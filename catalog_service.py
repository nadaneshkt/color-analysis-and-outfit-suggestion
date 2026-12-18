"""
catalog_service.py
Product catalog service with CIELAB color matching for shoppable combinations.
"""

import json
import os
import math
from typing import List, Dict, Any, Tuple, Optional
import numpy as np

from outfit_engine_v2 import SEASON_DATA, colors_clash, _get_allowed_roles

CATALOG_PATH = os.path.join(os.path.dirname(__file__), "catalog_products.json")


def load_catalog() -> List[Dict[str, Any]]:
    """Load product catalog from JSON file."""
    with open(CATALOG_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("products", [])


# ============================================================
# CIELAB Color Space Conversion (Pure Python/NumPy)
# ============================================================

# D65 reference white
REF_WHITE = np.array([95.047, 100.000, 108.883])


def hex_to_rgb(hex_color: str) -> np.ndarray:
    """Convert hex color to RGB array (0-255)."""
    hex_clean = hex_color.lstrip("#")
    if len(hex_clean) == 3:
        hex_clean = "".join([c * 2 for c in hex_clean])
    r = int(hex_clean[0:2], 16)
    g = int(hex_clean[2:4], 16)
    b = int(hex_clean[4:6], 16)
    return np.array([r, g, b], dtype=float)


def rgb_to_xyz(rgb: np.ndarray) -> np.ndarray:
    """Convert sRGB to XYZ (D65)."""
    # Normalize to 0-1
    rgb_norm = rgb / 255.0
    # Gamma correction
    mask = rgb_norm > 0.04045
    rgb_linear = np.zeros_like(rgb_norm)
    rgb_linear[mask] = ((rgb_norm[mask] + 0.055) / 1.055) ** 2.4
    rgb_linear[~mask] = rgb_norm[~mask] / 12.92
    # sRGB to XYZ matrix (D65)
    m = np.array([
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041]
    ])
    return m @ (rgb_linear * 100)


def xyz_to_lab(xyz: np.ndarray) -> np.ndarray:
    """Convert XYZ to CIELAB."""
    xyz_ratio = xyz / REF_WHITE
    # f(t) function
    mask = xyz_ratio > 0.008856
    f = np.zeros_like(xyz_ratio)
    f[mask] = xyz_ratio[mask] ** (1/3)
    f[~mask] = (903.3 * xyz_ratio[~mask] + 16) / 116
    L = 116 * f[1] - 16
    a = 500 * (f[0] - f[1])
    b = 200 * (f[1] - f[2])
    return np.array([L, a, b])


def hex_to_lab(hex_color: str) -> np.ndarray:
    """Convert hex color directly to CIELAB."""
    rgb = hex_to_rgb(hex_color)
    xyz = rgb_to_xyz(rgb)
    return xyz_to_lab(xyz)


def delta_e(lab1: np.ndarray, lab2: np.ndarray) -> float:
    """
    CIE76 Delta E (simple Euclidean distance in Lab space).
    For better perceptual accuracy, CIEDE2000 could be used but CIE76 is sufficient for catalog matching.
    """
    return float(np.linalg.norm(lab1 - lab2))


def compute_palette_match_score(item_lab: np.ndarray, season_palette: List[Dict], avoid_colors: List[Tuple]) -> float:
    """
    Compute how well an item matches a season's palette.
    Returns score 0-100 (higher = better match).
    """
    # Find minimum distance to any palette color
    min_dist = float("inf")
    for color in season_palette:
        palette_lab = hex_to_lab(color["hex"])
        dist = delta_e(item_lab, palette_lab)
        min_dist = min(min_dist, dist)
    
    # Convert distance to score (closer = higher score)
    # Delta E < 2 is imperceptible, < 10 is close match, > 20 is different
    if min_dist <= 2:
        score = 100
    elif min_dist <= 5:
        score = 90 - (min_dist - 2) * 10
    elif min_dist <= 10:
        score = 60 - (min_dist - 5) * 6
    elif min_dist <= 20:
        score = 30 - (min_dist - 10) * 2
    else:
        score = max(0, 10 - (min_dist - 20) * 0.5)
    
    # Penalty for avoid colors
    for avoid_name, avoid_hex in avoid_colors:
        avoid_lab = hex_to_lab(avoid_hex)
        avoid_dist = delta_e(item_lab, avoid_lab)
        if avoid_dist < 8:
            score *= 0.5  # Heavy penalty for avoid colors
        elif avoid_dist < 15:
            score *= 0.8  # Moderate penalty
    
    return max(0, min(100, score))


