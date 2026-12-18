import os
os.environ.setdefault("GLOG_minloglevel", "2")

from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import uuid
import time
import threading
from werkzeug.utils import secure_filename
from main import analyze, analyze_multiple_photos, refine_with_draping, get_recommendations
from stylist_explainer import explain_outfit
from catalog_service import get_all_catalog_combinations, build_catalog_combinations
from size_intelligence import (
    estimate_measurements,
    evaluate_combination_fit,
    generate_morph_params
)
from clothes_recolor import recolor_clothes_api
from vton_service import run_virtual_tryon, VALID_CATEGORIES as VTON_CATEGORIES

app = Flask(__name__)
CORS(app)

UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp'}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
CROP_TTL_SECONDS = 30 * 60  # 30 minutes


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def cleanup_old_crops():
    """Delete face crop files older than CROP_TTL_SECONDS."""
    now = time.time()
    for fname in os.listdir(UPLOAD_FOLDER):
        if fname.endswith('_face_crop.jpg'):
            fpath = os.path.join(UPLOAD_FOLDER, fname)
            try:
                if now - os.path.getmtime(fpath) > CROP_TTL_SECONDS:
                    os.remove(fpath)
            except OSError:
                pass


def cleanup_raw_uploads(image_paths):
    """Delete raw uploaded selfie files after analysis."""
    for path in image_paths:
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass


def _attach_catalog_and_stylist(result: dict, season: str, category: str, gender: str) -> dict:
    """Attach catalog combinations and stylist notes to recommendations."""
    # Get catalog combinations
    catalog_combos = build_catalog_combinations(season, category, gender, max_combinations=6)
    result["catalog_combinations"] = catalog_combos
    
    # Add stylist explanations to palette outfits
    if "recommendations" in result and "outfits" in result["recommendations"]:
        for outfit in result["recommendations"]["outfits"]:
            if "error" not in outfit:
                outfit["stylist_note"] = explain_outfit(
                    season, category, gender, outfit
                )
    
    # Add stylist notes to catalog combinations
    for combo in catalog_combos:
        if "top_item" in combo and "error" not in combo["top_item"]:
            # Create a synthetic outfit for stylist note
            synthetic_outfit = {
                "shirt": combo["top_item"].get("color_name", "Top"),
                "shirt_hex": combo["top_item"].get("primary_hex", "#000000"),
                "pant": combo["bottom_item"].get("color_name", "Bottom"),
                "pant_hex": combo["bottom_item"].get("primary_hex", "#000000"),
                "fabric": combo["top_item"].get("fabric", "Cotton"),
                "stitch": combo["top_item"].get("stitch", "Regular fit")
            }
            combo["stylist_note"] = explain_outfit(season, category, gender, synthetic_outfit)
    
    return result


@app.route('/')
def index():
    response = send_from_directory('.', 'index.html')
    # Prevent browser caching during development so latest index.html is always loaded
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response


@app.route('/analyze', methods=['POST'])
def analyze_route():
    # Run cleanup on each request (lightweight)
    cleanup_old_crops()

    files = request.files.getlist('images')
    if not files:
        return jsonify({"error": "No images uploaded"}), 400

    gender = request.form.get('gender', 'male')
    category = request.form.get('category') or ('saree' if gender == 'female' else 'formal')

    # Save all uploaded files with secure names
    image_paths = []
    for file in files:
        if not allowed_file(file.filename):
            return jsonify({"error": f"File type not allowed: {file.filename}"}), 400

        # Check file size by seeking
        file.seek(0, os.SEEK_END)
        size = file.tell()
        file.seek(0)
        if size > MAX_FILE_SIZE:
            return jsonify({"error": f"File too large: {file.filename} (max 10MB)"}), 400

        ext = file.filename.rsplit('.', 1)[1].lower()
        unique_name = f"{uuid.uuid4().hex}.{ext}"
        path = os.path.join(UPLOAD_FOLDER, unique_name)
        file.save(path)
        image_paths.append(path)

    try:
        # Single photo flow
        if len(image_paths) == 1:
            result = analyze(image_paths[0], category, gender)
        else:
            # Multiple photos — use robust multi-photo analysis
            result = analyze_multiple_photos(image_paths, category, gender)

        # Guard against analysis failures (no face, unreadable photo, etc.)
        # before indexing result["season"].
        if (
            not isinstance(result, dict)
            or result.get("error")
            or not result.get("season")
        ):
            error_message = (
                result.get("error")
                if isinstance(result, dict) and result.get("error")
                else (
                    "Could not detect a face or determine season from this photo. "
                    "Try a clearer, front-facing selfie."
                )
            )
            return jsonify({"error": error_message}), 400

        # Attach catalog combinations and stylist notes
        result = _attach_catalog_and_stylist(result, result["season"], category, gender)
    finally:
        # Always clean up raw uploaded selfies
        cleanup_raw_uploads(image_paths)

    return jsonify(result)


