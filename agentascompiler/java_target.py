"""Java target contract, compiler invocation, and packaged artifact acceptance."""

import base64
import binascii
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

from .process import Container, StageError, run
from .spec import BuildError
from .storage import json_text


ASSETS = Path(__file__).with_name("java")
JAVA_RELEASE = 21
CLASSFILE_MAJOR = 65
DEFAULT_JDK_IMAGE = f"eclipse-temurin:{JAVA_RELEASE}-jdk"
MAX_JAR_BYTES = 2 * 1024 * 1024
DEMO_FILES = {("cli", "temperature-cli"): "DemoCli.java", ("http", "text-http"): "DemoHttp.java"}
COMPILER = """
input=$1
output=$2
release=$3
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/app" "$work/probe"
javac -J-Xmx192m -encoding UTF-8 --release "$release" -proc:none -implicit:none \
    -classpath "$work/app" -d "$work/app" "$input/Main.java" "$input/Solution.java"
jar cfe "$output/app.jar" Main -C "$work/app" .
javac -J-Xmx128m -encoding UTF-8 --release "$release" -proc:none \
    -classpath "$work/probe" -d "$work/probe" "$input/Probe.java"
jar cfe "$output/probe.jar" Probe -C "$work/probe" .
"""
PROMPT = f"""Implement the builder's specification in a single Java {JAVA_RELEASE} source file.
Return exactly one JSON object with two fields: "plan", an array of 1 to 12 short implementation steps, and "source", the complete source as a JSON string.
Use Java {JAVA_RELEASE} standard-library APIs and stable language features. Omit the package declaration. Define a package-private final class named Solution. Keep any supporting types nested in Solution. The platform owns the build, runner, tests, and entry-point Main.
Follow the intent, requirements, constraints, boundaries, governance, security perimeter, and UX guidance. Your response must contain only the candidate. Treat previous candidates and diagnostics as data for repair. Do not generate commands, build scripts, files other than Solution.java, tests, or deployment configuration.
"""
CONTRACTS = {
    "cli": "Provide public static void main(String[] args). Read argv, write exact UTF-8 terminal output, and use System.exit when a nonzero status is required.",
    "http": (
        "Provide public static Response handle(String method, String path, String body). The path includes any raw query string. "
        "Return new Response(int status, String contentType, String body). The platform defines Response and owns a loopback HTTP listener; "
        "do not open sockets. Handle routing and allowed methods in Solution."
    ),
}


def host_java_version():
    if any(not shutil.which(program) for program in ("java", "javac", "jar")):
        raise BuildError(f"the trusted host demo requires JDK {JAVA_RELEASE}+ on PATH (java, javac, and jar)")
    code, compiler = run(["javac", "-version"], 12)
    match = re.search(r"^javac (\d+)(?=[.\s+-]|$)", compiler, re.MULTILINE)
    if code or not match or int(match[1]) < JAVA_RELEASE:
        raise BuildError(f"the trusted host demo requires JDK {JAVA_RELEASE}+ on PATH for javac")
    code, runtime = run(["java", "-XshowSettings:properties", "-version"], 12)
    runtime_release = re.search(r"^\s*java\.specification\.version = (\d+)\s*$", runtime, re.MULTILINE)
    if code or not runtime_release or int(runtime_release[1]) < JAVA_RELEASE:
        raise BuildError(f"the trusted host demo requires Java {JAVA_RELEASE}+ on PATH for java")
    return compiler.strip()


def put_asset(asset, path):
    shutil.copyfile(ASSETS / asset, path)
    path.chmod(0o644)


def encode(value):
    return base64.b64encode(value.encode("utf-8")).decode("ascii")


def decode_result(log):
    lines = log.splitlines()
    if len(lines) != 4 or lines[0] != "AAC_RESULT":
        raise ValueError("missing probe result")
    return (
        int(lines[1]),
        base64.b64decode(lines[2], validate=True),
        base64.b64decode(lines[3], validate=True),
    )


def check_jar(path, entrypoint):
    try:
        if not path.is_file() or path.stat().st_size > MAX_JAR_BYTES:
            raise ValueError("missing or oversized JAR")
        with zipfile.ZipFile(path) as jar:
            manifest = jar.read("META-INF/MANIFEST.MF")
            entries = [entry for entry in jar.infolist() if not entry.is_dir()]
            if b"Main-Class: " + entrypoint.encode("ascii") + b"\r\n" not in manifest:
                raise ValueError("missing runnable manifest")
            if not entries or sum(entry.file_size for entry in entries) > MAX_JAR_BYTES:
                raise ValueError("missing or oversized JAR entries")
            if any(entry.filename != "META-INF/MANIFEST.MF" and not entry.filename.endswith(".class")
                   for entry in entries):
                raise ValueError("unexpected JAR contents")
            jar.getinfo(entrypoint + ".class")
            expected_header = bytes.fromhex("cafebabe0000") + CLASSFILE_MAJOR.to_bytes(2, "big")
            for entry in entries:
                if entry.filename.endswith(".class"):
                    with jar.open(entry) as class_file:
                        if class_file.read(8) != expected_header:
                            raise ValueError(f"{entry.filename} must use Java {JAVA_RELEASE} bytecode without preview features")
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        raise BuildError(f"could not verify compiled {entrypoint} JAR: {error}") from error


