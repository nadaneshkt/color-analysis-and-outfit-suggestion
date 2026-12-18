# Product Requirements Document — AI Color Analysis

**Version:** 2.0  
**Date:** 2026-12-15  
**Status:** Production Ready (Phase 1 + Phase 2 Complete)

---

## 1. Executive Summary

AI Color Analysis is a web application that determines a user's seasonal color analysis category (11-season Korean system) from uploaded selfies and provides personalized outfit recommendations. The core classification uses deterministic pixel math (no external LLM required), ensuring privacy, speed, and reproducibility. An optional LLM stylist hook can generate personalized explanations when enabled.

**Phase 2** adds a shoppable product catalog with CIELAB color matching (48 sample catalog items — sample data, not live inventory) and a 2.5D "Preview on Me" interactive visualizer for approximate fit and color preview.

**Target Users:** Individuals seeking professional color analysis for wardrobe planning, shopping guidance, or personal styling.

**Key Differentiator:** Fully offline-capable core engine, per-request privacy, curated color combinations from design literature, garment-role-aware outfit generation, shoppable retail links, cross-brand size intelligence, and 2.5D fit/color preview.

---

## 2. Problem Statement

- Traditional color analysis requires in-person draping sessions ($150–300)
- Existing apps either: (a) use unreliable ML classifiers, (b) require cloud APIs, (c) lack outfit integration
- Users need actionable wardrobe advice, not just a season label
- Privacy concerns with uploading selfies to unknown servers
- **Phase 2 Gap:** No existing tool connects color analysis to shoppable retail items with fit visualization

---

## 3. User Stories

### Phase 1 (Complete)

| ID | Story | Priority |
|----|-------|----------|
| US-01 | As a user, I want to upload 1–3 selfies and get my season + outfits in <10s | P0 |
| US-02 | As a user, I want to verify my season via visual draping (A/B comparison) | P0 |
| US-03 | As a user, I want outfit recommendations for specific occasions (formal, casual, saree, etc.) | P0 |
| US-04 | As a user, I want to switch categories without re-uploading | P1 |
| US-05 | As a mobile user, I want to use the app on my phone via Wi-Fi without config | P0 |
| US-06 | As a privacy-conscious user, I want my photos deleted immediately after analysis | P0 |
| US-07 | As a developer, I want deterministic classification for testing and reproducibility | P1 |
| US-08 | As a stylist, I want curated color combinations, not random palette pairings | P1 |

### Phase 2 (Complete)

| ID | Story | Priority |
|----|-------|----------|
| US-09 | As a user, I want to see real retail items matching my season from Myntra/Amazon/Ajio | P0 |
| US-10 | As a user, I want top+bottom combinations that actually work together (color harmony) | P0 |
| US-11 | As a user, I want to know my size across FabIndia, Allen Solly, Roadster, H&M, W for Woman, Biba | P0 |
| US-12 | As a user, I want to preview how the outfit colors look on my skin tone | P0 |
| US-13 | As a user, I want to see how the fit changes when I change size (XS–XXL) | P1 |
| US-14 | As a user, I want to see tension lines when a size is too tight | P1 |
| US-15 | As a user, I want to buy the items directly via product links | P0 |

---

## 4. Functional Requirements

### 4.1 Core Analysis (`/analyze`)

- **FR-01:** Accept 1–3 image files (jpg/jpeg/png/webp, ≤10MB each)
- **FR-02:** Detect face using MediaPipe FaceLandmarker (single face, confidence ≥0.3)
- **FR-03:** Sample 5 facial regions (forehead, left/right cheek, nose bridge, chin)
- **FR-04:** Normalize lighting via grey-world assumption + exposure correction (target luminance 115)
- **FR-05:** Select representative skin tone via median-hue method (not average)
- **FR-06:** Classify season via deterministic rules:
  - Warmth = R_ratio - B_ratio (lighting-invariant)
  - Luminance = 0.299R + 0.587G + 0.114B (depth)
  - 11-season decision tree (see README)
