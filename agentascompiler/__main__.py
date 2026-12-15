"""Command-line entry point for AgentAsCompiler."""

import argparse
import os
import re
import sys
from pathlib import Path

from .java_target import DEFAULT_JDK_IMAGE
from .spec import BuildError, load_spec


def bounded_int(low, high):
    def parse(value):
        try:
            number = int(value)
        except ValueError as error:
            raise argparse.ArgumentTypeError("expected an integer") from error
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(f"expected an integer from {low} to {high}")
        return number
    return parse


def main(argv=None):
    parser = argparse.ArgumentParser(prog="agentascompiler", description="Build tested artifacts from a specification.")
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate", help="validate a specification")
    validate.add_argument("spec", type=Path)
    build = commands.add_parser("build", help="generate, build, test, and publish an artifact")
    build.add_argument("spec", type=Path)
    build.add_argument("--out", type=Path, help="new release directory; defaults to dist/<name>")
    build.add_argument("--demo", action="store_true", help="use the bundled implementation for an example")
    build.add_argument("--trusted-host-demo", action="store_true", help="use the local JDK for a bundled demo")
    build.add_argument("--base-url", default=os.getenv("AAC_BASE_URL", "http://127.0.0.1:11434/v1"))
    build.add_argument("--model", default=os.getenv("AAC_MODEL", ""))
    build.add_argument("--api-key-env", default="AAC_API_KEY", metavar="ENV_VAR")
    build.add_argument("--model-timeout", type=bounded_int(1, 600), default=120, metavar="SECONDS")
    build.add_argument("--stage-timeout", type=bounded_int(5, 300), default=60, metavar="SECONDS")
    build.add_argument("--attempts", type=bounded_int(1, 4), default=2)
    build.add_argument("--image", default=os.getenv("AAC_JDK_IMAGE", DEFAULT_JDK_IMAGE),
                       help=f"Java worker image (default: {DEFAULT_JDK_IMAGE})")
    args = parser.parse_args(argv)

    try:
        spec = load_spec(args.spec)
        kind = spec["target"]["kind"]
        if args.command == "validate":
            print(f"Valid Java {kind} specification with {len(spec['acceptance'])} acceptance cases.")
            return 0
        if args.trusted_host_demo and not args.demo:
            raise BuildError("--trusted-host-demo requires --demo")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", args.api_key_env):
            raise BuildError("--api-key-env must be an environment variable name")

        from .pipeline import build_project

        output = build_project(spec, args)
        print(f"Published {output / (spec['name'] + '.jar')}")
        print(f"Build report {output / 'build-report.json'}")
        return 0
    except (BuildError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Build interrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