# ============================================================
# Catalog Filtering & Matching
# ============================================================

def get_season_palette(season: str, gender: str) -> Tuple[List[Dict], List[Tuple]]:
    """Get palette and avoid colors for a season/gender."""
    data = SEASON_DATA.get(season, {})
    if not data:
        return [], []
    palette = data.get("palette", [])
    avoid = data.get("avoid_colors", [])
    return palette, avoid


def filter_catalog_by_season(
    season: str,
    gender: str,
    category: str,
    garment_role: Optional[str] = None,
    min_score: float = 30.0
) -> List[Dict[str, Any]]:
    """
    Filter catalog items matching season palette, excluding avoid colors.
    Returns items with added match_score.
    """
    catalog = load_catalog()
    palette, avoid = get_season_palette(season, gender)
    
    if not palette:
        return []
    
    results = []
    for item in catalog:
        # Filter by gender
        if item["gender"] != gender:
            continue
        # Filter by category
        if item["category"] != category:
            continue
        # Filter by garment role if specified
        if garment_role and item["garment_role"] != garment_role:
            continue
        
        # Compute color match score
        item_lab = hex_to_lab(item["primary_hex"])
        score = compute_palette_match_score(item_lab, palette, avoid)
        
        if score >= min_score:
            item_copy = item.copy()
            item_copy["match_score"] = round(score, 1)
            results.append(item_copy)
    
    # Sort by match score descending
    results.sort(key=lambda x: x["match_score"], reverse=True)
    return results


def build_catalog_combinations(
    season: str,
    category: str,
    gender: str,
    max_combinations: int = 6
) -> List[Dict[str, Any]]:
    """
    Build shoppable combinations from catalog.
    Male: top + bottom
    Female saree: top (blouse) + drape (saree)
    Female other: top + bottom
    """
    data = SEASON_DATA.get(season, {})
    if not data:
        return []
    
    # Determine pairing strategy based on gender and category
    is_female_saree = (gender == "female" and category == "saree")
    
    # Get filtered items by role
    tops = filter_catalog_by_season(season, gender, category, "top", min_score=25.0)
    
    if is_female_saree:
        # Female saree: pair top (blouse) with drape (saree)
        bottoms = []  # Not used for saree
        drapes = filter_catalog_by_season(season, gender, category, "drape", min_score=25.0)
        second_items = drapes
        second_role = "drape"
    else:
        # Male or female non-saree: top + bottom
        bottoms = filter_catalog_by_season(season, gender, category, "bottom", min_score=25.0)
        drapes = filter_catalog_by_season(season, gender, category, "drape", min_score=25.0) if gender == "female" else []
        second_items = bottoms
        second_role = "bottom"
    
    # Get season's curated combinations for reference
    curated = data.get("curated_combinations", [])
    curated_pairs = set()
    for combo in curated:
        if len(combo) == 2 and isinstance(combo[1], str):
            color_names = combo[0]
        else:
            color_names = combo[0]
        if len(color_names) >= 2:
            curated_pairs.add((color_names[0], color_names[1]))
    
    combinations = []
    used_top_ids = set()
    used_second_ids = set()
    
    # Try to match curated color pairs first
    color_by_name = {c["name"]: c for c in data.get("palette", [])}
    for first_name, second_name in curated_pairs:
        first_color = color_by_name.get(first_name)
        second_color = color_by_name.get(second_name)
        if not first_color or not second_color:
            continue
        
        # Find catalog items close to these colors
        first_items = [t for t in tops if delta_e(hex_to_lab(t["primary_hex"]), hex_to_lab(first_color["hex"])) < 15]
        second_items_filtered = [b for b in second_items if delta_e(hex_to_lab(b["primary_hex"]), hex_to_lab(second_color["hex"])) < 15]
        
        for first in first_items:
            if first["id"] in used_top_ids:
                continue
            for second in second_items_filtered:
                if second["id"] in used_second_ids:
                    continue
                if colors_clash(first, second):
                    continue
                
                combo = _build_combination_object(season, category, gender, first, second, None, curated=True)
                if combo:
                    combinations.append(combo)
                    used_top_ids.add(first["id"])
                    used_second_ids.add(second["id"])
                    break
            if len(combinations) >= max_combinations:
                return combinations
    
    # Fallback: algorithmic pairing by match score
    for first in tops:
        if first["id"] in used_top_ids:
            continue
        if len(combinations) >= max_combinations:
            break
        
        for second in second_items:
            if second["id"] in used_second_ids:
                continue
            if colors_clash(first, second):
                continue
            
            # Check role constraints
            if "top" not in _get_allowed_roles(first) or second_role not in _get_allowed_roles(second):
                continue
            
            combo = _build_combination_object(season, category, gender, first, second, None, curated=False)
            if combo:
                combinations.append(combo)
                used_top_ids.add(first["id"])
                used_second_ids.add(second["id"])
                break
    
    # For female saree: no additional drape needed (saree IS the drape)
    # For other female categories: add drape if available
    if gender == "female" and not is_female_saree and drapes:
        for i, combo in enumerate(combinations):
            if i < len(drapes):
                drape = drapes[i]
                if not colors_clash(combo["top_item"], drape) and not colors_clash(combo["bottom_item"], drape):
                    combo["drape_item"] = drape
                    combo["total_price_inr"] += drape["price_inr"]
    
    return combinations[:max_combinations]


