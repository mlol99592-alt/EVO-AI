# Model fit estimates

`backend.hardware.fit_model()` and `recommend()` use catalog size, minimum RAM/VRAM and a 1.2x headroom estimate. They are advisory only, not a guarantee that Ollama can load a model: context length, GPU offload, KV cache, quantization build, shared memory, background applications and backend implementation all affect actual fit. The Model Manager shows catalog-based estimates for recognized tags and labels unrecognized user imports as custom/unclassified. Check disk usage and actual Ollama behavior before relying on a model.
