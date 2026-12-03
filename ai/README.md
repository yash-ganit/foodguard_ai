# Local Qwen3 model

This optional container runs Ollama with Qwen3 0.6B. It downloads the model on
first start and keeps it in a Docker volume. FastAPI uses it for historic
violation summaries and advisory checklist recommendations.

From the project root, run the AI-only profile:

```sh
docker compose --profile ai up -d
docker compose logs -f qwen3
```

The Ollama API is available at `http://localhost:11434`. Stop the container
without deleting the downloaded model with:

```sh
docker compose --profile ai stop qwen3
```

In the `full` profile, Qwen runs alongside the API, Kafka broker, outbox
publisher, and workflow consumer at the same time; the qwen3 container is
capped at 2 GiB so this fits comfortably on an 8 GiB host. The Qwen model
volume is shared between profiles so the model is downloaded only once.
