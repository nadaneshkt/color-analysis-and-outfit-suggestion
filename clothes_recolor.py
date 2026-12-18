"""
clothes_recolor.py
Real-photo clothes recoloring using MediaPipe Image Segmenter (selfie_multiclass_256x256.tflite).

Uses the soft class-4 (clothes) confidence mask and CIELAB L/a/b blending so black,
white, grey, and bright garments all take the target color consistently while
preserving folds, shadows, and lighting.
"""

import os
os.environ.setdefault("GLOG_minloglevel", "2")

import cv2
import numpy as np
import base64
import colorsys
from typing import Tuple, Optional

# Lazy imports for MediaPipe (only loaded when needed)
_mp_available = False
try:
    import mediapipe as mp
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision
    _mp_available = True
except ImportError:
    _mp_available = False


class ClothesRecolorer:
    """Recolors clothes in images using MediaPipe Selfie Segmentation."""
    
    MODEL_PATH = 'selfie_multiclass_256x256.tflite'
    CLOTHES_CATEGORY = 4  # MediaPipe selfie_multiclass category for clothes
    
    def __init__(self):
        self._segmenter = None
        self._model_loaded = False
    
    def _ensure_model_loaded(self) -> bool:
        """Lazily load the MediaPipe ImageSegmenter model."""
        if self._model_loaded:
            return self._segmenter is not None
        
        if not _mp_available:
            print("MediaPipe not available")
            return False
        
        if not os.path.exists(self.MODEL_PATH):
            print(f"Model file not found: {self.MODEL_PATH}")
            return False
        
        try:
            base_options = mp_python.BaseOptions(model_asset_path=self.MODEL_PATH)
            options = vision.ImageSegmenterOptions(
                base_options=base_options,
                output_confidence_masks=True,
                output_category_mask=False,
                running_mode=vision.RunningMode.IMAGE
            )
            self._segmenter = vision.ImageSegmenter.create_from_options(options)
            self._model_loaded = True
            return True
        except Exception as e:
            print(f"Failed to load segmenter model: {e}")
            return False
    
    def _hex_to_hsv(self, hex_color: str) -> Tuple[float, float, float]:
        """Convert hex color to HSV (H: 0-1, S: 0-1, V: 0-1)."""
        hex_color = hex_color.lstrip('#')
        # Handle short hex format (e.g., #F00 -> #FF0000)
        if len(hex_color) == 3:
            hex_color = ''.join([c * 2 for c in hex_color])
        r = int(hex_color[0:2], 16) / 255.0
        g = int(hex_color[2:4], 16) / 255.0
        b = int(hex_color[4:6], 16) / 255.0
        return colorsys.rgb_to_hsv(r, g, b)
    
    def _hex_to_lab(self, hex_color: str) -> Tuple[float, float, float]:
        """Convert hex color to CIELAB (L: 0-100, a: -128 to 127, b: -128 to 127)."""
        hex_color = hex_color.lstrip('#')
        # Handle short hex format (e.g., #F00 -> #FF0000)
        if len(hex_color) == 3:
            hex_color = ''.join([c * 2 for c in hex_color])
        r = int(hex_color[0:2], 16) / 255.0
        g = int(hex_color[2:4], 16) / 255.0
        b = int(hex_color[4:6], 16) / 255.0
        
        # sRGB to XYZ (D65)
        def srgb_to_linear(c):
            if c <= 0.04045:
                return c / 12.92
            return ((c + 0.055) / 1.055) ** 2.4
        
        r_lin = srgb_to_linear(r)
        g_lin = srgb_to_linear(g)
        b_lin = srgb_to_linear(b)
        
        # sRGB to XYZ matrix (D65)
        x = 0.4124564 * r_lin + 0.3575761 * g_lin + 0.1804375 * b_lin
        y = 0.2126729 * r_lin + 0.7151522 * g_lin + 0.0721750 * b_lin
        z = 0.0193339 * r_lin + 0.1191920 * g_lin + 0.9503041 * b_lin
        
        # XYZ to Lab
        def f(t):
            if t > 0.008856:
                return t ** (1/3)
            return 7.787 * t + 16/116
        
        x_ref, y_ref, z_ref = 0.95047, 1.00000, 1.08883
        L = 116 * f(y / y_ref) - 16
        a = 500 * (f(x / x_ref) - f(y / y_ref))
        b = 200 * (f(y / y_ref) - f(z / z_ref))
        
        return L, a, b
    
    def _lab_to_rgb(self, L: float, a: float, b: float) -> Tuple[int, int, int]:
        """Convert CIELAB to sRGB (0-255)."""
        def f_inv(t):
            if t > 6/29:
                return t ** 3
            return 3 * (6/29) ** 2 * (t - 4/29)
        
        x_ref, y_ref, z_ref = 0.95047, 1.00000, 1.08883
        fy = (L + 16) / 116
        fx = a / 500 + fy
        fz = fy - b / 200
        
        x = x_ref * f_inv(fx)
        y = y_ref * f_inv(fy)
        z = z_ref * f_inv(fz)
        
        # XYZ to sRGB matrix
        r_lin =  3.2404542 * x - 1.5371385 * y - 0.4985314 * z
        g_lin = -0.9692660 * x + 1.8760108 * y + 0.0415560 * z
        b_lin =  0.0556434 * x - 0.2040259 * y + 1.0572252 * z
        
        def linear_to_srgb(c):
            if c <= 0.0031308:
                return 12.92 * c
            return 1.055 * (c ** (1/2.4)) - 0.055
        
        r = linear_to_srgb(r_lin)
        g = linear_to_srgb(g_lin)
        b = linear_to_srgb(b_lin)
        
        return (
            int(np.clip(r * 255, 0, 255)),
            int(np.clip(g * 255, 0, 255)),
            int(np.clip(b * 255, 0, 255))
        )
    
    @staticmethod
    def _mask_quality_for_ratio(clothes_ratio: float) -> str:
        """Classify mask coverage so the UI can show a helpful hint."""
        return "good" if clothes_ratio >= 0.08 else "low"

    def _recolor_lab(
        self,
        image_bgr: np.ndarray,
        soft_mask: np.ndarray,
        target_hex: str,
        strength: float = 0.85
    ) -> np.ndarray:
        """
        Blend the image toward target_hex in CIELAB using a soft 0-1 mask.

        a/b move toward the target chroma, while L is shifted around the
        garment's mean lightness. This preserves local folds/shadows and works
        consistently for black, white, grey, and bright garments.
        """
        strength = float(np.clip(strength, 0.0, 1.0))
        mask = np.clip(np.asarray(soft_mask, dtype=np.float32), 0.0, 1.0)
        if mask.ndim == 3:
            mask = mask[:, :, 0]

        target_L, target_a, target_b = self._hex_to_lab(target_hex)

        # OpenCV uint8 LAB: L is 0-255 (maps to 0-100), a/b are offset by 128.
        lab = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
        L = lab[:, :, 0] * (100.0 / 255.0)
        a = lab[:, :, 1] - 128.0
        b = lab[:, :, 2] - 128.0

        weight_sum = float(mask.sum())
        if weight_sum <= 1e-6:
            return image_bgr.copy()

        garment_mean_L = float((L * mask).sum() / weight_sum)

        # Preserve local folds as deviations from the garment mean. Damp the
        # contrast when darkening a light shirt (prevents black crush) and allow
        # a little more when lightening a dark shirt (prevents a flat result).
        deviation = L - garment_mean_L
        contrast_scale = float(
            np.clip(target_L / max(garment_mean_L, 1.0), 0.35, 1.25)
        )
        L_target_map = np.clip(
            target_L + deviation * contrast_scale, 4.0, 96.0
        )

        blend = mask * strength
        L_new = L + (L_target_map - L) * blend
        a_new = a + (target_a - a) * blend
        b_new = b + (target_b - b) * blend

        lab_new = np.empty(lab.shape, dtype=np.uint8)
        lab_new[:, :, 0] = np.clip(L_new * 255.0 / 100.0, 0, 255).astype(np.uint8)
        lab_new[:, :, 1] = np.clip(a_new + 128.0, 0, 255).astype(np.uint8)
        lab_new[:, :, 2] = np.clip(b_new + 128.0, 0, 255).astype(np.uint8)

        return cv2.cvtColor(lab_new, cv2.COLOR_LAB2BGR)

    def recolor_clothes(
        self,
        image_bgr: np.ndarray,
        target_hex: str,
        strength: float = 0.85
    ) -> Tuple[Optional[np.ndarray], float, str]:
        """
        Recolor clothes in the image toward target_hex.

        Args:
            image_bgr: Input image in BGR format (as loaded by cv2.imread)
            target_hex: Target color hex (e.g., "#FF0000")
            strength: Recoloring strength 0.0-1.0 (default 0.85)

        Returns:
            Tuple of (recolored_image_bgr, clothes_pixel_ratio, mask_quality).
            mask_quality is "good" when clothes cover >= 8% of the image,
            otherwise "low". Returns (None, 0.0, "low") if the model is
            unavailable or no clothes are found.
        """
        strength = float(np.clip(strength, 0.0, 1.0))
        if not self._ensure_model_loaded():
            return None, 0.0, "low"

        h, w = image_bgr.shape[:2]
        if max(h, w) > 1024:
            scale = 1024 / max(h, w)
            image_bgr = cv2.resize(image_bgr, (int(w * scale), int(h * scale)))
            h, w = image_bgr.shape[:2]

        rgb_frame = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)

        # Create MediaPipe image
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)

        # Run segmentation
        segmentation_result = self._segmenter.segment(mp_image)

        # Pull the soft class-4 (clothes) probability mask (0.0-1.0)
        confidence_masks = getattr(segmentation_result, 'confidence_masks', None)
        if not confidence_masks or len(confidence_masks) <= self.CLOTHES_CATEGORY:
            return None, 0.0, "low"

        clothes_prob = np.asarray(
            confidence_masks[self.CLOTHES_CATEGORY].numpy_view(),
            dtype=np.float32
        ).squeeze()
        if clothes_prob.ndim != 2:
            return None, 0.0, "low"

        # Confidence masks normally match the input size; guard against
        # model/version differences by resizing when needed.
        if clothes_prob.shape[:2] != (h, w):
            clothes_prob = cv2.resize(
                clothes_prob, (w, h), interpolation=cv2.INTER_LINEAR
            )

        clothes_prob = np.clip(clothes_prob, 0.0, 1.0)
        # Suppress very low-confidence background noise while keeping edges soft.
        clothes_prob = np.clip((clothes_prob - 0.05) / 0.95, 0.0, 1.0)

        # Small morphological close fills thin gaps and reconnects far-away
        # shirt patches without turning the mask into a hard binary region.
        kernel_size = max(3, int(round(min(h, w) * 0.01)))
        if kernel_size % 2 == 0:
            kernel_size += 1
        kernel_size = min(kernel_size, 9)
        kernel = cv2.getStructuringElement(
            cv2.MORPH_ELLIPSE, (kernel_size, kernel_size)
        )
        clothes_prob = cv2.morphologyEx(
            clothes_prob, cv2.MORPH_CLOSE, kernel
        )

        # Light Gaussian feather for soft mask edges.
        blur_size = min(15, kernel_size + 2)
        if blur_size % 2 == 0:
            blur_size += 1
        clothes_prob = cv2.GaussianBlur(
            clothes_prob, (blur_size, blur_size), 0
        )
        clothes_prob = np.clip(clothes_prob, 0.0, 1.0)

        # Coverage is the share of confidently-clothed pixels.
        clothes_ratio = float(
            np.count_nonzero(clothes_prob >= 0.5) / (h * w)
        )
        mask_quality = self._mask_quality_for_ratio(clothes_ratio)

        if clothes_ratio < 0.001:  # Less than 0.1% clothes
            return None, clothes_ratio, mask_quality

        recolored = self._recolor_lab(
            image_bgr, clothes_prob, target_hex, strength
        )

        return recolored, clothes_ratio, mask_quality
    
    def recolor_and_encode(
        self,
        image_path: str,
        target_hex: str,
        strength: float = 0.85
    ) -> Tuple[Optional[str], float, str, Optional[str]]:
        """
        Load image, recolor clothes, and return base64 JPEG.

        Returns:
            Tuple of (base64_jpeg_string, clothes_ratio, mask_quality, error_message)
            Returns (None, 0.0, "low", error_message) on failure.
        """
        if not os.path.exists(image_path):
            return None, 0.0, "low", f"Image not found: {image_path}"

        image_bgr = cv2.imread(image_path)
        if image_bgr is None:
            return None, 0.0, "low", f"Failed to load image: {image_path}"

        result, ratio, mask_quality = self.recolor_clothes(
            image_bgr, target_hex, strength
        )

        if result is None:
            return None, ratio, mask_quality, "No clothes detected or model unavailable"

        # Encode to JPEG
        _, buffer = cv2.imencode('.jpg', result, [cv2.IMWRITE_JPEG_QUALITY, 90])
        b64 = base64.b64encode(buffer).decode('utf-8')
        data_uri = f"data:image/jpeg;base64,{b64}"

        return data_uri, ratio, mask_quality, None


