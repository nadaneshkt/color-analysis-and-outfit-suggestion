"""
tests/test_vton_service.py
Test suite for the optional Cloud ZeroGPU Virtual Try-On integration.
Run with: pytest -v tests/test_vton_service.py
"""

import base64
import io
import os
import sys
import time
import types

import cv2
import numpy as np
import pytest

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import vton_service


def _write_image(path, color=(80, 120, 200)):
    image = np.zeros((32, 32, 3), dtype=np.uint8)
    image[:, :] = color
    assert cv2.imwrite(str(path), image)
    return str(path)


def _make_fake_gradio_client(predict_impl):
    """Build a fake gradio_client module with Client/handle_file."""
    module = types.ModuleType("gradio_client")

    class FakeClient:
        last_instance = None

        def __init__(self, src, token=None, **kwargs):
            self.src = src
            self.token = token
            self.kwargs = kwargs
            FakeClient.last_instance = self

        def predict(self, *args, **kwargs):
            return predict_impl(self, args, kwargs)

    def handle_file(path):
        return path

    module.Client = FakeClient
    module.handle_file = handle_file
    return module, FakeClient


def _make_inputs(tmp_path):
    person = _write_image(tmp_path / "person.jpg")
    garment = _write_image(tmp_path / "garment.jpg")
    return person, garment


def test_run_virtual_tryon_success(monkeypatch, tmp_path):
    """Successful Space call returns a base64 JPEG data URI."""
    monkeypatch.setenv("ENABLE_CLOUD_VTON", "true")
    monkeypatch.setenv("VTON_SPACE_ID", "test-user/test-vton-space")
    monkeypatch.setenv("VTON_TIMEOUT_SECONDS", "30")
    monkeypatch.delenv("HF_TOKEN", raising=False)

    person, garment = _make_inputs(tmp_path)
    output = _write_image(tmp_path / "result.jpg", color=(10, 200, 30))
    calls = []

    def predict_impl(client, args, kwargs):
        calls.append((client, args, kwargs))
        return output

    fake_module, FakeClient = _make_fake_gradio_client(predict_impl)
    monkeypatch.setitem(sys.modules, "gradio_client", fake_module)

    result = vton_service.run_virtual_tryon(
        person,
        garment,
        "burnt orange cotton kurta",
        category="upper_body",
    )

    assert result["status"] == "ok"
    assert result["space_id"] == "test-user/test-vton-space"
    assert result["vton_image"].startswith("data:image/jpeg;base64,")

    encoded = result["vton_image"].split(",", 1)[1]
    raw = base64.b64decode(encoded)
    assert raw[:2] == b"\xff\xd8"  # JPEG SOI marker

    assert calls, "Expected the Space to be called"
    assert FakeClient.last_instance.src == "test-user/test-vton-space"
    assert FakeClient.last_instance.token is None


def test_run_virtual_tryon_uses_hf_token(monkeypatch, tmp_path):
    """HF_TOKEN is forwarded to the Gradio client when present."""
    monkeypatch.setenv("ENABLE_CLOUD_VTON", "true")
    monkeypatch.setenv("HF_TOKEN", "hf_test_token")
    monkeypatch.setenv("VTON_TIMEOUT_SECONDS", "30")

    person, garment = _make_inputs(tmp_path)
    output = _write_image(tmp_path / "result.jpg")
    fake_module, FakeClient = _make_fake_gradio_client(
        lambda client, args, kwargs: output
    )
    monkeypatch.setitem(sys.modules, "gradio_client", fake_module)

    result = vton_service.run_virtual_tryon(person, garment, "kurta")

    assert result["status"] == "ok"
    assert FakeClient.last_instance.token == "hf_test_token"


def test_run_virtual_tryon_disabled(monkeypatch, tmp_path):
    """ENABLE_CLOUD_VTON=false disables the feature without calling the Space."""
    monkeypatch.setenv("ENABLE_CLOUD_VTON", "false")
    person, garment = _make_inputs(tmp_path)

    called = {"predict": False}

    def predict_impl(client, args, kwargs):
        called["predict"] = True
        return None

    fake_module, _ = _make_fake_gradio_client(predict_impl)
    monkeypatch.setitem(sys.modules, "gradio_client", fake_module)

    result = vton_service.run_virtual_tryon(person, garment, "kurta")

    assert "error" in result
    assert result["status_code"] == 503
    assert result["error_code"] == "disabled"
    assert "disabled" in result["error"].lower()
    assert called["predict"] is False


