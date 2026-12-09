# Hardware Detection & Local Model Selection

Harvey Local automatically detects system RAM, CPU cores, and GPU VRAM via `harvey/local_ai/hardware.py` (`psutil` + `nvidia-smi` + `platform`), maps the machine to a tier in `config/models.yaml`, and lets the user switch models on the **System & Logs** dashboard tab or via `POST /api/system/model`.

## Tier Matrix (`config/models.yaml`)

| Tier | Hardware Threshold | Recommended Model | Alternatives | Notes |
|---|---|---|---|---|
| `minimal` | `< 8 GB RAM`, `< 4 GB VRAM` | `qwen3:1.7b` (Apache-2.0) | `qwen3:0.6b`, `qwen3:1.7b` | Smallest memory footprint; classifiers reliable, shorter outreach copy. |
| `standard` *(default laptop)* | `>= 8 GB RAM` or `>= 4 GB VRAM` | `qwen3:4b` (Apache-2.0) | `qwen3:1.7b`, `qwen3:4b`, `qwen3:8b` | Balanced configuration for ordinary laptops and 6 GB GPUs. |
| `high_performance` | `>= 24 GB RAM` or `>= 8 GB VRAM` (or `>= 20 GB` Apple Silicon) | `qwen3:8b` (Apache-2.0) | `qwen3:4b`, `qwen3:8b` | Higher reasoning depth for nuanced ICPs and personalised outreach. |
| `workstation` | `>= 48 GB RAM` or `>= 16 GB VRAM` (or `>= 32 GB` Apple Silicon) | `qwen3:14b` (Apache-2.0) | `qwen3:8b`, `qwen3:14b` | Maximum local output quality for workstation GPUs. |

## Embedding Model

- **Model:** `sentence-transformers/all-MiniLM-L6-v2` (~90 MB, Apache-2.0)
- **Execution:** Runs on CPU (or GPU automatically if CUDA PyTorch is present) with `local_files_only=True` cached lookup so no internet access is required after initial setup.

## Verified Test Machine Profile

- **OS / Arch:** Windows 11 (`AMD64`)
- **CPU:** 8 physical / 16 logical cores
- **RAM:** 15.29 GB total
- **GPU:** NVIDIA GeForce RTX 3050 6GB Laptop GPU (`6.0 GB VRAM`)
- **Selected Tier:** `standard` -> `qwen3:4b` (2.5 GB quantized weights loaded onto CUDA0)
