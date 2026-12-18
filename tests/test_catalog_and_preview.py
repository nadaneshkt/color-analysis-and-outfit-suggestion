"""
tests/test_catalog_and_preview.py
Test suite for Phase 2: Catalog combinations & 2.5D Preview.
Run with: pytest -v tests/test_catalog_and_preview.py
"""

import pytest
import sys
import os
import json
import math

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from catalog_service import (
    load_catalog,
    hex_to_rgb,
    rgb_to_xyz,
    xyz_to_lab,
    hex_to_lab,
    delta_e,
    compute_palette_match_score,
    filter_catalog_by_season,
    build_catalog_combinations,
    get_all_catalog_combinations,
    colors_clash,
    _get_allowed_roles
)
from size_intelligence import (
    load_size_charts,
    estimate_measurements,
    find_best_size,
    classify_fit,
    evaluate_combination_fit,
    generate_morph_params,
    get_cross_brand_equivalents,
    gender_is_female
)
from outfit_engine_v2 import SEASON_DATA


# ============================================================
# TEST: Catalog loading
# ============================================================
def test_catalog_loads():
    catalog = load_catalog()
    assert len(catalog) >= 48, f"Expected at least 48 items, got {len(catalog)}"
    
    # Check required fields
    required_fields = ['id', 'marketplace', 'brand', 'title', 'gender', 'category', 
                       'garment_role', 'garment_type', 'primary_hex', 'color_name', 
                       'price_inr', 'size_chart_key', 'product_url']
    for item in catalog:
        for field in required_fields:
            assert field in item, f"Missing field {field} in {item.get('id', 'unknown')}"


def test_catalog_coverage():
    """Verify catalog has items for all genders, categories, roles."""
    catalog = load_catalog()
    
    genders = set(item['gender'] for item in catalog)
    assert 'male' in genders
    assert 'female' in genders
    
    male_cats = set(item['category'] for item in catalog if item['gender'] == 'male')
    assert 'formal' in male_cats
    assert 'casual' in male_cats
    assert 'semi_formal' in male_cats
    assert 'streetwear' in male_cats
    
    female_cats = set(item['category'] for item in catalog if item['gender'] == 'female')
    assert 'saree' in female_cats
    assert 'churidar' in female_cats
    assert 'western_casual' in female_cats
    assert 'indo_western' in female_cats
    
    roles = set(item['garment_role'] for item in catalog)
    assert 'top' in roles
    assert 'bottom' in roles
    # Drape is only for female
    drape_items = [item for item in catalog if item['garment_role'] == 'drape']
    assert len(drape_items) > 0
    assert all(item['gender'] == 'female' for item in drape_items)


def test_catalog_brands():
    """Verify all required brands are present."""
    catalog = load_catalog()
    brands = set(item['brand'] for item in catalog)
    required_brands = {'FabIndia', 'Allen Solly', 'Roadster', 'H&M', 'W for Woman', 'Biba'}
    for brand in required_brands:
        assert brand in brands, f"Missing brand: {brand}"
    
    marketplaces = set(item['marketplace'] for item in catalog)
    required_marketplaces = {'Myntra', 'Amazon', 'Ajio'}
    for mp in required_marketplaces:
        assert mp in marketplaces, f"Missing marketplace: {mp}"


# ============================================================
# TEST: CIELAB Color Space Conversion
# ============================================================
def test_hex_to_rgb():
    assert list(hex_to_rgb("#FF0000")) == [255.0, 0.0, 0.0]
    assert list(hex_to_rgb("#00FF00")) == [0.0, 255.0, 0.0]
    assert list(hex_to_rgb("#0000FF")) == [0.0, 0.0, 255.0]
    assert list(hex_to_rgb("#FFFFFF")) == [255.0, 255.0, 255.0]
    assert list(hex_to_rgb("#000000")) == [0.0, 0.0, 0.0]
    # Short hex
    assert list(hex_to_rgb("#F00")) == [255.0, 0.0, 0.0]


