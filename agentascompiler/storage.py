"""Private debugging runs and atomic publication of successful builds."""

import hashlib
import json
import os
import shutil
import stat
import tempfile
from pathlib import Path

from .spec import BuildError


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def create_cache_run():
    cache_base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache").expanduser()
    cache = cache_base / "agentascompiler"
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = cache.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise BuildError(f"private cache must be a directory owned by you with mode 700: {cache}")
    return Path(tempfile.mkdtemp(prefix="run-", dir=cache.resolve()))


def publish(output, artifact, report):
    output = output.expanduser().absolute()
    output.parent.mkdir(parents=True, exist_ok=True)
    if os.path.lexists(output):
        raise BuildError(f"output already exists: {output}")
    staging = Path(tempfile.mkdtemp(prefix=".aac-release-", dir=output.parent))
    try:
        shutil.copyfile(artifact, staging / artifact.name)
        (staging / "build-report.json").write_text(json_text(report), encoding="utf-8")
        try:
            staging.rename(output)
        except OSError as error:
            raise BuildError(f"could not publish build to {output}: {error.strerror}") from error
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return output
