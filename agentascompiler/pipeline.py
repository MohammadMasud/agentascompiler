"""Coordinate generation, bounded repair, acceptance, and release."""

import os
import sys
from pathlib import Path

from .candidate import CandidateError, parse_candidate
from .model import Model
from .process import StageError
from .spec import BuildError
from .storage import create_cache_run, digest, json_text, publish


def build_project(spec, options):
    from .java_target import JavaTarget

    output = options.out or Path("dist") / spec["name"]
    if os.path.lexists(output.expanduser()):
        raise BuildError(f"output already exists: {output}")

    target = JavaTarget(spec, options)
    target.preflight()
    model = None if options.demo else Model(
        options.base_url, options.model, options.api_key_env, options.model_timeout,
    )

    cache = create_cache_run()
    print(f"Private build cache {cache}", file=sys.stderr, flush=True)
    spec_data = json_text(spec)
    (cache / "spec.json").write_text(spec_data, encoding="utf-8")
    feedback = None
    previous = None
    attempts = 1 if options.demo else options.attempts

    for number in range(1, attempts + 1):
        attempt = cache / f"attempt-{number}"
        attempt.mkdir()
        print(f"Build attempt {number} of {attempts}", file=sys.stderr, flush=True)
        try:
            if model is None:
                candidate = target.demo_candidate()
            else:
                answer = model.generate(target.prompt, spec, previous, feedback)
                (attempt / "model-output.txt").write_text(answer, encoding="utf-8", errors="backslashreplace")
                candidate = parse_candidate(answer)
            previous = candidate
            (attempt / "plan.json").write_text(json_text(candidate["plan"]), encoding="utf-8")
            artifact, checks = target.build_and_test(candidate["source"], attempt)
        except (CandidateError, StageError) as error:
            feedback = str(error)[:6000]
            (attempt / "failure.txt").write_text(feedback + "\n", encoding="utf-8")
            if number == attempts:
                raise BuildError(f"all {attempts} build attempt(s) failed; see {attempt / 'failure.txt'}") from error
            continue

        report = {
            "report_version": 1,
            "target": spec["target"],
            "artifact": {"file": artifact.name, "sha256": digest(artifact.read_bytes())},
            "spec_sha256": digest(spec_data.encode("utf-8")),
            "generator": {"kind": "demo"} if model is None else {"kind": "model", "name": model.name},
            "attempts": number,
            "build_environment": target.environment,
            "acceptance_cases": checks,
        }
        return publish(output, artifact, report)
