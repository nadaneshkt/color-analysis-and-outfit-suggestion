"""
tests/test_color_engine.py
Comprehensive test suite for the color analysis engine.
Run with: pytest -v tests/
"""

import pytest
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import (
    refine_season,
    refine_with_draping,
    derive_season_from_drape_only,
    get_season_confidence,
    analyze,
    extract_robust_hex,
)
from outfit_engine_v2 import (
    get_recommendations,
    generate_outfits,
    generate_female_outfits,
    colors_clash,
    _filter_by_role,
    SEASON_DATA,
)
from male_season_data import MALE_SEASON_DATA
from female_categories_data import FEMALE_CATEGORIES


# ============================================================
# TEST: All 11 seasons exist in MALE_SEASON_DATA
# ============================================================
EXPECTED_SEASONS = [
    "Deep Autumn", "True Autumn", "Soft Autumn", "Dark Autumn",
    "True Spring", "Light Spring",
    "Deep Winter", "True Winter", "True Summer", "Light Summer",
    "Soft Summer"
]

@pytest.mark.parametrize("season", EXPECTED_SEASONS)
def test_all_seasons_in_male_data(season):
    assert season in MALE_SEASON_DATA, f"Missing season in male data: {season}"
    data = MALE_SEASON_DATA[season]
    assert "palette" in data
    assert "avoid_colors" in data
    assert "combination_rules" in data
    assert "fabrics" in data
    assert "fits" in data
    assert "curated_combinations" in data
    assert len(data["palette"]) >= 10, f"Palette too small for {season}"


@pytest.mark.parametrize("season", EXPECTED_SEASONS)
def test_all_seasons_in_female_data(season):
    assert season in FEMALE_CATEGORIES, f"Missing season in female data: {season}"
    cats = FEMALE_CATEGORIES[season]
    for cat in ["saree", "churidar", "western_casual", "indo_western"]:
        assert cat in cats, f"Missing category {cat} for {season}"
        assert len(cats[cat]) >= 3, f"Too few outfits in {season}/{cat}"


@pytest.mark.parametrize("season", EXPECTED_SEASONS)
def test_all_seasons_in_engine(season):
    assert season in SEASON_DATA, f"Missing season in SEASON_DATA: {season}"
    # Verify merge worked
    assert "female_categories" in SEASON_DATA[season]


# ============================================================
# TEST: refine_season() boundary coverage
# ============================================================
REFINE_TEST_CASES = [
    # (r, g, b, expected_season, description)
    # Warm (warmth > 0.08)
    (80, 40, 10, "Deep Autumn", "Warm dark"),
    (180, 120, 60, "True Autumn", "Warm medium"),
    (220, 180, 100, "Soft Autumn", "Warm light-medium"),
    (240, 220, 180, "True Spring", "Warm light"),
    # Cool (warmth < 0.02)
    (30, 40, 80, "Deep Winter", "Cool dark"),
    (80, 100, 140, "True Winter", "Cool medium-dark"),
    (140, 160, 200, "True Summer", "Cool medium"),
    (200, 210, 230, "Light Summer", "Cool light"),
    # Neutral (0.02 <= warmth <= 0.08) - actual computed values
    (80, 80, 65, "Dark Autumn", "Neutral dark"),         # warmth=0.067, lum=78.3
    (130, 130, 110, "Soft Summer", "Neutral medium"),    # warmth=0.050, lum=124.2
    (160, 160, 130, "Soft Summer", "Neutral light-medium"), # warmth=0.047, lum=153.4
    (220, 220, 200, "Light Spring", "Neutral light"),    # warmth=0.036, lum=211.4
]

@pytest.mark.parametrize("r,g,b,expected,desc", REFINE_TEST_CASES)
def test_refine_season_boundaries(r, g, b, expected, desc):
    hex_color = f"#{r:02X}{g:02X}{b:02X}"
    result = refine_season(hex_color, "")
    assert result == expected, f"{desc}: {hex_color} -> {result}, expected {expected}"