@app.route('/face_crop/<filename>')
def serve_face_crop(filename):
    # Only serve face crop files (security)
    if not filename.endswith('_face_crop.jpg'):
        return jsonify({"error": "Not found"}), 404
    return send_from_directory(UPLOAD_FOLDER, filename)


@app.route('/drape', methods=['POST'])
def drape_route():
    data = request.get_json()
    photo_season = data.get('photo_season')
    answers = data.get('answers', {})
    gender = data.get('gender', 'male')
    category = data.get('category') or ('saree' if gender == 'female' else 'formal')

    final_season, confidence = refine_with_draping(photo_season, answers)
    recommendations = get_recommendations(final_season, category, gender)

    # Attach catalog combinations and stylist notes
    result = {
        "season": final_season,
        "confidence": confidence,
        "recommendations": recommendations,
        "from_drape": True
    }
    result = _attach_catalog_and_stylist(result, final_season, category, gender)

    return jsonify(result)


@app.route('/category', methods=['POST'])
def category_route():
    data = request.get_json()
    season = data.get('season')
    gender = data.get('gender', 'male')
    category = data.get('category') or ('saree' if gender == 'female' else 'formal')
    recommendations = get_recommendations(season, category, gender)

    # Attach catalog combinations and stylist notes
    result = {
        "season": season,
        "category": category,
        "gender": gender,
        "recommendations": recommendations
    }
    result = _attach_catalog_and_stylist(result, season, category, gender)

    return jsonify(result)


@app.route('/catalog-outfits', methods=['POST'])
def catalog_outfits_route():
    """Direct endpoint for catalog combinations."""
    data = request.get_json()
    season = data.get('season')
    gender = data.get('gender', 'male')
    category = data.get('category') or ('saree' if gender == 'female' else 'formal')
    
    if not season:
        return jsonify({"error": "Season required"}), 400
    
    combos = build_catalog_combinations(season, category, gender, max_combinations=6)
    
    # Add stylist notes
    for combo in combos:
        if "top_item" in combo and "error" not in combo["top_item"]:
            synthetic_outfit = {
                "shirt": combo["top_item"].get("color_name", "Top"),
                "shirt_hex": combo["top_item"].get("primary_hex", "#000000"),
                "pant": combo["bottom_item"].get("color_name", "Bottom"),
                "pant_hex": combo["bottom_item"].get("primary_hex", "#000000"),
                "fabric": combo["top_item"].get("fabric", "Cotton"),
                "stitch": combo["top_item"].get("stitch", "Regular fit")
            }
            combo["stylist_note"] = explain_outfit(season, category, gender, synthetic_outfit)
    
    return jsonify({
        "season": season,
        "category": category,
        "gender": gender,
        "combinations": combos
    })


