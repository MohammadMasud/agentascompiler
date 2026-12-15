import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from agentascompiler.__main__ import main
from agentascompiler.java_target import JAVA_RELEASE, check_jar, host_java_version
from agentascompiler.process import run
from agentascompiler.spec import BuildError


ROOT = Path(__file__).resolve().parents[1]


def has_compatible_jdk():
    try:
        host_java_version()
    except BuildError:
        return False
    return True


def identify_image(container):
    container.image_id = "sha256:fake-worker"


def local_worker(_container, inputs, output, command):
    # Exercise worker commands without requiring a Docker daemon for this test.
    translated = []
    for argument in command:
        if argument == "/output":
            argument = str(output)
        elif argument == "/input" or argument.startswith("/input/"):
            argument = str(inputs) + argument[len("/input"):]
        translated.append(argument)
    return run(translated, 30)


class JavaReleaseTests(unittest.TestCase):
    def test_host_preflight_accepts_newer_jdk_and_rejects_old_runtime(self):
        for release in (25, 17):
            with self.subTest(release=release):
                versions = [(0, "javac 25.0.1"), (0, f"    java.specification.version = {release}\n")]
                with patch("agentascompiler.java_target.shutil.which", return_value="/jdk/bin/tool"), \
                        patch("agentascompiler.java_target.run", side_effect=versions):
                    if release == 25:
                        self.assertEqual(host_java_version(), "javac 25.0.1")
                    else:
                        with self.assertRaisesRegex(BuildError, "requires Java 21"):
                            host_java_version()

    def test_jar_validator_rejects_old_and_preview_bytecode(self):
        with tempfile.TemporaryDirectory() as directory:
            artifact = Path(directory) / "app.jar"
            for major, minor in ((65, 0), (52, 0), (65, 65535)):
                with self.subTest(major=major, minor=minor):
                    with zipfile.ZipFile(artifact, "w") as jar:
                        jar.writestr("META-INF/MANIFEST.MF", b"Manifest-Version: 1.0\r\nMain-Class: Main\r\n\r\n")
                        jar.writestr("Main.class", bytes.fromhex("cafebabe00000041"))
                        jar.writestr("Solution.class", bytes.fromhex("cafebabe")
                                     + minor.to_bytes(2, "big") + major.to_bytes(2, "big"))
                    if (major, minor) == (65, 0):
                        check_jar(artifact, "Main")
                    else:
                        with self.assertRaisesRegex(BuildError, "Java 21 bytecode"):
                            check_jar(artifact, "Main")


@unittest.skipUnless(has_compatible_jdk(), "JDK 21+ is required for host integration tests")
class PipelineTests(unittest.TestCase):
    def test_model_repair_publishes_only_binary_and_report(self):
        broken = {"plan": ["Initial candidate"], "source": "final class Solution {"}
        source = (ROOT / "agentascompiler/java/DemoCli.java").read_text(encoding="utf-8")
        source = source.replace("Integer.parseInt(args[0])", "Integer.parseInt(java.util.List.of(args).getFirst())")
        fixed = {"plan": ["Repair candidate"], "source": source}
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            output = workspace / "release"
            cache_base = workspace / "cache"
            with patch.dict(os.environ, {"XDG_CACHE_HOME": str(cache_base)}), \
                    patch("agentascompiler.process.Container.preflight", new=identify_image), \
                    patch("agentascompiler.process.Container.execute", new=local_worker), \
                    patch("agentascompiler.model.Model.generate") as generate, \
                    contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                generate.side_effect = [json.dumps(broken), json.dumps(fixed)]
                code = main([
                    "build", str(ROOT / "examples/temperature-cli.json"), "--model", "test",
                    "--out", str(output),
                ])

            self.assertEqual(code, 0)
            self.assertEqual(generate.call_count, 2)
            self.assertIn("compilation failed", generate.call_args_list[1][0][-1])
            self.assertEqual({file.name for file in output.iterdir()}, {"temperature-cli.jar", "build-report.json"})
            report = json.loads((output / "build-report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["attempts"], 2)
            self.assertEqual(len(report["acceptance_cases"]), 4)
            self.assertEqual(report["build_environment"]["java_release"], 21)
            self.assertEqual(report["build_environment"]["bytecode_major_version"], 65)
            with zipfile.ZipFile(output / "temperature-cli.jar") as jar:
                self.assertIn("Solution.class", jar.namelist())
                self.assertEqual(jar.read("Solution.class")[:8], bytes.fromhex("cafebabe00000041"))
                self.assertFalse(any(name.endswith(".java") for name in jar.namelist()))
            private = cache_base / "agentascompiler"
            self.assertEqual(private.stat().st_mode & 0o777, 0o700)
            run_dir, = private.iterdir()
            self.assertEqual(run_dir.stat().st_mode & 0o777, 0o700)
            self.assertTrue((run_dir / "attempt-1" / "failure.txt").is_file())
            self.assertEqual((run_dir / "attempt-2" / "Solution.java").read_text(encoding="utf-8"), source)
            result = subprocess.check_output(["java", "-jar", str(output / "temperature-cli.jar"), "25"])
            self.assertEqual(result, b"77.0\n")

    def test_http_handler_without_socket_access(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            assets = ROOT / "agentascompiler" / "java"
            sources = [
                shutil.copyfile(assets / "HttpMain.java", workspace / "Main.java"),
                shutil.copyfile(assets / "DemoHttp.java", workspace / "Solution.java"),
                ROOT / "tests" / "HttpContractCheck.java",
            ]
            code, output = run(
                ["javac", "--release", str(JAVA_RELEASE), "-encoding", "UTF-8",
                 "-d", directory, *(str(source) for source in sources)], 20,
            )
            self.assertEqual(code, 0, output)
            code, output = run(["java", "-cp", directory, "HttpContractCheck"], 15)
            self.assertEqual(code, 0, output)

    def test_failed_acceptance_does_not_publish(self):
        spec = json.loads((ROOT / "examples/temperature-cli.json").read_text(encoding="utf-8"))
        spec["acceptance"] = [{"name": "wrong answer", "args": ["0"], "exit_code": 0, "stdout": "wrong\n"}]
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            spec_path = workspace / "spec.json"
            spec_path.write_text(json.dumps(spec), encoding="utf-8")
            output = workspace / "release"
            cache_base = workspace / "cache"
            with patch.dict(os.environ, {"XDG_CACHE_HOME": str(cache_base)}), contextlib.redirect_stderr(io.StringIO()):
                code = main(["build", str(spec_path), "--demo", "--trusted-host-demo", "--out", str(output)])
            self.assertEqual(code, 1)
            self.assertFalse(output.exists())
            failure, = cache_base.glob("agentascompiler/run-*/attempt-1/failure.txt")
            self.assertIn("wrong answer: stdout differs", failure.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
