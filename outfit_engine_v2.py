# outfit_engine_v2.py
#
# Data modules (kept separate):
#   male_season_data.MALE_SEASON_DATA   — palette, rules, fabrics, fits, curated_combinations
#   female_categories_data.FEMALE_CATEGORIES — saree, churidar, etc.
#
# SEASON_DATA below merges both for the engine.
import random
import copy

from male_season_data import MALE_SEASON_DATA
from female_categories_data import FEMALE_CATEGORIES

SEASON_DATA = copy.deepcopy(MALE_SEASON_DATA)

for _season, _female_cats in FEMALE_CATEGORIES.items():
    if _season in SEASON_DATA:
        SEASON_DATA[_season]["female_categories"] = _female_cats


DEFAULT_ALLOWED_ROLES = ["top", "bottom", "accent", "outer", "drape"]


def _get_allowed_roles(color_entry):
    """Get allowed roles for a color, with safe default."""
    return color_entry.get("allowed_roles", DEFAULT_ALLOWED_ROLES)


def _filter_by_role(colors, role):
    """Filter palette colors by allowed garment role."""
    return [c for c in colors if role in _get_allowed_roles(c)]


def colors_clash(item1, item2):
    """Check if two items clash based on their color names."""
    # Get color name from either 'name' (palette) or 'color_name' (catalog)
    name1 = item1.get("name") or item1.get("color_name") or ""
    name2 = item2.get("name") or item2.get("color_name") or ""
    
    clash_groups = [
        ["Burnt Orange", "Rust", "Terracotta", "Rust Orange", "Soft Terracotta"],
        ["Mustard Gold", "Muted Gold", "Mustard", "Golden Yellow"],
        ["Camel", "Warm Camel", "Peach Beige", "Cream"],
        ["Burgundy", "Ruby Red", "Dark Red", "Crimson", "Dark Burgundy"],
        ["Navy Blue", "Cobalt", "Sapphire Blue", "Soft Navy", "Midnight Blue", "Sapphire", "Royal Blue"],
        ["Forest Green", "Dark Olive", "Dark Moss", "Olive Green", "Muted Olive", "Deep Olive"],
    ]
    for group in clash_groups:
        if name1 in group and name2 in group:
            return True
    return False


def _match_curated_combination(season_data, category, gender):
    """
    Try to match a curated combination for the season/category.
    Returns list of outfit dicts or empty list if none match.
    """
    curated = season_data.get("curated_combinations", [])
    if not curated:
        return []

    palette = season_data["palette"]
    color_by_name = {c["name"]: c for c in palette}

    outfits = []
    fabrics = season_data["fabrics"].get(category, ["Cotton"])
    fits = season_data["fits"].get(category, ["Regular fit"])

    for combo in curated:
        # combo format: ((color1, color2, ...), category) or ((color1, color2),)
        if len(combo) == 2 and isinstance(combo[1], str):
            color_names, combo_category = combo
        else:
            color_names = combo[0]
            combo_category = category

        if combo_category != category:
            continue

        # Need at least 2 colors (top, bottom)
        if len(color_names) < 2:
            continue

        # Check all colors exist in palette
        colors = []
        valid = True
        for name in color_names:
            if name in color_by_name:
                colors.append(color_by_name[name])
            else:
                valid = False
                break

        if not valid:
            continue

        # Check role constraints
        if "bottom" not in _get_allowed_roles(colors[1]):
            continue  # Second color can't be a pant
        if "top" not in _get_allowed_roles(colors[0]):
            continue  # First color can't be a shirt/top

        # Check clash
        if colors_clash(colors[0], colors[1]):
            continue

        # Build outfit
        shirt = colors[0]
        pant = colors[1]

        outfit = {
            "shirt": shirt["name"],
            "shirt_hex": shirt["hex"],
            "pant": pant["name"],
            "pant_hex": pant["hex"],
            "accessory": suggest_accessory(shirt, pant, category),
            "fabric": fabrics[len(outfits) % len(fabrics)],
            "stitch": fits[len(outfits) % len(fits)],
            "why": f"Curated harmony: {shirt['name']} + {pant['name']} is a verified {season_data.get('season_name', '')} combination for {category}."
        }

        # Add stylist note
        outfit["stylist_note"] = _get_fallback_male_explanation(
            season_data.get("season_name", ""), category, outfit
        )

        # Add accent if 3+ colors
        if len(colors) >= 3 and "accent" in _get_allowed_roles(colors[2]):
            outfit["accent"] = colors[2]["name"]
            outfit["accent_hex"] = colors[2]["hex"]

        outfits.append(outfit)

    return outfits


