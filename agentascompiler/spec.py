"""Load and validate the builder's specification and acceptance cases."""

import json
import re
from pathlib import Path


class BuildError(Exception):
    """An actionable platform error."""


class SpecError(BuildError):
    """A builder-authored specification is invalid."""


BUILDER_SECTIONS = (
    "intent", "requirements", "constraints", "boundaries", "governance",
    "security_perimeter", "ux_guidelines",
)
HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
PROJECT_NAME = re.compile(r"[a-z][a-z0-9-]{0,63}")
MAX_SPEC_BYTES = 128 * 1024


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def require_fields(value, required, optional, label):
    if not isinstance(value, dict):
        raise SpecError(f"{label} must be an object")
    missing = required - value.keys()
    extra = value.keys() - required - optional
    if missing:
        raise SpecError(f"{label} is missing: {', '.join(sorted(missing))}")
    if extra:
        raise SpecError(f"{label} has unknown fields: {', '.join(sorted(extra))}")


def require_text(value, label, limit=8192, allow_empty=False):
    if not isinstance(value, str) or len(value) > limit or (not allow_empty and not value.strip()):
        raise SpecError(f"{label} must be text of at most {limit} characters")
    try:
        encoded = value.encode("utf-8")
    except UnicodeError as error:
        raise SpecError(f"{label} must contain valid UTF-8 text") from error
    if len(encoded) > limit:
        raise SpecError(f"{label} must use at most {limit} bytes in UTF-8")


def validate_case(case, kind, index):
    label = f"acceptance[{index}]"
    if kind == "cli":
        require_fields(case, {"name", "args", "exit_code", "stdout"}, {"stderr"}, label)
        args = case["args"]
        if not isinstance(args, list) or len(args) > 32:
            raise SpecError(f"{label}.args must contain at most 32 strings")
        for arg in args:
            require_text(arg, f"{label}.args", 1024, allow_empty=True)
            if "\x00" in arg:
                raise SpecError(f"{label}.args cannot contain NUL")
        if type(case["exit_code"]) is not int or not 0 <= case["exit_code"] <= 125:
            raise SpecError(f"{label}.exit_code must be an integer from 0 to 125")
        require_text(case["stdout"], f"{label}.stdout", allow_empty=True)
        require_text(case.get("stderr", ""), f"{label}.stderr", allow_empty=True)
    else:
        require_fields(case, {"name", "method", "path", "status", "response"}, {"request", "content_type"}, label)
        if not isinstance(case["method"], str) or case["method"] not in HTTP_METHODS:
            raise SpecError(f"{label}.method must be one of {', '.join(sorted(HTTP_METHODS))}")
        path = case["path"]
        require_text(path, f"{label}.path", 2048)
        if not path.startswith("/") or path.startswith("//") or not re.fullmatch(r"/[A-Za-z0-9._~/%?=&+,:@!-]*", path):
            raise SpecError(f"{label}.path must be an origin-relative URL with optional query")
        if re.search(r"%(?![0-9A-Fa-f]{2})", path):
            raise SpecError(f"{label}.path has invalid percent encoding")
        if type(case["status"]) is not int or not 200 <= case["status"] <= 599:
            raise SpecError(f"{label}.status must be an integer from 200 to 599")
        if case.get("request") and case["method"] in {"GET", "DELETE", "OPTIONS"}:
            raise SpecError(f"{label}.request is supported for POST, PUT, and PATCH")
        require_text(case.get("request", ""), f"{label}.request", allow_empty=True)
        require_text(case["response"], f"{label}.response", allow_empty=True)
        if "content_type" in case:
            require_text(case["content_type"], f"{label}.content_type", 128)
            if not re.fullmatch(r"[ -~]+", case["content_type"]):
                raise SpecError(f"{label}.content_type must contain printable ASCII")
    require_text(case["name"], f"{label}.name", 80)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]*", case["name"]):
        raise SpecError(f"{label}.name may contain letters, digits, spaces, dots, underscores, and hyphens")


def load_spec(path: Path):
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_SPEC_BYTES + 1)
        if len(data) > MAX_SPEC_BYTES:
            raise SpecError("specification exceeds 128 KiB")
        spec = json.loads(data, object_pairs_hook=unique_object)
    except (OSError, ValueError, RecursionError) as error:
        raise SpecError(f"cannot read specification: {error}") from error

    sections = set(BUILDER_SECTIONS)
    require_fields(spec, {"version", "name", "target", "acceptance"} | sections, set(), "spec")
    if type(spec["version"]) is not int or spec["version"] != 1:
        raise SpecError("spec.version must be 1")
    if not isinstance(spec["name"], str) or not PROJECT_NAME.fullmatch(spec["name"]):
        raise SpecError("spec.name must be a lowercase slug up to 64 characters")
    require_fields(spec["target"], {"language", "kind"}, set(), "spec.target")
    if spec["target"]["language"] != "java" or spec["target"]["kind"] not in ("cli", "http"):
        raise SpecError("spec.target must select java with kind cli or http")

    require_text(spec["intent"], "spec.intent")
    for section in BUILDER_SECTIONS[1:]:
        values = spec[section]
        if not isinstance(values, list) or not 1 <= len(values) <= 32:
            raise SpecError(f"spec.{section} must contain 1 to 32 statements")
        for value in values:
            require_text(value, f"spec.{section}", 2048)

    cases = spec["acceptance"]
    if not isinstance(cases, list) or not 1 <= len(cases) <= 32:
        raise SpecError("spec.acceptance must contain 1 to 32 cases")
    names = set()
    for index, case in enumerate(cases):
        validate_case(case, spec["target"]["kind"], index)
        name = case["name"]
        if name in names:
            raise SpecError(f"duplicate acceptance case: {name}")
        names.add(name)
    return spec
