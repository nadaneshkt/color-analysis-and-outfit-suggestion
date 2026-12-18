import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import numpy as np
from collections import Counter
import os
import uuid

from outfit_engine_v2 import get_recommendations


def normalize_lighting(rgb_frame):
    # Grey world assumption — neutralize color cast
    # Average of each channel should be equal in neutral lighting
    avg_r = np.mean(rgb_frame[:, :, 0])
    avg_g = np.mean(rgb_frame[:, :, 1])
    avg_b = np.mean(rgb_frame[:, :, 2])
    avg_grey = (avg_r + avg_g + avg_b) / 3

    # Scale each channel to remove color cast
    scale_r = avg_grey / avg_r if avg_r > 0 else 1
    scale_g = avg_grey / avg_g if avg_g > 0 else 1
    scale_b = avg_grey / avg_b if avg_b > 0 else 1

    normalized = rgb_frame.copy().astype(float)
    normalized[:, :, 0] = np.clip(normalized[:, :, 0] * scale_r, 0, 255)
    normalized[:, :, 1] = np.clip(normalized[:, :, 1] * scale_g, 0, 255)
    normalized[:, :, 2] = np.clip(normalized[:, :, 2] * scale_b, 0, 255)

    return normalized.astype(np.uint8)


def extract_robust_hex(image_path):
    img = cv2.imread(image_path)
    if img is None:
        return None, None

    h, w = img.shape[:2]
    if w > 1000:
        scale = 1000 / w
        img = cv2.resize(img, (1000, int(h * scale)))
    h, w = img.shape[:2]
    rgb_frame = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    rgb_frame = normalize_lighting(rgb_frame)
    rgb_frame = correct_exposure(rgb_frame)
    base_options = python.BaseOptions(model_asset_path='face_landmarker.task')
    options = vision.FaceLandmarkerOptions(
        base_options=base_options,
        num_faces=1,
        min_face_detection_confidence=0.3,
        min_face_presence_confidence=0.3
    )

    with vision.FaceLandmarker.create_from_options(options) as landmarker:
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        detection_result = landmarker.detect(mp_image)

        if not detection_result.face_landmarks:
            return None, None

        landmarks = detection_result.face_landmarks[0]

        # Sample from 5 different face regions
        sample_regions = {
            "forehead":    [10, 67, 69, 104, 108, 151],
            "left_cheek":  [205, 206, 207, 187, 123],
            "right_cheek": [425, 426, 427, 411, 352],
            "nose_bridge": [6, 197, 195, 5],
            "chin":        [152, 377, 396, 148],
        }

        region_hexes = []

        for region_name, indices in sample_regions.items():
            pixels = []
            for idx in indices:
                lm = landmarks[idx]
                x, y = int(lm.x * w), int(lm.y * h)
                region = rgb_frame[max(0, y - 2):y + 3, max(0, x - 2):x + 3]
                if region.size > 0:
                    pixels.extend(region.reshape(-1, 3).tolist())

            if pixels:
                avg = [int(sum(c) / len(pixels)) for c in zip(*pixels)]
                hex_val = '#{:02X}{:02X}{:02X}'.format(avg[0], avg[1], avg[2])
                region_hexes.append((region_name, hex_val, avg))
                print(f"  {region_name}: {hex_val}")

        # Remove outliers and average
        final_hex, face_rgb = get_representative_hex(region_hexes)
        print(f"Averaged hex: {final_hex}")

        # Save face crop with unique name
        fx = max(0, int(landmarks[234].x * w) - 10)
        fy = max(0, int(landmarks[10].y * h) - 20)
        fw = min(w, int(landmarks[454].x * w) + 10) - fx
        fh = min(h, int(landmarks[152].y * h) + 20) - fy
        face_crop = cv2.cvtColor(
            rgb_frame[fy:fy + fh, fx:fx + fw],
            cv2.COLOR_RGB2BGR
        )
        crop_filename = f"{uuid.uuid4().hex}_face_crop.jpg"
        crop_path = os.path.join('uploads', crop_filename)
        cv2.imwrite(crop_path, face_crop)

        return final_hex, crop_filename


