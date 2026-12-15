# Architecture and controls

```mermaid
flowchart LR
    S[Builder specification] --> V[Python validator]
    V --> M[Local or hosted model]
    M --> C[Private candidate cache]
    C --> J[Java compiler and JAR packager]
    J --> T[Packaged artifact acceptance]
    T -->|passes| R[Runnable JAR and build report]
    T -->|fails within budget| M
    J -->|fails within budget| M
```

1. The validator checks the JSON structure, target, and acceptance cases before a model call or build starts.
2. A configurable model returns a plan and one Java compilation unit. The platform supplies the model's filename, generated-entry-point contract, and all build commands. It controls the retries and sends limited failure feedback.
3. The Java worker compiles the solution and acceptance probe with `javac --release 21` and annotation processing disabled. It verifies Java 21 class files (major version 65 with preview features disabled) and packages the runnable artifact. A platform-owned entry point passes arguments to the CLI implementation or handles loopback HTTP transport for the service.
4. Acceptance launches the packaged artifact with builder-authored inputs. CLI cases check the exit status, stdout, and stderr. HTTP cases use an ephemeral loopback port and check status, body, and optionally Content-Type. Expected values stay in the Python process. Each case starts a fresh process, so cases are independent.
5. The release directory gets the verified JAR and JSON report. Failed attempts keep their debug material in the cache.

## Build isolation and application behavior

The Docker worker uses a preinstalled image, disables external networking, mounts its inputs read-only, and runs as a non-root user with a read-only root filesystem, dropped capabilities, and no new privileges. Docker retains the loopback interface for the HTTP probe. The compiler gets a scratch output mount and the acceptance worker gets a bounded temporary filesystem. Memory, CPU, process count, stage duration, and log size are limited. The container does not get host credentials, the model API key, or the Docker socket as inputs. The reported Docker image ID identifies the local image used. Override the default Temurin JDK 21 image with `--image` or `AAC_JDK_IMAGE`. Use an image with a POSIX shell and a JDK that supports `--release 21`. The build report records the Java release and bytecode version.

Treat model output and resulting artifacts as untrusted code. A container shares kernel and engine infrastructure with other workloads. Deploying the JAR also creates a separate runtime boundary. In the HTTP target, the platform wrapper binds to loopback and limits the UTF-8 request and response body, while the generated code implements application behavior. Apply your own deployment controls for authentication, secret access, network exposure, observability, and workload isolation.

The build report records checks and provenance. It is unsigned. With a hosted model, the descriptive specification and repair context leave your machine. The debug cache contains the original acceptance data and must be protected as build data. Its directory is owner-only on Unix, the CLI checks those permissions, and each run has its own private directory.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Docker preflight failed | Start Docker, use the correct context, and pull the configured JDK image. Confirm that the CLI can access the daemon and the daemon can mount the cache directory. |
| Compiler reports that release 21 is unsupported | Use a JDK 21 or newer image. For host demos, check both `javac -version` and `java -version`. |
| A model request fails | Check the API prefix, exact model ID, token environment variable, and endpoint availability. Model request timeouts can be changed with `--model-timeout`. |
| All build attempts failed | Read the private `failure.txt`, `compile.log`, and per-case logs. Refine the descriptive spec and cases or choose a model with stronger Java support. |
| Acceptance timed out | Inspect the failed case and the generated code's startup and termination paths. `--stage-timeout` bounds each compiler or probe invocation. |
| HTTP host demo reports a socket error | Run the demo in an environment that permits binding to IPv4 loopback or use the Docker worker. |
| Output already exists | Pass a new `--out` directory. Each published build has its own artifact and report. |

## Add a language target

The prototype shares the spec loader, model endpoint, bounded retries, cache, and release writer. `JavaTarget` is the first compiler adapter. When adding a language, extend the spec validator and route target selection through the pipeline. Define the source contract, native compiler invocation, artifact validation, and a packaged-artifact probe. Update the release reporting and CLI artifact name handling for the new output type. Keep the execution boundary independent of model requests and add a runnable example for each supported application kind.

[Docker container run reference](https://docs.docker.com/reference/cli/docker/container/run) · [Java 21 compiler reference](https://docs.oracle.com/en/java/javase/21/docs/specs/man/javac.html)
