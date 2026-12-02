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

The `full` profile uses a resource coordinator to start Qwen only while FastAPI
is generating a summary or checklist. The workflow consumer, outbox publisher,
and broker are stopped during inference and restarted afterward; pending
outbox events remain in Lakebase. The Qwen model volume is shared between
profiles so the model is downloaded only once.