def test_rgb_to_xyz():
    # White should map to D65 reference white (approximately)
    white_xyz = rgb_to_xyz(np.array([255.0, 255.0, 255.0]))
    assert abs(white_xyz[0] - 95.047) < 1.0
    assert abs(white_xyz[1] - 100.000) < 1.0
    assert abs(white_xyz[2] - 108.883) < 1.0
    
    # Black
    black_xyz = rgb_to_xyz(np.array([0.0, 0.0, 0.0]))
    assert list(black_xyz) == [0.0, 0.0, 0.0]


def test_xyz_to_lab():
    # D65 white point should be L*=100, a*=0, b*=0
    white_lab = xyz_to_lab(np.array([95.047, 100.000, 108.883]))
    assert abs(white_lab[0] - 100.0) < 0.1
    assert abs(white_lab[1]) < 0.1
    assert abs(white_lab[2]) < 0.1
    
    # Black
    black_lab = xyz_to_lab(np.array([0.0, 0.0, 0.0]))
    assert abs(black_lab[0] - 0.0) < 0.1
    assert abs(black_lab[1]) < 0.1
    assert abs(black_lab[2]) < 0.1


def test_hex_to_lab():
    # White
    white_lab = hex_to_lab("#FFFFFF")
    assert abs(white_lab[0] - 100.0) < 1.0
    assert abs(white_lab[1]) < 1.0
    assert abs(white_lab[2]) < 1.0
    
    # Red
    red_lab = hex_to_lab("#FF0000")
    assert 50 < red_lab[0] < 60  # L*
    assert 70 < red_lab[1] < 90  # a* (positive = red)
    assert 50 < red_lab[2] < 80  # b* (positive = yellow)


def test_delta_e():
    # Identical colors
    lab1 = np.array([50.0, 20.0, 30.0])
    lab2 = np.array([50.0, 20.0, 30.0])
    assert delta_e(lab1, lab2) == 0.0
    
    # Known difference
    lab1 = np.array([50.0, 0.0, 0.0])
    lab2 = np.array([50.0, 10.0, 0.0])
    assert abs(delta_e(lab1, lab2) - 10.0) < 0.01
    
    # White vs Black (large difference)
    white_lab = hex_to_lab("#FFFFFF")
    black_lab = hex_to_lab("#000000")
    de = delta_e(white_lab, black_lab)
    assert de > 100  # Large perceptual difference


def test_compute_palette_match_score():
    # Test with a color that matches palette exactly
    palette = [{"name": "Red", "hex": "#FF0000", "tone": "medium", "temp": "warm"}]
    avoid = [("Green", "#00FF00")]
    
    red_lab = hex_to_lab("#FF0000")
    score = compute_palette_match_score(red_lab, palette, avoid)
    assert score > 90  # Exact match should score high
    
    # Color close to avoid should be penalized
    green_lab = hex_to_lab("#00FF00")
    score = compute_palette_match_score(green_lab, palette, avoid)
    assert score < 50  # Penalized for being avoid color


# ============================================================
# TEST: Catalog Filtering
# ============================================================
def test_filter_catalog_by_season():
    # Deep Autumn male formal
    items = filter_catalog_by_season("Deep Autumn", "male", "formal", "top", min_score=20.0)
    assert len(items) > 0
    for item in items:
        assert item['gender'] == 'male'
        assert item['category'] == 'formal'
        assert item['garment_role'] == 'top'
        assert 'match_score' in item
        assert item['match_score'] >= 20.0
    
    # Check sorting (highest score first)
    scores = [item['match_score'] for item in items]
    assert scores == sorted(scores, reverse=True)


def test_filter_catalog_female_saree():
    items = filter_catalog_by_season("True Winter", "female", "saree", "drape", min_score=20.0)
    assert len(items) > 0
    for item in items:
        assert item['gender'] == 'female'
        assert item['category'] == 'saree'
        assert item['garment_role'] == 'drape'