def generate_outfits(season, category, count=3, gender="male"):
    data = SEASON_DATA.get(season)
    if not data:
        return []

    gender = (gender or "male").strip().lower()

    # Route to correct outfit data based on gender
    if gender == "female":
        return generate_female_outfits(season, category, count)

    # Try curated combinations first
    curated_outfits = _match_curated_combination(data, category, gender)
    if curated_outfits:
        return curated_outfits[:count]

    palette = data["palette"]
    rules = data["combination_rules"].get(category, [("medium", "dark")])
    fabrics = data["fabrics"].get(category, ["Cotton"])
    fits = data["fits"].get(category, ["Regular fit"])

    outfits = []
    used_pairs = set()
    used_shirts = set()
    used_pants = set()

    for shirt_tone, pant_tone in rules:
        # Filter by tone AND role
        shirts = random.sample(
            [c for c in palette if c["tone"] == shirt_tone and "top" in _get_allowed_roles(c)],
            min(len([c for c in palette if c["tone"] == shirt_tone and "top" in _get_allowed_roles(c)]), 10)
        )
        pants = random.sample(
            [c for c in palette if c["tone"] == pant_tone and "bottom" in _get_allowed_roles(c)],
            min(len([c for c in palette if c["tone"] == pant_tone and "bottom" in _get_allowed_roles(c)]), 10)
        )

        for shirt in shirts:
            if shirt["name"] in used_shirts:
                continue
            for pant in pants:
                if pant["name"] in used_pants:
                    continue
                if shirt["name"] == pant["name"]:
                    continue
                if colors_clash(shirt, pant):
                    continue
                pair_key = f"{shirt['name']}|{pant['name']}"
                if pair_key in used_pairs:
                    continue

                used_pairs.add(pair_key)
                used_shirts.add(shirt["name"])
                used_pants.add(pant["name"])
                fabric = fabrics[len(outfits) % len(fabrics)]
                fit = fits[len(outfits) % len(fits)]

                outfit = {
                    "shirt":     shirt["name"],
                    "shirt_hex": shirt["hex"],
                    "pant":      pant["name"],
                    "pant_hex":  pant["hex"],
                    "accessory": suggest_accessory(shirt, pant, category),
                    "fabric":    fabric,
                    "stitch":    fit,
                    "why":       generate_why(shirt, pant, season, category)
                }
                # Add stylist note
                outfit["stylist_note"] = _get_fallback_male_explanation(season, category, outfit)
                outfits.append(outfit)
                break

            if len(outfits) >= count:
                return outfits

    return outfits


def generate_female_outfits(season, category, count=3):
    data = SEASON_DATA.get(season)
    if not data:
        return []

    female_data = data.get("female_categories", {})
    outfits = female_data.get(category, [])

    if not outfits:
        return [{"error": f"No female outfits for {season} — {category} yet"}]

    # Shuffle for variety
    import random
    outfits = random.sample(outfits, min(count, len(outfits)))

    # Add stylist_note to each outfit
    for outfit in outfits:
        if "error" not in outfit:
            outfit["stylist_note"] = _get_fallback_female_explanation(season, category, outfit)

    return outfits


