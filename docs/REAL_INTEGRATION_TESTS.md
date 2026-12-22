# Real-model integration

A genuine Windows run completed with bundled Ollama 0.40.16, qwen2.5:0.5b (about 398 MB) and all-minilm:latest (about 46 MB). See [verification](RELEASE_VERIFICATION.md) and evidence/real-model-results.json.

Tested actual downloads, runtime restart, nine streamed content chunks, SQLite reopen, approval-gated memory and semantic retrieval, document embeddings/RAG and process shutdown. The desktop UI separately produced a real model reply and displayed an approval popup without automatically saving the proposed memory.

Small test models bound setup cost; they do not establish production quality. The offline check used the Python guard, disabled cloud and unusable HTTP(S) proxies in the child. The Windows network adapter remained connected. A clean disconnected VM/packet capture remains necessary for stronger assurance.

## Reproduce explicitly

With dependencies and the pinned runtime extracted by the build script:

```powershell
python scripts/validate_real_model.py --profile C:\Path\To\TestProfile --report C:\Path\To\real-model-results.json --download-models
```

Downloads occur only with --download-models. Omit it to require weights already in the selected test profile. The script owns a sidecar on loopback port 11439, uses no ordinary user profile and never terminates external services. It leaves synthetic records/models in the chosen profile for inspection.

Ordinary pytest never downloads weights. Its two integration tests skip without a compatible service/model on the default port.
