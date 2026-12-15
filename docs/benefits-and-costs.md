# Benefits and costs

## What this workflow changes

- Builders version intent, requirements, constraints, boundaries, governance, security rules, UX guidelines, and acceptance cases as their primary project input.
- Consumers get a runnable artifact and a machine-readable build report. Operators can trace the artifact back to a specification digest and the checks run for that build.
- Acceptance cases give builders a repeatable way to request behavioral changes. Keep narrowly scoped cases alongside broader workflows and expected failures.
- The source cache gives maintainers a place to diagnose a compiler error, inspect a failed attempt, or perform a source review when policy requires one.
- Additional language targets can implement their own generation contract, artifact builder, and verifier while reusing specification handling, generation, and release reporting.

## What to budget for

| Cost | What changes it |
| --- | --- |
| Local inference | Model weights on disk, memory required to load the model, CPU or GPU time, power use, and repair attempts. |
| Hosted inference | Provider rates, input and output tokens, request volume, and retries. A repair includes the previous candidate and feedback. Check the configured provider's own rate card. |
| Build infrastructure | Container runtime, Java build image storage, compiler and test time, and the maintenance cost of keeping dependencies current. |
| Private storage | Specifications, model output, generated source, logs, and intermediate files accumulate until an operator removes old runs. |
| Human review | Spec writing, acceptance design, policy approval, application security review, and diagnosing behavior the tests did not cover. |

For a hosted provider with per-million-token rates, estimate inference spend as the sum over model calls of `(input tokens × input rate + output tokens × output rate) / 1,000,000`. The prototype allows a maximum of four attempts per build. Its default is two. A bundled demo uses zero model calls. For a local deployment, measure total wall time and peak memory using a representative sample of builds on the hardware you will use.

## Release criteria

A successful build establishes that compilation succeeded and the artifact met the specified acceptance cases. Treat governance and security statements as inputs for generation and for your review process. Container controls apply during platform-managed build and test. Any deployment of the artifact has its own runtime boundary and approval process. Budget for review of data handling and authorization, and retain the spec and release report for traceability.