# Global instance for reuse
_recolorer = None

def get_recolorer() -> ClothesRecolorer:
    global _recolorer
    if _recolorer is None:
        _recolorer = ClothesRecolorer()
    return _recolorer


def recolor_clothes_api(
    image_path: str,
    target_hex: str,
    strength: float = 0.85
) -> Tuple[Optional[str], float, str, Optional[str]]:
    """Convenience function for API use."""
    recolorer = get_recolorer()
    return recolorer.recolor_and_encode(image_path, target_hex, strength)


if __name__ == "__main__":
    # Quick test
    import sys
    if len(sys.argv) >= 3:
        image_path = sys.argv[1]
        target_hex = sys.argv[2]
        strength = float(sys.argv[3]) if len(sys.argv) > 3 else 0.85
        
        result, ratio, mask_quality, error = recolor_clothes_api(
            image_path, target_hex, strength
        )
        if error:
            print(f"Error: {error}")
        else:
            print(f"Success! Clothes ratio: {ratio:.2%} (mask: {mask_quality})")
            print(f"Base64 length: {len(result)}")
            # Save for inspection
            with open('recolored_output.jpg', 'wb') as f:
                import base64
                header, data = result.split(',', 1)
                f.write(base64.b64decode(data))
            print("Saved to recolored_output.jpg")