# ============================================================
# TEST: Catalog Combinations
# ============================================================
def test_build_catalog_combinations_deep_autumn_male():
    combos = build_catalog_combinations("Deep Autumn", "formal", "male", max_combinations=3)
    assert len(combos) > 0
    assert len(combos) <= 3
    
    for combo in combos:
        assert 'combo_id' in combo
        assert 'top_item' in combo
        assert 'bottom_item' in combo
        assert 'harmony_score' in combo
        assert 'harmony_note' in combo
        assert 'total_price_inr' in combo
        assert 'curated' in combo
        
        # Verify structure
        top = combo['top_item']
        bottom = combo['bottom_item']
        assert top['gender'] == 'male'
        assert top['category'] == 'formal'
        assert top['garment_role'] == 'top'
        assert bottom['garment_role'] == 'bottom'
        
        # Harmony score should be reasonable
        assert 0 <= combo['harmony_score'] <= 100
        
        # Price should be sum
        assert combo['total_price_inr'] == top['price_inr'] + bottom['price_inr']


def test_build_catalog_combinations_female_with_drape():
    combos = build_catalog_combinations("True Winter", "saree", "female", max_combinations=3)
    assert len(combos) > 0
    
    for combo in combos:
        top = combo['top_item']
        drape = combo['bottom_item']  # For saree, second item is drape
        assert top['gender'] == 'female'
        assert top['category'] == 'saree'
        assert drape['garment_role'] == 'drape'
        
        # Drape item is the saree itself (bottom_item for saree)
        if 'drape_item' in combo and combo['drape_item']:
            extra_drape = combo['drape_item']
            assert extra_drape['garment_role'] == 'drape'
            assert combo['total_price_inr'] == top['price_inr'] + drape['price_inr'] + extra_drape['price_inr']
        else:
            assert combo['total_price_inr'] == top['price_inr'] + drape['price_inr']


def test_catalog_combinations_respect_clash():
    """Verify that clashing colors are not paired."""
    # This is tested implicitly - we just verify no crashed combos
    combos = build_catalog_combinations("Deep Autumn", "formal", "male", max_combinations=10)
    for combo in combos:
        top = combo['top_item']
        bottom = combo['bottom_item']
        # Should not clash
        assert not colors_clash(top, bottom), f"Clashing combo: {top['color_name']} + {bottom['color_name']}"


def test_catalog_combinations_respect_roles():
    """Verify garment role constraints are respected."""
    combos = build_catalog_combinations("True Spring", "formal", "male", max_combinations=5)
    for combo in combos:
        top = combo['top_item']
        bottom = combo['bottom_item']
        # Top should allow "top" role, bottom should allow "bottom" role
        assert 'top' in _get_allowed_roles(top), f"{top['color_name']} not allowed as top"
        assert 'bottom' in _get_allowed_roles(bottom), f"{bottom['color_name']} not allowed as bottom"


def test_get_all_catalog_combinations():
    combos = get_all_catalog_combinations("True Autumn", "casual", "male")
    assert isinstance(combos, list)
    assert len(combos) <= 6


# ============================================================
# TEST: Size Intelligence - Body Measurements
# ============================================================
def test_estimate_measurements_male():
    m = estimate_measurements(175, 70, "male", "rectangle")
    assert 'chest' in m
    assert 'waist' in m
    assert 'hip' in m
    assert 'shoulder' in m
    assert m['height'] == 175
    assert m['weight'] == 70
    # Reasonable ranges
    assert 85 < m['chest'] < 115
    assert 75 < m['waist'] < 110
    assert 90 < m['hip'] < 120


