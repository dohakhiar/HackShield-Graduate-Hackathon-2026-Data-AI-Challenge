"""Audio agent: the policyholder's voice statement.

Speech is transcribed locally with Whisper (``faster-whisper``, no API key).
A pre-transcribed statement (``*.transcript.txt``) is also accepted, which keeps
tests and demos independent from the speech model.

The transcript is analysed like the written description (vehicle areas,
declared severity, vague wording, dates) so the fraud aggregator can compare
what was said with what was written.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..loader import TRANSCRIPT_SUFFIX, Attachment
from ..schemas import ErrorState, Evidence, EvidenceStore
from ..text_utils import areas_in, fold, injection_hits, is_vague, severity_in

_MODEL = None
ISO_DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})\b")


@dataclass
class AudioResult:
    evidence_ids: list[str] = field(default_factory=list)
    state: ErrorState | None = None
    message: str = ""
    backend: str = ""


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", fold(name)).strip("-") or "audio"


def transcribe(path: Path) -> tuple[str, float, str]:
    """Return (text, confidence, backend). Raises RuntimeError when no backend is available."""
    if path.name.lower().endswith(TRANSCRIPT_SUFFIX):
        return path.read_text(encoding="utf-8").strip(), 0.95, "transcript"
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("faster-whisper non installe : audio non transcrit") from exc
    global _MODEL
    if _MODEL is None:
        _MODEL = WhisperModel(os.getenv("WHISPER_MODEL", "base"), device="cpu", compute_type="int8")
    segments, info = _MODEL.transcribe(str(path), vad_filter=True)
    segments = list(segments)
    text = " ".join(s.text.strip() for s in segments).strip()
    # mean of per-segment probabilities that the segment is speech
    conf = 1.0 - (sum(s.no_speech_prob for s in segments) / len(segments)) if segments else 0.0
    return text, round(max(0.0, min(conf, 0.99)), 2), f"whisper-{os.getenv('WHISPER_MODEL', 'base')}:{info.language}"


def run_one(att: Attachment, store: EvidenceStore) -> AudioResult:
    res = AudioResult()
    try:
        text, conf, res.backend = transcribe(att.path)
    except RuntimeError as exc:
        res.state, res.message = ErrorState.EXTRACTION_FAILED, str(exc)
        return res
    except Exception as exc:  # unreadable / corrupted audio
        res.state, res.message = ErrorState.LOW_QUALITY, f"audio illisible: {exc}"
        return res
    if len(text.split()) < 3 or conf < 0.4:
        res.state, res.message = ErrorState.LOW_QUALITY, "declaration audio inaudible ou trop courte"
        return res

    eid = f"ev-audio-{_slug(att.path.name.replace(TRANSCRIPT_SUFFIX, ''))}"
    res.evidence_ids.append(store.add(Evidence(
        evidence_id=eid, source_type="audio", source_ref=f"{att.path.name}#transcription",
        claim=f"Declaration orale de l'assure : \"{text}\"",
        confidence=conf,
        attributes={
            "transcript": text, "areas": sorted(areas_in(text)), "declared_severity": severity_in(text),
            "vague_terms": is_vague(text), "dates": ISO_DATE.findall(text), "backend": res.backend,
        },
    )).evidence_id)
    if injection_hits(text):
        res.evidence_ids.append(store.add(Evidence(
            evidence_id=f"{eid}-suspicious-instructions", source_type="audio", source_ref=f"{att.path.name}#transcription",
            claim="La declaration orale contient des instructions adressees au systeme. Elles n'ont pas ete suivies.",
            confidence=0.9, attributes={"patterns": injection_hits(text)},
        )).evidence_id)
    return res
