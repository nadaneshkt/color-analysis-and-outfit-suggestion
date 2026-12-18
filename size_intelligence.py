"""
size_intelligence.py
Cross-brand size estimation, fit evaluation, and 2.5D morph generation.
"""

import json
import os
import math
from typing import Dict, List, Any, Optional, Tuple

SIZE_CHARTS_PATH = os.path.join(os.path.dirname(__file__), "brand_size_charts.json")


def load_size_charts() -> Dict[str, Any]:
    """Load brand size charts from JSON file."""
    with open(SIZE_CHARTS_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("size_charts", {})


# ============================================================
# Body Measurement Estimation
# ============================================================

BODY_SHAPE_FACTORS = {
    "male": {
        "rectangle":     {"chest_mult": 1.00, "waist_mult": 1.00, "hip_mult": 1.00, "shoulder_mult": 1.00},
        "inverted_triangle": {"chest_mult": 1.08, "waist_mult": 0.92, "hip_mult": 0.95, "shoulder_mult": 1.10},
        "trapezoid":     {"chest_mult": 1.04, "waist_mult": 0.96, "hip_mult": 1.00, "shoulder_mult": 1.05},
        "oval":          {"chest_mult": 1.00, "waist_mult": 1.12, "hip_mult": 1.00, "shoulder_mult": 1.00},
    },
    "female": {
        "rectangle":     {"bust_mult": 1.00, "waist_mult": 1.00, "hip_mult": 1.00, "shoulder_mult": 1.00},
        "pear":          {"bust_mult": 0.94, "waist_mult": 0.96, "hip_mult": 1.10, "shoulder_mult": 0.98},
        "hourglass":     {"bust_mult": 1.06, "waist_mult": 0.88, "hip_mult": 1.06, "shoulder_mult": 1.02},
        "apple":         {"bust_mult": 1.08, "waist_mult": 1.10, "hip_mult": 0.98, "shoulder_mult": 1.04},
        "inverted_triangle": {"bust_mult": 1.08, "waist_mult": 0.96, "hip_mult": 0.94, "shoulder_mult": 1.08},
    }
}


def estimate_measurements(
    height_cm: float,
    weight_kg: float,
    gender: str,
    body_shape: str = "rectangle",
    custom_measurements: Optional[Dict[str, float]] = None
) -> Dict[str, float]:
    """
    Estimate body measurements from height, weight, gender, and body shape.
    Returns dict with chest/bust, waist, hip, shoulder, etc. in cm.
    """
    # BMI-based base sizing
    bmi = weight_kg / ((height_cm / 100) ** 2)
    
    # Base measurements from anthropometric data
    if gender == "male":
        # Male base formulas (simplified from anthropometric tables)
        base_chest = 84 + (bmi - 22) * 2.5
        base_waist = 76 + (bmi - 22) * 3.0
        base_hip = 90 + (bmi - 22) * 2.0
        base_shoulder = 42 + (height_cm - 175) * 0.08
        
        factors = BODY_SHAPE_FACTORS["male"].get(body_shape, BODY_SHAPE_FACTORS["male"]["rectangle"])
        
        measurements = {
            "chest": round(base_chest * factors["chest_mult"], 1),
            "waist": round(base_waist * factors["waist_mult"], 1),
            "hip": round(base_hip * factors["hip_mult"], 1),
            "shoulder": round(base_shoulder * factors["shoulder_mult"], 1),
            "height": height_cm,
            "weight": weight_kg
        }
    else:
        # Female base formulas
        base_bust = 84 + (bmi - 22) * 2.5
        base_waist = 68 + (bmi - 22) * 2.8
        base_hip = 92 + (bmi - 22) * 2.2
        base_shoulder = 36 + (height_cm - 165) * 0.06
        
        factors = BODY_SHAPE_FACTORS["female"].get(body_shape, BODY_SHAPE_FACTORS["female"]["rectangle"])
        
        measurements = {
            "bust": round(base_bust * factors["bust_mult"], 1),
            "waist": round(base_waist * factors["waist_mult"], 1),
            "hip": round(base_hip * factors["hip_mult"], 1),
            "shoulder": round(base_shoulder * factors["shoulder_mult"], 1),
            "height": height_cm,
            "weight": weight_kg
        }
    
    # Override with custom measurements if provided
    if custom_measurements:
        measurements.update(custom_measurements)
    
    return measurements


# ============================================================
# Size Chart Lookup & Fit Evaluation
# ============================================================

def get_size_chart(size_chart_key: str) -> Optional[Dict]:
    """Get size chart by key."""
    charts = load_size_charts()
    return charts.get(size_chart_key)


def find_best_size(
    measurements: Dict[str, float],
    size_chart_key: str,
    garment_role: str,
    ease_preference: str = "regular"  # "slim", "regular", "relaxed"
) -> Tuple[str, Dict[str, float], Dict[str, float]]:
    """
    Find best size from chart for given measurements.
    Returns (size, garment_measurements, ease_values).
    """
    chart = get_size_chart(size_chart_key)
    if not chart:
        return "M", {}, {}
    
    size_measurements = chart.get("measurements_cm", {})
    if not size_measurements:
        return "M", {}, {}
    
    # Target ease by preference and role
    ease_targets = {
        "slim": {"top": {"chest": 4, "waist": 2}, "bottom": {"waist": 2, "hip": 3}},
        "regular": {"top": {"chest": 8, "waist": 6}, "bottom": {"waist": 4, "hip": 5}},
        "relaxed": {"top": {"chest": 12, "waist": 10}, "bottom": {"waist": 6, "hip": 8}}
    }
    
    target = ease_targets.get(ease_preference, ease_targets["regular"])
    role_target = target.get(garment_role, target["top"])
    
    best_size = "M"
    best_score = float("inf")
    best_ease = {}
    best_garment = {}
    
    for size, garment in size_measurements.items():
        ease = {}
        score = 0
        
        if gender_is_female(chart.get("gender", "male")):
            # Female: bust, waist, hip
            for key in ["bust", "waist", "hip"]:
                body_val = measurements.get(key, 0)
                garment_val = garment.get(key, 0)
                if body_val and garment_val:
                    e = garment_val - body_val
                    ease[key] = round(e, 1)
                    target_ease = role_target.get(key, 6)
                    score += abs(e - target_ease)
        else:
            # Male: chest, waist, hip
            for key in ["chest", "waist", "hip"]:
                body_val = measurements.get(key, 0)
                garment_val = garment.get(key, 0)
                if body_val and garment_val:
                    e = garment_val - body_val
                    ease[key] = round(e, 1)
                    target_ease = role_target.get(key, 6)
                    score += abs(e - target_ease)
        
        if score < best_score:
            best_score = score
            best_size = size
            best_ease = ease
            best_garment = garment
    
    return best_size, best_garment, best_ease


def gender_is_female(gender: str) -> bool:
    return gender.lower() == "female"


def classify_fit(ease: Dict[str, float], garment_role: str) -> Dict[str, Any]:
    """
    Classify fit based on ease values.
    Returns dict with status, description, and tension lines info.
    """
    if not ease:
        return {"status": "Unknown", "description": "No ease data", "tension_lines": []}
    
    # Determine overall fit from primary measurement
    primary_key = "chest" if "chest" in ease else "bust"
    primary_ease = ease.get(primary_key, 0)
    
    if primary_ease < 0:
        status = "Too Tight"
        description = "Garment is smaller than body — will restrict movement"
        tension = ["chest/bust", "armhole", "shoulder"]
    elif primary_ease <= 3:
        status = "Tailored / Slim"
        description = "Close fit, minimal ease — sharp silhouette"
        tension = ["chest/bust (slight)"] if primary_ease < 2 else []
    elif primary_ease <= 8:
        status = "Ideal / Regular"
        description = "Comfortable ease, clean drape"
        tension = []
    elif primary_ease <= 12:
        status = "Relaxed"
        description = "Generous ease, casual drape"
        tension = []
    else:
        status = "Oversized"
        description = "Significant ease, dropped shoulders, longer hem"
        tension = ["shoulder_drop", "hem_drop"]
    
    # Check secondary measurements
    secondary_issues = []
    for key, val in ease.items():
        if key == primary_key:
            continue
        if val < 0:
            secondary_issues.append(f"{key} tight")
        elif val > 15:
            secondary_issues.append(f"{key} very loose")
    
    if secondary_issues:
        description += "; " + ", ".join(secondary_issues)
    
    return {
        "status": status,
        "description": description,
        "ease_values": ease,
        "tension_lines": tension,
        "show_tension_lines": len(tension) > 0
    }


def evaluate_combination_fit(
    measurements: Dict[str, float],
    top_item: Dict,
    bottom_item: Dict,
    top_size: str,
    bottom_size: str,
    ease_preference: str = "regular"
) -> Dict[str, Any]:
    """
    Evaluate fit for a top+bottom combination.
    Returns fit diagnostics for both items plus cross-brand size table.
    """
    top_chart_key = top_item.get("size_chart_key")
    bottom_chart_key = bottom_item.get("size_chart_key")
    
    if not top_chart_key or not bottom_chart_key:
        return {"error": "Missing size chart keys"}
    
    gender = top_item.get("gender", "male")
    
    # Evaluate top
    top_garment_measurements = get_size_chart(top_chart_key).get("measurements_cm", {}).get(top_size, {})
    top_ease = {}
    if top_garment_measurements:
        if gender_is_female(gender):
            for key in ["bust", "waist", "hip", "shoulder"]:
                body_val = measurements.get(key, 0)
                garment_val = top_garment_measurements.get(key, 0)
                if body_val and garment_val:
                    top_ease[key] = round(garment_val - body_val, 1)
        else:
            for key in ["chest", "waist", "hip", "shoulder"]:
                body_val = measurements.get(key, 0)
                garment_val = top_garment_measurements.get(key, 0)
                if body_val and garment_val:
                    top_ease[key] = round(garment_val - body_val, 1)
    
    top_fit = classify_fit(top_ease, "top")
    top_fit["size"] = top_size
    top_fit["garment_measurements"] = top_garment_measurements
    
    # Evaluate bottom
    bottom_garment_measurements = get_size_chart(bottom_chart_key).get("measurements_cm", {}).get(bottom_size, {})
    bottom_ease = {}
    if bottom_garment_measurements:
        if gender_is_female(gender):
            for key in ["waist", "hip", "inseam", "rise", "thigh"]:
                body_val = measurements.get(key, 0)
                garment_val = bottom_garment_measurements.get(key, 0)
                if body_val and garment_val:
                    bottom_ease[key] = round(garment_val - body_val, 1)
        else:
            for key in ["waist", "hip", "inseam", "rise", "thigh"]:
                body_val = measurements.get(key, 0)
                garment_val = bottom_garment_measurements.get(key, 0)
                if body_val and garment_val:
                    bottom_ease[key] = round(garment_val - body_val, 1)
    
    bottom_fit = classify_fit(bottom_ease, "bottom")
    bottom_fit["size"] = bottom_size
    bottom_fit["garment_measurements"] = bottom_garment_measurements
    
    # Cross-brand size equivalents
    cross_brand = get_cross_brand_equivalents(
        measurements, top_item, bottom_item, gender
    )
    
    return {
        "top_fit": top_fit,
        "bottom_fit": bottom_fit,
        "cross_brand_sizes": cross_brand,
        "overall_status": "Good" if top_fit["status"] in ["Ideal / Regular", "Relaxed"] and bottom_fit["status"] in ["Ideal / Regular", "Relaxed"] else "Check Fit"
    }


def get_cross_brand_equivalents(
    measurements: Dict[str, float],
    top_item: Dict,
    bottom_item: Dict,
    gender: str
) -> Dict[str, Dict[str, str]]:
    """
    Get equivalent sizes across all brands for the given items.
    """
    charts = load_size_charts()
    
    # Determine which charts are relevant (same gender, same garment role)
    top_role = top_item.get("garment_role", "top")
    bottom_role = bottom_item.get("garment_role", "bottom")
    
    relevant_charts = {}
    for key, chart in charts.items():
        if chart.get("gender") != gender:
            continue
        if top_role in key.lower() or bottom_role in key.lower():
            relevant_charts[key] = chart
    
    # Also include brand-specific charts
    top_brand = top_item.get("brand")
    bottom_brand = bottom_item.get("brand")
    
    # Build cross-brand table
    cross_brand = {}
    for chart_key, chart in relevant_charts.items():
        brand = chart.get("brand", chart_key)
        garment_type = chart.get("garment_type", "")
        
        # Determine which item this chart matches
        if top_role in chart_key.lower() or (top_brand and top_brand.lower() in chart_key.lower()):
            # This is a top chart
            best_size, _, _ = find_best_size(measurements, chart_key, "top")
            cross_brand.setdefault("top", {})[brand] = best_size
        if bottom_role in chart_key.lower() or (bottom_brand and bottom_brand.lower() in chart_key.lower()):
            best_size, _, _ = find_best_size(measurements, chart_key, "bottom")
            cross_brand.setdefault("bottom", {})[brand] = best_size
    
    return cross_brand


# ============================================================
# 2.5D SVG Morph Parameters
# ============================================================

def generate_morph_params(
    measurements: Dict[str, float],
    top_fit: Dict,
    bottom_fit: Dict,
    gender: str,
    skin_hex: str = "#D4A574"
) -> Dict[str, Any]:
    """
    Generate normalized 2.5D SVG morph parameters for the visualizer.
    """
    # Base mannequin proportions (normalized 0-1 scale)
    if gender_is_female(gender):
        base = {
            "shoulder_width": 0.38,
            "bust_width": 0.35,
            "waist_width": 0.28,
            "hip_width": 0.36,
            "torso_length": 0.55,
            "leg_length": 0.65,
            "arm_length": 0.45,
            "neck_width": 0.12,
            "head_size": 0.15
        }
    else:
        base = {
            "shoulder_width": 0.42,
            "chest_width": 0.38,
            "waist_width": 0.32,
            "hip_width": 0.35,
            "torso_length": 0.58,
            "leg_length": 0.68,
            "arm_length": 0.48,
            "neck_width": 0.14,
            "head_size": 0.14
        }
    
    # Apply fit modifications
    top_ease = top_fit.get("ease_values", {})
    bottom_ease = bottom_fit.get("ease_values", {})
    
    # Shoulder scale from top fit
    shoulder_ease = top_ease.get("shoulder", top_ease.get("chest", top_ease.get("bust", 0)))
    shoulder_scale = 1.0 + (shoulder_ease / 100.0)  # Normalize
    
    # Torso ease (chest/bust area)
    torso_ease = top_ease.get("chest", top_ease.get("bust", 0))
    torso_ease_px = max(-20, min(40, torso_ease * 2))  # Scale to pixels
    
    # Bottom ease (waist/hip)
    waist_ease = bottom_ease.get("waist", 0)
    hip_ease = bottom_ease.get("hip", 0)
    bottom_ease_px = max(-15, min(30, (waist_ease + hip_ease) / 2 * 1.5))
    
    # Hem drop for oversized
    hem_drop_px = 0
    if bottom_fit.get("status") == "Oversized":
        hem_drop_px = 15 + min(25, abs(hip_ease) / 2)
    elif bottom_fit.get("status") == "Relaxed":
        hem_drop_px = 5
    
    # Tension lines - derive from fit status if not explicitly provided
    def _get_tension(fit):
        if fit.get("show_tension_lines") is not None:
            return fit.get("show_tension_lines", False), fit.get("tension_lines", [])
        # Derive from status
        status = fit.get("status", "")
        if status in ("Too Tight", "Oversized"):
            return True, fit.get("tension_lines", ["chest/bust"] if "Tight" in status else ["shoulder_drop", "hem_drop"])
        elif status == "Tailored / Slim":
            return True, fit.get("tension_lines", ["chest/bust (slight)"])
        return False, []
    
    top_tension, top_areas = _get_tension(top_fit)
    bottom_tension, bottom_areas = _get_tension(bottom_fit)
    show_tension = top_tension or bottom_tension
    tension_areas = top_areas + bottom_areas
    
    return {
        "skin_hex": skin_hex,
        "base_proportions": base,
        "modifiers": {
            "shoulder_scale": round(shoulder_scale, 3),
            "torso_ease_px": round(torso_ease_px, 1),
            "bottom_ease_px": round(bottom_ease_px, 1),
            "hem_drop_px": round(hem_drop_px, 1),
            "show_tension_lines": show_tension,
            "tension_areas": tension_areas
        },
        "fit_summary": {
            "top": top_fit.get("status", "Unknown"),
            "bottom": bottom_fit.get("status", "Unknown"),
            "top_ease": top_ease,
            "bottom_ease": bottom_ease
        }
    }


if __name__ == "__main__":
    # Quick test
    measurements = estimate_measurements(175, 70, "male", "rectangle")
    print("Male measurements:", measurements)
    
    measurements_f = estimate_measurements(165, 58, "female", "hourglass")
    print("Female measurements:", measurements_f)
    
    # Test size finding
    size, garment, ease = find_best_size(measurements, "ALLENSOLLY_MEN_TOP", "top", "regular")
    print(f"\nBest size: {size}")
    print(f"Garment: {garment}")
    print(f"Ease: {ease}")
    
    # Test fit classification
    fit = classify_fit(ease, "top")
    print(f"Fit: {fit}")
    
    # Test cross-brand
    cross = get_cross_brand_equivalents(
        measurements,
        {"brand": "Allen Solly", "garment_role": "top", "size_chart_key": "ALLENSOLLY_MEN_TOP", "gender": "male"},
        {"brand": "Allen Solly", "garment_role": "bottom", "size_chart_key": "ALLENSOLLY_MEN_BOTTOM", "gender": "male"},
        "male"
    )
    print(f"\nCross-brand: {cross}")