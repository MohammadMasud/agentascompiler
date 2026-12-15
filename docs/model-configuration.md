# Model configuration

The Python CLI calls an OpenAI-compatible Chat Completions endpoint. The base URL ends at the API prefix, usually `/v1`. The platform appends `/chat/completions`. Configure the endpoint with `--base-url` or `AAC_BASE_URL`, and the installed or provider-specific model with `--model` or `AAC_MODEL`. The default URL is `http://127.0.0.1:11434/v1`.

The endpoint must accept `model`, `messages`, and `stream: false` and return text in `choices[0].message.content`. The model must be able to follow a structured JSON output contract and generate Java 21 source using stable language features and standard-library APIs. Start with a model that performs well on the requirements and edge cases in your own project.

## Local model

Start Ollama or another OpenAI-compatible local server, install a model through that server, and use its exact model ID.

```sh
export AAC_MODEL='your-installed-model'
python3 -m agentascompiler build examples/temperature-cli.json
```

## Hosted model

Provide the base URL, model ID, and a token through your shell or secret manager. The platform reads `AAC_API_KEY` by default. Use `--api-key-env` to read a different environment variable.

```sh
export AAC_BASE_URL='https://your-provider.example/v1'
export AAC_MODEL='your-model-id'
python3 -m agentascompiler build examples/text-http.json
```

The client uses HTTPS for remote endpoints and accepts HTTP on loopback. It rejects redirects and URL-embedded credentials. Model calls include your descriptive spec and can include earlier generated source and build feedback during repair. Consult the endpoint operator's retention and processing policy before sending proprietary specs.

[Ollama compatibility](https://github.com/ollama/ollama/blob/main/docs/api/openai-compatibility.mdx) · [Chat Completions API](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)
