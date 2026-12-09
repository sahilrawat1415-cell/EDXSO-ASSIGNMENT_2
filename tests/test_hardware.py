"""Hardware detection and tier selection tests."""

from harvey.local_ai.hardware import detect_hardware, select_tier


def test_tier_selection_covers_laptop_and_gpu_profiles():
    tier_min, _ = select_tier(ram_total_gb=4.0, gpu_vram_gb=0.0, apple_silicon=False)
    assert tier_min == "minimal"

    tier_std, _ = select_tier(ram_total_gb=15.3, gpu_vram_gb=6.0, apple_silicon=False)
    assert tier_std == "standard"

    tier_hi, _ = select_tier(ram_total_gb=16.0, gpu_vram_gb=8.0, apple_silicon=False)
    assert tier_hi == "high_performance"

    tier_ws, _ = select_tier(ram_total_gb=64.0, gpu_vram_gb=24.0, apple_silicon=False)
    assert tier_ws == "workstation"


def test_detect_hardware_returns_valid_profile():
    hw = detect_hardware()
    assert hw.ram_total_gb > 0
    assert hw.cpu_cores_logical >= 1
    assert hw.recommended_tier in {"minimal", "standard", "high_performance", "workstation"}
    assert hw.recommended_model.startswith("qwen3:")
    assert hw.model_licence == "Apache-2.0"
