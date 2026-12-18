import numpy as np
import pytest

from AT import weights


def test_weights_load_without_pickle_and_are_read_only():
    kernel, bias = weights.load_alexnet_conv1()
    assert kernel.shape == (11, 11, 3, 96) and kernel.dtype == np.float32
    assert bias.shape == (96,) and bias.dtype == np.float32
    assert not kernel.flags.writeable and not bias.flags.writeable


def test_tampered_weights_are_rejected(tmp_path, monkeypatch):
    fake = tmp_path / "alexnet_conv1.npz"
    np.savez(fake, kernel=np.zeros((11, 11, 3, 96), np.float32), bias=np.zeros(96, np.float32))
    monkeypatch.setattr(weights, "WEIGHTS_FILE", fake)
    weights.load_alexnet_conv1.cache_clear()
    try:
        with pytest.raises(weights.WeightsIntegrityError):
            weights.load_alexnet_conv1()
    finally:
        weights.load_alexnet_conv1.cache_clear()
