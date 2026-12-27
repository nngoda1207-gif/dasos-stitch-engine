"""Vision providers.

LocalCVProvider  : always available. Computer vision only. No AI model is involved.
AnthropicProvider: optional. Reads ANTHROPIC_API_KEY from the environment. Without the key it
                   reports itself unavailable and never produces output. Keys are never stored
                   in the code or in the project files.

The AI provider only refines names, stitch-type suggestions, angles and notes for regions the
local analysis found. See schema.validate_ai_refinement.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import urllib.error
import urllib.request
from abc import ABC, abstractmethod

from PIL import Image

from dasos_engine.analysis.schema import AIOutputError

ANTHROPIC_ENDPOINT = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
DEFAULT_MODEL = "claude-sonnet-5-6"
MAX_AI_IMAGE_DIM = 1024


class ProviderError(RuntimeError):
    """The provider could not answer (network, HTTP error, timeout, bad response)."""


class VisionProvider(ABC):
    name: str
    ai_connected: bool

    @abstractmethod
    def status(self) -> dict: ...


class LocalCVProvider(VisionProvider):
    name = "local-cv"
    ai_connected = False

    def status(self) -> dict:
        return {"name": self.name, "label": "Local image analysis (no AI model)", "ai_connected": False,
                "available": True,
                "message": "Runs on this computer. Colours, regions, widths and angles are measured from pixels. "
                           "No AI model is used."}

    def describe(self) -> dict:
        return {"name": self.name, "label": "Local image analysis (no AI model)", "ai_connected": False}


class AnthropicProvider(VisionProvider):
    name = "anthropic"
    ai_connected = True

    def __init__(self, model: str | None = None, timeout: float = 60.0) -> None:
        self.model = model or os.environ.get("DASOS_AI_MODEL", DEFAULT_MODEL)
        self.timeout = timeout

    @staticmethod
    def api_key() -> str | None:
        key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        return key or None

    def status(self) -> dict:
        if not self.api_key():
            return {"name": self.name, "label": "AI analysis", "ai_connected": False, "available": False,
                    "message": "AI analysis is not connected yet. Set the ANTHROPIC_API_KEY environment "
                               "variable on the computer running the server, then restart it."}
        return {"name": self.name, "label": f"AI analysis ({self.model})", "ai_connected": True,
                "available": True, "message": "AI model connected. Names and suggestions come from the model; "
                                              "geometry and colours are measured locally."}

    def describe(self) -> dict:
        return {"name": self.name, "label": f"AI analysis ({self.model})", "ai_connected": True}


def prepare_ai_image(image_bytes: bytes) -> tuple[str, str]:
    """Downscale for the model and return (base64, media_type)."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        img = img.convert("RGB")
        if max(img.size) > MAX_AI_IMAGE_DIM:
            s = MAX_AI_IMAGE_DIM / max(img.size)
            img = img.resize((round(img.size[0] * s), round(img.size[1] * s)), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii"), "image/png"


def build_prompt(region_table: list[dict]) -> str:
    rows = "\n".join(
        f"- id {r['id']}: colour {r['colour_hex']}, area {r['area_mm2']} mm2, width {r['width_mm']} mm, "
        f"length {r['length_mm']} mm, local suggestion {r['stitch_type']}, "
        f"position (x,y mm) {r['centroid_mm']}"
        for r in region_table)
    return (
        "You are assisting an embroidery digitizer. The image is artwork to be embroidered. "
        "The regions below were found by computer vision; use the ids exactly as given.\n\n"
        f"Regions:\n{rows}\n\n"
        "For each region, judge what it depicts and suggest how a digitizer would stitch it. "
        "Allowed stitch_type values: running, satin, fill, zigzag, bean. Give angle_deg as a number "
        "between -180 and 180 in design coordinates (0 = horizontal right, 90 = up), following the "
        "direction of the subject (for example hair strands, leaf veins, lettering baseline). "
        "Also list short observations about gradients, fine details and fabric-sensitive areas.\n\n"
        "Reply with ONLY a JSON object, no prose, no markdown fences, in this shape:\n"
        '{"regions": [{"id": "r01", "name": "short name", "stitch_type": "fill", '
        '"angle_deg": 30, "notes": "one sentence"}], "observations": ["..."]}'
    )


def parse_model_text(text: str) -> object:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise AIOutputError(f"AI answer was not valid JSON: {exc.msg}") from None


def refine_with_anthropic(provider: AnthropicProvider, image_bytes: bytes,
                          region_table: list[dict]) -> object:
    key = provider.api_key()
    if not key:
        raise ProviderError(provider.status()["message"])
    b64, media = prepare_ai_image(image_bytes)
    body = {
        "model": provider.model,
        "max_tokens": 2000,
        "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": media, "data": b64}},
            {"type": "text", "text": build_prompt(region_table)},
        ]}],
    }
    req = urllib.request.Request(
        ANTHROPIC_ENDPOINT, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"content-type": "application/json", "x-api-key": key,
                 "anthropic-version": ANTHROPIC_VERSION})
    try:
        with urllib.request.urlopen(req, timeout=provider.timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ProviderError(f"AI service returned HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ProviderError(f"AI service could not be reached: {exc}") from None
    text = "".join(b.get("text", "") for b in payload.get("content", []) if b.get("type") == "text")
    if not text:
        raise AIOutputError("AI answer contained no text")
    return parse_model_text(text)


def get_providers() -> dict[str, VisionProvider]:
    return {"local": LocalCVProvider(), "ai": AnthropicProvider()}