def test_estimate_measurements_female():
    m = estimate_measurements(165, 58, "female", "hourglass")
    assert 'bust' in m
    assert 'waist' in m
    assert 'hip' in m
    assert 'shoulder' in m
    assert m['height'] == 165
    assert m['weight'] == 58
    # Hourglass: bust and hip larger, waist smaller
    assert m['bust'] > m['waist']
    assert m['hip'] > m['waist']


def test_estimate_measurements_body_shapes():
    """Test that body shapes produce different measurements."""
    base = estimate_measurements(175, 70, "male", "rectangle")
    inv_tri = estimate_measurements(175, 70, "male", "inverted_triangle")
    oval = estimate_measurements(175, 70, "male", "oval")
    
    # Inverted triangle: broader chest/shoulders, narrower waist
    assert inv_tri['chest'] > base['chest']
    assert inv_tri['waist'] < base['waist']
    assert inv_tri['shoulder'] > base['shoulder']
    
    # Oval: larger waist
    assert oval['waist'] > base['waist']


def test_estimate_measurements_custom_override():
    custom = {'chest': 100.0, 'waist': 85.0}
    m = estimate_measurements(175, 70, "male", "rectangle", custom_measurements=custom)
    assert m['chest'] == 100.0
    assert m['waist'] == 85.0


# ============================================================
# TEST: Size Chart Lookup
# ============================================================
def test_load_size_charts():
    charts = load_size_charts()
    assert len(charts) > 0
    
    # Check required brands
    required = ['FABINDIA_MEN_TOP', 'FABINDIA_MEN_BOTTOM', 'ALLENSOLLY_MEN_TOP', 
                'ALLENSOLLY_MEN_BOTTOM', 'ROADSTER_MEN_TOP', 'ROADSTER_MEN_BOTTOM',
                'HM_MEN_TOP', 'HM_MEN_BOTTOM', 'WFORWOMAN_WOMEN_TOP', 'WFORWOMAN_WOMEN_BOTTOM',
                'BIBA_WOMEN_TOP', 'BIBA_WOMEN_BOTTOM', 'FABINDIA_WOMEN_TOP', 'FABINDIA_WOMEN_BOTTOM',
                'ALLENSOLLY_WOMEN_TOP', 'ALLENSOLLY_WOMEN_BOTTOM', 'HM_WOMEN_TOP', 'HM_WOMEN_BOTTOM']
    for key in required:
        assert key in charts, f"Missing size chart: {key}"


def test_get_size_chart():
    chart = load_size_charts().get("ALLENSOLLY_MEN_TOP")
    assert chart is not None
    assert chart['brand'] == 'Allen Solly'
    assert chart['gender'] == 'male'
    assert chart['garment_type'] == 'top'
    assert 'measurements_cm' in chart
    assert 'M' in chart['measurements_cm']
    assert 'chest' in chart['measurements_cm']['M']


# ============================================================
# TEST: Find Best Size
# ============================================================
def test_find_best_size_male():
    measurements = {'chest': 100, 'waist': 90, 'hip': 104, 'shoulder': 44}
    size, garment, ease = find_best_size(measurements, "ALLENSOLLY_MEN_TOP", "top", "regular")
    
    assert size in ['XS', 'S', 'M', 'L', 'XL', 'XXL']
    assert 'chest' in garment
    assert 'chest' in ease
    # Ease should be positive for regular fit
    assert ease['chest'] > 0


def test_find_best_size_female():
    measurements = {'bust': 92, 'waist': 76, 'hip': 98, 'shoulder': 38}
    size, garment, ease = find_best_size(measurements, "WFORWOMAN_WOMEN_TOP", "top", "regular")
    
    assert size in ['XS', 'S', 'M', 'L', 'XL', 'XXL']
    assert 'bust' in garment
    assert 'bust' in ease
    assert ease['bust'] > 0


