# AgentAsCompiler

AgentAsCompiler takes a software builder's specification and delivers a tested executable artifact. The first target is Java 21 LTS, with command-line programs and HTTP services. The Python CLI coordinates the model, compilation, acceptance testing, and release. The Java toolchain builds JVM bytecode and packages it in a runnable JAR.

The builder maintains the intent, requirements, constraints, boundaries, governance, security perimeter, UX guidance, and acceptance cases. Generated Java source stays in a private local debug cache. Each successful release contains the JAR and a build report with its SHA-256 checksum, canonical JSON specification checksum, build environment, and passing case names.

## The code-free software vision

This prototype explores **code-free software**, a development model with two durable artifacts. The human-language specification captures what people want the software to do. The machine-executable artifact delivers that behavior as native machine code or, for Java, JVM bytecode in a runnable JAR.

Generated source, agent plans, and build logs are temporary intermediates for tracking and debugging. The prototype retains them so builders can inspect a run. Once the agents and build environment can reliably reproduce a build from the same specification, builders could regenerate those intermediates on demand and discard them after each run.

Once the Agent-as-Compiler matures, the next natural progression would be toward Agent-as-Runtime, where an agent runtime (similar to the JVM) is installed to bypass traditional compilation and process human language into executable instructions using just-in-time (JIT) compilation.

## Quick start

Use macOS or Linux with Python 3.8 or later and a running Docker engine that can mount files from your home or cache directory. The CLI uses Python's standard library. Docker builds use the Eclipse Temurin JDK 21 image. Run the resulting JAR with Java 21 or later.

```sh
git clone https://github.com/MohammadMasud/agentascompiler.git
cd agentascompiler
docker pull eclipse-temurin:21-jdk
python3 -m agentascompiler validate examples/temperature-cli.json
python3 -m agentascompiler build examples/temperature-cli.json --demo
python3 -m agentascompiler build examples/text-http.json --demo
```

The bundled demos run without a model. Run the CLI artifact:

```sh
java -jar dist/temperature-cli/temperature-cli.jar 25
```

It prints `77.0`. Start the HTTP artifact:

```sh
java -jar dist/text-http/text-http.jar --port 8080
```

In another terminal:

```sh
curl -fsS http://127.0.0.1:8080/health
curl -fsS --data-binary 'Hello, world' http://127.0.0.1:8080/uppercase
```

The service binds to IPv4 loopback. Stop it with Ctrl-C. Use `--out path/to/new-release` to build again into a fresh directory. The CLI refuses to overwrite an existing release.

For a bundled demo on a machine with JDK 21 or later and without Docker, add `--demo --trusted-host-demo`:

```sh
python3 -m agentascompiler build examples/temperature-cli.json --demo --trusted-host-demo --out dist/host-cli
```

The HTTP demo needs permission to bind to loopback on the host when using that option. Model-generated candidates always use the Docker worker.

If you previously set `AAC_JDK_IMAGE`, update it to a JDK 21 or newer image, or unset it to use the default. Rebuild older JARs into a fresh release directory with `--out` to produce Java 21 bytecode.

## Build your own application

1. Copy an example JSON spec. Set a unique project name and fill in the descriptive sections and acceptance cases. [Specification reference](docs/specification.md)
2. Start a local OpenAI-compatible model server or configure a hosted endpoint. [Model configuration](docs/model-configuration.md)
3. Validate the spec, then run a model build without `--demo`.

```sh
export AAC_MODEL='your-installed-model'
python3 -m agentascompiler validate my-app.json
python3 -m agentascompiler build my-app.json
```

The default endpoint is `http://127.0.0.1:11434/v1`. Use `--base-url` or `AAC_BASE_URL` to override it. Use `--attempts` to set a budget from one to four candidates. When a compiler or acceptance step fails, the agent can repair the candidate within that budget. Only a passing candidate reaches the release directory.

## Inspect a build

Read `dist/<name>/build-report.json` for the JAR and specification digests, build mode, Java bytecode version, generator, and acceptance results. A debug cache path is printed at the start of each build. It contains the spec, model responses, implementation plans, Java source, and attempt logs. The default cache is `~/.cache/agentascompiler/`. Use `XDG_CACHE_HOME` to configure its parent directory. Keep it outside version control and remove old run folders according to your retention needs.

The prototype builds standard-library applications and exercises builder-authored examples. Text in the governance and security sections guides generation. The isolation controls and acceptance checks are the executable gates. Review your specification and artifact before distributing it or granting deployment access. [Architecture, controls, and troubleshooting](docs/architecture.md)

## More documentation

- [Benefits, operating costs, and release criteria](docs/benefits-and-costs.md)
- [Specification and acceptance case reference](docs/specification.md)
- [Local and hosted model configuration](docs/model-configuration.md)
- [Architecture, controls, and adding a language](docs/architecture.md)

Run the repository tests with `python3 -m unittest discover -s tests -v`. Put a JDK 21 or later on `PATH` to run the Java integration tests.
