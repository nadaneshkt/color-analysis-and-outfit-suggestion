# AI Color Analysis & Outfit Recommendation Engine

A local-first Flask + MediaPipe application for seasonal color analysis, outfit recommendations, and virtual previews — built around Indian skin tones (Fitzpatrick IV–VI) and Indian wardrobes.

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Flask](https://img.shields.io/badge/backend-Flask-000000)
![MediaPipe](https://img.shields.io/badge/vision-MediaPipe-00A67E)
![Tests](https://img.shields.io/badge/tests-267%20passing-brightgreen)

---

## Overview

Upload one or more well-lit selfies. The app samples five facial regions with MediaPipe Face Landmarker, normalizes lighting and exposure, derives a representative skin hex, and maps it to an **11-season Korean seasonal color profile** using deterministic warmth/luminance math. A short visual drape check can refine the result. The final season drives palette recommendations, shoppable catalog combinations, and preview tools.

The project is positioned for **Indian skin tones in the Fitzpatrick IV–VI range** and Indian wardrobe contexts — saree, churidar, kurta/ethnic wear, indo-western, western casual, formal, semi-formal, and streetwear. Seasonal color analysis is a styling tool, not a medical diagnosis.

### At a glance

| Capability | Runs | External API | Notes |
|---|---|---|---|
| Seasonal color analysis | Local | None | MediaPipe + deterministic pixel math |
| Outfit recommendations | Local | None | Curated combinations, role rules, clash detection |
| 2.5D Fit & Size Preview | Local | None | Approximate fit preview with cross-brand sizes |
| My Photo Color Preview | Local | None | MediaPipe soft masks + CIELAB blending, zero API cost |
| AI Try-On (Beta) | Optional cloud | Hugging Face ZeroGPU | `gradio_client` + IDM-VTON |

> **Sample data and approximations**
>
> - **Catalog:** sample data only — not live inventory or pricing. The original **48 catalog items are sample data**; the current `catalog_products.json` contains **136 rows / 96 unique product IDs** across 6 brands and 3 marketplaces.
> - **Size charts:** the **18 core size charts are approximate reference charts** (plus 3 drape charts — 21 keys total in the current JSON). Always verify against the brand's current size guide before purchase.
> - **2.5D preview:** the **2.5D preview is an approximate fit preview**, not a true-to-body simulation or a guarantee of real-world fit.

---

## Key Features

### 1. Local-first seasonal color analysis

- **MediaPipe Face Landmarker** samples five regions: forehead, left cheek, right cheek, nose bridge, and chin.
- **Lighting normalization** uses a grey-world assumption to reduce color cast, followed by exposure correction toward a neutral luminance target.
- **Representative skin hex** is selected from the sample closest to the median hue, rather than a simple average.
- **11-season classification** via lighting-invariant warmth (`R_ratio - B_ratio`) and luminance thresholds:
  - Warm: Deep Autumn, True Autumn, Soft Autumn, True Spring
  - Cool: Deep Winter, True Winter, True Summer, Light Summer
  - Neutral: Dark Autumn, Soft Summer, Light Spring
- **Multi-photo support** weights stable photos more heavily and reports confidence/vote counts.
- **Visual Color Check (draping):** four A/B comparisons refine the photo-derived season when the answers are close.
- **No external LLM is required** for core analysis. An optional local Ollama stylist can add prose explanations; deterministic templates are used by default.
- **Gender-aware wardrobes:**
  - Women: saree, churidar, western casual, indo-western, plus kurta-based ethnic outfits.
  - Men: formal, casual, semi-formal, streetwear.
- **Curated color combinations**, garment-role constraints, and clash detection keep recommendations wearable.

### 2. 2.5D Fit & Size Preview

The **2.5D Fit & Size Preview** tab renders a parametric SVG mannequin tinted with the user's skin hex and dressed in the selected top/bottom colors.

- Body shape selection (male: rectangle, inverted triangle, trapezoid, oval; female: rectangle, pear, hourglass, apple, inverted triangle).
- Height, weight, optional custom measurements, and ease preference (slim / regular / relaxed).
- Top and bottom sizes from XS–XXL.
- Real-time silhouette morph: shoulder scale, torso ease, bottom ease, and hem drop.
- Fit diagnostics with tension lines for tight fits and dropped shoulders for oversized fits.
- **Cross-brand size comparison** across FabIndia, Allen Solly, Roadster, H&M, W for Woman, and Biba.

> The size charts are approximate reference charts, and the mannequin is an approximate fit preview — use them as guidance, not as a substitute for trying on the garment.

### 3. My Photo Color Preview (local, zero API cost)

The **My Photo Color Preview** tab recolors clothing in the uploaded photo without sending it to a cloud service.

- Uses the MediaPipe `selfie_multiclass_256x256.tflite` Image Segmenter and its **soft class-4 clothes confidence mask**.
- Blends in **CIELAB L/a/b** space: `a`/`b` move toward the target chroma while `L` follows the garment's local lightness, preserving folds, shadows, and lighting.
- Handles **dark, light, and bright shirts consistently**, including black, white, grey, and saturated colors.
- Strength slider (0.4–1.0 in the UI; the API clamps to 0–1) and a target color picker.
- Reports detected clothing coverage and a `mask_quality` hint: `"good"` at ≥8% coverage, otherwise `"low"` with a tip to use a closer, well-lit photo.
- **Zero external API calls** — all processing is local.

### 4. AI Try-On (Beta) — optional cloud feature

The third preview tab, **AI Try-On (Beta)**, is an optional integration with **IDM-VTON** on a Hugging Face **ZeroGPU** Space via `gradio_client`.

- Optional dependency: `gradio_client` is imported lazily, so the core app and tests work without it.
- Default Space: `yisol/IDM-VTON`; default endpoint: `/tryon`.
- Accepts a person photo plus a garment image or HTTP(S) garment URL, an optional description, and a category (`upper_body`, `lower_body`, or `dresses`).
- **Automatic 3:4 portrait padding:** the person photo is fitted into a 768×1024 canvas with LANCZOS resizing; leftover space is filled with an edge-matched median border color.
- **Post-processing:** crops back to the original photo's crop box, applies bottom-edge noise trimming (removes the bottom 6% to eliminate hallucinated waistband/hem artifacts), and encodes a quality-92 JPEG data URI.
- Handles queue, offline, timeout, missing-dependency, and invalid-input cases with clear messages instead of crashing the Flask route.
- Shared free GPU capacity can queue; typical generation takes roughly 15–40 seconds, with a default 180-second timeout.

---

## Privacy & Architecture

### Stack

- **Backend:** Flask (`app.py`) with Flask-CORS.
- **Frontend:** vanilla HTML/CSS/JavaScript (`index.html`) — no build step or framework.
- **Vision:** MediaPipe Face Landmarker and MediaPipe Image Segmenter.
- **Color math:** OpenCV, NumPy, CIELAB/CIE76 ΔE.
- **Optional cloud:** `gradio_client` + Pillow for the AI Try-On beta.

```text
Browser (vanilla HTML/JS)
        │
        ▼
Flask app.py
   ├── main.py                  face landmarks, skin hex, season logic
   ├── outfit_engine_v2.py      recommendations, curated combos, role rules
   ├── catalog_service.py       catalog matching, CIELAB scoring, combinations
   ├── size_intelligence.py     measurements, fit evaluation, 2.5D morph params
   ├── clothes_recolor.py       MediaPipe soft mask + CIELAB recolor
   └── vton_service.py          optional IDM-VTON via gradio_client
```

### Request lifecycle and cleanup

- Uploaded files are saved under `uploads/` with UUID-based names.
- Automatic temporary-file cleanup is implemented in `finally` blocks after analysis, recolor, and VTON requests, including failure paths.
- Raw uploads for `/analyze` are removed after the analysis attempt.
- A derived face crop is retained only to power the photo color preview and visual drape check. It becomes eligible for cleanup after **30 minutes**; `cleanup_old_crops()` runs on each `/analyze` request.
- **No persistent photo storage** is used: raw uploads are deleted, and derived face crops are transient.
- The browser `sessionStorage` stores only non-photo state — season, gender, category, and the selected preview tab. It never stores photos or object URLs. The **Start Over** button clears this state and reloads the page.

### Input safety

- Allowed upload types: `jpg`, `jpeg`, `png`, `webp`.
- Per-file limit: **10 MB**.
- UUID filenames; `/face_crop/<filename>` only serves files ending in `_face_crop.jpg`.
- Recolor JSON fallback rejects path traversal and validates `face_crop_url` formats.
- VTON validates person/garment files and category values before calling the Space.

### API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/` | Serves the single-page frontend |
| `POST` | `/analyze` | Multipart photo analysis; returns season, hex, confidence, recommendations, face crop URL, catalog combinations |
| `POST` | `/drape` | Refines the season from visual drape answers |
| `POST` | `/category` | Rebuilds recommendations for a season/category/gender |
| `POST` | `/catalog-outfits` | Returns catalog combinations with stylist notes |
| `POST` | `/preview-combination` | Returns 2.5D morph parameters, fit diagnostics, and cross-brand sizes |
| `POST` | `/recolor-preview` | Multipart image or JSON face-crop recolor; returns base64 JPEG, coverage, and mask quality |
| `POST` | `/vton-preview` | Optional multipart AI try-on; returns a base64 JPEG or a clear 400/503 error |
| `GET` | `/face_crop/<filename>` | Serves a temporary face crop |
| `GET` | `/health` | Returns `{"status": "running"}` |

---

## Project Structure

```text
color-analyzis/
├── app.py                         # Flask routes, upload validation, cleanup
├── main.py                        # Face landmarks, skin hex, season classification
├── clothes_recolor.py             # MediaPipe soft-mask CIELAB recoloring
├── vton_service.py                # Optional IDM-VTON / ZeroGPU integration
├── outfit_engine_v2.py            # Recommendation engine and curated combinations
├── catalog_service.py             # Catalog filtering, CIELAB matching, combinations
├── size_intelligence.py           # Measurements, fit evaluation, 2.5D morph params
├── stylist_explainer.py           # Optional Ollama stylist + deterministic fallback
├── male_season_data.py            # Men's seasonal palettes and outfit data
├── female_categories_data.py      # Women's seasonal/category outfit data
├── catalog_products.json          # Sample catalog data (136 rows / 96 unique IDs)
├── brand_size_charts.json         # 18 core + 3 drape approximate reference charts
├── index.html                     # Vanilla JS SPA and preview modal
├── download_model.py              # Downloads face_landmarker.task
├── requirements.txt
├── .gitignore
├── tests/
│   ├── test_color_engine.py
│   ├── test_catalog_and_preview.py
│   ├── test_clothes_recolor.py
│   └── test_vton_service.py
├── face_landmarker.task           # Local only; ignored by .gitignore (*.task)
└── selfie_multiclass_256x256.tflite  # Local only; ignored by .gitignore (*.tflite)
```

`uploads/`, `validation/photos/`, `*.tflite`, and `*.task` are ignored so photos and model weights are not committed.

---

## Setup & Run

### Prerequisites

- Python 3.10+ (use a MediaPipe-supported Python version if your platform lacks a wheel).
- The two MediaPipe model files described below.

### 1. Install dependencies

```bash
python -m venv .venv
```

Windows:

```powershell
.venv\Scripts\activate
```

macOS/Linux:

```bash
source .venv/bin/activate
```

Then:

```bash
pip install -r requirements.txt
```

`requirements.txt` includes Flask, Flask-CORS, OpenCV, MediaPipe, NumPy, Werkzeug, pytest, `gradio_client`, and Pillow.

### 2. Provide the local models

Both model files belong in the project root and are excluded from Git:

```text
face_landmarker.task
selfie_multiclass_256x256.tflite
```

- `face_landmarker.task` is required for face detection and skin sampling. Run:

  ```bash
  python download_model.py
  ```

  The script uses `requests`; if it is not already available, run `pip install requests` first.

- `selfie_multiclass_256x256.tflite` is required for **My Photo Color Preview** recoloring. Download the MediaPipe Selfie Multiclass model and place it in the project root.

If the `.tflite` model is missing, recoloring returns a clear “model unavailable / no clothes detected” response instead of crashing. The rest of the app still runs.

### 3. Start the server

```bash
python app.py
```

Open:

```text
http://127.0.0.1:5000
```

The development server runs with `debug=True` on port 5000.

### Optional environment variables

Set these in your shell before starting `python app.py`. Core analysis and local recoloring need no environment variables or API keys.

| Variable | Default | Description |
|---|---|---|
| `ENABLE_CLOUD_VTON` | `true` | Set to `false` to disable the optional AI Try-On endpoint. The tab remains visible; requests return a clear 503 message. |
| `VTON_SPACE_ID` | `yisol/IDM-VTON` | Hugging Face Space ID for the IDM-VTON integration. |
| `HF_TOKEN` | unset | Optional Hugging Face token for gated/private Spaces or higher quota. |
| `VTON_API_NAME` | `/tryon` | Gradio endpoint name (a leading slash is added if omitted). |
| `VTON_TIMEOUT_SECONDS` | `180` | Wall-clock timeout for the Space call; values below 5 are clamped to 5. |

Optional local stylist (disabled by default):

| Variable | Default | Description |
|---|---|---|
| `ENABLE_LLM_STYLIST` | `false` | Set to `true` to use Ollama for outfit explanations. |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server URL. |
| `OLLAMA_MODEL` | `llama3.2:3b` | Model used for stylist explanations. |
| `LLM_TIMEOUT` | `5` | Timeout in seconds before falling back to deterministic templates. |

---

## Testing & Validation

### Automated tests

```bash
pytest -q
```

The current checkout reports:

```text
267 passed
```

Coverage includes:

- All 11 seasons across male/female data and the recommendation engine.
- Season boundary logic, multi-photo weighted voting, and drape refinement.
- Catalog loading, CIELAB conversion/ΔE scoring, season filtering, and combination generation.
- Size-chart loading, body measurement estimation, fit classification, cross-brand sizes, and 2.5D morph parameters.
- Recolor mask quality, LAB darkening/lightening, fold preservation, strength clamping, and endpoint cleanup.
- VTON success, token forwarding, disabled mode, queue/timeout handling, image preparation, bottom trimming, and temp-file cleanup.
- Frontend JavaScript syntax regression checks.

### Labeled-photo validation (optional)

The optional accuracy harness is expected at `validation/run_validation.py`:

```bash
python validation/run_validation.py
```

It is intended for comparing predictions against labeled photos placed under `validation/photos/` (gitignored).

> **Current checkout note:** `validation/run_validation.py` is not present in this checkout. Add or restore the harness locally before running the command above.

---

## Troubleshooting

| Issue | Solution |
|---|---|
| `face_landmarker.task` not found | Run `python download_model.py`, or place the model in the project root. |
| Recolor says model unavailable | Download `selfie_multiclass_256x256.tflite` and place it in the project root. |
| `ModuleNotFoundError: mediapipe` | Activate the virtual environment and `pip install -r requirements.txt`; use a Python version with a MediaPipe wheel. |
| Face not detected | Use a clear, front-facing, well-lit photo without sunglasses or heavy filters. |
| AI Try-On says queue is busy / Space unavailable | Retry in a minute; free ZeroGPU capacity is shared. Set `ENABLE_CLOUD_VTON=false` to disable the feature. |
| AI Try-On times out | Increase `VTON_TIMEOUT_SECONDS` or retry when the Space is less busy. |
| Port 5000 already in use | Stop the other process or change the port in `app.py`. |
| Recolor mask quality is low | Use a closer, well-lit photo where the shirt is clearly visible. |
| Validation harness missing | Restore `validation/run_validation.py` locally; labeled photos belong in `validation/photos/` and are gitignored. |

---

## Notes and Limitations

- Seasonal color analysis is a styling aid, not a clinical or medical assessment.
- Catalog items, prices, and product URLs are **sample data**, not live inventory.
- Size charts are **approximate reference charts**; brand sizing varies.
- The 2.5D mannequin is an **approximate fit preview**.
- AI Try-On is a **beta** feature that depends on a shared external Space and network availability.
- The core analysis, recommendations, and local recoloring work without cloud services or API keys.
