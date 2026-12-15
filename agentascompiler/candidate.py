"""Validate the model's Java source handoff before writing any files."""

import json

from .spec import BuildError, unique_object


class CandidateError(BuildError):
    """The model returned an invalid candidate envelope."""


def parse_candidate(answer):
    text = answer.strip()
    if text.startswith("```json\n") and text.endswith("\n```"):
        text = text[8:-4]
    try:
        data = json.loads(text, object_pairs_hook=unique_object)
    except (ValueError, RecursionError) as error:
        raise CandidateError("return one JSON object with plan and source fields") from error
    if not isinstance(data, dict) or data.keys() != {"plan", "source"}:
        raise CandidateError("return exactly two fields, plan and source")
    plan = data["plan"]
    source = data["source"]
    if (not isinstance(plan, list) or not 1 <= len(plan) <= 12
            or any(not isinstance(step, str) or not step.strip() or len(step) > 400 for step in plan)):
        raise CandidateError("plan must contain 1 to 12 short implementation steps")
    if not isinstance(source, str) or not source.strip() or "\x00" in source:
        raise CandidateError("source must contain a complete Java compilation unit")
    try:
        if len(source.encode("utf-8")) > 64 * 1024:
            raise CandidateError("source must be at most 64 KiB")
        for step in plan:
            step.encode("utf-8")
    except UnicodeError as error:
        raise CandidateError("plan and source must contain valid UTF-8 text") from error
    return data
