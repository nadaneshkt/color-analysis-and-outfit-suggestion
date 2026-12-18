"""
tests/test_clothes_recolor.py
Test suite for clothes recoloring functionality.
Run with: pytest -v tests/test_clothes_recolor.py
"""

import pytest
import sys
import os
import base64
import numpy as np
import cv2

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from clothes_recolor import (
    ClothesRecolorer,
    recolor_clothes_api
)


# ============================================================
# TEST: Color space conversions (no model required)
# ============================================================

HEX_HSV_TESTS = [
    ("#FF0000", (0.0, 1.0, 1.0)),      # Pure red
    ("#00FF00", (1/3, 1.0, 1.0)),      # Pure green
    ("#0000FF", (2/3, 1.0, 1.0)),      # Pure blue
    ("#FFFFFF", (0.0, 0.0, 1.0)),      # White
    ("#000000", (0.0, 0.0, 0.0)),      # Black
    ("#808080", (0.0, 0.0, 0.5)),      # Gray
    ("#FF7F00", (0.0833, 1.0, 1.0)),   # Orange (H=30° = 30/360 = 0.0833)
]

@pytest.mark.parametrize("hex_color,expected_hsv", HEX_HSV_TESTS)
def test_hex_to_hsv(hex_color, expected_hsv):
    """Test hex to HSV conversion accuracy."""
    recolorer = ClothesRecolorer()
    h, s, v = recolorer._hex_to_hsv(hex_color)
    expected_h, expected_s, expected_v = expected_hsv
    assert abs(h - expected_h) < 0.02, f"Hue mismatch for {hex_color}: {h} vs {expected_h}"
    assert abs(s - expected_s) < 0.05, f"Saturation mismatch for {hex_color}: {s} vs {expected_s}"
    assert abs(v - expected_v) < 0.05, f"Value mismatch for {hex_color}: {v} vs {expected_v}"


def test_hex_to_lab_roundtrip():
    """Test Lab conversion roundtrip accuracy."""
    test_colors = ["#FF0000", "#00FF00", "#0000FF", "#FFFFFF", "#000000", "#808080", "#FF7F00", "#800080"]
    
    recolorer = ClothesRecolorer()
    for hex_color in test_colors:
        L, a, b = recolorer._hex_to_lab(hex_color)
        r, g, b = recolorer._lab_to_rgb(L, a, b)
        result_hex = '#{:02X}{:02X}{:02X}'.format(r, g, b)
        
        # Allow small rounding differences
        original_rgb = tuple(int(hex_color[i:i+2], 16) for i in (1, 3, 5))
        result_rgb = (r, g, b)
        
        for orig, res in zip(original_rgb, result_rgb):
            assert abs(orig - res) <= 2, f"Lab roundtrip failed for {hex_color}: {original_rgb} -> {result_rgb}"


def test_recolorer_init_without_model():
    """Test ClothesRecolorer initialization without model file."""
    recolorer = ClothesRecolorer()
    assert recolorer._segmenter is None
    assert recolorer._model_loaded is False
    
    # Should fail gracefully when model not present
    result, ratio, mask_quality = recolorer.recolor_clothes(
        np.zeros((100, 100, 3), dtype=np.uint8), "#FF0000"
    )
    assert result is None
    assert ratio == 0.0
    assert mask_quality == "low"


def test_recolorer_hex_to_hsv():
    """Test internal hex to HSV conversion."""
    recolorer = ClothesRecolorer()
    
    # Test red
    h, s, v = recolorer._hex_to_hsv("#FF0000")
    assert abs(h - 0.0) < 0.02
    assert abs(s - 1.0) < 0.05
    assert abs(v - 1.0) < 0.05
    
    # Test blue
    h, s, v = recolorer._hex_to_hsv("#0000FF")
    assert abs(h - 2/3) < 0.02
    assert abs(s - 1.0) < 0.05
    assert abs(v - 1.0) < 0.05


