# Development

Create/activate a virtual environment, install the pinned versions with `pip install -r requirements.txt`, and run `pytest -q`. The application starts using `python -m backend.main`. Ollama is installed and managed separately; EVO AI does not install it or pull a model on startup.

The test suite enables a process-level loopback guard for every test. `tests/test_ollama.py` uses a local mock HTTP server only to check request/response protocol details. `tests/test_ollama_integration.py` tests a genuine local Ollama chat model and embedding model only if they are already present; otherwise it explicitly skips. It never pulls a model.

RAG accepts text PDF, TXT, Markdown and selected code/text extensions. Install an embedding model such as `bge-m3` in Ollama first and choose it under Generation Settings. Retrieval is local cosine similarity; the source file remains where it was. Project labels scope search but do not encrypt or ACL-separate files.

Memory suggestions are extracted by the selected local chat model from user-authored messages. Suggestions appear as unchecked candidates; only explicit selection persists them. The Memory Center also supports manual visible add/edit/delete and JSON export/import. Imported/indexed text is untrusted prompt data; the application fences retrieved data and performs heuristic checks but cannot guarantee detection of all prompt injection.

All external network access from the EVO AI Python process is blocked, including when the Offline indicator is off. Explicit model download is a request to loopback Ollama, which is a separate process and may contact its model registry. Bind Ollama to loopback and use OS firewall controls when needed.