def get_representative_hex(region_hexes):
    # Convert all hex samples to HSV
    # Find the sample closest to the median HUE
    # That's your representative skin tone — not average

    import colorsys

    all_rgb = [data[2] for data in region_hexes]

    # Convert to HSV
    hsv_values = []
    for r, g, b in all_rgb:
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        hsv_values.append((h, s, v))

    # Find median hue — most representative skin tone
    hues = [h for h, s, v in hsv_values]
    median_hue = sorted(hues)[len(hues) // 2]

    # Find the RGB sample closest to median hue
    closest_idx = min(
        range(len(hues)),
        key=lambda i: abs(hues[i] - median_hue)
    )

    r, g, b = all_rgb[closest_idx]
    region_name = region_hexes[closest_idx][0]
    hex_color = '#{:02X}{:02X}{:02X}'.format(r, g, b)

    print(f"Representative region: {region_name} → {hex_color}")
    return hex_color, [r, g, b]


def analyze_multiple_photos(image_paths, category="formal", gender="male"):
    all_seasons = []
    all_hexes = []
    face_crop_paths = []

    for path in image_paths:
        print(f"\nProcessing: {path}")
        hex_color, face_crop_path = extract_robust_hex(path)
        if not hex_color:
            print(f"  No face detected — skipping")
            continue
        all_hexes.append(hex_color)
        face_crop_paths.append(face_crop_path)
        season = refine_season(hex_color, "")
        all_seasons.append(season)
        print(f"  Hex: {hex_color} → Season: {season}")

    if not all_seasons:
        return {"error": "No faces detected in any photo"}

    # Single function handles all voting logic
    final_season, confidence, confidence_pct = get_season_confidence(
        all_seasons, all_hexes
    )

    # Representative hex from all stable photos
    all_regions = [(f"photo_{i}", h, [
        int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)
    ]) for i, h in enumerate(all_hexes)]

    final_hex, _ = get_representative_hex(all_regions)
    recommendations = get_recommendations(final_season, category, gender)

    # Return first face crop for draping
    face_crop_url = f"/face_crop/{face_crop_paths[0]}" if face_crop_paths else None

    return {
        "hex": final_hex,
        "season": final_season,
        "confidence": confidence,
        "confidence_pct": confidence_pct,
        "votes": dict(Counter(all_seasons)),
        "photos_used": len(all_seasons),
        "photos_total": len(image_paths),
        "recommendations": recommendations,
        "face_crop_url": face_crop_url
    }


def correct_exposure(rgb_frame):
    # Calculate actual brightness
    luminance_map = (0.299 * rgb_frame[:, :, 0] +
                     0.587 * rgb_frame[:, :, 1] +
                     0.114 * rgb_frame[:, :, 2])

    avg_luminance = np.mean(luminance_map)

    # Target luminance for accurate skin reading — 115 is neutral
    target = 115.0

    if avg_luminance < 1:
        return rgb_frame

    # Scale factor to bring image to target brightness
    scale = target / avg_luminance

    # Only correct if significantly off — don't touch good photos
    if 0.85 < scale < 1.15:
        print(f"  Exposure OK (avg_lum={avg_luminance:.0f}) — no correction")
        return rgb_frame

    # Clip scale to avoid over-correction
    scale = max(0.5, min(scale, 1.8))

    corrected = np.clip(rgb_frame.astype(float) * scale, 0, 255)
    print(f"  Exposure corrected: {avg_luminance:.0f} → {avg_luminance * scale:.0f} (scale={scale:.2f})")
    return corrected.astype(np.uint8)


def refine_season(hex_color, llama_season):
    hex_clean = hex_color.lstrip('#')
    r = int(hex_clean[0:2], 16)
    g = int(hex_clean[2:4], 16)
    b = int(hex_clean[4:6], 16)

    total = r + g + b
    if total == 0:
        return "True Autumn"

    # Ratios — lighting invariant
    r_ratio = r / total
    g_ratio = g / total
    b_ratio = b / total

    # Luminance — depth of skin tone
    luminance = 0.299 * r + 0.587 * g + 0.114 * b

    # Warmth from ratios — more stable than absolute warm_score
    warmth = r_ratio - b_ratio  # positive = warm, negative = cool

    print(f"R:{r_ratio:.3f} G:{g_ratio:.3f} B:{b_ratio:.3f} | Warmth:{warmth:.3f} | Lum:{luminance:.1f}")

    if warmth > 0.08:
        if luminance < 90:
            return "Deep Autumn"
        elif luminance < 160:
            return "True Autumn"    # widened this range
        elif luminance < 195:
            return "Soft Autumn"    # widened this range
        else:
            return "True Spring"    # now harder to reach

    elif warmth < 0.02:         # COOL
        if luminance < 90:
            return "Deep Winter"
        elif luminance < 125:
            return "True Winter"
        elif luminance < 160:
            return "True Summer"
        else:
            return "Light Summer"

    else:                       # NEUTRAL (0.02 to 0.08)
        if luminance < 90:
            return "Dark Autumn"
        elif luminance < 125:
            return "Soft Autumn"
        elif luminance < 160:
            return "Soft Summer"
        else:
            return "Light Spring"