def test_find_best_size_ease_preferences():
    """Test that ease preference affects size selection."""
    measurements = {'chest': 100, 'waist': 90, 'hip': 104, 'shoulder': 44}
    
    size_slim, _, ease_slim = find_best_size(measurements, "ALLENSOLLY_MEN_TOP", "top", "slim")
    size_reg, _, ease_reg = find_best_size(measurements, "ALLENSOLLY_MEN_TOP", "top", "regular")
    size_relaxed, _, ease_rel = find_best_size(measurements, "ALLENSOLLY_MEN_TOP", "top", "relaxed")
    
    # Slim should have less ease (possibly smaller size)
    # At minimum, ease should be less for slim
    assert ease_slim['chest'] <= ease_reg['chest']


# ============================================================
# TEST: Fit Classification
# ============================================================
def test_classify_fit_too_tight():
    ease = {'chest': -2, 'waist': -1}
    fit = classify_fit(ease, "top")
    assert fit['status'] == 'Too Tight'
    assert fit['show_tension_lines'] == True
    assert 'chest/bust' in fit['tension_lines']


def test_classify_fit_slim():
    ease = {'chest': 2, 'waist': 1}
    fit = classify_fit(ease, "top")
    assert fit['status'] == 'Tailored / Slim'


def test_classify_fit_ideal():
    ease = {'chest': 6, 'waist': 4}
    fit = classify_fit(ease, "top")
    assert fit['status'] == 'Ideal / Regular'
    assert fit['show_tension_lines'] == False


def test_classify_fit_relaxed():
    ease = {'chest': 10, 'waist': 8}
    fit = classify_fit(ease, "top")
    assert fit['status'] == 'Relaxed'


def test_classify_fit_oversized():
    ease = {'chest': 15, 'waist': 12}
    fit = classify_fit(ease, "top")
    assert fit['status'] == 'Oversized'
    assert 'shoulder_drop' in fit['tension_lines']


def test_classify_fit_female():
    ease = {'bust': 4, 'waist': 2, 'hip': 5}
    fit = classify_fit(ease, "top")
    assert fit['status'] in ['Ideal / Regular', 'Tailored / Slim']


# ============================================================
# TEST: Combination Fit Evaluation
# ============================================================
def test_evaluate_combination_fit():
    measurements = {'chest': 100, 'waist': 90, 'hip': 104, 'shoulder': 44}
    
    top_item = {
        'size_chart_key': 'ALLENSOLLY_MEN_TOP',
        'gender': 'male',
        'garment_role': 'top'
    }
    bottom_item = {
        'size_chart_key': 'ALLENSOLLY_MEN_BOTTOM',
        'gender': 'male',
        'garment_role': 'bottom'
    }
    
    result = evaluate_combination_fit(measurements, top_item, bottom_item, 'M', 'M', 'regular')
    
    assert 'top_fit' in result
    assert 'bottom_fit' in result
    assert 'cross_brand_sizes' in result
    assert 'overall_status' in result
    
    # Check top fit
    assert 'status' in result['top_fit']
    assert 'size' in result['top_fit']
    assert 'ease_values' in result['top_fit']
    
    # Check bottom fit
    assert 'status' in result['bottom_fit']
    assert 'size' in result['bottom_fit']
    assert 'ease_values' in result['bottom_fit']
    
    # Cross-brand sizes
    cross = result['cross_brand_sizes']
    assert 'top' in cross or 'bottom' in cross


# ============================================================
# TEST: Cross-Brand Size Equivalents
# ============================================================
def test_get_cross_brand_equivalents():
    measurements = {'chest': 100, 'waist': 90, 'hip': 104, 'shoulder': 44}
    
    top_item = {'brand': 'Allen Solly', 'garment_role': 'top', 'size_chart_key': 'ALLENSOLLY_MEN_TOP', 'gender': 'male'}
    bottom_item = {'brand': 'Allen Solly', 'garment_role': 'bottom', 'size_chart_key': 'ALLENSOLLY_MEN_BOTTOM', 'gender': 'male'}
    
    cross = get_cross_brand_equivalents(measurements, top_item, bottom_item, 'male')
    
    # Should have top and/or bottom equivalents
    assert 'top' in cross or 'bottom' in cross
    
    if 'top' in cross:
        for brand, size in cross['top'].items():
            assert size in ['XS', 'S', 'M', 'L', 'XL', 'XXL']


