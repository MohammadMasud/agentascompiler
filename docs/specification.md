# Builder specification

A specification is a UTF-8 JSON document. Start by copying either file in [examples](../examples/). Keep the spec in version control and put secrets in your deployment environment. The generator receives the specification's descriptive sections in its prompt.

| Field | What to provide |
| --- | --- |
| `version` | The number `1`. |
| `name` | A lowercase project slug beginning with a letter, up to 64 characters. |
| `target` | `{"language":"java","kind":"cli"}` or `{"language":"java","kind":"http"}`. Both target Java 21. |
| `intent` | What the software should accomplish and who will use it. |
| `requirements` | Observable behavior, including failure behavior and edge cases. |
| `constraints` | Technical constraints such as supported formats and dependencies. |
| `boundaries` | What the application is permitted to read, write, and change. |
| `governance` | Release requirements, applicable standards, and approval expectations. |
| `security_perimeter` | Trust boundaries, data handling, allowed access, and expected failure behavior. |
| `ux_guidelines` | Terminal output and messages for a CLI, or API conventions and errors for an HTTP service. |
| `acceptance` | One to 32 named cases with builder-authored inputs and expected outcomes. |

The six descriptive sections after `intent` accept arrays of one to 32 text statements. The prototype gives these statements to the model as instructions. Express verifiable requirements as acceptance cases, then review additional obligations with your normal release controls.

## CLI acceptance

Each case requires a unique `name`, an `args` array of strings, an `exit_code` from 0 through 125, and exact `stdout` text. Optional `stderr` defaults to an empty string. Include trailing newlines explicitly as `\n`. A command receives one argument for each array item, including items that contain spaces.

## HTTP acceptance

Each case requires a unique `name`, a `method`, a URL `path` beginning with one slash, an HTTP `status` from 200 through 599, and exact UTF-8 `response` text. Optional `content_type` checks the exact response header, for example `text/plain; charset=utf-8`. The supported methods are GET, POST, PUT, PATCH, DELETE, and OPTIONS. POST, PUT, and PATCH accept an optional UTF-8 `request` body. Query strings are allowed. Percent-encode spaces and other characters outside the permitted URL syntax.

The generator receives the descriptive specification. Acceptance data stays with the platform. Repair requests can include compiler diagnostics and the names of failed cases, so use descriptive names without private data. Each case runs against the packaged artifact. The suite should cover invalid inputs, authorization or policy decisions that the app must make, and expected failure states.
