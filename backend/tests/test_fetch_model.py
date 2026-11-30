import hashlib

import pytest

from scripts.fetch_model import fetch_model


def test_fetch_model_verifies_weights_before_installing(tmp_path):
    source = tmp_path / "source.pt"
    source.write_bytes(b"model bytes")
    target = tmp_path / "models" / "fish.pt"
    fetch_model(source.as_uri(), target, hashlib.sha256(b"model bytes").hexdigest())
    assert target.read_bytes() == b"model bytes"


def test_fetch_model_rejects_unexpected_weights(tmp_path):
    source = tmp_path / "source.pt"
    source.write_bytes(b"untrusted")
    target = tmp_path / "models" / "fish.pt"
    with pytest.raises(ValueError, match="checksum"):
        fetch_model(source.as_uri(), target, "0" * 64)
    assert not target.exists()