def _build_combination_object(
    season: str,
    category: str,
    gender: str,
    top: Dict,
    bottom: Dict,
    drape: Optional[Dict],
    curated: bool
) -> Optional[Dict]:
    """Build a structured combination object with harmony scoring."""
    
    # Compute harmony score based on color distance
    top_lab = hex_to_lab(top["primary_hex"])
    bottom_lab = hex_to_lab(bottom["primary_hex"])
    color_distance = delta_e(top_lab, bottom_lab)
    
    # Harmony: complementary colors (distance 30-60) score higher than monochromatic (<15) or clashing (>80)
    if color_distance < 10:
        harmony_base = 70  # Tonal
    elif color_distance < 30:
        harmony_base = 90  # Harmonious contrast
    elif color_distance < 60:
        harmony_base = 85  # Complementary
    else:
        harmony_base = 50  # High contrast / potential clash
    
    # Average match scores
    avg_match = (top.get("match_score", 50) + bottom.get("match_score", 50)) / 2
    
    # Final harmony score
    harmony_score = round((harmony_base * 0.6 + avg_match * 0.4), 1)
    
    # Generate harmony note
    if curated:
        harmony_note = f"Curated seasonal harmony: {top['color_name']} + {bottom['color_name']}"
    elif color_distance < 15:
        harmony_note = f"Tonal pairing: {top['color_name']} and {bottom['color_name']} share undertones"
    elif color_distance < 40:
        harmony_note = f"Balanced contrast: {top['color_name']} complements {bottom['color_name']}"
    else:
        harmony_note = f"Bold contrast: {top['color_name']} pops against {bottom['color_name']}"
    
    combo_id = f"{top['id']}-{bottom['id']}"
    if drape:
        combo_id += f"-{drape['id']}"
    
    total_price = top["price_inr"] + bottom["price_inr"]
    if drape:
        total_price += drape["price_inr"]
    
    return {
        "combo_id": combo_id,
        "top_item": top,
        "bottom_item": bottom,
        "drape_item": drape,
        "harmony_score": harmony_score,
        "harmony_note": harmony_note,
        "total_price_inr": total_price,
        "curated": curated,
        "season": season,
        "category": category,
        "gender": gender
    }


def get_all_catalog_combinations(season: str, category: str, gender: str) -> List[Dict]:
    """Get combinations for API response."""
    return build_catalog_combinations(season, category, gender, max_combinations=6)


if __name__ == "__main__":
    # Quick test
    catalog = load_catalog()
    print(f"Loaded {len(catalog)} catalog items")
    
    # Test for Deep Autumn male formal
    combos = build_catalog_combinations("Deep Autumn", "formal", "male", max_combinations=3)
    print(f"\nDeep Autumn Formal Male combinations: {len(combos)}")
    for c in combos:
        print(f"  {c['combo_id']}: {c['top_item']['color_name']} + {c['bottom_item']['color_name']} = {c['harmony_score']} ({c['harmony_note']})")
    
    # Test for True Winter female saree
    combos = build_catalog_combinations("True Winter", "saree", "female", max_combinations=3)
    print(f"\nTrue Winter Saree Female combinations: {len(combos)}")
    for c in combos:
        drape_info = f" + {c['drape_item']['color_name']}" if c.get('drape_item') else ""
        print(f"  {c['combo_id']}: {c['top_item']['color_name']} + {c['bottom_item']['color_name']}{drape_info} = {c['harmony_score']}")