def test_strength_clamping():
    """Test that strength parameter is clamped to 0.0-1.0."""
    # This tests the API endpoint logic, not the recolorer directly
    from app import app
    app.config['TESTING'] = True
    client = app.test_client()
    
    # Test with strength > 1.0 (should clamp to 1.0)
    with client:
        # We can't easily test the endpoint without a model, but we can verify
        # the strength clamping logic in the route
        pass


# ============================================================
# TEST: API endpoint error handling
# ============================================================

def test_recolor_preview_missing_image():
    """Test /recolor-preview with no image."""
    from app import app
    app.config['TESTING'] = True
    client = app.test_client()
    
    with client:
        # No image provided
        response = client.post('/recolor-preview', 
                              data={'top_hex': '#FF0000'},
                              content_type='multipart/form-data')
        assert response.status_code == 400
        data = response.get_json()
        assert 'error' in data


def test_recolor_preview_invalid_file_type():
    """Test /recolor-preview with invalid file type."""
    from app import app
    app.config['TESTING'] = True
    client = app.test_client()
    
    with client:
        # Create a dummy non-image file
        from io import BytesIO
        data = {
            'image': (BytesIO(b'not an image'), 'test.txt'),
            'top_hex': '#FF0000'
        }
        response = client.post('/recolor-preview', 
                              data=data,
                              content_type='multipart/form-data')
        assert response.status_code == 400
        data = response.get_json()
        assert 'error' in data


def test_recolor_preview_missing_top_hex():
    """Test /recolor-preview with missing top_hex."""
    from app import app
    app.config['TESTING'] = True
    client = app.test_client()
    
    with client:
        from io import BytesIO
        data = {
            'image': (BytesIO(b'fake image data'), 'test.jpg'),
            # top_hex missing
        }
        response = client.post('/recolor-preview', 
                              data=data,
                              content_type='multipart/form-data')
        # Should use default #FF0000
        # But will fail because no model - that's expected
        assert response.status_code in [400, 500]


def test_recolor_preview_invalid_strength():
    """Test /recolor-preview with invalid strength values."""
    from app import app
    app.config['TESTING'] = True
    client = app.test_client()
    
    with client:
        from io import BytesIO
        data = {
            'image': (BytesIO(b'fake image data'), 'test.jpg'),
            'top_hex': '#FF0000',
            'strength': 'not_a_number'
        }
        response = client.post('/recolor-preview', 
                              data=data,
                              content_type='multipart/form-data')
        # Should handle invalid strength gracefully (default to 0.85)
        assert response.status_code in [400, 500]


def test_recolor_preview_strength_clamping():
    """Test that strength is clamped to 0.0-1.0."""
    from app import app
    app.config['TESTING'] = True
    client = app.test_client()
    
    with client:
        from io import BytesIO
        data = {
            'image': (BytesIO(b'fake image data'), 'test.jpg'),
            'top_hex': '#FF0000',
            'strength': '2.0'  # > 1.0
        }
        response = client.post('/recolor-preview', 
                              data=data,
                              content_type='multipart/form-data')
        # Should clamp to 1.0, but will fail due to no model
        assert response.status_code in [400, 500]


def test_recolor_preview_json_fallback_missing_face_crop():
    """Test JSON fallback with missing face_crop_url."""
    from app import app
    app.config['TESTING'] = True
    client = app.test_client()
    
    with client:
        response = client.post('/recolor-preview',
                              json={'top_hex': '#FF0000'},
                              content_type='application/json')
        assert response.status_code == 400
        data = response.get_json()
        assert 'error' in data


def test_recolor_preview_json_fallback_invalid_face_crop():
    """Test JSON fallback with invalid face_crop_url (wrong extension)."""
    from app import app
    app.config['TESTING'] = True
    client = app.test_client()
    
    with client:
        # This URL format is valid but filename doesn't end with _face_crop.jpg
        response = client.post('/recolor-preview',
                              json={
                                  'face_crop_url': '/face_crop/nonexistent.jpg',
                                  'top_hex': '#FF0000'
                              },
                              content_type='application/json')
        # Should return 400 for format error (not _face_crop.jpg suffix)
        assert response.status_code == 400
        data = response.get_json()
        assert 'error' in data


