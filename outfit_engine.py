# outfit_engine.py
# Korean Color Analysis - Outfit Recommendation Engine
# Based on Japanese Dictionary of Color Combinations principles

SEASON_PALETTES = {
    "Deep Autumn": {
        "your_best_colors": ["#8B4513", "#D2691E", "#B8860B", "#556B2F", "#8B0000", "#2F4F4F", "#704214", "#C49A00"],
        "avoid_colors": ["#FFB6C1", "#E0E0E0", "#ADD8E6", "#FFFACD", "#98FB98"],
        "color_names": ["Saddle Brown", "Chocolate", "Dark Goldenrod", "Dark Olive Green", "Dark Red", "Dark Slate Gray", "Sepia", "Mustard Gold"],
        "avoid_names": ["Baby Pink", "Light Gray", "Light Blue", "Lemon Chiffon", "Pale Green"],

        "formal": [
            {
                "shirt": "Deep Burgundy",
                "shirt_hex": "#722F37",
                "pant": "Charcoal Brown",
                "pant_hex": "#36251C",
                "accessory": "Gold tie or belt",
                "fabric": "Wool or cotton twill",
                "stitch": "Slim fit, structured shoulder",
                "why": "High contrast warm tones — professional and authoritative"
            },
            {
                "shirt": "Mustard Gold",
                "shirt_hex": "#C49A00",
                "pant": "Dark Olive",
                "pant_hex": "#3C3A1E",
                "accessory": "Brown leather shoes, bronze watch",
                "fabric": "Cotton poplin or linen blend",
                "stitch": "Regular fit, spread collar",
                "why": "Earth tones create cohesion, gold elevates for formal setting"
            },
            {
                "shirt": "Ivory White",
                "shirt_hex": "#FFFFF0",
                "pant": "Dark Chocolate Brown",
                "pant_hex": "#3C1A0E",
                "accessory": "Tan leather belt and shoes",
                "fabric": "Egyptian cotton shirt, wool trouser",
                "stitch": "Fitted, button-down collar",
                "why": "Classic high contrast — ivory over brown works better than white for Deep Autumn"
            }
        ],

        "casual": [
            {
                "shirt": "Burnt Orange",
                "shirt_hex": "#CC5500",
                "pant": "Dark Khaki",
                "pant_hex": "#5C4A24",
                "accessory": "Brown canvas sneakers",
                "fabric": "Jersey or flannel",
                "stitch": "Relaxed fit",
                "why": "Warm earth palette — effortless and natural on your skin tone"
            },
            {
                "shirt": "Olive Green",
                "shirt_hex": "#6B7C3A",
                "pant": "Dark Denim",
                "pant_hex": "#2B3A52",
                "accessory": "Tan boots or white canvas shoes",
                "fabric": "Chambray or cotton",
                "stitch": "Regular fit",
                "why": "Muted warm tones — grounded and stylish without trying too hard"
            },
            {
                "shirt": "Rust Brown",
                "shirt_hex": "#8B3103",
                "pant": "Cream Chinos",
                "pant_hex": "#D4C5A0",
                "accessory": "Dark brown loafers",
                "fabric": "Linen or cotton blend",
                "stitch": "Slim straight",
                "why": "Warm contrast — rust grounds the outfit, cream lightens without washing out"
            }
        ],

        "streetwear": [
            {
                "shirt": "Dark Olive Hoodie",
                "shirt_hex": "#4A5240",
                "pant": "Black Cargo",
                "pant_hex": "#1C1C1C",
                "accessory": "Tan or brown chunky sneakers",
                "fabric": "French terry or fleece",
                "stitch": "Oversized fit",
                "why": "Deep neutrals with warm base — streetwear needs contrast, black anchors the look"
            },
            {
                "shirt": "Camel Oversized Tee",
                "shirt_hex": "#C19A6B",
                "pant": "Dark Brown Joggers",
                "pant_hex": "#3E2723",
                "accessory": "White or off-white sneakers",
                "fabric": "Heavy cotton",
                "stitch": "Boxy oversized",
                "why": "Tonal warm dressing — monochromatic earth tones work powerfully for Deep Autumn"
            }
        ],

        "semi_formal": [
            {
                "shirt": "Deep Teal",
                "shirt_hex": "#00574B",
                "pant": "Dark Brown Chinos",
                "pant_hex": "#4A3728",
                "accessory": "Brown oxford shoes, simple watch",
                "fabric": "Cotton twill or ponte",
                "stitch": "Slim fit",
                "why": "Teal is a Deep Autumn gem — rich, warm-cool balance that elevates without full formal"
            },
            {
                "shirt": "Warm Terracotta",
                "shirt_hex": "#C66B3D",
                "pant": "Dark Charcoal",
                "pant_hex": "#2C2C2C",
                "accessory": "Black leather loafers",
                "fabric": "Oxford cloth or linen",
                "stitch": "Regular fit, tucked",
                "why": "Terracotta is your power color — works for business casual and evening events"
            }
        ]
    },
    "Deep Winter": {
        "your_best_colors": ["#000080", "#DC143C", "#FFFFFF", "#4B0082", "#006400", "#8B0000", "#191970", "#C0C0C0"],
        "color_names": ["Navy Blue", "Crimson", "Pure White", "Deep Purple", "Forest Green", "Dark Red", "Midnight Blue", "Silver"],
        "avoid_colors": ["#F5DEB3", "#D2691E", "#F0E68C", "#DEB887", "#CD853F"],
        "avoid_names": ["Wheat", "Chocolate", "Khaki", "Burlywood", "Peru"],

        "formal": [
            {
                "shirt": "Pure White",
                "shirt_hex": "#FFFFFF",
                "pant": "Charcoal Black",
                "pant_hex": "#1C1C1C",
                "accessory": "Silver cufflinks, black leather shoes",
                "fabric": "Egyptian cotton / wool",
                "stitch": "Slim fit, spread collar",
                "why": "Classic high contrast — pure white and black is the power combination for Deep Winter"
            },
            {
                "shirt": "Crimson Red",
                "shirt_hex": "#DC143C",
                "pant": "Jet Black",
                "pant_hex": "#0A0A0A",
                "accessory": "Black oxford shoes, silver watch",
                "fabric": "Cotton poplin / wool trouser",
                "stitch": "Fitted, button-down",
                "why": "Icy-cool red against black creates dramatic authority — Deep Winter's signature look"
            },
            {
                "shirt": "Royal Navy",
                "shirt_hex": "#002366",
                "pant": "Black",
                "pant_hex": "#0A0A0A",
                "accessory": "Black belt, silver tie bar",
                "fabric": "Wool blend / cotton twill",
                "stitch": "Regular fit, structured",
                "why": "Navy and black is a cool-toned power pairing — understated but commanding"
            }
        ],

        "casual": [
            {
                "shirt": "Icy Blue",
                "shirt_hex": "#A5C8E1",
                "pant": "Dark Navy",
                "pant_hex": "#0A1045",
                "accessory": "White sneakers, silver chain",
                "fabric": "Cotton jersey",
                "stitch": "Regular fit",
                "why": "Cool tones stay within your natural palette — icy blue refreshes without washing out"
            },
            {
                "shirt": "Pure White Tee",
                "shirt_hex": "#FFFFFF",
                "pant": "Dark Denim",
                "pant_hex": "#1A237E",
                "accessory": "Black or white sneakers",
                "fabric": "Heavy cotton",
                "stitch": "Relaxed fit",
                "why": "The simplest Deep Winter casual — high contrast, always clean"
            },
            {
                "shirt": "Forest Green",
                "shirt_hex": "#014421",
                "pant": "Black Chinos",
                "pant_hex": "#1C1C1C",
                "accessory": "Black boots",
                "fabric": "Cotton twill",
                "stitch": "Slim fit",
                "why": "Deep cool green anchors the outfit — works with your cool undertone"
            }
        ],

        "semi_formal": [
            {
                "shirt": "Deep Purple",
                "shirt_hex": "#4B0082",
                "pant": "Charcoal Grey",
                "pant_hex": "#36454F",
                "accessory": "Black shoes, simple silver watch",
                "fabric": "Cotton / ponte blend",
                "stitch": "Slim fit",
                "why": "Deep Winter owns jewel tones — purple is your semi-formal power color"
            },
            {
                "shirt": "Icy Pink",
                "shirt_hex": "#E8B4B8",
                "pant": "Dark Navy",
                "pant_hex": "#0A1045",
                "accessory": "Navy loafers, silver accessories",
                "fabric": "Oxford cloth",
                "stitch": "Regular fit, tucked",
                "why": "Icy pinks work for Deep Winter — cool undertone stops it from clashing"
            }
        ],

        "streetwear": [
            {
                "shirt": "Black Hoodie",
                "shirt_hex": "#0A0A0A",
                "pant": "Dark Grey Cargo",
                "pant_hex": "#2D2D2D",
                "accessory": "White chunky sneakers",
                "fabric": "French terry / fleece",
                "stitch": "Oversized",
                "why": "Monochrome dark is Deep Winter streetwear — white sneakers add the contrast pop"
            },
            {
                "shirt": "Crimson Graphic Tee",
                "shirt_hex": "#DC143C",
                "pant": "Black Joggers",
                "pant_hex": "#0A0A0A",
                "accessory": "Black or white sneakers",
                "fabric": "Heavy cotton",
                "stitch": "Regular / boxy",
                "why": "Red and black is the boldest Deep Winter combo — high energy, high contrast"
            }
        ]
    },

}