def test_run_virtual_tryon_queue_busy_error(monkeypatch, tmp_path):
    """Queue/busy errors become a clear, non-raising 503 payload."""
    monkeypatch.setenv("ENABLE_CLOUD_VTON", "true")
    monkeypatch.setenv("VTON_TIMEOUT_SECONDS", "30")
    person, garment = _make_inputs(tmp_path)

    def predict_impl(client, args, kwargs):
        raise RuntimeError("Queue is full, please try again later")

    fake_module, _ = _make_fake_gradio_client(predict_impl)
    monkeypatch.setitem(sys.modules, "gradio_client", fake_module)

    result = vton_service.run_virtual_tryon(person, garment, "kurta")

    assert "error" in result
    assert result["status_code"] == 503
    assert result["error_code"] == "busy"
    assert "queue" in result["error"].lower() or "busy" in result["error"].lower()


def test_run_virtual_tryon_timeout(monkeypatch, tmp_path):
    """A slow Space call times out with a clear 503 payload."""
    monkeypatch.setenv("ENABLE_CLOUD_VTON", "true")
    monkeypatch.setenv("VTON_TIMEOUT_SECONDS", "30")
    monkeypatch.setattr(vton_service, "get_timeout_seconds", lambda: 0.05)
    person, garment = _make_inputs(tmp_path)

    def predict_impl(client, args, kwargs):
        time.sleep(0.25)
        return None

    fake_module, _ = _make_fake_gradio_client(predict_impl)
    monkeypatch.setitem(sys.modules, "gradio_client", fake_module)

    result = vton_service.run_virtual_tryon(person, garment, "kurta")

    assert "error" in result
    assert result["status_code"] == 503
    assert result["error_code"] == "timeout"
    assert "timed out" in result["error"].lower()


def test_prepare_person_image_and_clean_vton_output(tmp_path):
    """Pre-processing pads to 768x1024; post-processing crops padding and trims."""
    from PIL import Image

    # 1:2 portrait photo -> fitted to 512x1024 centered with 128px side padding.
    original = np.zeros((400, 200, 3), dtype=np.uint8)
    original[:, :] = (20, 60, 200)  # blue center
    original[385:390, :, :] = (0, 255, 0)  # bottom strip that should be trimmed
    original[:10, :, :] = (240, 230, 220)  # warm border sampled for padding
    original[-10:, :, :] = (240, 230, 220)
    original[:, :10, :] = (240, 230, 220)
    original[:, -10:, :] = (240, 230, 220)

    person_path = str(tmp_path / "person.png")
    cv2.imwrite(person_path, cv2.cvtColor(original, cv2.COLOR_RGB2BGR))

    prepared_path, crop_box = vton_service._prepare_person_image(person_path)
    try:
        with Image.open(prepared_path) as prepared:
            assert prepared.size == (768, 1024)
            # Padding uses the sampled warm border color.
            assert prepared.getpixel((0, 0)) == (240, 230, 220)

        assert crop_box == (128, 0, 640, 1024)

        data_uri = vton_service._clean_vton_output(prepared_path, crop_box)
        assert data_uri is not None
        assert data_uri.startswith("data:image/jpeg;base64,")

        output_bytes = base64.b64decode(data_uri.split(",", 1)[1])
        with Image.open(io.BytesIO(output_bytes)) as cleaned:
            # Side padding (768 -> 512) is gone and bottom 6% is trimmed.
            expected_height = 1024 - int(round(1024 * 0.06))
            assert cleaned.size == (512, expected_height)

            # The trimmed green strip no longer reaches the bottom edge.
            bottom_pixel = cleaned.getpixel((256, expected_height - 1))
            assert bottom_pixel[2] > bottom_pixel[1] + 40  # still blue, not green
    finally:
        if os.path.exists(prepared_path):
            os.remove(prepared_path)


