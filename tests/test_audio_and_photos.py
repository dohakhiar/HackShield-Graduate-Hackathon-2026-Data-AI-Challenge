"""Voice statement and real-photo paths (no model download needed)."""
from pathlib import Path

from vericlaim.agents import audio_agent, image_agent
from vericlaim.loader import REPO_ROOT, Attachment
from vericlaim.pipeline import run_claim
from vericlaim.schemas import EvidenceStore

SAMPLES = REPO_ROOT / "samples"


def test_consistent_voice_statement_is_covered():
    res = run_claim(str(SAMPLES / "voice-consistent" / "claim.json"))
    d = res["decision"]
    assert d["decision"] == "covered" and d["eligible_amount_eur"] == 1550
    assert any(e["source_type"] == "audio" for e in res["evidence_store"]["evidences"])


def test_contradicting_voice_statement_goes_to_fraud_review():
    d = run_claim(str(SAMPLES / "voice-contradiction" / "claim.json"))["decision"]
    codes = {s["code"] for s in d["fraud_signals"]}
    assert d["route"] == "fraud_review"
    assert {"AUDIO_FORM_MISMATCH", "AUDIO_DATE_MISMATCH"} <= codes


def test_audio_without_speech_model_fails_safely(tmp_path, monkeypatch):
    wav = tmp_path / "statement.wav"
    wav.write_bytes(b"RIFF0000WAVEfmt ")

    def no_model(path):
        raise RuntimeError("faster-whisper non installe : audio non transcrit")

    monkeypatch.setattr(audio_agent, "transcribe", no_model)
    r = audio_agent.run_one(Attachment(path=wav, kind="audio", declared_ref=wav.name), EvidenceStore(claim_id="X"))
    assert r.state.value == "extraction_failed" and not r.evidence_ids


def test_real_photo_with_vision_model(tmp_path, monkeypatch):
    from PIL import Image, ImageDraw

    photo = tmp_path / "car.jpg"
    im = Image.new("RGB", (640, 480), "white")
    d = ImageDraw.Draw(im)
    for i in range(0, 640, 16):
        d.line([(i, 0), (640 - i, 480)], fill="black", width=2)
    im.save(photo)
    monkeypatch.setattr(image_agent, "analyse_with_vlm", lambda p: {
        "view": "left", "damage_detected": True, "severity": "moderate", "zone": "left front door",
        "areas": ["side"], "damage_ratio": None, "model": "ollama:test", "model_confidence": 0.9})
    store = EvidenceStore(claim_id="X")
    r = image_agent.run_one(Attachment(path=photo, kind="image", declared_ref=photo.name), store)
    assert r.backend == "ollama-vision" and r.state is None
    ev = store.evidences[0]
    assert ev.attributes["areas"] == ["side"] and ev.confidence <= 0.75


def test_real_photo_without_model_goes_to_human(tmp_path, monkeypatch):
    from PIL import Image, ImageDraw

    photo = tmp_path / "car.png"
    im = Image.new("RGB", (640, 480), "white")
    ImageDraw.Draw(im).rectangle([100, 100, 400, 300], outline="black", width=5)
    for i in range(0, 640, 10):
        ImageDraw.Draw(im).line([(i, 0), (i, 480)], fill="gray")
    im.save(photo)
    monkeypatch.setattr(image_agent, "analyse_with_vlm", lambda p: None)
    r = image_agent.run_one(Attachment(path=photo, kind="image", declared_ref=photo.name), EvidenceStore(claim_id="X"))
    assert r.state.value == "extraction_failed"


def test_blurry_photo_is_low_quality(tmp_path):
    from PIL import Image

    photo = tmp_path / "blur.jpg"
    Image.new("RGB", (640, 480), (120, 120, 120)).save(photo)
    r = image_agent.run_one(Attachment(path=photo, kind="image", declared_ref=photo.name), EvidenceStore(claim_id="X"))
    assert r.state.value == "low_quality"
