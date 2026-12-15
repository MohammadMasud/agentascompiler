"""Bounded subprocess execution and isolated Java worker invocations."""

import os
import selectors
import signal
import subprocess
import time
import uuid

from .spec import BuildError


class StageError(BuildError):
    """Compilation or acceptance feedback that can be sent to the model."""


def run(command, timeout, cwd=None):
    deadline = time.monotonic() + timeout
    output = bytearray()
    child_env = os.environ.copy()
    for name in ("JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "JDK_JAVAC_OPTIONS", "_JAVA_OPTIONS", "CLASSPATH"):
        child_env.pop(name, None)
    child_env["LC_ALL"] = "C"
    try:
        process = subprocess.Popen(
            command, cwd=cwd, env=child_env, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True,
        )
    except OSError as error:
        raise BuildError(f"cannot start {command[0]}: {error.strerror}") from error
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    raise StageError("stage timed out")
                chunk = os.read(process.stdout.fileno(), 8192)
                if not chunk:
                    break
                output.extend(chunk)
                if len(output) > 64 * 1024:
                    raise StageError("stage output exceeded 64 KiB")
        remaining = max(0, deadline - time.monotonic())
        return process.wait(timeout=remaining), output.decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired as error:
        raise StageError("stage timed out") from error
    finally:
        if process.returncode is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
        process.stdout.close()


class Container:
    def __init__(self, image, timeout):
        self.image = image
        self.timeout = timeout

    def preflight(self):
        code, output = run(["docker", "image", "inspect", "--format", "{{.Id}}", self.image], 15)
        if code:
            tail = output.strip().splitlines()[-1:] or ["no Docker response"]
            raise BuildError(f"Docker preflight failed for {self.image}: {tail[0]}")
        self.image_id = output.strip()

    def execute(self, inputs, output, command):
        name = "aac-" + uuid.uuid4().hex
        mounts = ["--mount", f"type=bind,src={inputs},dst=/input,readonly"]
        if output is not None:
            mounts += ["--mount", f"type=bind,src={output},dst=/output"]
        options = [
            "--name", name, "--rm", "--pull=never", "--network=none", "--read-only",
            "--cap-drop=ALL", "--security-opt=no-new-privileges:true", "--user=65534:65534",
            "--pids-limit=96", "--memory=512m", "--memory-swap=512m", "--cpus=1",
            "--log-driver=none", "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777",
            "--workdir=/tmp", "--env", "HOME=/tmp", "--env", "LC_ALL=C",
        ]
        try:
            code, log = run(["docker", "run", *options, *mounts, "--entrypoint", command[0], self.image_id, *command[1:]], self.timeout)
        except (StageError, KeyboardInterrupt):
            run(["docker", "rm", "--force", name], 15)
            raise
        if code in (125, 126, 127):
            raise BuildError(f"Docker could not run the Java worker (exit {code}): {log.strip()[:1000]}")
        return code, log