# ============================================================
# TEST: 2.5D Morph Parameters
# ============================================================
def test_generate_morph_params():
    measurements = {'chest': 100, 'waist': 90, 'hip': 104, 'shoulder': 44}
    top_fit = {'status': 'Ideal / Regular', 'ease_values': {'chest': 6, 'waist': 4}}
    bottom_fit = {'status': 'Ideal / Regular', 'ease_values': {'waist': 4, 'hip': 5}}
    
    morph = generate_morph_params(measurements, top_fit, bottom_fit, 'male', '#D4A574')
    
    assert 'skin_hex' in morph
    assert morph['skin_hex'] == '#D4A574'
    assert 'base_proportions' in morph
    assert 'modifiers' in morph
    assert 'fit_summary' in morph
    
    mods = morph['modifiers']
    assert 'shoulder_scale' in mods
    assert 'torso_ease_px' in mods
    assert 'bottom_ease_px' in mods
    assert 'hem_drop_px' in mods
    assert 'show_tension_lines' in mods
    assert 'tension_areas' in mods


def test_generate_morph_params_oversized():
    measurements = {'chest': 100, 'waist': 90, 'hip': 104, 'shoulder': 44}
    top_fit = {'status': 'Oversized', 'ease_values': {'chest': 15, 'waist': 12, 'shoulder': 8}}
    bottom_fit = {'status': 'Oversized', 'ease_values': {'waist': 10, 'hip': 12}}
    
    morph = generate_morph_params(measurements, top_fit, bottom_fit, 'male', '#D4A574')
    
    mods = morph['modifiers']
    assert mods['shoulder_scale'] > 1.0
    assert mods['hem_drop_px'] > 10
    assert mods['show_tension_lines'] == True
    assert 'shoulder_drop' in mods['tension_areas']


def test_generate_morph_params_female():
    measurements = {'bust': 92, 'waist': 76, 'hip': 98, 'shoulder': 38}
    top_fit = {'status': 'Ideal / Regular', 'ease_values': {'bust': 6, 'waist': 4}}
    bottom_fit = {'status': 'Ideal / Regular', 'ease_values': {'waist': 4, 'hip': 5}}
    
    morph = generate_morph_params(measurements, top_fit, bottom_fit, 'female', '#B0C4DE')
    
    base = morph['base_proportions']
    assert 'bust_width' in base  # Female has bust_width not chest_width
    assert base['shoulder_width'] < 0.4  # Female shoulders narrower


# ============================================================
# TEST: Gender Helper
# ============================================================
def test_gender_is_female():
    assert gender_is_female("female") == True
    assert gender_is_female("Female") == True
    assert gender_is_female("male") == False
    assert gender_is_female("Male") == False


# ============================================================
# TEST: Full Integration - All Seasons
# ============================================================
@pytest.mark.parametrize("season", [
    "Deep Autumn", "True Autumn", "Soft Autumn", "Dark Autumn",
    "True Spring", "Light Spring",
    "Deep Winter", "True Winter", "True Summer", "Light Summer",
    "Soft Summer"
])
def test_catalog_combinations_all_seasons_male(season):
    combos = build_catalog_combinations(season, "formal", "male", max_combinations=2)
    assert len(combos) > 0, f"No combos for {season} male formal"
    for combo in combos:
        assert combo['top_item']['gender'] == 'male'
        assert combo['top_item']['category'] == 'formal'