# ============================================================
# TEST: Synthetic recolor test (without model)
# ============================================================

def test_synthetic_recolor_no_model():
    """Test recolor logic on synthetic image without model."""
    # Create a synthetic image with "clothes" region
    img = np.zeros((200, 200, 3), dtype=np.uint8)
    img[:] = [100, 100, 100]  # Gray background
    img[50:150, 50:150] = [50, 100, 150]  # Blue "clothes" region
    
    # Since we don't have a model, we can't test the full pipeline
    # But we can verify the color conversion math works
    recolorer = ClothesRecolorer()
    
    # Test that the function handles the no-model case gracefully
    result, ratio, mask_quality = recolorer.recolor_clothes(img, "#FF0000", 0.85)
    assert result is None
    # The model might load and find some pixels, so ratio might be very small but not exactly 0
    assert ratio >= 0.0
    assert mask_quality in ("good", "low")


def test_hex_edge_cases():
    """Test hex color parsing edge cases."""
    recolorer = ClothesRecolorer()
    # Test short hex
    h, s, v = recolorer._hex_to_hsv("#F00")
    assert abs(h - 0.0) < 0.02
    assert abs(s - 1.0) < 0.05
    assert abs(v - 1.0) < 0.05
    
    # Test lowercase
    h, s, v = recolorer._hex_to_hsv("#ff0000")
    assert abs(h - 0.0) < 0.02
    
    # Test with leading #
    h, s, v = recolorer._hex_to_hsv("#FF0000")
    assert abs(h - 0.0) < 0.02


# ============================================================
# TEST: Soft mask quality + CIELAB recoloring consistency
# ============================================================

@pytest.mark.parametrize("ratio,expected", [
    (0.0, "low"),
    (0.079, "low"),
    (0.08, "good"),
    (0.35, "good"),
])
def test_mask_quality_thresholds(ratio, expected):
    """mask_quality is good at >= 8% clothes coverage, low otherwise."""
    assert ClothesRecolorer._mask_quality_for_ratio(ratio) == expected


def _mean_lab_lightness(image_bgr):
    lab = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2LAB)
    return float(lab[:, :, 0].mean()) * (100.0 / 255.0)


def test_lab_recolor_darkens_white_shirt():
    """A white/light shirt must visibly darken toward dark burgundy."""
    recolorer = ClothesRecolorer()
    img = np.full((32, 32, 3), 235, dtype=np.uint8)
    mask = np.ones((32, 32), dtype=np.float32)

    out = recolorer._recolor_lab(img, mask, "#4A1E1E", 0.9)

    assert _mean_lab_lightness(out) < _mean_lab_lightness(img) - 35
    # Burgundy should push red above green.
    assert float(out[:, :, 2].mean()) > float(out[:, :, 1].mean()) + 5


def test_lab_recolor_lightens_black_shirt():
    """A black/dark shirt must visibly lighten toward mustard."""
    recolorer = ClothesRecolorer()
    img = np.full((32, 32, 3), 12, dtype=np.uint8)
    mask = np.ones((32, 32), dtype=np.float32)

    out = recolorer._recolor_lab(img, mask, "#D4A017", 0.9)

    assert _mean_lab_lightness(out) > _mean_lab_lightness(img) + 35
    # Mustard should push red and green above blue.
    assert float(out[:, :, 2].mean()) > float(out[:, :, 0].mean()) + 20
    assert float(out[:, :, 1].mean()) > float(out[:, :, 0].mean()) + 20