- **FR-07:** Multi-photo weighted voting (luminance stability → weight 1–3)
- **FR-08:** Generate unique face crop per request (`{uuid}_face_crop.jpg`)
- **FR-09:** Delete raw uploads immediately after analysis
- **FR-10:** Return JSON with hex, season, confidence, recommendations, face_crop_url

### 4.2 Draping Confirmation (`/drape`)

- **FR-11:** 4-round visual A/B test (warmth, depth, clarity, final)
- **FR-12:** Derive pure-drape season from answers
- **FR-13:** Compare photo vs drape: family mismatch → trust photo; distance 0 → High; distance 1 → Medium; >1 → trust photo
- **FR-14:** Return refined season + updated recommendations

### 4.3 Outfit Recommendations

- **FR-15:** Male: generate from palette + combination_rules + curated_combinations
- **FR-16:** Female: serve pre-curated outfits per season × category (saree, churidar, western_casual, indo_western)
- **FR-17:** Garment-role constraints: palette colors tagged with allowed_roles (top/bottom/accent/outer)
- **FR-18:** Curated combinations prioritized over algorithmic pairing
- **FR-19:** Clash detection prevents same-color-group pairings
- **FR-20:** Category switching via `/category` endpoint without re-analysis
- **FR-21:** Stylist note per outfit (LLM if enabled, else deterministic template)

### 4.4 Phase 2: Catalog & Preview

> **Data & preview disclaimers:** The 48 catalog items are **sample data** for demonstration (not live inventory or pricing), the 18 size charts are **approximate reference charts** (verify with brand sizing before purchase), and the 2.5D preview is an **approximate fit preview**, not a guarantee of real-world fit.

#### 4.4.1 Product Catalog (`catalog_service.py`)

- **FR-22:** Load 48 sample catalog items from `catalog_products.json` (sample data: Myntra/Amazon/Ajio, 6 brands)
- **FR-23:** CIELAB ΔE color matching: sRGB → XYZ → Lab (D65), perceptual distance scoring
- **FR-24:** Palette match scoring: min ΔE to season palette → 0-100 score; avoid-color penalty (ΔE<8 → 50% reduction)
- **FR-25:** Filter by season, gender, category, garment_role with min_score threshold
- **FR-26:** Build shoppable combinations: curated pairs first → algorithmic fallback (tone rules + role filter + clash check)
- **FR-27:** Female: include drape item when available
- **FR-27:** Harmony scoring: tonal (70) / harmonious contrast (90) / complementary (85) / bold (50)
- **FR-28:** Return structured combo cards with product links, prices, marketplace badges, harmony notes

#### 4.4.2 Size Intelligence (`size_intelligence.py`)

- **FR-29:** Load 18 approximate reference size charts from `brand_size_charts.json` (6 brands × top/bottom/drape × gender)
- **FR-30:** Body estimation: Height + Weight + Gender + Body Shape → Measurements
  - Male shapes: rectangle, inverted_triangle, trapezoid, oval
  - Female shapes: rectangle, pear, hourglass, apple, inverted_triangle
  - BMI-based base + shape multipliers
- **FR-31:** Best size finder: target ease by preference (slim/regular/relaxed) → minimal Δ from target
- **FR-32:** Fit classification: Too Tight (<0) → Slim (0-3) → Ideal (3-8) → Relaxed (8-12) → Oversized (>12)
- **FR-33:** Tension line detection: chest/bust, shoulder_drop, hem_drop
- **FR-34:** Cross-brand equivalents: best size per brand → side-by-side comparison table

#### 4.4.3 2.5D Approximate Fit Preview (`/preview-combination` endpoint + `index.html`)

- **FR-35:** Accept top/bottom items, sizes, measurements, body shape, ease preference
- **FR-36:** Evaluate combination fit → top_fit, bottom_fit, cross_brand_sizes, overall_status
- **FR-37:** Generate 2.5D morph parameters:
  - Base proportions (gender-specific)
  - Modifiers: shoulder_scale, torso_ease_px, bottom_ease_px, hem_drop_px
  - Tension lines: chest/bust, shoulder_drop, hem_drop
  - Skin hex tint for mannequin
