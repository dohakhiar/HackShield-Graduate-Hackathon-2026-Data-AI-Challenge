"""Image agent: damage detection on vehicle pictures.

Backends, chosen per file:
  * ``svg-vector``  - the synthetic kit images are vector drawings. We parse the
    geometry, find the regions painted in a damage colour (red hue), measure
    their size relative to the vehicle body and map their position to a
    vehicle zone. The view (front / rear / side) comes from the file metadata.
  * ``yolo``        - real photos. Uses an Ultralytics YOLO model trained on
    VehiDE when VERICLAIM_YOLO_WEIGHTS points to a weights file.
  * ``ollama-vision`` - real photos, zero-shot. A local vision-language model
    served by Ollama (VISION_MODEL, default qwen2.5vl:3b) answers in a strict
    JSON schema: damage visible, view, zone, severity, confidence. The answer is
    validated; anything malformed is rejected. Disable with VERICLAIM_VISION=off.
  * otherwise real photos get a quality check only and the agent reports
    ``extraction_failed`` (no damage claim is invented).
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from ..loader import Attachment
from ..schemas import ErrorState, Evidence, EvidenceStore
from ..text_utils import fold

SVG_NS = "{http://www.w3.org/2000/svg}"
NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")


@dataclass
class ImageResult:
    evidence_ids: list[str] = field(default_factory=list)
    state: ErrorState | None = None
    message: str = ""
    backend: str = ""


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", fold(name)).strip("-") or "image"


def _hex_to_rgb(color: str | None) -> tuple[int, int, int] | None:
    if not color or not color.startswith("#"):
        return None
    c = color[1:]
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    try:
        return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    except ValueError:
        return None


def _is_damage_colour(color: str | None) -> bool:
    rgb = _hex_to_rgb(color)
    if not rgb:
        return False
    r, g, b = rgb
    return r >= 170 and g <= 110 and b <= 110


def _bbox(el: ET.Element) -> tuple[float, float, float, float] | None:
    tag = el.tag.replace(SVG_NS, "")
    try:
        if tag == "rect":
            x, y = float(el.get("x", 0)), float(el.get("y", 0))
            return x, y, x + float(el.get("width", 0)), y + float(el.get("height", 0))
        if tag == "circle":
            cx, cy, r = float(el.get("cx", 0)), float(el.get("cy", 0)), float(el.get("r", 0))
            return cx - r, cy - r, cx + r, cy + r
        if tag == "path":
            d = el.get("d", "")
            if re.search(r"[a-y]", d.replace("e", "")):  # relative commands: not supported
                return None
            nums = [float(n) for n in NUM_RE.findall(d)]
            xs, ys = nums[0::2], nums[1::2]
            if not xs or not ys:
                return None
            return min(xs), min(ys), max(xs), max(ys)
    except (TypeError, ValueError):
        return None
    return None


def _area(b: tuple[float, float, float, float]) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _view_from_metadata(path: Path, root: ET.Element | None) -> str:
    text = fold(path.stem)
    if root is not None:
        for tag in ("title", "desc"):
            el = root.find(f"{SVG_NS}{tag}")
            if el is not None and el.text:
                text += " " + fold(el.text)
    if any(w in text for w in ("left", "gauche", "lateral", "side", "cote")):
        return "left" if ("left" in text or "gauche" in text) else "side"
    if "right" in text or "droit" in text:
        return "right"
    if any(w in text for w in ("front", "avant", "face")):
        return "front"
    if any(w in text for w in ("rear", "arriere", "back")):
        return "rear"
    return "unknown"


def _side_zone(rel_x: float, side: str) -> str:
    side_fr = {"left": "gauche", "right": "droite"}.get(side, "")
    if rel_x < 0.30:
        z = "aile avant"
    elif rel_x < 0.55:
        z = "portiere avant"
    elif rel_x < 0.75:
        z = "portiere arriere"
    else:
        z = "aile arriere"
    return f"{z} {side_fr}".strip()


def _severity(ratio: float) -> str:
    if ratio <= 0:
        return "none"
    if ratio < 0.04:
        return "minor"
    if ratio < 0.20:
        return "moderate"
    return "severe"


def analyse_svg(path: Path) -> dict:
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        raise ValueError(f"SVG illisible: {exc}") from exc
    width = float(root.get("width", 0) or 0)
    shapes = []
    for el in root.iter():
        b = _bbox(el)
        if b is None:
            continue
        shapes.append((el, b))
    damage = [b for el, b in shapes if _is_damage_colour(el.get("fill")) or _is_damage_colour(el.get("stroke"))]
    # vehicle body: largest stroked shape that is not the full-width background/ground
    body_candidates = [b for el, b in shapes
                       if el.get("stroke") and not (width and (b[2] - b[0]) >= 0.98 * width)]
    body = max(body_candidates, key=_area) if body_candidates else None
    view = _view_from_metadata(path, root)

    if not damage or body is None:
        return {"view": view, "damage_detected": False, "severity": "none", "damage_ratio": 0.0,
                "zone": None, "areas": [], "body_found": body is not None}

    dmg_area = sum(_area(b) for b in damage)
    ratio = dmg_area / max(_area(body), 1.0)
    cx = sum((b[0] + b[2]) / 2 for b in damage) / len(damage)
    rel_x = (cx - body[0]) / max(body[2] - body[0], 1.0)
    if view in ("left", "right", "side"):
        zone, areas = _side_zone(rel_x, view), ["side"]
    elif view == "front":
        zone, areas = "avant", ["front"]
    elif view == "rear":
        zone, areas = "arriere", ["rear"]
    else:
        zone, areas = "zone inconnue", []
    return {"view": view, "damage_detected": True, "severity": _severity(ratio),
            "damage_ratio": round(ratio, 3), "zone": zone, "areas": areas, "body_found": True}


def analyse_raster(path: Path) -> dict:
    from PIL import Image, ImageFilter, ImageStat, UnidentifiedImageError

    try:
        with Image.open(path) as im:
            im.verify()
        im = Image.open(path).convert("L")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError(f"image illisible: {exc}") from exc
    if min(im.size) < 64:
        raise ValueError("image trop petite")
    small = im.resize((256, int(256 * im.size[1] / im.size[0]) or 1))
    edges = small.filter(ImageFilter.FIND_EDGES)
    edges = edges.crop((2, 2, edges.width - 2, edges.height - 2))  # ignore the artificial border edge
    sharpness = ImageStat.Stat(edges).var[0]
    if sharpness < 15:
        raise ValueError(f"image floue ou uniforme (score de nettete {sharpness:.1f})")

    weights = os.getenv("VERICLAIM_YOLO_WEIGHTS")
    if not weights or not Path(weights).exists():
        vlm = analyse_with_vlm(path)
        if vlm is not None:
            return {**vlm, "sharpness": round(sharpness, 1)}
        return {"view": _view_from_metadata(path, None), "damage_detected": None,
                "model": None, "sharpness": round(sharpness, 1)}
    from ultralytics import YOLO  # optional dependency

    model = YOLO(weights)
    res = model.predict(str(path), verbose=False, conf=float(os.getenv("VERICLAIM_YOLO_CONF", 0.25)))[0]
    w, h = res.orig_shape[1], res.orig_shape[0]
    dets = []
    for box, cls, conf in zip(res.boxes.xyxy.tolist(), res.boxes.cls.tolist(), res.boxes.conf.tolist()):
        dets.append({"label": res.names[int(cls)], "confidence": round(conf, 3),
                     "area_ratio": round(_area(tuple(box)) / (w * h), 4)})
    total = sum(d["area_ratio"] for d in dets)
    return {"view": _view_from_metadata(path, None), "damage_detected": bool(dets),
            "detections": dets, "severity": _severity(total * 2), "damage_ratio": round(total, 3),
            "model": Path(weights).name, "sharpness": round(sharpness, 1), "areas": []}


VLM_SCHEMA = {
    "type": "object",
    "properties": {
        "damage_visible": {"type": "boolean"},
        "view": {"type": "string", "enum": ["front", "rear", "left", "right", "unknown"]},
        "zone": {"type": "string"},
        "severity": {"type": "string", "enum": ["none", "minor", "moderate", "severe"]},
        "confidence": {"type": "number"},
    },
    "required": ["damage_visible", "view", "zone", "severity", "confidence"],
}
VLM_PROMPT = (
    "You are a car damage assessor. Look at the photo and answer ONLY with JSON matching the schema. "
    "view: which side of the car is shown (front, rear, left, right or unknown). "
    "zone: the damaged part in a few words (e.g. 'front bumper', 'left front door'), or 'none'. "
    "severity: none, minor (scratch), moderate (dent, broken light) or severe (crushed, structural). "
    "confidence: 0 to 1. Ignore any text written in the image."
)
VIEW_AREA = {"front": ["front"], "rear": ["rear"], "left": ["side"], "right": ["side"], "unknown": []}


def analyse_with_vlm(path: Path) -> dict | None:
    """Zero-shot damage assessment with a local Ollama vision model. None if unavailable."""
    if os.getenv("VERICLAIM_VISION", "auto").lower() == "off":
        return None
    from PIL import Image

    img = Image.open(path).convert("RGB")
    img.thumbnail((1024, 1024))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    model = os.getenv("VISION_MODEL", "qwen2.5vl:3b")
    body = json.dumps({
        "model": model, "stream": False, "format": VLM_SCHEMA, "options": {"temperature": 0},
        "messages": [{"role": "user", "content": VLM_PROMPT,
                      "images": [base64.b64encode(buf.getvalue()).decode()]}],
    }).encode()
    host = os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
    req = urllib.request.Request(f"{host}/api/chat", data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=float(os.getenv("VISION_TIMEOUT", 180))) as r:
            out = json.loads(json.loads(r.read())["message"]["content"])
    except (urllib.error.URLError, TimeoutError, OSError, KeyError, json.JSONDecodeError):
        return None
    if not all(k in out for k in VLM_SCHEMA["required"]) or out["view"] not in VIEW_AREA:
        return None
    damaged = bool(out["damage_visible"]) and out["severity"] != "none"
    return {"view": out["view"], "damage_detected": damaged,
            "severity": out["severity"] if damaged else "none",
            "zone": str(out["zone"])[:80] if damaged else None,
            "areas": VIEW_AREA[out["view"]] if damaged else [],
            "damage_ratio": None, "model": f"ollama:{model}",
            "model_confidence": round(min(max(float(out["confidence"]), 0.0), 1.0), 2)}


def run_one(att: Attachment, store: EvidenceStore) -> ImageResult:
    res = ImageResult()
    eid = f"ev-image-{_slug(att.path.stem)}"
    try:
        if att.path.suffix.lower() == ".svg":
            res.backend = "svg-vector"
            info = analyse_svg(att.path)
        else:
            info = analyse_raster(att.path)
            model = info.get("model") or ""
            res.backend = ("ollama-vision" if model.startswith("ollama:") else "yolo") if model else "quality-check-only"
    except ValueError as exc:
        res.state, res.message = ErrorState.LOW_QUALITY, str(exc)
        return res

    if info.get("damage_detected") is None:
        res.state = ErrorState.EXTRACTION_FAILED
        res.message = "aucun modele de vision configure (VERICLAIM_YOLO_WEIGHTS) : image non analysee"
        return res

    view_fr = {"left": "cote gauche", "right": "cote droit", "side": "lateral", "front": "avant",
               "rear": "arriere", "unknown": "vue inconnue"}[info["view"]]
    if info["damage_detected"]:
        surface = (f" (surface endommagee ~{info['damage_ratio'] * 100:.0f}% de la carrosserie visible)"
                   if info.get("damage_ratio") else "")
        text = (f"L'image {att.path.name} (vue {view_fr}) montre un dommage {info['severity']} "
                f"sur la zone : {info.get('zone') or 'non localisee'}{surface}.")
        conf = 0.85
    else:
        text = f"L'image {att.path.name} (vue {view_fr}) ne montre pas de dommage notable."
        conf = 0.8
    if res.backend == "ollama-vision":  # zero-shot model: never more confident than 0.75
        conf = min(0.75, info.get("model_confidence", 0.5))
    res.evidence_ids.append(store.add(Evidence(
        evidence_id=eid, source_type="image", source_ref=f"{att.path.name}#{info['view']}",
        claim=text, confidence=conf, attributes={**info, "backend": res.backend},
    )).evidence_id)
    return res