def test_run_virtual_tryon_rejects_missing_person_image(tmp_path):
    """Missing person input returns a clear 400 payload, never raises."""
    garment = _write_image(tmp_path / "garment.jpg")

    result = vton_service.run_virtual_tryon(
        str(tmp_path / "does_not_exist.jpg"), garment, "kurta"
    )

    assert "error" in result
    assert result["status_code"] == 400


def test_vton_endpoint_missing_person_image_returns_400():
    """POST /vton-preview without person_image returns 400 JSON error."""
    from app import app

    client = app.test_client()
    response = client.post(
        "/vton-preview",
        data={},
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    data = response.get_json()
    assert "error" in data


def test_vton_endpoint_cleans_up_temp_uploads(monkeypatch, tmp_path):
    """All temp uploads are removed in finally, even when the Space fails."""
    import app as app_module

    monkeypatch.setattr(app_module, "UPLOAD_FOLDER", str(tmp_path))
    captured = {}

    def fake_run_virtual_tryon(
        person_path, garment_path, garment_description, category
    ):
        captured["person_path"] = person_path
        captured["garment_path"] = garment_path
        captured["description"] = garment_description
        captured["category"] = category
        # Both temp files must exist while the service is running.
        assert os.path.exists(person_path)
        assert os.path.exists(garment_path)
        return {
            "error": "The free ZeroGPU queue is busy right now.",
            "status_code": 503,
            "error_code": "busy",
        }

    monkeypatch.setattr(app_module, "run_virtual_tryon", fake_run_virtual_tryon)

    client = app_module.app.test_client()
    response = client.post(
        "/vton-preview",
        data={
            "person_image": (io.BytesIO(b"fake-person"), "person.jpg"),
            "garment_image": (io.BytesIO(b"fake-garment"), "garment.png"),
            "garment_description": "burnt orange kurta",
            "category": "upper_body",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 503
    assert "error" in response.get_json()
    assert captured["description"] == "burnt orange kurta"
    assert captured["category"] == "upper_body"
    assert not os.path.exists(captured["person_path"])
    assert not os.path.exists(captured["garment_path"])
    assert list(tmp_path.iterdir()) == []


def test_vton_endpoint_returns_image_and_cleans_up(monkeypatch, tmp_path):
    """Successful /vton-preview response returns the data URI and cleans up."""
    import app as app_module

    monkeypatch.setattr(app_module, "UPLOAD_FOLDER", str(tmp_path))
    captured = {}

    def fake_run_virtual_tryon(
        person_path, garment_path, garment_description, category
    ):
        captured["person_path"] = person_path
        captured["garment_path"] = garment_path
        return {
            "vton_image": "data:image/jpeg;base64,AAAA",
            "space_id": "yisol/IDM-VTON",
            "status": "ok",
            "category": category,
        }

    monkeypatch.setattr(app_module, "run_virtual_tryon", fake_run_virtual_tryon)

    client = app_module.app.test_client()
    response = client.post(
        "/vton-preview",
        data={
            "person_image": (io.BytesIO(b"fake-person"), "person.jpg"),
            "garment_url": "https://example.com/garment.jpg",
            "category": "dresses",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["vton_image"] == "data:image/jpeg;base64,AAAA"
    assert data["status"] == "ok"
    assert captured["garment_path"] == "https://example.com/garment.jpg"
    assert not os.path.exists(captured["person_path"])
    assert list(tmp_path.iterdir()) == []


def test_vton_endpoint_cleans_up_on_validation_error(monkeypatch, tmp_path):
    """Temp files saved before a later validation failure are still removed."""
    import app as app_module

    monkeypatch.setattr(app_module, "UPLOAD_FOLDER", str(tmp_path))
    client = app_module.app.test_client()
    response = client.post(
        "/vton-preview",
        data={
            "person_image": (io.BytesIO(b"fake-person"), "person.jpg"),
            "garment_image": (io.BytesIO(b"fake-garment"), "garment.txt"),
            "category": "upper_body",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert "error" in response.get_json()
    assert list(tmp_path.iterdir()) == []
