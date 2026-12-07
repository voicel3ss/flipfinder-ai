# Local model operation

## Ollama

The default service is `http://127.0.0.1:11434`. The configured host must be loopback. The client disables proxy inheritance, checks the installed model tag, model digest, remote-model metadata and vision capabilities, and requests structured JSON. Pydantic validates the result. Marketplace content is data. The model has no tools or transaction permissions.

Choose one profile and pull only the desired weights:

| Profile | Explicit command | Initial limits |
| --- | --- | --- |
| Low-resource | `ollama pull qwen3-vl:2b-instruct` | One 640px image, concurrency 1, 12 jobs/day |
| Balanced | `ollama pull qwen3-vl:4b-instruct` | Two 896px images, concurrency 1, 30 jobs/day |
| High-performance | `ollama pull qwen3-vl:8b-instruct` | Four 1280px images, concurrency 2, 60 jobs/day |

Tags are checked against your installed service. Changing the profile changes local settings. Downloading weights is always explicit. Ollama manages its inference device. Diagnostics reports GPU use only for a loaded model that reports VRAM usage. The measured mean is based on completed uncached inferences in that workspace. A model's self-reported confidence is a heuristic. Confirm candidate identities before using them in a valuation.

By default, analysis runs when explicitly requested. The automatic queue setting prioritizes eligible imported images and caps unfamiliar titles, processing concurrency, and daily submissions. Queue state survives restart. Cancellation suppresses further work and result application. A running Ollama request can finish before resources are released. Retrying a failed job counts toward the daily limit. Cache keys include the images, listing text, model digest, prompt version and input resolution.

[Qwen3-VL model tags](https://ollama.com/library/qwen3-vl/tags) · [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)

## Similarity without model downloads

Uploaded images receive a content hash and a 64-bit difference hash. The **Find visually similar items** action compares perceptual hashes if semantic weights are absent. It labels this method in the results. Hash agreement can find resized copies. Similar shapes and uniform backgrounds can also agree. Duplicate review combines the hash with listing attributes and title similarity.

## Optional OpenCLIP

1. Activate the project's Python virtual environment. Install the matching PyTorch and torchvision build for your operating system and CPU or CUDA runtime. [PyTorch local installation selector](https://pytorch.org/get-started/locally/)
2. Install the Python adapter with `python -m pip install open-clip-torch==3.2.0`.
3. Explicitly download a trusted OpenCLIP **ViT-B-32** checkpoint. Use the OpenCLIP weights file, such as `open_clip_model.safetensors`, from the model's file list. Set `OPENCLIP_WEIGHTS` in the root `.env` to its absolute path and restart. [LAION checkpoint files](https://huggingface.co/laion/CLIP-ViT-B-32-laion2B-s34B-b79K/tree/main)
4. Index an image from listing details or a comparable row in Market Research. Indexed listings and completed sales can use cosine similarity as additional matching evidence. Similarity search uses the first image or, when the source listing lacks a photo, its title. Embeddings are normalized and stored in local SQLite.
5. Start with a small catalog. The index uses exhaustive comparisons. The optional OpenCLIP stack and CUDA require hardware-specific validation. The base installation omits these large dependencies.

[OpenCLIP implementation and supported models](https://github.com/mlfoundations/open_clip)

