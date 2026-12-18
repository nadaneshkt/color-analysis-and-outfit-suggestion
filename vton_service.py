"""
vton_service.py
Optional Cloud ZeroGPU Virtual Try-On integration.

The feature is controlled entirely through environment variables and imports
``gradio_client`` lazily, so the core Flask app and the test suite work even
when the optional dependency is not installed.

Environment variables:
    ENABLE_CLOUD_VTON      "true"/"false" (default: "true" for local testing)
    VTON_SPACE_ID          Hugging Face Space ID (default: "yisol/IDM-VTON")
    VTON_API_NAME          Gradio endpoint name (default: "/tryon")
    VTON_TIMEOUT_SECONDS   Timeout for the Space call (default: 180)
    HF_TOKEN               Optional Hugging Face token
"""

import base64
import io
import os
import tempfile
import threading
import urllib.request
from typing import Optional, Tuple

DEFAULT_SPACE_ID = "yisol/IDM-VTON"
DEFAULT_API_NAME = "/tryon"
DEFAULT_TIMEOUT_SECONDS = 180.0
VALID_CATEGORIES = {"upper_body", "lower_body", "dresses"}

# Output canvas used to stabilize IDM-VTON framing (3:4 portrait).
CANVAS_WIDTH = 768
CANVAS_HEIGHT = 1024
DEFAULT_PADDING_COLOR = (243, 239, 233)  # soft neutral #f3efe9
DEFAULT_TRIM_BOTTOM_RATIO = 0.06


def is_vton_enabled() -> bool:
    """Return True unless ENABLE_CLOUD_VTON is explicitly disabled."""
    value = os.getenv("ENABLE_CLOUD_VTON", "true")
    return value.strip().lower() not in {"0", "false", "no", "off", ""}


def get_space_id() -> str:
    """Return the configured Hugging Face Space ID."""
    return (os.getenv("VTON_SPACE_ID") or DEFAULT_SPACE_ID).strip() or DEFAULT_SPACE_ID


def get_api_name() -> str:
    """Return the configured Gradio endpoint name (with a leading slash)."""
    value = (os.getenv("VTON_API_NAME") or DEFAULT_API_NAME).strip()
    if not value:
        return DEFAULT_API_NAME
    return value if value.startswith("/") else "/" + value


