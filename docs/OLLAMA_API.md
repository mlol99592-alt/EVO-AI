# Ollama API integration

The adapter uses Ollama's loopback API only. It calls `GET /api/tags` to inspect installed models/details, `POST /api/chat` with `stream: true` to receive NDJSON chat chunks, and `POST /api/pull` only after an explicit Download click. Local embeddings use `POST /api/embed` with an input array. Deletion uses `DELETE /api/delete` only after an explicit confirmation in the model manager. Request fields and behavior were checked against official Ollama API pages on 2026-11-12.

- Chat: https://docs.ollama.com/api/chat
- Installed models: https://docs.ollama.com/api/tags
- Pull: https://docs.ollama.com/api/pull
- Embeddings: https://docs.ollama.com/api/embed
- Delete: https://docs.ollama.com/api/delete

The adapter fixes its base address at `http://127.0.0.1:11434`; configuration cannot redirect prompts to a remote host. Ollama is a separate process, outside the Python process-level network guard. Model removal is destructive and requires an explicit dialog confirmation; no automatic deletes occur.
