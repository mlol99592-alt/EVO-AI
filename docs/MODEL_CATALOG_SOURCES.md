# Model catalog notes

Model catalog data are estimates and can change when a registry updates a tag. Before pulling a model, verify the exact current Ollama tag and terms at its source page. Approximate storage and quantization reflect Ollama's displayed tag sizes; they do not guarantee runtime memory, which also depends on context length, operating system, and backend settings.

- Qwen 3.5 tags/sizes: [Ollama qwen3.5 library](https://ollama.com/library/qwen3.5). License: Apache-2.0 [official Qwen3.5 model card](https://huggingface.co/Qwen/Qwen3.5-9B).
- Qwen2.5-Coder tags/sizes: [Ollama qwen2.5-coder library](https://ollama.com/library/qwen2.5-coder). The 0.5B, 1.5B, 7B, 14B and 32B sizes use Apache 2.0; 3B is under Qwen-Research license [Qwen Team license table](https://qwenlm.github.io/blog/qwen2.5-coder-family/).
- Qwen3-Coder tags/sizes: [Ollama qwen3-coder library](https://ollama.com/library/qwen3-coder). Its 30B tag is about 19GB; the 480B variant requires at least 250GB memory and is omitted.
- BGE-M3 tag size/description: [Ollama bge-m3 library](https://ollama.com/library/bge-m3); its model license is MIT.
- SDXL: [Stability AI model card](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0), CreativeML OpenRAIL++-M.
- FLUX.1 schnell: [Black Forest Labs model card](https://huggingface.co/black-forest-labs/FLUX.1-schnell), Apache-2.0.

Hardware-fit calculations are heuristics and intentionally reserve 20% headroom. They are recommendations, not a guarantee that the selected model will fit or respond quickly.