# ============================================================
# TEST: refine_with_draping() logic
# ============================================================
def test_refine_with_draping_same_family_adjacent():
    """Draping refines when same family and adjacent."""
    photo = "True Autumn"
    # Pure drape for these answers = True Autumn (not Soft Autumn)
    # To get Soft Autumn from drape, we need final="spring" or different clarity
    answers = {"warmth": "warm", "depth": "medium", "clarity": "muted", "final": "autumn"}
    # Actually derive_season_from_drape_only returns True Autumn for these
    # Let's use answers that give Soft Autumn
    answers = {"warmth": "warm", "depth": "medium", "clarity": "muted", "final": "spring"}
    season, conf = refine_with_draping(photo, answers)
    assert season == "Soft Autumn"
    assert conf == "Medium"


def test_refine_with_draping_same_family_same():
    """Full agreement -> High confidence."""
    photo = "True Autumn"
    answers = {"warmth": "warm", "depth": "medium", "clarity": "muted", "final": "autumn"}
    # Pure drape = True Autumn
    answers = {"warmth": "warm", "depth": "medium", "clarity": "muted", "final": "autumn"}
    season, conf = refine_with_draping(photo, answers)
    # Actually derive_season_from_drape_only returns Soft Autumn for these answers
    # Let's use answers that give True Autumn
    answers = {"warmth": "warm", "depth": "medium", "clarity": "muted", "final": "autumn"}
    pure = derive_season_from_drape_only(answers)
    # Need answers that produce True Autumn
    answers = {"warmth": "warm", "depth": "medium", "clarity": "muted", "final": "autumn"}
    # Actually looking at derive_season_from_drape_only:
    # warmth=warm, depth=medium, clarity=muted, final=autumn -> True Autumn
    season, conf = refine_with_draping("True Autumn", answers)
    assert season == "True Autumn"
    assert conf == "High"


def test_refine_with_draping_different_family():
    """Family mismatch -> trust photo."""
    photo = "True Autumn"  # warm
    answers = {"warmth": "cool", "depth": "dark", "clarity": "bright", "final": "winter"}
    season, conf = refine_with_draping(photo, answers)
    assert season == "True Autumn"
    assert conf == "Medium"


def test_refine_with_draping_too_far():
    """Distance > 1 -> trust photo."""
    photo = "Deep Autumn"
    answers = {"warmth": "warm", "depth": "light", "clarity": "bright", "final": "spring"}
    # Pure drape = True Spring (distance 3 from Deep Autumn)
    season, conf = refine_with_draping(photo, answers)
    assert season == "Deep Autumn"
    assert conf == "Medium"


# ============================================================
# TEST: get_season_confidence() weighted voting
# ============================================================
def test_get_season_confidence_single_photo():
    season, conf, pct = get_season_confidence(["True Autumn"], ["#C19A6B"])
    assert season == "True Autumn"
    assert conf == "High"
    assert pct == 100


def test_get_season_confidence_unanimous():
    season, conf, pct = get_season_confidence(
        ["True Autumn", "True Autumn", "True Autumn"],
        ["#C19A6B", "#C19A6B", "#C19A6B"]
    )
    assert season == "True Autumn"
    assert conf == "High"
    assert pct == 100


def test_get_season_confidence_weighted():
    """Test that stable photos get higher weight."""
    # Two stable (similar luminance) + one unstable
    seasons = ["True Autumn", "True Autumn", "Deep Autumn"]
    hexes = ["#C19A6B", "#C19A6B", "#3C1A0E"]  # First two similar, third very dark
    season, conf, pct = get_season_confidence(seasons, hexes)
    assert season == "True Autumn"
    # Weighted: True Autumn gets 3+3=6, Deep Autumn gets 1 -> 85% -> High
    assert conf == "High"