def get_timeout_seconds() -> float:
    """Return the configured Space timeout in seconds (minimum 5s)."""
    try:
        value = float(os.getenv("VTON_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS)))
    except (TypeError, ValueError):
        return DEFAULT_TIMEOUT_SECONDS
    return max(5.0, value)


def _error(
    message: str,
    code: str,
    status_code: int = 503,
    space_id: Optional[str] = None,
) -> dict:
    """Build a consistent, user-friendly error payload."""
    payload = {
        "error": message,
        "status": "error",
        "error_code": code,
        "status_code": status_code,
    }
    if space_id:
        payload["space_id"] = space_id
    return payload


def _import_gradio_client():
    """Lazily import gradio_client so it stays an optional dependency."""
    try:
        from gradio_client import Client, handle_file
    except Exception as exc:  # ImportError, but be defensive
        raise ImportError(
            "Cloud AI Try-On needs the optional 'gradio_client' package. "
            "Install it with: pip install gradio_client"
        ) from exc
    return Client, handle_file


def _sample_border_color(image) -> Tuple[int, int, int]:
    """Sample the median color of the photo's outer border for padding."""
    try:
        import numpy as np

        pixels = np.asarray(image.convert("RGB"), dtype=np.uint8)
        if pixels.ndim != 3 or pixels.size == 0:
            return DEFAULT_PADDING_COLOR
        border = np.concatenate(
            (
                pixels[0, :, :],
                pixels[-1, :, :],
                pixels[:, 0, :],
                pixels[:, -1, :],
            ),
            axis=0,
        )
        median = np.median(border, axis=0)
        return tuple(int(round(float(v))) for v in median)
    except Exception:
        return DEFAULT_PADDING_COLOR


def _prepare_person_image(path: str) -> Tuple[str, Tuple[int, int, int, int]]:
    """
    Fit a person photo inside a 768x1024 (3:4) canvas using LANCZOS.

    Any leftover space is filled with an edge-matched median border color
    (falling back to soft #f3efe9). Returns ``(temp_path, crop_box)`` where
    ``crop_box`` is ``(left, top, right, bottom)`` of the original photo on
    the canvas. The caller owns ``temp_path`` and must delete it.
    """
    from PIL import Image, ImageOps

    with Image.open(path) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")

    src_w, src_h = image.size
    if src_w <= 0 or src_h <= 0:
        raise ValueError("Invalid person image dimensions")

    scale = min(CANVAS_WIDTH / src_w, CANVAS_HEIGHT / src_h)
    new_w = max(1, min(CANVAS_WIDTH, int(round(src_w * scale))))
    new_h = max(1, min(CANVAS_HEIGHT, int(round(src_h * scale))))

    resized = image.resize((new_w, new_h), Image.Resampling.LANCZOS)
    background = _sample_border_color(image)
    canvas = Image.new("RGB", (CANVAS_WIDTH, CANVAS_HEIGHT), background)

    left = (CANVAS_WIDTH - new_w) // 2
    top = (CANVAS_HEIGHT - new_h) // 2
    right = left + new_w
    bottom = top + new_h
    canvas.paste(resized, (left, top))

    fd, temp_path = tempfile.mkstemp(prefix="vton_person_", suffix=".png")
    os.close(fd)
    try:
        canvas.save(temp_path, format="PNG")
    except Exception:
        try:
            os.remove(temp_path)
        except OSError:
            pass
        raise

    return temp_path, (left, top, right, bottom)


def _clean_vton_output(
    output_path: str,
    crop_box: Tuple[int, int, int, int],
    trim_bottom_ratio: float = DEFAULT_TRIM_BOTTOM_RATIO,
) -> Optional[str]:
    """
    Remove canvas padding and the artifact-prone bottom band from a VTON result.

    Resizes the returned image back to 768x1024 if needed, crops back to the
    original photo's ``crop_box`` so side padding disappears, trims the bottom
    ``trim_bottom_ratio`` to remove hallucinated waistband/hem noise, and
    encodes the cleaned result as a quality-92 JPEG data URI.
    """
    try:
        from PIL import Image

        with Image.open(output_path) as opened:
            image = opened.convert("RGB")

        if image.size != (CANVAS_WIDTH, CANVAS_HEIGHT):
            image = image.resize(
                (CANVAS_WIDTH, CANVAS_HEIGHT), Image.Resampling.LANCZOS
            )

        left = max(0, min(CANVAS_WIDTH - 1, int(round(crop_box[0]))))
        top = max(0, min(CANVAS_HEIGHT - 1, int(round(crop_box[1]))))
        right = max(left + 1, min(CANVAS_WIDTH, int(round(crop_box[2]))))
        bottom = max(top + 1, min(CANVAS_HEIGHT, int(round(crop_box[3]))))

        cleaned = image.crop((left, top, right, bottom))

        ratio = max(0.0, min(0.95, float(trim_bottom_ratio)))
        trim_pixels = int(round(cleaned.height * ratio))
        if trim_pixels > 0:
            new_height = max(1, cleaned.height - trim_pixels)
            cleaned = cleaned.crop((0, 0, cleaned.width, new_height))

        buffer = io.BytesIO()
        cleaned.save(buffer, format="JPEG", quality=92)
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{encoded}"
    except Exception:
        return None


def _call_with_timeout(fn, timeout_seconds: float):
    """
    Run fn() in a daemon thread and enforce a wall-clock timeout.

    gradio_client does not expose a per-call timeout on every version, so a
    daemon thread keeps the Flask request from hanging indefinitely.
    """
    holder = {}

    def worker():
        try:
            holder["result"] = fn()
        except BaseException as exc:  # surfaced below in the caller
            holder["error"] = exc

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join(timeout_seconds)

    if thread.is_alive():
        raise TimeoutError(
            f"AI try-on timed out after {timeout_seconds:.0f} seconds"
        )
    if "error" in holder:
        raise holder["error"]
    return holder.get("result")


def _friendly_error(exc: Exception) -> Tuple[str, str]:
    """Map low-level Gradio/network errors to clear user-facing messages."""
    message = str(exc) or exc.__class__.__name__
    lowered = message.lower()

    if isinstance(exc, TimeoutError) or "timeout" in lowered or "timed out" in lowered:
        return (
            "The AI try-on request timed out. The free ZeroGPU queue may be busy "
            "— please try again in a minute.",
            "timeout",
        )

    if any(
        marker in lowered
        for marker in ("queue", "queued", "rate limit", "too many requests", "429", "busy")
    ):
        return (
            "The free ZeroGPU queue is busy right now. Please wait a minute and try again.",
            "busy",
        )

    if any(
        marker in lowered
        for marker in (
            "sleep",
            "offline",
            "unavailable",
            "not running",
            "loading",
            "no space",
            "404",
            "503",
            "connect",
        )
    ):
        return (
            "The AI try-on Space is asleep or temporarily unavailable. "
            "Please try again in a few minutes.",
            "space_unavailable",
        )

    if any(
        marker in lowered
        for marker in ("garment", "invalid file", "unsupported", "could not process")
    ):
        return (
            "The garment or person image could not be processed. Use a clear, "
            "well-lit garment photo and a front-facing full-body photo.",
            "invalid_input",
        )

    return (
        "AI try-on could not be generated right now. Please try again with a "
        "clear, full-body photo and a garment image.",
        "generation_failed",
    )


def _predict_tryon(
    client,
    handle_file,
    person_image_path: str,
    garment_image_path_or_url: str,
    garment_description: str,
    category: str,
    api_name: str,
):
    """
    Call the Space using the common IDM-VTON/Kolors signature.

    A minimal (person, garment, description) fallback keeps the integration
    usable with public Spaces that expose a simpler endpoint.
    """
    person_arg = handle_file(person_image_path) if handle_file else person_image_path
    garment_arg = (
        handle_file(garment_image_path_or_url)
        if handle_file
        else garment_image_path_or_url
    )

    # IDM-VTON exposes an ImageEditor input for the person image.
    editor_arg = {
        "background": person_arg,
        "layers": [],
        "composite": None,
    }

    try:
        return client.predict(
            editor_arg,
            garment_arg,
            garment_description,
            True,   # auto-generate mask
            False,  # do not auto-crop
            30,     # denoise steps
            42,     # seed
            api_name=api_name,
        )
    except TypeError:
        # Some Spaces expose a simpler three-argument endpoint.
        return client.predict(
            person_arg,
            garment_arg,
            garment_description,
            api_name=api_name,
        )
    except Exception as exc:
        lowered = str(exc).lower()
        signature_markers = (
            "positional",
            "argument",
            "parameter",
            "unexpected keyword",
            "incompatible",
            "expected",
        )
        if any(marker in lowered for marker in signature_markers):
            return client.predict(
                person_arg,
                garment_arg,
                garment_description,
                api_name=api_name,
            )
        raise


def _find_output_source(value):
    """Find a usable image path/URL in the nested Gradio response."""
    if value is None:
        return None

    if isinstance(value, str):
        candidate = value.strip()
        if candidate.startswith(("http://", "https://")) or os.path.exists(candidate):
            return candidate
        return None

    if isinstance(value, (list, tuple)):
        for item in value:
            found = _find_output_source(item)
            if found:
                return found
        return None

    if isinstance(value, dict):
        for key in ("path", "url", "image", "value", "data", "name"):
            if key in value:
                found = _find_output_source(value[key])
                if found:
                    return found
        for item in value.values():
            found = _find_output_source(item)
            if found:
                return found
        return None

    # PIL Image (or similar) returned by a custom Space.
    if hasattr(value, "save"):
        import tempfile

        fd, path = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        value.save(path)
        return path

    return None


def _encode_output_to_data_uri(value) -> Optional[str]:
    """Convert a Gradio file/path/URL result into a JPEG data URI."""
    source = _find_output_source(value)
    if not source:
        return None

    try:
        import cv2
        import numpy as np

        if source.startswith(("http://", "https://")):
            with urllib.request.urlopen(source, timeout=30) as response:
                raw = response.read()
            image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        else:
            image = cv2.imread(source)

        if image is None:
            return None

        ok, buffer = cv2.imencode(
            ".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90]
        )
        if not ok:
            return None

        encoded = base64.b64encode(buffer.tobytes()).decode("ascii")
        return f"data:image/jpeg;base64,{encoded}"
    except Exception:
        return None


def run_virtual_tryon(
    person_image_path: str,
    garment_image_path_or_url: str,
    garment_description: str = "",
    category: str = "upper_body",
) -> dict:
    """
    Generate a virtual try-on image through the configured ZeroGPU Space.

    Returns a dict with ``vton_image`` on success, or an ``error`` plus a
    ``status_code`` hint on failure. This function never raises for expected
    queue/offline/timeout conditions, so Flask routes cannot 500 on it.
    """
    space_id = get_space_id()

    if not is_vton_enabled():
        return _error(
            "Cloud AI Try-On is currently disabled. Set ENABLE_CLOUD_VTON=true "
            "to enable this optional feature.",
            "disabled",
            503,
            space_id,
        )

    if not person_image_path or not os.path.exists(person_image_path):
        return _error(
            "Please upload a clear, front-facing person photo first.",
            "invalid_input",
            400,
            space_id,
        )

    garment = (garment_image_path_or_url or "").strip()
    if not garment:
        return _error(
            "Please upload a garment photo (flat-lay or product image) first.",
            "invalid_input",
            400,
            space_id,
        )
    if not (
        garment.startswith(("http://", "https://")) or os.path.exists(garment)
    ):
        return _error(
            "The garment image could not be found. Upload a JPG/PNG or use a "
            "valid image URL.",
            "invalid_input",
            400,
            space_id,
        )

    category = (category or "upper_body").strip().lower()
    if category not in VALID_CATEGORIES:
        category = "upper_body"

    description = (garment_description or "").strip() or "a garment"

    try:
        Client, handle_file = _import_gradio_client()
    except ImportError as exc:
        return _error(str(exc), "missing_dependency", 503, space_id)

    try:
        prepared_person_path, crop_box = _prepare_person_image(person_image_path)
    except Exception:
        return _error(
            "The uploaded person photo could not be read. Please upload a clear "
            "JPG or PNG photo.",
            "invalid_input",
            400,
            space_id,
        )

    hf_token = os.getenv("HF_TOKEN") or None
    api_name = get_api_name()
    timeout_seconds = get_timeout_seconds()

    try:
        def call_space():
            try:
                client = Client(space_id, token=hf_token) if hf_token else Client(space_id)
            except TypeError:
                # Older gradio_client releases used hf_token=.
                client = (
                    Client(space_id, hf_token=hf_token)
                    if hf_token
                    else Client(space_id)
                )
            return _predict_tryon(
                client,
                handle_file,
                prepared_person_path,
                garment,
                description,
                category,
                api_name,
            )

        try:
            output = _call_with_timeout(call_space, timeout_seconds)
        except Exception as exc:
            message, code = _friendly_error(exc)
            return _error(message, code, 503, space_id)
    finally:
        try:
            if prepared_person_path and os.path.exists(prepared_person_path):
                os.remove(prepared_person_path)
        except OSError:
            pass

    source = _find_output_source(output)
    if not source:
        return _error(
            "The AI try-on Space returned an unreadable image. Please try again.",
            "generation_failed",
            503,
            space_id,
        )

    temp_output_path = None
    try:
        if source.startswith(("http://", "https://")):
            fd, temp_output_path = tempfile.mkstemp(
                prefix="vton_output_", suffix=".png"
            )
            os.close(fd)
            with urllib.request.urlopen(source, timeout=30) as response:
                with open(temp_output_path, "wb") as output_file:
                    output_file.write(response.read())
            output_path = temp_output_path
        else:
            output_path = source

        data_uri = _clean_vton_output(
            output_path, crop_box, DEFAULT_TRIM_BOTTOM_RATIO
        )
    except Exception:
        data_uri = None
    finally:
        if temp_output_path:
            try:
                if os.path.exists(temp_output_path):
                    os.remove(temp_output_path)
            except OSError:
                pass

    if not data_uri:
        return _error(
            "The AI try-on Space returned an unreadable image. Please try again.",
            "generation_failed",
            503,
            space_id,
        )

    return {
        "vton_image": data_uri,
        "space_id": space_id,
        "status": "ok",
        "category": category,
    }