@app.route('/preview-combination', methods=['POST'])
def preview_combination_route():
    """
    Generate 2.5D preview morph parameters for a combination.
    Expected input:
    {
        "gender": "male"|"female",
        "skin_hex": "#D4A574",
        "top_item": {...},  // from catalog combination
        "bottom_item": {...},
        "top_size": "M",
        "bottom_size": "M",
        "measurements": {...},  // optional: if not provided, estimated from height/weight
        "height_cm": 175,
        "weight_kg": 70,
        "body_shape": "rectangle",
        "ease_preference": "regular"
    }
    """
    data = request.get_json()
    
    gender = data.get('gender', 'male')
    skin_hex = data.get('skin_hex', '#D4A574')
    top_item = data.get('top_item')
    bottom_item = data.get('bottom_item')
    top_size = data.get('top_size', 'M')
    bottom_size = data.get('bottom_size', 'M')
    ease_preference = data.get('ease_preference', 'regular')
    
    if not top_item or not bottom_item:
        return jsonify({"error": "top_item and bottom_item required"}), 400
    
    # Get measurements: either provided directly or estimated
    measurements = data.get('measurements')
    if not measurements:
        height_cm = data.get('height_cm', 175 if gender == 'male' else 165)
        weight_kg = data.get('weight_kg', 70 if gender == 'male' else 58)
        body_shape = data.get('body_shape', 'rectangle')
        measurements = estimate_measurements(height_cm, weight_kg, gender, body_shape)
    
    # Evaluate fit
    fit_result = evaluate_combination_fit(
        measurements, top_item, bottom_item, top_size, bottom_size, ease_preference
    )
    
    if "error" in fit_result:
        return jsonify({"error": fit_result["error"]}), 400
    
    # Generate morph parameters
    morph_params = generate_morph_params(
        measurements,
        fit_result["top_fit"],
        fit_result["bottom_fit"],
        gender,
        skin_hex
    )
    
    return jsonify({
        "morph_params": morph_params,
        "fit_diagnostics": {
            "top_fit": fit_result["top_fit"],
            "bottom_fit": fit_result["bottom_fit"],
            "overall_status": fit_result.get("overall_status", "Unknown")
        },
        "cross_brand_sizes": fit_result.get("cross_brand_sizes", {}),
        "measurements_used": measurements
    })


@app.route('/recolor-preview', methods=['POST'])
def recolor_preview_route():
    """
    Recolor clothes in a photo to a target hex color.
    
    Accepts multipart form-data:
    - image: file (jpg/jpeg/png/webp)
    - top_hex: target color hex (e.g., "#FF0000")
    - strength: float 0.0-1.0 (default 0.85)
    
    OR JSON:
    {
        "face_crop_url": "/face_crop/...",  // from /analyze response
        "top_hex": "#FF0000",
        "strength": 0.85
    }
    
    Returns:
    {
        "recolored_image": "data:image/jpeg;base64,...",
        "clothes_pixel_ratio": 0.15,
        "mask_quality": "good"  // or "low" when coverage < 8%
    }
    """
    # Handle multipart form-data (file upload)
    if 'image' in request.files:
        file = request.files['image']
        if not file or file.filename == '':
            return jsonify({"error": "No image file provided"}), 400
        
        if not allowed_file(file.filename):
            return jsonify({"error": f"File type not allowed: {file.filename}"}), 400
        
        top_hex = request.form.get('top_hex', '#FF0000')
        try:
            strength = float(request.form.get('strength', 0.85))
        except ValueError:
            strength = 0.85
        strength = max(0.0, min(1.0, strength))
        
        # Save uploaded file temporarily
        ext = file.filename.rsplit('.', 1)[1].lower()
        unique_name = f"{uuid.uuid4().hex}.{ext}"
        path = os.path.join(UPLOAD_FOLDER, unique_name)
        file.save(path)
        
        try:
            result, ratio, mask_quality, error = recolor_clothes_api(
                path, top_hex, strength
            )
            if error:
                return jsonify({"error": error}), 400

            return jsonify({
                "recolored_image": result,
                "clothes_pixel_ratio": ratio,
                "mask_quality": mask_quality
            })
        finally:
            # Always clean up temp upload
            cleanup_raw_uploads([path])
    
    # Handle JSON fallback (face_crop_url + top_hex)
    data = request.get_json(silent=True) or {}
    face_crop_url = data.get('face_crop_url')
    top_hex = data.get('top_hex', '#FF0000')
    try:
        strength = float(data.get('strength', 0.85))
    except (ValueError, TypeError):
        strength = 0.85
    strength = max(0.0, min(1.0, strength))
    
    if not face_crop_url:
        return jsonify({"error": "Either image file or face_crop_url required"}), 400
    
    # Normalize face_crop_url: handle full URL, relative path, or bare filename
    # Block path traversal attempts
    if '..' in face_crop_url or face_crop_url.startswith('/') and '//' in face_crop_url:
        return jsonify({"error": "Invalid face_crop_url format"}), 400
    
    filename = None
    if face_crop_url.startswith('http://') or face_crop_url.startswith('https://'):
        # Full URL - extract path after /face_crop/
        try:
            from urllib.parse import urlparse
            parsed = urlparse(face_crop_url)
            path_parts = parsed.path.split('/face_crop/')
            if len(path_parts) == 2:
                filename = path_parts[1].split('?')[0]  # Remove query params
        except Exception:
            pass
    elif face_crop_url.startswith('/face_crop/'):
        # Relative path
        filename = face_crop_url.split('/face_crop/')[-1].split('?')[0]
    else:
        # Assume bare filename (e.g., "abc123_face_crop.jpg")
        filename = face_crop_url.split('?')[0]
    
    if not filename or not filename.endswith('_face_crop.jpg'):
        return jsonify({"error": "Invalid face_crop_url format"}), 400
    
    # Block path traversal in filename
    if '..' in filename or '/' in filename or '\\' in filename:
        return jsonify({"error": "Invalid face_crop_url format"}), 400
    
    path = os.path.join(UPLOAD_FOLDER, filename)
    
    if not os.path.exists(path):
        return jsonify({"error": "Face crop not found"}), 404
    
    result, ratio, mask_quality, error = recolor_clothes_api(
        path, top_hex, strength
    )
    if error:
        return jsonify({"error": error}), 400

    return jsonify({
        "recolored_image": result,
        "clothes_pixel_ratio": ratio,
        "mask_quality": mask_quality
    })