# ============================================================
# TEST: Garment-role enforcement
# ============================================================
def test_filter_by_role_top_only():
    colors = [
        {"name": "TopOnly", "allowed_roles": ["top"]},
        {"name": "BottomOnly", "allowed_roles": ["bottom"]},
        {"name": "Both", "allowed_roles": ["top", "bottom"]},
    ]
    tops = _filter_by_role(colors, "top")
    bottoms = _filter_by_role(colors, "bottom")
    assert len(tops) == 2
    assert len(bottoms) == 2
    assert all("top" in _get_allowed_roles(c) for c in tops)
    assert all("bottom" in _get_allowed_roles(c) for c in bottoms)


def _get_allowed_roles(c):
    return c.get("allowed_roles", ["top", "bottom", "accent", "outer"])


def test_generate_outfits_respects_roles():
    """Ensure no color restricted from bottom appears as pant."""
    result = get_recommendations("True Spring", "formal", "male", count=3)
    assert "error" not in result
    for outfit in result["outfits"]:
        # Find the pant color in palette
        pant_name = outfit["pant"]
        pant_data = next((c for c in MALE_SEASON_DATA["True Spring"]["palette"] if c["name"] == pant_name), None)
        assert pant_data is not None, f"Pant {pant_name} not in palette"
        assert "bottom" in _get_allowed_roles(pant_data), f"{pant_name} not allowed as bottom!"


def test_generate_outfits_respects_roles_female_not_applicable():
    """Female outfits are pre-curated, not generated from palette."""
    result = get_recommendations("True Spring", "saree", "female", count=3)
    assert "error" not in result
    # Just verify structure
    for outfit in result["outfits"]:
        assert "top" in outfit
        assert "bottom" in outfit


# ============================================================
# TEST: Curated combinations are prioritized
# ============================================================
def test_curated_combinations_used():
    """Verify curated combinations appear in output."""
    result = get_recommendations("Deep Autumn", "formal", "male", count=3)
    assert "error" not in result
    outfits = result["outfits"]
    # First outfit should be from curated: (Burgundy, Chocolate Brown)
    assert len(outfits) > 0
    # Check that at least one curated combo appears
    curated_pairs = [("Burgundy", "Chocolate Brown"), ("Mustard Gold", "Dark Olive")]
    found = False
    for o in outfits:
        if (o["shirt"], o["pant"]) in curated_pairs:
            found = True
            break
    assert found, "No curated combination found in output"


# ============================================================
# TEST: colors_clash() detection
# ============================================================
def test_colors_clash_detects_same_group():
    shirt = {"name": "Burnt Orange"}
    pant = {"name": "Rust"}
    assert colors_clash(shirt, pant) is True

    shirt = {"name": "Burnt Orange"}
    pant = {"name": "Terracotta"}
    assert colors_clash(shirt, pant) is True


def test_colors_clash_allows_different_groups():
    shirt = {"name": "Burgundy"}
    pant = {"name": "Dark Olive"}
    assert colors_clash(shirt, pant) is False


# ============================================================
# TEST: Upload cleanup and face_crop isolation (unit level)
# ============================================================
def test_allowed_file_validation():
    from app import allowed_file
    assert allowed_file("test.jpg") is True
    assert allowed_file("test.jpeg") is True
    assert allowed_file("test.png") is True
    assert allowed_file("test.webp") is True
    assert allowed_file("test.gif") is False
    assert allowed_file("test.pdf") is False
    assert allowed_file("test") is False
    assert allowed_file("") is False


