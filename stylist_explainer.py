"""
stylist_explainer.py
Optional pluggable LLM stylist hook for generating personalized outfit explanations.

Controlled by environment variables:
- ENABLE_LLM_STYLIST: "true" or "false" (default: "false")
- OLLAMA_HOST: Ollama server URL (default: "http://localhost:11434")
- OLLAMA_MODEL: Model name (default: "llama3.2:3b")
- LLM_TIMEOUT: Request timeout in seconds (default: 5)
"""

import os
import json
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError


# Configuration from environment
ENABLE_LLM_STYLIST = os.getenv("ENABLE_LLM_STYLIST", "false").lower() == "true"
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
LLM_TIMEOUT = int(os.getenv("LLM_TIMEOUT", "5"))


# Deterministic fallback explanations (no LLM needed)
FALLBACK_TEMPLATES = {
    "formal": {
        "warm": "{shirt} in {shirt_hex} paired with {pant} in {pant_hex} creates a polished, authoritative look. The warm undertones harmonize with your season's palette, while the structured fit ensures professional presence.",
        "cool": "{shirt} in {shirt_hex} with {pant} in {pant_hex} delivers crisp, clean contrast — the hallmark of cool-season formal wear. Silver accessories complete the sharp aesthetic.",
        "neutral": "{shirt} in {shirt_hex} over {pant} in {pant_hex} balances warmth and coolness for versatile formalwear. The tonal harmony works across lighting conditions."
    },
    "casual": {
        "warm": "{shirt} in {shirt_hex} and {pant} in {pant_hex} is your go-to relaxed combination. Earthy, approachable, and effortlessly you — perfect for weekends and casual Fridays.",
        "cool": "{shirt} in {shirt_hex} with {pant} in {pant_hex} keeps it cool and collected. Muted tones, clean lines, zero fuss.",
        "neutral": "{shirt} in {shirt_hex} paired with {pant} in {pant_hex} bridges warm and cool for maximum wardrobe flexibility. Dress up or down with accessories."
    },
    "semi_formal": {
        "warm": "{shirt} in {shirt_hex} with {pant} in {pant_hex} strikes the smart-casual balance. Rich enough for evening, relaxed enough for day.",
        "cool": "{shirt} in {shirt_hex} over {pant} in {pant_hex} — polished without stiffness. The cool palette keeps it modern.",
        "neutral": "{shirt} in {shirt_hex} and {pant} in {pant_hex} adapts to any semi-formal occasion. Versatile by design."
    },
    "streetwear": {
        "warm": "{shirt} in {shirt_hex} + {pant} in {pant_hex} brings street energy with your seasonal colors. Oversized fits, bold presence.",
        "cool": "{shirt} in {shirt_hex} with {pant} in {pant_hex} — monochrome cool, high contrast, unmistakably you.",
        "neutral": "{shirt} in {shirt_hex} over {pant} in {pant_hex} works the neutral streetwear angle. Layer freely."
    },
    "saree": {
        "warm": "{top} in {top_hex} with {bottom} in {bottom_hex} drapes beautifully in your warm palette. Gold accents honor tradition while flattering your season.",
        "cool": "{top} in {top_hex} paired with {bottom} in {bottom_hex} brings cool elegance to the drape. Silver details complete the look.",
        "neutral": "{top} in {top_hex} and {bottom} in {bottom_hex} — a versatile saree combination that works across occasions."
    },
    "churidar": {
        "warm": "{top} in {top_hex} over {bottom} in {bottom_hex} with {dupatta} creates a cohesive warm-toned ensemble. Traditional silhouette, seasonal colors.",
        "cool": "{top} in {top_hex} with {bottom} in {bottom_hex} and {dupatta} — cool, composed, and classically tailored.",
        "neutral": "{top} in {top_hex} over {bottom} in {bottom_hex} with {dupatta} balances warm and cool for everyday elegance."
    },
    "western_casual": {
        "warm": "{top} in {top_hex} and {bottom} in {bottom_hex} — your warm-season casual uniform. Effortless, grounded, wearable.",
        "cool": "{top} in {top_hex} with {bottom} in {bottom_hex} keeps it light, cool, and contemporary.",
        "neutral": "{top} in {top_hex} paired with {bottom} in {bottom_hex} — maximum mix-and-match potential."
    },
    "indo_western": {
        "warm": "{top} in {top_hex} over {bottom} in {bottom_hex} fuses tradition with modernity in your warm palette. Statement piece, seasonal soul.",
        "cool": "{top} in {top_hex} with {bottom} in {bottom_hex} — cool fusion at its finest. Clean lines, cultural roots.",
        "neutral": "{top} in {top_hex} and {bottom} in {bottom_hex} bridges worlds in neutral harmony. Versatile fusion."
    }
}


