# AI Color Analysis — Korean Seasonal Color Analysis with Outfit Recommendations

A production-ready Flask + MediaPipe application that analyzes skin tone from uploaded photos, classifies users into one of 11 seasonal color analysis categories, and generates personalized outfit recommendations with curated color combinations.

![Architecture](https://img.shields.io/badge/architecture-Flask%20%2B%20MediaPipe%20%2B%20Outfit%20Engine-blue)
![Phase 2](https://img.shields.io/badge/Phase%202-Catalog%20%2B%202.5D%20Preview-orange)
![Tests](https://img.shields.io/badge/tests-pytest-green)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

---

## 🎯 Features

### Phase 1: Core Analysis (Complete)
- **11-Season Classification** — Deep/True/Soft Autumn, Dark Autumn, True/Light Spring, Deep/True Winter, True/Soft/Light Summer
- **Deterministic Pixel Math** — No external LLM required for core classification (warmth = R_ratio - B_ratio, luminance depth)
- **MediaPipe Face Landmarks** — Robust skin sampling from 5 facial regions with lighting normalization
- **Curated Color Combinations** — Verified harmonies from *A Dictionary of Color Combinations* prioritized over algorithmic pairing
- **Garment-Role Constraints** — Colors tagged with allowed roles (top/bottom/accent/outer) prevent unsuitable assignments
- **Per-Request Privacy** — Unique face crop per upload, automatic cleanup of raw selfies and 30-min crop TTL
- **Mobile-Friendly** — Works on phone via Wi-Fi (no hardcoded localhost), responsive single-page UI
- **Optional LLM Stylist** — Pluggable Ollama hook for personalized explanations (disabled by default)

### Phase 2: Shoppable Catalog & Approximate 2.5D Preview (Complete)
- **48 Sample Catalog Items** — **Sample data** (not live inventory): 48 realistic retail items from Myntra, Amazon, Ajio across FabIndia, Allen Solly, Roadster, H&M, W for Woman, Biba
- **CIELAB Color Matching** — Perceptual ΔE distance scoring against season palettes with avoid-color penalties
- **Shoppable Combinations** — Top + Bottom (+ Drape for female) pairings respecting curated harmonies, garment roles, and clash detection
- **Approximate Reference Size Charts** — 18 approximate reference size charts (6 brands × 3 garment types × gender) with chest/bust, waist, hip, shoulder, length, inseam; verify with brand sizing before purchase
- **Body Measurement Estimation** — Height/weight + body shape (rectangle, pear, hourglass, apple, inverted_triangle, trapezoid, oval) → measurements
- **Fit Evaluation Engine** — Ease calculation (garment - body), fit classification (Too Tight → Oversized), tension-line detection
- **Cross-Brand Size Equivalents** — "You're M in Allen Solly → L in FabIndia, S in H&M" across all 6 brands
- **Approximate 2.5D "Preview on Me" Visualizer** — Approximate fit and color preview only (not a true-to-body simulation); SVG mannequin tinted with user's skin tone wearing selected Top/Bottom colors
  - Live controls: Body Shape, Height/Weight, Top/Bottom Size (XS–XXL)
  - Real-time silhouette morph: shoulder scale, torso ease, bottom ease, hem drop
  - Tension lines for tight fit, dropped shoulders for oversized
  - Cross-brand size comparison table (6 brands side-by-side)

---

## 🏗 Architecture

```mermaid
flowchart TD
    A[User Uploads Photo] --> B[/analyze endpoint/]
    B --> C[save to uploads/{uuid}.jpg]
    C --> D[extract_robust_hex]
    D --> E[MediaPipe FaceLandmarker]
    E --> F[Sample 5 face regions]
    F --> G[Normalize lighting + exposure]
    G --> H[Median-hue representative hex]
    H --> I[Save face_crop_{uuid}.jpg]
    I --> J[refine_season hex → season]
    J --> K[get_recommendations]
    K --> L{gender?}
    L -->|male| M[generate_outfits]
    L -->|female| N[generate_female_outfits]
    M --> O[Curated combos → Tone rules → Role filter]
    N --> P[Pre-curated female outfits]
    O --> Q[Add stylist_note via stylist_explainer]
    P --> Q
    Q --> R[Return JSON + face_crop_url]
    R --> S[Frontend renders results]
    S --> T[Draping UI: 4 rounds A/B]
    T --> U[/drape endpoint]
    U --> V[refine_with_draping]
    V --> W[Final season + outfits]
    W --> X[build_catalog_combinations]
    X --> Y[CIELAB ΔE matching]
    Y --> Z[Shoppable combos + cross-brand sizes]
    Z --> AA[/preview-combination endpoint]
    AA --> AB[2.5D SVG morph params]
    AB --> AC[Interactive 2.5D visualizer]
```

### Data Flow Summary

| Endpoint | Input | Core Function | Output |
|----------|-------|---------------|--------|
| `POST /analyze` | multipart images + gender + category | `analyze()` / `analyze_multiple_photos()` | `{hex, season, confidence, recommendations, face_crop_url, catalog_combinations}` |
| `POST /drape` | `{photo_season, answers, gender, category}` | `refine_with_draping()` | `{season, confidence, recommendations, from_drape, catalog_combinations}` |
| `POST /category` | `{season, gender, category}` | `get_recommendations()` | `{season, category, gender, your_best_colors, avoid_colors, outfits, catalog_combinations}` |
| `POST /catalog-outfits` | `{season, gender, category}` | `build_catalog_combinations()` | `{season, category, gender, combinations[]}` |
| `POST /preview-combination` | `{gender, skin_hex, top_item, bottom_item, top_size, bottom_size, measurements, body_shape}` | `evaluate_combination_fit()` + `generate_morph_params()` | `{morph_params, fit_diagnostics, cross_brand_sizes}` |
| `GET /face_crop/<filename>` | filename | Static file serve | Face crop image |
| `GET /health` | — | — | `{"status": "running"}` |

---

## 🚀 Quick Start

### Prerequisites

- Python 3.10+
- `face_landmarker.task` (MediaPipe model) in project root
- (Optional) Ollama running locally for LLM stylist

### Installation

```bash
git clone <repo>
cd color-analyzis
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Requirements

```text
flask
flask-cors
opencv-python
mediapipe
numpy
werkzeug
pytest
```

### Run Server

```bash
python app.py
# Server starts at http://localhost:5000
```

### Mobile / LAN Testing

1. Ensure phone and laptop on same Wi-Fi
2. Find laptop IP: `ipconfig` (Windows) / `ifconfig` (Mac/Linux)
3. On phone browser: `http://<LAPTOP_IP>:5000`
4. Works automatically — `index.html` uses `window.location.origin`

---

## 🧪 Running Tests

```bash
pytest -v tests/
```

### Test Coverage (149 Phase 1 + 47 Phase 2 = 196 tests)

**Phase 1:**
- All 11 seasons present in male/female data + engine
- `refine_season()` boundary coverage (warm/cool/neutral × depth)
- `refine_with_draping()` logic (same family, different family, distance)
- Weighted voting in `get_season_confidence()`
- Garment-role enforcement (no bottom-restricted color as pant)
- Curated combination prioritization
- Upload validation & cleanup functions
- Full pipeline for all seasons × categories (male + female)
- Stylist explainer deterministic fallback

**Phase 2:**
- CIELAB `delta_e` accuracy (white/black/red reference points)
- Catalog loading (48 items, 6 brands, 3 marketplaces, all categories)
- CIELAB conversion accuracy (sRGB → XYZ → Lab)
- Palette match scoring with avoid-color penalties
- Catalog filtering by season/gender/category/role
- Combination generation across all 11 seasons × both genders
- Garment-role enforcement in combinations
- Clash detection in combinations
- Body measurement estimation (male/female, 5 body shapes)
- Size chart loading (18 charts, all 6 sizes)
- Best size finding with ease preferences (slim/regular/relaxed)
- Fit classification (Too Tight → Oversized)
- Combination fit evaluation with cross-brand sizes
- Cross-brand size equivalents across 6 brands
- 2.5D morph parameter generation (male/female, all fit statuses)
- Full integration: all 11 seasons × all categories × both genders

---

## 📁 Project Structure

```
color-analyzis/
├── app.py                      # Flask server, routes, upload handling
├── main.py                     # Core analysis: hex extraction, season classification
├── outfit_engine_v2.py         # Recommendation engine, curated combos, role filter
├── male_season_data.py         # 11 seasons: palette, rules, fabrics, fits, combos
├── female_categories_data.py   # 11 seasons × 4 female categories
├── stylist_explainer.py        # Optional LLM stylist (Ollama) + deterministic fallback
├── catalog_service.py          # CIELAB matching, catalog combos, shoppable pairs
├── size_intelligence.py        # Body estimation, fit eval, cross-brand sizes, 2.5D morph
├── catalog_products.json       # 48 sample catalog items (sample data)
├── brand_size_charts.json      # 18 approximate reference size charts
├── index.html                  # SPA frontend (vanilla JS, 2.5D SVG visualizer)
├── face_landmarker.task        # MediaPipe model (required)
├── tests/
│   ├── test_color_engine.py    # Phase 1 tests (149 tests)
│   └── test_catalog_and_preview.py  # Phase 2 tests (47 tests)
├── requirements.txt
├── .gitignore
├── PRD.md                      # Product Requirements Document
└── README.md
```

---

## ⚙️ Configuration (Environment Variables)

| Variable | Default | Description |
|----------|---------|-------------|
| `ENABLE_LLM_STYLIST` | `false` | Enable Ollama-based personalized explanations |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server URL |
| `OLLAMA_MODEL` | `llama3.2:3b` | Model name for stylist |
| `LLM_TIMEOUT` | `5` | Seconds before fallback to deterministic template |

---

## 🔒 Privacy & Security

- **No persistent face storage** — Raw uploads deleted immediately after analysis
- **Per-request face crops** — Saved as `uploads/{uuid}_face_crop.jpg`, served via `/face_crop/<filename>`
- **Automatic cleanup** — Crops older than 30 minutes purged on each request
- **Filename sanitization** — `werkzeug.utils.secure_filename` + UUID prefix
- **Extension validation** — Only jpg/jpeg/png/webp allowed
- **Size limit** — 10 MB max per file
- **No hardcoded origins** — Frontend uses `window.location.origin` for API calls

---

## 🎨 Season Definitions (refine_season logic)

| Warmth | Luminance | Season |
|--------|-----------|--------|
| > 0.08 (warm) | < 90 | Deep Autumn |
| > 0.08 | 90–159 | True Autumn |
| > 0.08 | 160–194 | Soft Autumn |
| > 0.08 | ≥ 195 | True Spring |
| < 0.02 (cool) | < 90 | Deep Winter |
| < 0.02 | 90–124 | True Winter |
| < 0.02 | 125–159 | True Summer |
| < 0.02 | ≥ 160 | Light Summer |
| 0.02–0.08 (neutral) | < 90 | Dark Autumn |
| 0.02–0.08 | 90–124 | Soft Autumn |
| 0.02–0.08 | 125–159 | Soft Summer |
| 0.02–0.08 | ≥ 160 | Light Spring |

*Warmth = R_ratio - B_ratio (lighting-invariant). Luminance = 0.299R + 0.587G + 0.114B.*

---

## 🧩 Phase 2: Catalog & Preview Details

### Catalog Products (`catalog_products.json`) — Sample Data

48 sample catalog items (sample data, not live inventory) across:
- **Marketplaces**: Myntra, Amazon, Ajio
- **Brands**: FabIndia, Allen Solly, Roadster, H&M, W for Woman, Biba
- **Categories**: 
  - Male: formal, casual, semi_formal, streetwear (top, bottom)
  - Female: saree, churidar, western_casual, indo_western (top, bottom, drape)
- **Fields**: id, marketplace, brand, title, gender, category, garment_role, garment_type, primary_hex, color_name, price_inr, size_chart_key, product_url

### Color Matching Pipeline

1. **sRGB → CIELAB** conversion (D65 white point, CIE76 ΔE)
2. **Palette Scoring**: min ΔE to any season palette color → 0-100 score
3. **Avoid Penalty**: ΔE < 8 to avoid color → 50% score reduction
4. **Filter**: min_score threshold (default 30) → ranked candidates
5. **Combination Building**: 
   - Curated color pairs first (from `curated_combinations`)
   - Fallback: top × bottom pairing by tone rules + role filter + clash check
   - Female: add drape if available
6. **Harmony Scoring**: color distance → tonal (70) / harmonious (90) / complementary (85) / bold (50)

### Size Intelligence

**Body Estimation**: Height + Weight + Gender + Body Shape → Measurements
- Male shapes: rectangle, inverted_triangle, trapezoid, oval
- Female shapes: rectangle, pear, hourglass, apple, inverted_triangle
- BMI-based base + shape multipliers

**Fit Evaluation**:
- Ease = Garment_cm - Body_cm
- Classification: Too Tight (<0) → Slim (0-3) → Ideal (3-8) → Relaxed (8-12) → Oversized (>12)
- Tension lines: chest/bust, shoulder_drop, hem_drop

**Cross-Brand**: Best size per brand for same measurements → side-by-side table

### 2.5D Morph Parameters

```json
{
  "skin_hex": "#D4A574",
  "base_proportions": { "shoulder_width": 0.42, "chest_width": 0.38, ... },
  "modifiers": {
    "shoulder_scale": 1.05,
    "torso_ease_px": 12,
    "bottom_ease_px": 8,
    "hem_drop_px": 15,
    "show_tension_lines": true,
    "tension_areas": ["chest/bust", "shoulder_drop"]
  },
  "fit_summary": { "top": "Ideal / Regular", "bottom": "Relaxed", ... }
}
```

**SVG Mannequin**: Parametric paths scaled by modifiers, tinted with user's skin hex, garments rendered in item colors. This 2.5D preview is an approximate fit preview only, not a guarantee of real-world fit.

---

## 🛠 Troubleshooting

| Issue | Solution |
|-------|----------|
| `face_landmarker.task` not found | Download from MediaPipe, place in project root |
| `ModuleNotFoundError: mediapipe` | `pip install mediapipe` (requires Python 3.10–3.12) |
| Face not detected | Use well-lit, front-facing photo, no sunglasses |
| Port 5000 in use | Change `app.run(port=5001)` or kill existing process |
| Mobile can't connect | Check firewall, ensure same Wi-Fi, use laptop LAN IP |
| Preview modal not opening | Check browser console for JS errors, ensure combo has catalog_combinations |

---

## 📄 License

MIT License — see `PRD.md` for full product specification.

---

## 🙏 Acknowledgments

- MediaPipe Face Landmarker for robust face detection
- Korean Seasonal Color Analysis methodology
- *A Dictionary of Color Combinations* (Seigensha) for curated harmonies
- CIE Colorimetry standards for CIELAB/ΔE implementation