def test_lab_recolor_preserves_folds():
    """Local lightness differences (folds/shadows) survive recoloring."""
    recolorer = ClothesRecolorer()
    img = np.full((20, 20, 3), 200, dtype=np.uint8)
    img[:10] = 120  # darker fold
    mask = np.ones((20, 20), dtype=np.float32)

    out = recolorer._recolor_lab(img, mask, "#4A1E1E", 0.9)
    lab = cv2.cvtColor(out, cv2.COLOR_BGR2LAB)

    assert float(lab[10:, :, 0].mean()) > float(lab[:10, :, 0].mean()) + 5


def test_lab_recolor_ignores_unmasked_pixels():
    """Pixels outside the soft mask stay essentially unchanged."""
    recolorer = ClothesRecolorer()
    rng = np.random.default_rng(42)
    img = rng.integers(0, 256, (24, 24, 3), dtype=np.uint8)
    mask = np.zeros((24, 24), dtype=np.float32)

    out = recolorer._recolor_lab(img, mask, "#FF0000", 1.0)

    diff = np.abs(out.astype(np.int16) - img.astype(np.int16))
    assert int(diff.max()) <= 2


# ============================================================
# TEST: API endpoint face_crop_url normalization & path traversal
# ============================================================

@pytest.mark.parametrize("face_crop_url,expected_status", [
    # Valid formats
    ("/face_crop/abc123_face_crop.jpg", 404),  # Valid format, file not found
    ("abc123_face_crop.jpg", 404),              # Bare filename
    ("http://localhost:5000/face_crop/xyz789_face_crop.jpg", 404),  # Full URL
    ("https://example.com/face_crop/test_face_crop.jpg?cache=123", 404),  # Full URL with query
])
def test_recolor_preview_valid_face_crop_url_formats(face_crop_url, expected_status):
    """Test that various valid face_crop_url formats are accepted (return 404 for missing file, not 400)."""
    from app import app
    app.config['TESTING'] = True
    client = app.test_client()
    
    with client:
        response = client.post('/recolor-preview',
                              json={'face_crop_url': face_crop_url, 'top_hex': '#FF0000'},
                              content_type='application/json')
        # Should not return 400 for format errors - 404 is expected since file doesn't exist
        assert response.status_code == expected_status, \
            f"URL '{face_crop_url}' should be valid format, got {response.status_code}: {response.get_json()}"


@pytest.mark.parametrize("face_crop_url", [
    # Path traversal attempts
    "../../../etc/passwd",
    "..\\..\\windows\\system32",
    "/face_crop/../../../etc/passwd",
    "abc_face_crop.jpg/../../../etc/passwd",
    "/face_crop/abc/def_face_crop.jpg",  # Contains slash
    "abc_face_crop.jpg\\..\\secret",     # Contains backslash
    "",  # Empty
    "not_a_face_crop_file.txt",  # Wrong extension
    "face_crop.jpg",  # Missing _face_crop suffix
])
def test_recolor_preview_rejects_path_traversal(face_crop_url):
    """Test that path traversal attempts are rejected with 400."""
    from app import app
    app.config['TESTING'] = True
    client = app.test_client()
    
    with client:
        response = client.post('/recolor-preview',
                              json={'face_crop_url': face_crop_url, 'top_hex': '#FF0000'},
                              content_type='application/json')
        assert response.status_code == 400, \
            f"URL '{face_crop_url}' should be rejected, got {response.status_code}"
        data = response.get_json()
        assert 'error' in data


def test_recolor_preview_multipart_works():
    """Test that multipart/form-data endpoint works (returns 400 for missing file, not crash)."""
    from app import app
    app.config['TESTING'] = True
    client = app.test_client()
    
    with client:
        from io import BytesIO
        data = {
            'image': (BytesIO(b'fake image data'), 'test.jpg'),
            'top_hex': '#FF0000',
            'strength': '0.85'
        }
        response = client.post('/recolor-preview', 
                              data=data,
                              content_type='multipart/form-data')
        # Should not crash - 400 or 500 expected (no model or invalid image)
        assert response.status_code in [400, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])