def _get_fallback_explanation(category, temp, outfit):
    """Generate deterministic fallback explanation."""
    templates = FALLBACK_TEMPLATES.get(category, FALLBACK_TEMPLATES["casual"])
    template = templates.get(temp, templates["neutral"])

    # Build format dict from outfit
    fmt = {
        "shirt": outfit.get("shirt", outfit.get("top", "Top")),
        "shirt_hex": outfit.get("shirt_hex", outfit.get("top_hex", "#000000")),
        "pant": outfit.get("pant", outfit.get("bottom", "Bottom")),
        "pant_hex": outfit.get("pant_hex", outfit.get("bottom_hex", "#000000")),
        "top": outfit.get("top", outfit.get("shirt", "Top")),
        "top_hex": outfit.get("top_hex", outfit.get("shirt_hex", "#000000")),
        "bottom": outfit.get("bottom", outfit.get("pant", "Bottom")),
        "bottom_hex": outfit.get("bottom_hex", outfit.get("pant_hex", "#000000")),
        "dupatta": outfit.get("dupatta", "dupatta"),
    }
    return template.format(**fmt)


def _call_ollama(prompt):
    """Call Ollama via CLI (more reliable than HTTP on some setups)."""
    try:
        result = subprocess.run(
            ["ollama", "run", OLLAMA_MODEL, prompt],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=LLM_TIMEOUT
        )
        return result.stdout.strip()
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return None


def _generate_llm_prompt(season, category, gender, outfit):
    """Build the LLM prompt for outfit explanation."""
    gender_ctx = "women's" if gender == "female" else "men's"
    category_label = category.replace("_", " ")

    if gender == "female":
        top = outfit.get("top", outfit.get("shirt", "top"))
        top_hex = outfit.get("top_hex", outfit.get("shirt_hex", ""))
        bottom = outfit.get("bottom", outfit.get("pant", "bottom"))
        bottom_hex = outfit.get("bottom_hex", outfit.get("pant_hex", ""))
        dupatta = outfit.get("dupatta", "")
        fabric = outfit.get("fabric", "")
        pattern = outfit.get("pattern", "")
        item_desc = f"{top} ({top_hex}) with {bottom} ({bottom_hex})"
        if dupatta:
            item_desc += f", dupatta: {dupatta}"
    else:
        shirt = outfit.get("shirt", "shirt")
        shirt_hex = outfit.get("shirt_hex", "")
        pant = outfit.get("pant", "pant")
        pant_hex = outfit.get("pant_hex", "")
        fabric = outfit.get("fabric", "")
        stitch = outfit.get("stitch", "")
        item_desc = f"{shirt} ({shirt_hex}) with {pant} ({pant_hex})"

    prompt = f"""You are a Korean Color Analysis stylist. Write ONE concise sentence (max 30 words) explaining why this {category_label} outfit works for a {season} {gender_ctx} client.

Outfit: {item_desc}
Fabric: {fabric}
Season: {season}
Category: {category_label}

Rules:
- Reference the season's color theory (warm/cool, depth, clarity)
- Mention how the combination flatters the skin tone
- No fluff, no markdown, just the explanation sentence."""

    return prompt


def explain_outfit(season, category, gender, outfit):
    """
    Generate a personalized styling explanation for an outfit.

    Args:
        season: Season name (e.g., "Deep Autumn")
        category: Category (e.g., "formal", "saree", "casual")
        gender: "male" or "female"
        outfit: Outfit dict with shirt/top, pant/bottom, hex codes, fabric, etc.

    Returns:
        String explanation (never raises, never blocks > LLM_TIMEOUT)
    """
    # Determine temperature from outfit for fallback
    temp = "neutral"
    if "shirt" in outfit:
        # Find the color in palette to get temp
        pass  # We'll infer from season
    elif "top" in outfit:
        pass

    # Infer temp from season name
    warm_seasons = {"Deep Autumn", "True Autumn", "Soft Autumn", "Dark Autumn", "True Spring", "Light Spring"}
    cool_seasons = {"Deep Winter", "True Winter", "True Summer", "Light Summer", "Soft Summer"}
    if season in warm_seasons:
        temp = "warm"
    elif season in cool_seasons:
        temp = "cool"
    else:
        temp = "neutral"

    # If LLM disabled, return fallback immediately
    if not ENABLE_LLM_STYLIST:
        return _get_fallback_explanation(category, temp, outfit)

    # Try LLM with timeout
    prompt = _generate_llm_prompt(season, category, gender, outfit)

    # Use ThreadPoolExecutor for timeout control
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(_call_ollama, prompt)
        try:
            response = future.result(timeout=LLM_TIMEOUT)
            if response and len(response) > 10:
                return response.strip()
        except FuturesTimeoutError:
            pass
        except Exception:
            pass

    # Fallback on any failure
    return _get_fallback_explanation(category, temp, outfit)


# Allow direct testing
if __name__ == "__main__":
    # Test fallback
    test_outfit = {
        "shirt": "Burgundy",
        "shirt_hex": "#722F37",
        "pant": "Chocolate Brown",
        "pant_hex": "#3C1A0E",
        "fabric": "Wool or cotton twill",
        "stitch": "Slim fit, structured shoulder"
    }
    print("Fallback (warm):", explain_outfit("Deep Autumn", "formal", "male", test_outfit))

    test_outfit2 = {
        "top": "Icy Pink Blouse",
        "top_hex": "#E8B4B8",
        "bottom": "Royal Navy Saree",
        "bottom_hex": "#002366",
        "fabric": "Georgette or chiffon",
        "pattern": "Silver or pearl embroidery border"
    }
    print("Fallback (cool):", explain_outfit("True Winter", "saree", "female", test_outfit2))