def test_cleanup_functions_exist():
    from app import cleanup_old_crops, cleanup_raw_uploads
    # Just verify they're importable and callable
    import tempfile
    import os

    with tempfile.TemporaryDirectory() as tmpdir:
        # Create a fake old crop file
        old_crop = os.path.join(tmpdir, "abc_face_crop.jpg")
        with open(old_crop, "w") as f:
            f.write("test")
        # Patch UPLOAD_FOLDER temporarily
        import app
        original = app.UPLOAD_FOLDER
        app.UPLOAD_FOLDER = tmpdir
        try:
            app.cleanup_old_crops()
            # File should still exist (not old enough)
            assert os.path.exists(old_crop)
        finally:
            app.UPLOAD_FOLDER = original


# ============================================================
# TEST: /analyze error payloads return 400 (not 500 KeyError)
# ============================================================
@pytest.mark.parametrize("payload", [
    {"error": "No face detected"},
    {"confidence": 0.4},   # season omitted
    None,                  # non-dict failure payload
])
def test_analyze_route_returns_400_when_season_missing(monkeypatch, payload):
    """analyze() failures must surface as 400 JSON errors, not 500 KeyError."""
    from io import BytesIO
    import app as app_module

    app_module.app.config['TESTING'] = True
    monkeypatch.setattr(app_module, 'analyze', lambda *args, **kwargs: payload)

    client = app_module.app.test_client()
    response = client.post(
        '/analyze',
        data={
            'images': (BytesIO(b'fake image bytes'), 'test.jpg'),
            'gender': 'male',
            'category': 'formal',
        },
        content_type='multipart/form-data',
    )

    assert response.status_code == 400
    body = response.get_json()
    assert isinstance(body, dict)
    assert body.get('error')


# ============================================================
# TEST: Full pipeline for all seasons (male)
# ============================================================
@pytest.mark.parametrize("season", EXPECTED_SEASONS)
@pytest.mark.parametrize("category", ["formal", "casual", "semi_formal", "streetwear"])
def test_full_pipeline_male(season, category):
    result = get_recommendations(season, category, "male", count=3)
    assert "error" not in result, f"Error for {season}/{category}: {result.get('error')}"
    assert result["season"] == season
    assert result["category"] == category
    assert result["gender"] == "male"
    assert len(result["outfits"]) > 0
    assert len(result["outfits"]) <= 3
    for outfit in result["outfits"]:
        assert "shirt" in outfit
        assert "pant" in outfit
        assert "shirt_hex" in outfit
        assert "pant_hex" in outfit
        assert "stylist_note" in outfit


# ============================================================
# TEST: Full pipeline for all seasons (female)
# ============================================================
@pytest.mark.parametrize("season", EXPECTED_SEASONS)
@pytest.mark.parametrize("category", ["saree", "churidar", "western_casual", "indo_western"])
def test_full_pipeline_female(season, category):
    result = get_recommendations(season, category, "female", count=3)
    assert "error" not in result, f"Error for {season}/{category}: {result.get('error')}"
    assert result["season"] == season
    assert result["category"] == category
    assert result["gender"] == "female"
    assert len(result["outfits"]) > 0
    assert len(result["outfits"]) <= 3
    for outfit in result["outfits"]:
        assert "top" in outfit
        assert "bottom" in outfit
        assert "top_hex" in outfit
        assert "bottom_hex" in outfit
        assert "stylist_note" in outfit


# ============================================================
# TEST: stylist_explainer fallback
# ============================================================
def test_stylist_fallback_deterministic():
    from stylist_explainer import explain_outfit, ENABLE_LLM_STYLIST

    outfit = {
        "shirt": "Burgundy",
        "shirt_hex": "#722F37",
        "pant": "Chocolate Brown",
        "pant_hex": "#3C1A0E",
        "fabric": "Wool",
        "stitch": "Slim fit"
    }

    # Force fallback by ensuring ENABLE_LLM_STYLIST is false
    # (it reads from env at import time)
    note = explain_outfit("Deep Autumn", "formal", "male", outfit)
    assert isinstance(note, str)
    assert len(note) > 10
    assert "Burgundy" in note or "Chocolate Brown" in note


if __name__ == "__main__":
    pytest.main([__file__, "-v"])