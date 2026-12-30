
"""Camera capture and local multimodal image analysis for Spidy."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import cv2
import ollama
import numpy as np


VISION_MODEL = os.environ.get("SPIDY_VISION_MODEL", "qwen2.5vl:3b")
PROJECT_FOLDER = Path(__file__).resolve().parent
CAPTURE_FILE = PROJECT_FOLDER / "spidy_vision_capture.jpg"

MAX_IMAGE_EDGE = 1280

# Automatic low-light enhancement settings
LOW_LIGHT_THRESHOLD = 75.0
LOW_LIGHT_ALPHA = 1.8
LOW_LIGHT_BETA = 35


def capture_camera_image(camera_index: int = 0, warmup_frames: int = 6):
    """Capture one settled camera frame without opening a separate window."""
    camera = None

    try:
        camera = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)

        if not camera.isOpened():
            camera.release()
            camera = cv2.VideoCapture(camera_index)

        if not camera.isOpened():
            return None, "Camera open nahi ho pa raha. Check karo camera busy to nahi hai."

        camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

        frame = None

        for _ in range(max(1, warmup_frames)):
            success, latest = camera.read()

            if not success or latest is None:
                return None, "Camera se image read nahi ho pa rahi."

            frame = latest

        return frame.copy(), None

    except Exception as error:
        print("[SPIDY VISION CAMERA ERROR]", error)
        return None, f"Camera capture mein problem hui: {error}"

    finally:
        if camera is not None:
            camera.release()


def _enhance_low_light(image):
    """Automatically improve brightness only when an image is too dark."""
    brightness = float(np.mean(image))

    if brightness < LOW_LIGHT_THRESHOLD:
        print(
            f"[SPIDY VISION] Low light detected: {brightness:.2f}. "
            "Applying automatic brightness enhancement."
        )

        image = cv2.convertScaleAbs(
            image,
            alpha=LOW_LIGHT_ALPHA,
            beta=LOW_LIGHT_BETA,
        )

    return image


def _prepare_image(image):
    """Validate, resize and enhance an image before analysis."""
    if image is None or not hasattr(image, "shape") or len(image.shape) < 2:
        raise ValueError("Image available nahi hai.")

    height, width = image.shape[:2]
    longest_edge = max(height, width)

    if longest_edge > MAX_IMAGE_EDGE:
        scale = MAX_IMAGE_EDGE / float(longest_edge)

        image = cv2.resize(
            image,
            (max(1, int(width * scale)), max(1, int(height * scale))),
            interpolation=cv2.INTER_AREA,
        )

    image = _enhance_low_light(image)

    return image


def _response_text(response: Any) -> str:
    if isinstance(response, dict):
        message = response.get("message", {})

        if isinstance(message, dict):
            return str(message.get("content", "")).strip()

    try:
        return str(response.message.content).strip()
    except Exception:
        return ""


def analyze_image(
    image,
    prompt: str = "Describe what you see in this image.",
    model: str | None = None,
):
    """Save and analyze one image with Spidy's local Ollama vision model."""

    if image is None:
        return "Image available nahi hai."

    active_model = (model or VISION_MODEL).strip()
    user_prompt = str(
        prompt or "Describe what you see in this image."
    ).strip()

    temporary_file = None

    try:
        image = _prepare_image(image)

        CAPTURE_FILE.parent.mkdir(parents=True, exist_ok=True)

        temporary_file = CAPTURE_FILE.with_name(
            CAPTURE_FILE.stem + ".tmp.jpg"
        )

        saved = cv2.imwrite(
            str(temporary_file),
            image,
            [int(cv2.IMWRITE_JPEG_QUALITY), 88],
        )

        if (
            not saved
            or not temporary_file.exists()
            or temporary_file.stat().st_size == 0
        ):
            return "Captured image save nahi ho paayi."

        temporary_file.replace(CAPTURE_FILE)

        vision_instructions = (
            "You are Spidy Vision, a careful visual assistant. "
            "Inspect the attached image itself. "
            "Answer the user's question directly and in the language used by the user. "
            "For Hinglish written in Roman letters, reply naturally in Hinglish. "
            "Describe concrete visible details and spatial positions. "
            "Read text only when it is legible. "
            "Give counts only when you can distinguish the objects confidently. "
            "Say when a detail is unclear. "
            "Do not guess private identity, intent, or emotions from appearance. "
            "Keep a normal answer concise; use short bullets when the user asks "
            "for several details."
            "\n\nUser question: "
            + user_prompt
        )

        response = ollama.chat(
            model=active_model,
            messages=[
                {
                    "role": "user",
                    "content": vision_instructions,
                    "images": [str(CAPTURE_FILE)],
                }
            ],
            options={
                "temperature": 0.15,
                "num_predict": 450,
            },
        )

        answer = _response_text(response)

        if not answer:
            return "Vision model ne khaali response diya. Ek baar phir try karo."

        return answer

    except ValueError as error:
        return str(error)

    except Exception as error:
        print("[SPIDY VISION ERROR]", error)

        error_text = str(error).casefold()

        if "not found" in error_text or "pull" in error_text:
            return (
                f"Vision model '{active_model}' nahi mila. Pehle Ollama mein "
                f"`ollama pull {active_model}` chalao."
            )

        return (
            "Vision AI se connect nahi ho pa raha. Ollama chalu hai aur "
            f"'{active_model}' model installed hai, yeh check karo."
        )

    finally:
        if temporary_file is not None:
            try:
                temporary_file.unlink(missing_ok=True)
            except OSError:
                pass


def analyze_camera(
    prompt: str = "Describe what you see in this image.",
    camera_index: int = 0,
):
    """Capture a single camera frame and analyze it."""

    image, error = capture_camera_image(camera_index=camera_index)

    if error:
        return error

    return analyze_image(image=image, prompt=prompt)


def capture_screen_image():
    """Capture one desktop snapshot after an explicit user request."""

    try:
        from PIL import ImageGrab

        try:
            screenshot = ImageGrab.grab(all_screens=True)
        except TypeError:
            screenshot = ImageGrab.grab()

        rgb = np.asarray(screenshot.convert("RGB"))

        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), None

    except Exception as error:
        print("[SPIDY VISION SCREEN ERROR]", error)
        return None, f"Screen capture mein problem hui: {error}"


def analyze_screen(
    prompt: str = "Describe what you see on the screen.",
):
    """Capture and analyze one desktop frame; never a continuous watcher."""

    image, error = capture_screen_image()

    if error:
        return error

    return analyze_image(image=image, prompt=prompt)


if __name__ == "__main__":
    question = input("What should Spidy look for? ").strip()

    print(
        analyze_camera(
            question or "Describe what you see in this image."
        )
    )