def get_recommendations(season, category):
    season_data = SEASON_PALETTES.get(season)
    if not season_data:
        return {"error": f"Season '{season}' not found"}

    category_data = season_data.get(category.lower())
    if not category_data:
        return {"error": f"Category '{category}' not found"}

    return {
        "season": season,
        "category": category,
        "your_best_colors": list(zip(season_data["color_names"], season_data["your_best_colors"])),
        "avoid_colors": list(zip(season_data["avoid_names"], season_data["avoid_colors"])),
        "outfits": category_data
    }

# Test it
if __name__ == "__main__":
    result = get_recommendations("Deep Autumn", "formal")
    print(f"\nSeason: {result['season']}")
    print(f"Category: {result['category']}")
    print(f"\nYour Best Colors: {result['your_best_colors']}")
    print(f"\nOutfit Combinations:")
    for i, outfit in enumerate(result['outfits'], 1):
        print(f"\n  Option {i}:")
        print(f"    Shirt: {outfit['shirt']} ({outfit['shirt_hex']})")
        print(f"    Pant:  {outfit['pant']} ({outfit['pant_hex']})")
        print(f"    Accessory: {outfit['accessory']}")
        print(f"    Fabric: {outfit['fabric']}")
        print(f"    Fit: {outfit['stitch']}")
        print(f"    Why: {outfit['why']}")