@app.route('/vton-preview', methods=['POST'])
def vton_preview_route():
    """
    Generate a Cloud ZeroGPU Virtual Try-On image.

    Accepts multipart form-data:
    - person_image: file (jpg/jpeg/png/webp) [required]
    - garment_image: file (optional, preferred)
    - garment_url: http(s) garment image URL (optional fallback)
    - garment_description: text description (optional)
    - category: upper_body | lower_body | dresses (default: upper_body)

    Returns 200 with {"vton_image": "data:image/jpeg;base64,...", ...}
    or 400/503 with {"error": "..."}.
    """
    temp_paths = []
    try:
        person_file = request.files.get('person_image')
        if not person_file or person_file.filename == '':
            return jsonify({"error": "Please upload a person photo first."}), 400
        if not allowed_file(person_file.filename):
            return jsonify(
                {"error": f"File type not allowed for person image: {person_file.filename}"}
            ), 400

        category = (request.form.get('category') or 'upper_body').strip().lower()
        if category not in VTON_CATEGORIES:
            return jsonify(
                {"error": "Invalid category. Use upper_body, lower_body, or dresses."}
            ), 400

        person_ext = person_file.filename.rsplit('.', 1)[1].lower()
        person_path = os.path.join(
            UPLOAD_FOLDER, f"vton_person_{uuid.uuid4().hex}.{person_ext}"
        )
        person_file.save(person_path)
        temp_paths.append(person_path)

        garment_arg = ''
        garment_file = request.files.get('garment_image')
        garment_url = (request.form.get('garment_url') or '').strip()

        if garment_file and garment_file.filename:
            if not allowed_file(garment_file.filename):
                return jsonify(
                    {"error": f"File type not allowed for garment image: {garment_file.filename}"}
                ), 400
            garment_ext = garment_file.filename.rsplit('.', 1)[1].lower()
            garment_path = os.path.join(
                UPLOAD_FOLDER, f"vton_garment_{uuid.uuid4().hex}.{garment_ext}"
            )
            garment_file.save(garment_path)
            temp_paths.append(garment_path)
            garment_arg = garment_path
        elif garment_url:
            if not garment_url.startswith(('http://', 'https://')):
                return jsonify(
                    {"error": "garment_url must be an http(s) image URL."}
                ), 400
            garment_arg = garment_url
        else:
            return jsonify(
                {"error": "Please upload a garment image or provide a garment_url."}
            ), 400

        garment_description = (request.form.get('garment_description') or '').strip()

        result = run_virtual_tryon(
            person_path,
            garment_arg,
            garment_description,
            category
        )

        if result.get("error"):
            status_code = result.get("status_code", 503)
            if status_code not in (400, 503):
                status_code = 503
            return jsonify({"error": result["error"]}), status_code

        return jsonify({
            "vton_image": result["vton_image"],
            "space_id": result.get("space_id"),
            "status": result.get("status", "ok"),
            "category": result.get("category", category)
        })
    except Exception:
        app.logger.exception("VTON preview failed")
        return jsonify(
            {"error": "AI try-on failed unexpectedly. Please try again in a minute."}
        ), 503
    finally:
        cleanup_raw_uploads(temp_paths)


@app.route('/health', methods=['GET'])
def health():
    return jsonify({"status": "running"})


if __name__ == '__main__':
    app.run(debug=True, port=5000)