- **FR-38:** Interactive SVG visualizer (approximate fit preview, not a true-to-body simulation):
  - Parametric mannequin paths scaled by modifiers
  - Skin-tinted mannequin (user's detected hex)
  - Top/bottom garments rendered in item colors
  - Live controls: Body Shape, Height/Weight, Top Size, Bottom Size
  - Real-time morph update (debounced 300ms)
  - Tension lines overlay for tight/oversized fits
- **FR-39:** Cross-brand size table: 6 brands × Top/Bottom in modal

#### 4.4.4 Frontend Enhancements (`index.html`)

- **FR-40:** Catalog combination cards with "Preview on Me" button
- **FR-41:** Product cards: brand, marketplace pill, color swatch, price (₹), external link
- **FR-42:** Modal preview with 2.5D SVG canvas + collapsible controls panel
- **FR-43:** Body measurements form (Height, Weight, Body Shape, Ease Preference)
- **FR-44:** Size dropdowns (XS–XXL) for Top/Bottom
- **FR-45:** Fit diagnostics cards (status badge + description + tension lines)
- **FR-46:** Cross-brand size table (6 brands × Top/Bottom)
- **FR-47:** Debounced live updates (300ms) on all controls

### 4.5 API Endpoints (Extended)

- **FR-48:** `POST /catalog-outfits` — Direct catalog query `{season, gender, category}` → combinations[]
- **FR-49:** `POST /preview-combination` — 2.5D approximate fit preview morph params + fit diagnostics + cross-brand sizes

---

## 5. Non-Functional Requirements

| ID | Requirement | Target |
|----|-------------|--------|
| NFR-01 | Analysis latency (single photo) | < 3s (MediaPipe dominant) |
| NFR-02 | Multi-photo analysis | < 5s |
| NFR-03 | Catalog query latency | < 500ms |
| NFR-04 | Preview generation latency | < 1s |
| NFR-05 | Memory usage | < 500MB |
| NFR-06 | Concurrent users | 10+ (stateless, file-based cleanup) |
| NFR-07 | Photo retention | 0s (raw), 30min (face crop) |
| NFR-08 | Test coverage | ≥90% on core logic |
| NFR-09 | Browser support | Chrome/Firefox/Safari/Edge (last 2 versions) |
| NFR-10 | Mobile viewport | 320px–768px responsive |
| NFR-11 | No external API calls (core) | Ollama optional, timeout 5s |
| NFR-12 | No heavy deps for Phase 2 | Only stdlib, NumPy, Flask |

---

## 6. Data Models (Extended)

### Catalog Product Entry
```json
{
  "id": "MYN-FABINDIA-001",
  "marketplace": "Myntra",
  "brand": "FabIndia",
  "title": "Men's Cotton Kurta - Rust Orange",
  "gender": "male",
  "category": "casual",
  "garment_role": "top",
  "garment_type": "kurta",
  "primary_hex": "#CC5500",
  "color_name": "Burnt Orange",
  "price_inr": 1899,
  "size_chart_key": "FABINDIA_MEN_TOP",
  "product_url": "https://www.myntra.com/..."
}
```

### Size Chart Entry
```json
{
  "FABINDIA_MEN_TOP": {
    "brand": "FabIndia",
    "gender": "male",
    "garment_type": "top",
    "measurements_cm": {
      "M": {"chest": 100, "waist": 92, "shoulder": 44, "length": 74, "sleeve": 62}
    }
  }
}
```

### Catalog Combination Output
```json
{
  "combo_id": "MYN-FABINDIA-001-MYN-FABINDIA-002",
  "top_item": {...},
  "bottom_item": {...},
  "drape_item": {...},
  "harmony_score": 88.5,
  "harmony_note": "Balanced contrast: Warm Camel complements Coffee Brown",
  "total_price_inr": 4098,
  "curated": true,
  "season": "True Autumn",
  "category": "formal",
  "gender": "male"
}
```

### Fit Diagnostics Output
```json
{
  "top_fit": {
    "status": "Ideal / Regular",
    "description": "Comfortable ease, clean drape",
    "ease_values": {"chest": 6, "waist": 4, "shoulder": 2},
    "size": "M",
    "show_tension_lines": false,
    "tension_areas": []
  },
  "bottom_fit": {
    "status": "Relaxed",
    "description": "Generous ease, casual drape",
    "ease_values": {"waist": 6, "hip": 8, "inseam": 2},
    "size": "M",
    "show_tension_lines": false,
    "tension_areas": []
  },
  "cross_brand_sizes": {
    "top": {"FabIndia": "M", "Allen Solly": "L", "Roadster": "M", "H&M": "M"},
    "bottom": {"FabIndia": "M", "Allen Solly": "M", "Roadster": "L", "H&M": "L"}
  },
  "overall_status": "Good"
}
```

### 2.5D Morph Parameters
```json
{
  "skin_hex": "#D4A574",
  "base_proportions": {
    "shoulder_width": 0.42,
    "chest_width": 0.38,
    "waist_width": 0.32,
    "hip_width": 0.35,
    "torso_length": 0.58,
    "leg_length": 0.68,
    "arm_length": 0.48,
    "neck_width": 0.14,
    "head_size": 0.14
  },
  "modifiers": {
    "shoulder_scale": 1.05,
    "torso_ease_px": 12,
    "bottom_ease_px": 8,
    "hem_drop_px": 15,
    "show_tension_lines": true,
    "tension_areas": ["chest/bust", "shoulder_drop"]
  },
  "fit_summary": {
    "top": "Ideal / Regular",
    "bottom": "Relaxed",
    "top_ease": {"chest": 6, "waist": 4},
    "bottom_ease": {"waist": 6, "hip": 8}
  }
}
```

---

## 7. Technical Architecture (Extended)

### Components

| Component | File | Responsibility |
|-----------|------|----------------|
| Flask Server | `app.py` | Routes, upload handling, cleanup, CORS |
| Core Analysis | `main.py` | Face detection, hex extraction, season classification |
| Outfit Engine | `outfit_engine_v2.py` | Recommendation generation, curated combos, role filter |
| Catalog Service | `catalog_service.py` | CIELAB matching, catalog combos, shoppable pairs |
| Size Intelligence | `size_intelligence.py` | Body estimation, fit eval, cross-brand sizes, 2.5D morph |
| Male Data | `male_season_data.py` | 11 seasons × palette/rules/fabrics/fits/combos |
| Female Data | `female_categories_data.py` | 11 seasons × 4 categories × 3 outfits |
| LLM Hook | `stylist_explainer.py` | Optional Ollama + deterministic fallback |
| Frontend | `index.html` | SPA, draping UI, category switching, 2.5D visualizer |
| Catalog Data | `catalog_products.json` | 48 sample catalog items (sample data) |
| Size Charts | `brand_size_charts.json` | 18 approximate reference size charts |

### Dependencies

| Package | Purpose | Version |
|---------|---------|---------|
| Flask | Web framework | ≥2.3 |
| Flask-CORS | CORS headers | ≥4.0 |
| OpenCV | Image processing | ≥4.8 |
| MediaPipe | Face landmarks | ≥0.10 |
| NumPy | Array math | ≥1.24 |
| Werkzeug | Filename security | ≥2.3 |
| pytest | Testing | ≥7.4 |

### External Assets

- `face_landmarker.task` — MediaPipe FaceLandmarker model (required, ~3MB)
- `catalog_products.json` — Sample product catalog (48 sample items, not live inventory)
- `brand_size_charts.json` — Approximate reference size charts (18 charts)

---

## 8. Security & Privacy

### Threat Model

| Threat | Mitigation |
|--------|------------|
| Photo leakage | Raw uploads deleted post-analysis; face crops auto-expire (30 min) |
| Filename injection | `secure_filename` + UUID prefix; extension allowlist |
| DoS via large uploads | 10MB limit per file; Flask max-content-length |
| Face crop enumeration | UUID filenames; served only via `/face_crop/<uuid>_face_crop.jpg` |
| LLM prompt injection | Not applicable (LLM disabled by default; fixed prompt template) |
| CORS misconfiguration | `CORS(app)` allows all; can restrict via env in production |
| Preview data exposure | Morph params ephemeral, not stored; no PII in preview |

### Data Retention Policy

| Data Type | Retention | Deletion Trigger |
|-----------|-----------|------------------|
| Raw uploaded selfies | 0 seconds | Immediate after analysis |
| Face crops | 30 minutes | Background cleanup on each request |
| Analysis results | Not stored | In-memory only, returned to client |
| Preview morph params | Not stored | Ephemeral, returned to client |

---

## 9. Testing Strategy

### Unit Tests (`tests/test_color_engine.py` — Phase 1)

| Test Group | Coverage |
|------------|----------|
| Season data integrity | All 11 seasons in male/female/engine |
| `refine_season` boundaries | 12 test cases covering all warmth×depth regions |
| `refine_with_draping` | Same family, different family, distance 0/1/>1 |
| `get_season_confidence` | Single, unanimous, weighted voting |
| Garment-role enforcement | No bottom-restricted color as pant |
| Curated combinations | Prioritized in output |
| Color clash detection | Same-group detection, cross-group allowed |
| Upload validation | Extension, size, sanitization |
| Full pipeline | All 11 seasons × all categories (M+F) |
| Stylist fallback | Deterministic output without LLM |

### Unit Tests (`tests/test_catalog_and_preview.py` — Phase 2)

| Test Group | Coverage |
|------------|----------|
| Catalog loading | 48 items, 6 brands, 3 marketplaces, all categories |
| CIELAB conversion | sRGB → XYZ → Lab accuracy (white/black/red refs) |
| Delta E | White/black/red reference distances |
| Palette match scoring | Exact match high score, avoid penalty |
| Catalog filtering | Season/gender/category/role + min_score |
| Combination generation | All 11 seasons × both genders |
| Role enforcement in combos | No bottom-restricted as pant |
| Clash detection in combos | No clashing pairs in output |
| Body estimation | Male/female, 5 shapes, custom override |
| Size chart loading | 18 charts, all 6 sizes |
| Best size finding | Slim/regular/relaxed ease prefs |
| Fit classification | Too Tight → Oversized |
| Combination fit eval | Cross-brand sizes, overall status |
| Cross-brand equivalents | 6 brands, valid sizes |
| 2.5D morph params | Male/female, all fit statuses |
| Full integration | All 11 seasons × all categories × both genders |

### Integration Tests (Manual)

1. Single photo upload → season + outfits + catalog combos
2. Multi-photo upload → weighted consensus
3. Draping 4 rounds → refined season + catalog combos
4. Category switching (male + female) → refreshed combos
5. Mobile LAN access (`window.location.origin`)
6. Preview modal: body form → size dropdowns → live SVG morph → tension lines → cross-brand table

### CI/CD

```yaml
# .github/workflows/test.yml
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: '3.11'}
      - run: pip install -r requirements.txt
      - run: pytest -v tests/
```

---

## 10. Deployment

### Development

```bash
python app.py  # http://localhost:5000
```

### Production (Docker)

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 5000
CMD ["gunicorn", "-b", "0.0.0.0:5000", "app:app"]
```

### Environment Variables (Production)

```bash
ENABLE_LLM_STYLIST=false
OLLAMA_HOST=http://ollama:11434
OLLAMA_MODEL=llama3.2:3b
LLM_TIMEOUT=5
```

### Reverse Proxy (Nginx)

```nginx
server {
    listen 80;
    server_name color.example.com;
    location / {
        proxy_pass http://localhost:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

---

## 11. Future Enhancements (Post-v2)

| Feature | Effort | Value |
|---------|--------|-------|
| Wardrobe upload & audit | Medium | High |
| Seasonal shopping links (affiliate) | Low | High |
| Male ethnic wear (kurta, sherwani) | Medium | Medium |
| Color-blind accessibility mode | Low | High |
| Batch analysis API | Low | Medium |
| User accounts & history | High | Medium |
| iOS/Android native wrappers | High | Medium |
| AR try-on (WebXR) | High | High |
| Community looks & sharing | Medium | Medium |

---

## 12. Acceptance Criteria

| Criterion | Verification |
|-----------|--------------|
| All 11 seasons return valid recommendations (M+F) | `pytest tests/test_color_engine.py::test_full_pipeline_*` |
| Face crop unique per request | Manual: upload 2 photos simultaneously, verify different UUIDs |
| Raw uploads deleted | Manual: check `uploads/` after analysis |
| Mobile LAN works | Test on phone browser at `http://<LAN_IP>:5000` |
| Draping refines correctly | Test cases in `test_refine_with_draping_*` |
| Curated combos appear first | `test_curated_combinations_used` |
| No bottom-restricted color as pant | `test_generate_outfits_respects_roles` |
| LLM timeout → fallback | Set `LLM_TIMEOUT=1`, disable Ollama, verify response <2s |
| Deterministic classification | Same hex → same season across runs |
| **Phase 2: Catalog loads 48 sample items (sample data)** | `test_catalog_loads` |
| **Phase 2: CIELAB ΔE accuracy** | `test_delta_e` |
| **Phase 2: Combinations all seasons** | `test_catalog_combinations_all_seasons_*` |
| **Phase 2: Body estimation shapes** | `test_estimate_measurements_body_shapes` |
| **Phase 2: Fit classification** | `test_classify_fit_*` |
| **Phase 2: Cross-brand sizes** | `test_get_cross_brand_equivalents` |
| **Phase 2: 2.5D morph params** | `test_generate_morph_params_*` |
| **Phase 2: Preview modal opens** | Manual: click "Preview on Me" → modal with SVG |
| **Phase 2: Live morph updates** | Manual: change size → silhouette morphs in <300ms |
| **Phase 2: Tension lines appear** | Manual: select XS for L body → red tension lines |
| **Phase 2: Cross-brand table renders** | Manual: open preview → 6 brands × Top/Bottom visible |

---

## 13. Appendix: Season Decision Tree (refine_season)

```
warmth = R_ratio - B_ratio
luminance = 0.299R + 0.587G + 0.114B

IF warmth > 0.08:           # WARM
    IF luminance < 90:       Deep Autumn
    ELIF luminance < 160:    True Autumn
    ELIF luminance < 195:    Soft Autumn
    ELSE:                    True Spring

ELIF warmth < 0.02:         # COOL
    IF luminance < 90:       Deep Winter
    ELIF luminance < 125:    True Winter
    ELIF luminance < 160:    True Summer
    ELSE:                    Light Summer

ELSE:                       # NEUTRAL (0.02–0.08)
    IF luminance < 90:       Dark Autumn
    ELIF luminance < 125:    Soft Autumn
    ELIF luminance < 160:    Soft Summer
    ELSE:                    Light Spring
```

---

## 14. Appendix: CIELAB ΔE Formula (CIE76)

```
ΔE = √[(L1-L2)² + (a1-a2)² + (b1-b2)²]

Reference: D65 white point (X=95.047, Y=100.000, Z=108.883)
sRGB → XYZ matrix (D65):
[0.4124564, 0.3575761, 0.1804375]
[0.2126729, 0.7151522, 0.0721750]
[0.0193339, 0.1191920, 0.9503041]
```

---

## 15. Appendix: 2.5D Morph Modifier Formulas

```
shoulder_scale = 1.0 + (shoulder_ease / 100.0)
torso_ease_px = clamp(torso_ease * 2, -20, 40)
bottom_ease_px = clamp((waist_ease + hip_ease) / 2 * 1.5, -15, 30)
hem_drop_px = 0 (Ideal) | 5 (Relaxed) | 15+ (Oversized)
tension_lines:
  chest/bust: chest_ease < 0
  shoulder_drop: shoulder_ease > 10
  hem_drop: hem_drop_px > 10
```

---

**End of PRD v2.0**