@pytest.mark.parametrize("season", [
    "Deep Autumn", "True Autumn", "Soft Autumn", "Dark Autumn",
    "True Spring", "Light Spring",
    "Deep Winter", "True Winter", "True Summer", "Light Summer",
    "Soft Summer"
])
def test_catalog_combinations_all_seasons_female(season):
    combos = build_catalog_combinations(season, "saree", "female", max_combinations=2)
    assert len(combos) > 0, f"No combos for {season} female saree"
    for combo in combos:
        assert combo['top_item']['gender'] == 'female'
        assert combo['top_item']['category'] == 'saree'


# ============================================================
# TEST: Size Chart Coverage
# ============================================================
def test_size_chart_completeness():
    charts = load_size_charts()
    
    # Each chart should have all 6 sizes
    for key, chart in charts.items():
        measurements = chart.get('measurements_cm', {})
        for size in ['XS', 'S', 'M', 'L', 'XL', 'XXL']:
            assert size in measurements, f"Missing size {size} in {key}"
            # Each size should have at least 3 measurements
            assert len(measurements[size]) >= 3, f"Too few measurements for {key} {size}"


# Import numpy for tests
import numpy as np


# ============================================================
# TEST: Frontend JavaScript Syntax Validation (Regression Test)
# ============================================================
def test_frontend_javascript_syntax():
    """
    Regression test to ensure index.html's <script> block has valid template literal syntax.
    This prevents "Missing } in template expression" errors that would break the entire frontend.
    """
    import re
    
    # Read index.html
    index_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'index.html')
    with open(index_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Extract script content
    script_match = re.search(r'<script>(.*?)</script>', content, re.DOTALL)
    assert script_match, "No <script> tag found in index.html"
    script = script_match.group(1)
    
    # Check for balanced backticks
    backtick_count = script.count('`')
    assert backtick_count % 2 == 0, f"Unbalanced backticks in index.html: {backtick_count}"
    
    # Check all ${...} template expressions have matching braces
    lines = script.split('\n')
    errors = []
    
    for i, line in enumerate(lines, 1):
        pos = 0
        while True:
            start = line.find('${', pos)
            if start == -1:
                break
            # Find matching }
            brace_count = 1
            pos = start + 2
            found = False
            for j in range(start + 2, len(line)):
                if line[j] == '{':
                    brace_count += 1
                elif line[j] == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        found = True
                        break
            if not found:
                errors.append(f'Line {i}: Unclosed template expression at col {start}: {line.strip()[:80]}')
            pos = start + 2
    
    assert not errors, f"Template expression syntax errors in index.html:\n" + "\n".join(errors)


def test_index_html_labels_have_for_attributes():
    """
    Ensure all <label> elements in index.html have a matching 'for' attribute
    for accessibility compliance.
    """
    from html.parser import HTMLParser
    
    index_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'index.html')
    with open(index_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    class LabelChecker(HTMLParser):
        def __init__(self):
            super().__init__()
            self.labels = []
            self.in_label = False
            self.current_label = None
            
        def handle_starttag(self, tag, attrs):
            attrs_dict = dict(attrs)
            if tag == 'label':
                self.in_label = True
                self.current_label = {
                    'line': self.getpos()[0],
                    'for': attrs_dict.get('for'),
                    'text': ''
                }
                
        def handle_endtag(self, tag):
            if tag == 'label' and self.in_label:
                self.labels.append(self.current_label)
                self.current_label = None
                self.in_label = False
                
        def handle_data(self, data):
            if self.in_label and self.current_label:
                self.current_label['text'] += data
    
    parser = LabelChecker()
    parser.feed(content)
    
    missing_for = []
    for label in parser.labels:
        if not label['for']:
            missing_for.append(f'Line {label["line"]}: Label "{label["text"].strip()[:50]}" missing for attribute')
    
    assert not missing_for, f"Labels missing 'for' attribute:\n" + "\n".join(missing_for)


# Import numpy for tests
import numpy as np

if __name__ == "__main__":
    pytest.main([__file__, "-v"])