def _get_fallback_female_explanation(season, category, outfit):
    """Deterministic fallback explanation for female outfits."""
    warm_seasons = {"Deep Autumn", "True Autumn", "Soft Autumn", "Dark Autumn", "True Spring", "Light Spring"}
    cool_seasons = {"Deep Winter", "True Winter", "True Summer", "Light Summer", "Soft Summer"}
    temp = "warm" if season in warm_seasons else ("cool" if season in cool_seasons else "neutral")

    templates = {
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

    template = templates.get(category, templates["western_casual"]).get(temp, templates["western_casual"]["neutral"])

    fmt = {
        "top": outfit.get("top", "Top"),
        "top_hex": outfit.get("top_hex", "#000000"),
        "bottom": outfit.get("bottom", "Bottom"),
        "bottom_hex": outfit.get("bottom_hex", "#000000"),
        "dupatta": outfit.get("dupatta", "dupatta"),
    }
    return template.format(**fmt)


def suggest_accessory(shirt, pant, category):
    if category == "formal":
        if shirt["temp"] == "warm":
            return "Gold or bronze accessories, tan leather shoes"
        return "Silver accessories, black leather shoes"
    elif category == "casual":
        return "White or tan canvas sneakers"
    elif category == "semi_formal":
        return "Brown oxford shoes, simple watch"
    else:
        return "Chunky sneakers, minimal accessories"


def generate_why(shirt, pant, season, category):
    contrast = "high" if shirt["tone"] != pant["tone"] else "tonal"
    if contrast == "high":
        return f"{shirt['name']} over {pant['name']} creates strong contrast — flatters {season} skin tone in {category} settings"
    else:
        return f"Tonal {shirt['temp']} pairing — {shirt['name']} and {pant['name']} stay within your natural palette"


def _get_fallback_male_explanation(season, category, outfit):
    """Deterministic fallback explanation for male outfits."""
    warm_seasons = {"Deep Autumn", "True Autumn", "Soft Autumn", "Dark Autumn", "True Spring", "Light Spring"}
    cool_seasons = {"Deep Winter", "True Winter", "True Summer", "Light Summer", "Soft Summer"}
    temp = "warm" if season in warm_seasons else ("cool" if season in cool_seasons else "neutral")

    templates = {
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
        }
    }

    template = templates.get(category, templates["casual"]).get(temp, templates["casual"]["neutral"])

    fmt = {
        "shirt": outfit.get("shirt", "Shirt"),
        "shirt_hex": outfit.get("shirt_hex", "#000000"),
        "pant": outfit.get("pant", "Pant"),
        "pant_hex": outfit.get("pant_hex", "#000000"),
    }
    return template.format(**fmt)


def get_recommendations(season, category, gender="male", count=3):
    data = SEASON_DATA.get(season)
    if not data:
        return {"error": f"Season '{season}' not in engine yet"}

    outfits = generate_outfits(season, category, count, gender)

    return {
        "season": season,
        "category": category,
        "gender": gender,
        "your_best_colors": [(c["name"], c["hex"]) for c in data["palette"]],
        "avoid_colors": data["avoid_colors"],
        "outfits": outfits
    }


if __name__ == "__main__":
    test_cases = [
        ("Deep Autumn", "casual"),
        ("True Autumn", "formal"),
        ("True Winter", "streetwear"),
        ("True Summer", "semi_formal"),
        ("True Spring", "casual"),
        ("Deep Winter", "formal"),
        ("Light Summer", "casual"),
        ("Light Spring", "semi_formal"),
        ("Soft Autumn", "formal"),
        ("Soft Summer", "casual"),
        ("Dark Autumn", "streetwear"),
    ]

    for season, category in test_cases:
        result = get_recommendations(season, category, count=3)
        if "error" in result:
            print(f"ERROR: {result['error']}")
            continue
        print(f"\n{'='*45}")
        print(f"Season: {result['season']} | Category: {result['category']}")
        for i, o in enumerate(result['outfits'], 1):
            if "error" in o:
                print(f"  Outfit {i}: {o['error']}")
            else:
                print(f"  Outfit {i}: {o['shirt']} + {o['pant']}")