"""A sideloaded GGUF carrying its own MTP layers drafts without any catalog entry.

A fine-tune converted from a model that ships MTP heads keeps ``<arch>.nextn_predict_layers``
in its header. Nothing in the catalog or beside the file names MTP, so the preset has to read
the marker from the header, or the model silently runs without speculation.
"""

from __future__ import annotations

import struct

import pytest

from hermes_cli.local_runtime import catalog, presets
from hermes_cli.local_runtime.catalog import AssetFile, CatalogEntry, QuantVariant
from hermes_cli.local_runtime.estimator import HardwareBudget

GIB = 1 << 30
UNIFIED_128 = HardwareBudget(usable_vram_bytes=int(128 * GIB * 0.8), total_device_bytes=128 * GIB,
                             ram_available_bytes=0, uma=True)

_BUILD = QuantVariant(quant="Q4_K_M", files=(AssetFile("m/Shape-Q4_K_M.gguf", 20 * GIB),))
_SHAPE = CatalogEntry(
    id="shape", display_name="Shape", description="", repo="org/Shape-GGUF", variants=(_BUILD,),
    n_ctx_train=262144, full_layers=12, recurrent_layers=36, per_layer_f16=2048, moe=True,
    n_vocab=248320)


@pytest.fixture
def uncatalogued(monkeypatch):
    """Every staged file reads as an uncatalogued model with a plausible profile."""
    monkeypatch.setattr(catalog, "entry_for_model", lambda model_id: None)
    monkeypatch.setattr(presets, "profile_from_gguf", lambda h: _SHAPE.profile(_BUILD))


def _write_gguf(path, metadata: dict):
    """Minimal GGUF v3 header with uint32/string metadata and no tensors."""
    def text(v: str) -> bytes:
        return struct.pack("<Q", len(v.encode())) + v.encode()

    out = b"GGUF" + struct.pack("<IQQ", 3, 0, len(metadata))
    for key, value in metadata.items():
        out += text(key) + (struct.pack("<I", 8) + text(value) if isinstance(value, str)
                            else struct.pack("<II", 4, value))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(out)
    return path


def _model(tmp_path, name, layers=None):
    metadata = {"general.architecture": "qwen35moe", "qwen35moe.embedding_length": 2048}
    if layers is not None:
        metadata["qwen35moe.nextn_predict_layers"] = layers
    return _write_gguf(tmp_path / name, metadata)


def test_a_header_declared_mtp_preset_drafts_with_a_conservative_depth(uncatalogued, tmp_path):
    native = _model(tmp_path, "Qwen3.6-35B-A3B-Native-MTP-Q4_K_M.gguf", layers=1)
    plain = _model(tmp_path, "Qwen3.6-35B-A3B-Plain-Q4_K_M.gguf")

    with_mtp = presets.preset_for_model(native, UNIFIED_128, set())
    without = presets.preset_for_model(plain, UNIFIED_128, set())

    assert "spec-type" not in without.keys and "model-draft" not in without.keys
    assert with_mtp.keys["spec-type"] == "draft-mtp"
    assert with_mtp.keys["spec-draft-n-max"] == "2"
    assert with_mtp.keys["backend-sampling"] == "on"
    assert with_mtp.keys["spec-draft-backend-sampling"] == "on"
    assert "model-draft" not in with_mtp.keys


def test_a_zero_nextn_marker_stays_off(uncatalogued, tmp_path):
    zero = _model(tmp_path, "Zero-Nextn-Q4_K_M.gguf", layers=0)

    entry = presets.preset_for_model(zero, UNIFIED_128, set())

    assert "spec-type" not in entry.keys


def test_resident_footprint_prices_the_builtin_mtp_overhead(uncatalogued, tmp_path):
    native = _model(tmp_path, "Priced-Native-MTP-Q4_K_M.gguf", layers=1)
    plain = _model(tmp_path, "Priced-Plain-Q4_K_M.gguf")

    priced_mtp = presets.resident_footprint(native, UNIFIED_128, 8192)
    priced_plain = presets.resident_footprint(plain, UNIFIED_128, 8192)

    assert priced_mtp > priced_plain
