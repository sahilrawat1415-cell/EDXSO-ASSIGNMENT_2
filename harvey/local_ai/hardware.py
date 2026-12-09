"""Hardware probing and local model tier recommendation."""

from __future__ import annotations

import platform
import subprocess
from dataclasses import asdict, dataclass

import psutil
import yaml

from harvey.paths import CONFIG_DIR


@dataclass
class HardwareProfile:
    os: str
    arch: str
    cpu_cores_physical: int
    cpu_cores_logical: int
    ram_total_gb: float
    ram_available_gb: float
    gpu_name: str
    gpu_vram_gb: float
    has_dedicated_gpu: bool
    apple_silicon: bool
    recommended_tier: str
    recommended_tier_label: str
    recommended_model: str
    alternative_models: list[str]
    model_licence: str
    embedding_model: str
    embedding_licence: str
    recommendation_reason: str

    def to_dict(self) -> dict:
        return asdict(self)


def _detect_nvidia_gpu() -> tuple[str, float]:
    """Query NVIDIA GPU name and VRAM (GB) via nvidia-smi when installed."""
    try:
        proc = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=3,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            first_line = proc.stdout.strip().splitlines()[0]
            parts = [p.strip() for p in first_line.split(",")]
            if len(parts) >= 2:
                name = parts[0]
                vram_mb = float(parts[1])
                return name, round(vram_mb / 1024.0, 2)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return "", 0.0


def load_models_config() -> dict:
    cfg_path = CONFIG_DIR / "models.yaml"
    if not cfg_path.exists():
        return {
            "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
            "embedding_licence": "Apache-2.0",
            "tiers": {
                "minimal": {"label": "Minimal", "recommended_model": "qwen3:1.7b", "alternatives": ["qwen3:1.7b"], "licence": "Apache-2.0"},
                "standard": {"label": "Standard Laptop", "recommended_model": "qwen3:4b", "alternatives": ["qwen3:1.7b", "qwen3:4b"], "licence": "Apache-2.0"},
                "high_performance": {"label": "High Performance", "recommended_model": "qwen3:8b", "alternatives": ["qwen3:4b", "qwen3:8b"], "licence": "Apache-2.0"},
                "workstation": {"label": "Workstation", "recommended_model": "qwen3:14b", "alternatives": ["qwen3:8b", "qwen3:14b"], "licence": "Apache-2.0"},
            },
        }
    with open(cfg_path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def select_tier(ram_total_gb: float, gpu_vram_gb: float, apple_silicon: bool = False) -> tuple[str, str]:
    """Map hardware capabilities to a safe local model tier."""
    if gpu_vram_gb >= 16.0 or (apple_silicon and ram_total_gb >= 32.0) or ram_total_gb >= 48.0:
        return "workstation", f"{ram_total_gb:.1f} GB RAM / {gpu_vram_gb:.1f} GB VRAM supports 14B quantized inference."
    if gpu_vram_gb >= 8.0 or (apple_silicon and ram_total_gb >= 20.0) or ram_total_gb >= 24.0:
        return "high_performance", f"{ram_total_gb:.1f} GB RAM / {gpu_vram_gb:.1f} GB VRAM fits 8B smoothly."
    if ram_total_gb >= 8.0 or gpu_vram_gb >= 4.0:
        return "standard", f"{ram_total_gb:.1f} GB RAM / {gpu_vram_gb:.1f} GB VRAM fits 4B cleanly on laptop hardware."
    return "minimal", f"{ram_total_gb:.1f} GB RAM without large GPU VRAM; recommending 1.7B for stability."


def detect_hardware() -> HardwareProfile:
    mem = psutil.virtual_memory()
    ram_total_gb = round(mem.total / (1024 ** 3), 2)
    ram_avail_gb = round(mem.available / (1024 ** 3), 2)
    sys_name = platform.system()
    arch = platform.machine()
    apple_silicon = sys_name == "Darwin" and arch.lower() in {"arm64", "aarch64"}

    gpu_name, gpu_vram_gb = _detect_nvidia_gpu()
    has_gpu = bool(gpu_name and gpu_vram_gb > 0) or apple_silicon
    if apple_silicon and not gpu_name:
        gpu_name = "Apple Silicon Unified Memory"

    cfg = load_models_config()
    tiers = cfg.get("tiers", {})
    tier_key, reason = select_tier(ram_total_gb, gpu_vram_gb, apple_silicon=apple_silicon)
    tier_cfg = tiers.get(tier_key, {})

    return HardwareProfile(
        os=f"{sys_name} {platform.release()}",
        arch=arch,
        cpu_cores_physical=psutil.cpu_count(logical=False) or 1,
        cpu_cores_logical=psutil.cpu_count(logical=True) or 1,
        ram_total_gb=ram_total_gb,
        ram_available_gb=ram_avail_gb,
        gpu_name=gpu_name or "CPU only / integrated",
        gpu_vram_gb=gpu_vram_gb,
        has_dedicated_gpu=has_gpu,
        apple_silicon=apple_silicon,
        recommended_tier=tier_key,
        recommended_tier_label=tier_cfg.get("label", tier_key),
        recommended_model=tier_cfg.get("recommended_model", "qwen3:4b"),
        alternative_models=list(tier_cfg.get("alternatives", ["qwen3:1.7b", "qwen3:4b", "qwen3:8b"])),
        model_licence=tier_cfg.get("licence", "Apache-2.0"),
        embedding_model=cfg.get("embedding_model", "sentence-transformers/all-MiniLM-L6-v2"),
        embedding_licence=cfg.get("embedding_licence", "Apache-2.0"),
        recommendation_reason=reason,
    )