def get_season_confidence(all_seasons, all_hexes):
    from collections import Counter

    luminances = []
    for h in all_hexes:
        r, g, b = int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)
        luminances.append(0.299 * r + 0.587 * g + 0.114 * b)

    median_lum = sorted(luminances)[len(luminances) // 2]

    # Weight each photo instead of discarding
    weighted_seasons = []
    for season, lum in zip(all_seasons, luminances):
        deviation = abs(lum - median_lum) / median_lum

        if deviation < 0.15:
            weight = 3      # very stable photo — count 3 times
        elif deviation < 0.30:
            weight = 2      # acceptable photo — count 2 times
        else:
            weight = 1      # poor lighting — count once, not zero

        weighted_seasons.extend([season] * weight)
        print(f"  {season} (lum={lum:.0f}, weight={weight})")

    votes = Counter(weighted_seasons)
    final_season = votes.most_common(1)[0][0]
    top_count = votes.most_common(1)[0][1]
    confidence_pct = int((top_count / len(weighted_seasons)) * 100)

    if confidence_pct >= 75:
        confidence = "High"
    elif confidence_pct >= 50:
        confidence = "Medium"
    else:
        confidence = "Low"

    print(f"Weighted votes: {dict(votes)}")
    print(f"Final: {final_season} ({confidence} — {confidence_pct}%)")
    return final_season, confidence, confidence_pct


def analyze(image_path, category="formal", gender="male"):
    print(f"\n--- Step 1: Extract forehead hex ---")
    hex_color, face_crop_path = extract_robust_hex(image_path)
    if not hex_color:
        return {"error": "Face not detected"}
    print(f"Hex: {hex_color}")

    print(f"\n--- Step 2: Classify season from pixel ratios ---")
    season = refine_season(hex_color, "")
    print(f"Season: {season}")

    print(f"\n--- Step 3: Get outfit recommendations ---")
    recommendations = get_recommendations(season, category, gender)

    face_crop_url = f"/face_crop/{face_crop_path}" if face_crop_path else None

    return {
        "hex": hex_color,
        "season": season,
        "confidence": "Medium",
        "recommendations": recommendations,
        "face_crop_url": face_crop_url
    }


def derive_season_from_drape_only(answers):
    warmth = answers.get("warmth", "warm")
    depth = answers.get("depth", "dark")
    clarity = answers.get("clarity", "muted")
    final = answers.get("final", "autumn")

    if warmth == "warm":
        if depth == "dark":
            return "Deep Autumn"
        elif clarity == "muted":
            return "True Autumn" if final == "autumn" else "Soft Autumn"
        else:
            return "True Spring"
    else:
        if depth == "dark":
            return "Deep Winter"
        elif clarity == "muted":
            return "True Summer"
        else:
            return "Light Summer"


def refine_with_draping(photo_season, answers):
    pure_drape = derive_season_from_drape_only(answers)
    print(f"Pure drape: {pure_drape} | Photo: {photo_season}")

    warm_seasons = {"Deep Autumn", "True Autumn", "Soft Autumn",
                    "Dark Autumn", "True Spring", "Light Spring"}

    photo_family = "warm" if photo_season in warm_seasons else "cool"
    drape_family = "warm" if pure_drape in warm_seasons else "cool"

    # Different families — photo wins completely
    if photo_family != drape_family:
        print(f"Family mismatch — trusting photo: {photo_season}")
        return photo_season, "Medium"

    # Same family — check how far apart they are
    season_order = [
        "Deep Autumn", "True Autumn", "Soft Autumn",
        "True Spring", "Light Spring",
        "Deep Winter", "True Winter", "True Summer",
        "Soft Summer", "Light Summer"
    ]

    try:
        photo_idx = season_order.index(photo_season)
        drape_idx = season_order.index(pure_drape)
        distance = abs(photo_idx - drape_idx)
    except ValueError:
        return photo_season, "Medium"

    if distance == 0:
        # Full agreement
        return photo_season, "High"
    elif distance == 1:
        # One step away — draping refines
        return pure_drape, "Medium"
    else:
        # More than one step — photo is more reliable, ignore draping
        print(f"Drape too far from photo ({distance} steps) — trusting photo")
        return photo_season, "Medium"


if __name__ == "__main__":
    IMAGE_PATH = r"C:\Users\HP\new project\testpic2.jpeg"
    CATEGORY = "casual"

    result = analyze(IMAGE_PATH, CATEGORY)

    if "error" in result:
        print(f"\nERROR: {result['error']}")
    else:
        print(f"\n========== FINAL RESULTS ==========")
        print(f"Skin hex:   {result['hex']}")
        print(f"Season:     {result['season']} ({result['confidence']} confidence)")
        print(f"\nCategory: {CATEGORY.upper()}")
        print(f"------------------------------------")
        for i, outfit in enumerate(result['recommendations']['outfits'], 1):
            print(f"\nOutfit {i}: {outfit['shirt']} + {outfit['pant']}")
            print(f"  Accessory : {outfit['accessory']}")
            print(f"  Fabric    : {outfit['fabric']}")
            print(f"  Fit       : {outfit['stitch']}")
            print(f"  Why       : {outfit['why']}")