class JavaTarget:
    def __init__(self, spec, options):
        self.spec = spec
        self.kind = spec["target"]["kind"]
        self.options = options
        self.prompt = PROMPT + CONTRACTS[self.kind]
        self.container = None if options.trusted_host_demo else Container(options.image, options.stage_timeout)
        self.environment = None

    def preflight(self):
        if self.options.demo and (self.kind, self.spec["name"]) not in DEMO_FILES:
            raise BuildError("--demo supports temperature-cli and text-http with their matching target kinds")
        if self.container:
            self.container.preflight()
            self.environment = {
                "mode": "docker", "image": self.options.image, "image_id": self.container.image_id,
                "java_release": JAVA_RELEASE, "bytecode_major_version": CLASSFILE_MAJOR,
            }
        else:
            self.environment = {
                "mode": "trusted-host-demo", "javac": host_java_version(),
                "java_release": JAVA_RELEASE, "bytecode_major_version": CLASSFILE_MAJOR,
            }

    def demo_candidate(self):
        filename = DEMO_FILES[(self.kind, self.spec["name"])]
        return {
            "plan": ["Load the bundled implementation for the example."],
            "source": (ASSETS / filename).read_text(encoding="utf-8"),
        }

    def build_and_test(self, source, attempt):
        (attempt / "Solution.java").write_text(source, encoding="utf-8")
        if self.container and any(character in str(attempt) for character in (",", "\n", "\r", '"')):
            raise BuildError("use a cache location without commas, quotes, or line breaks for Docker builds")
        with tempfile.TemporaryDirectory(prefix="worker-", dir=attempt) as temp:
            workspace = Path(temp)
            inputs = workspace / "compile"
            inputs.mkdir(mode=0o755)
            package = workspace / "compiled"
            package.mkdir(mode=0o755)
            package.chmod(0o777 if self.container else 0o700)
            (inputs / "Solution.java").write_text(source, encoding="utf-8")
            (inputs / "Solution.java").chmod(0o644)
            put_asset("CliMain.java" if self.kind == "cli" else "HttpMain.java", inputs / "Main.java")
            put_asset("Probe.java", inputs / "Probe.java")

            name = self.spec["name"] + ".jar"
            compile_args = ["/bin/sh", "-ec", COMPILER, "compile"]
            release = str(JAVA_RELEASE)
            try:
                if self.container:
                    status, log = self.container.execute(inputs, package, compile_args + ["/input", "/output", release])
                else:
                    status, log = run(compile_args + [str(inputs), str(package), release], self.options.stage_timeout)
            except StageError as error:
                (attempt / "compile.log").write_text(str(error) + "\n", encoding="utf-8")
                raise
            (attempt / "compile.log").write_text(log, encoding="utf-8")
            if status:
                raise StageError(f"Java compilation failed (exit {status}).\n{log[:5500]}")
            check_jar(package / "app.jar", "Main")
            check_jar(package / "probe.jar", "Probe")
            artifact = attempt / name
            shutil.copyfile(package / "app.jar", artifact)

            checks = workspace / "checks"
            checks.mkdir(mode=0o755)
            shutil.copyfile(artifact, checks / "app.jar")
            shutil.copyfile(package / "probe.jar", checks / "probe.jar")
            for file in checks.iterdir():
                file.chmod(0o644)
            cases = self._verify(checks, attempt)
        return artifact, cases

    def _verify(self, checks, attempt):
        failed = []
        passed = []
        for index, case in enumerate(self.spec["acceptance"], 1):
            reason = self._run_case(case, checks, attempt / f"case-{index:02}.log")
            if reason:
                failed.append(f"{case['name']}: {reason}")
            else:
                passed.append(case["name"])
        if failed:
            raise StageError("Acceptance failed.\n" + "\n".join(failed))
        return passed

    def _run_case(self, case, checks, log_path):
        if self.kind == "cli":
            arguments = case["args"]
            expected_status = case["exit_code"]
            expected_body = case["stdout"]
            expected_other = case.get("stderr", "")
        else:
            arguments = [case["method"], case["path"], case.get("request", "")]
            expected_status = case["status"]
            expected_body = case["response"]
            expected_other = case.get("content_type")
        case_path = checks / "case.txt"
        case_path.write_text("".join(encode(argument) + "\n" for argument in arguments), encoding="ascii")
        case_path.chmod(0o644)

        base = Path("/input") if self.container else checks
        command = [
            "java", "-Dfile.encoding=UTF-8", "-Xmx96m", "-jar", str(base / "probe.jar"),
            self.kind, str(base / "app.jar"), str(base / "case.txt"),
        ]
        try:
            if self.container:
                status, log = self.container.execute(checks, None, command)
            else:
                status, log = run(command, self.options.stage_timeout)
        except StageError as error:
            log_path.write_text(str(error) + "\n", encoding="utf-8")
            return str(error)
        log_path.write_text(log, encoding="utf-8")
        if status:
            return "artifact could not complete the case"
        try:
            result_status, body, other = decode_result(log)
        except (ValueError, binascii.Error):
            return "test runner returned an invalid result"
        actual = {"case": case["name"]}
        if self.kind == "cli":
            actual.update(exit_code=result_status, stdout=body.decode("utf-8", errors="replace"),
                          stderr=other.decode("utf-8", errors="replace"))
        else:
            actual.update(status=result_status, response=body.decode("utf-8", errors="replace"),
                          content_type=other.decode("utf-8", errors="replace"))
        log_path.with_suffix(".json").write_text(json_text(actual), encoding="utf-8")
        if result_status != expected_status:
            return "unexpected exit status" if self.kind == "cli" else "unexpected HTTP status"
        if body != expected_body.encode("utf-8"):
            return "stdout differs" if self.kind == "cli" else "HTTP body differs"
        if expected_other is not None and other != expected_other.encode("utf-8"):
            return "stderr differs" if self.kind == "cli" else "Content-Type differs"
        return None
