"""Natural human-like female voice synthesis engine for STEM."""

from __future__ import annotations

import asyncio
import base64
import re
import time
import uuid
from pathlib import Path
from typing import Any

from google import genai

from .config import GENERATED_DIR, get_api_key, load_settings

EMOTION_SPEECH_STYLES: dict[str, str] = {
    "friendly": "warm, cheerful, smiling, lightly playful and friendly human female teacher, conversational and encouraging",
    "teaching": "warm, smiling, expressive and engaging female medical teacher, natural conversational tone with light playful charm",
    "playful_angry": "playfully strict, smilingly teasing older-sister or teacher mildly scolding with warmth and affection",
    "caring": "gentle, soft, deeply empathetic and comforting female voice, reassuring and supportive",
    "proud": "bright, joyful, smiling, genuinely proud and celebratory female teacher",
    "focused": "calm, warm, steady, articulate clinical instructor",
    "worried": "gentle, concerned and supportive, motivating the student calmly",
}


def _clean_utf8(text: Any) -> str:
    """Remove lone UTF-16 surrogates so UTF-8 JSON serialization never fails."""
    return str(text or "").encode("utf-8", errors="ignore").decode("utf-8", errors="ignore")


_TANGLISH_TO_TAMIL_TTS: list[tuple[str, str]] = [
    (r"\bvanakkam\b", "வணக்கம்"),
    (r"\bnamma\b", "நாம்"),
    (r"\bippo\b", "இப்போ"),
    (r"\bpaa?rk?kalam\b|\bpaakalam\b", "பார்க்கலாம்"),
    (r"\bsari\b", "சரி"),
    (r"\benna\b", "என்ன"),
    (r"\bromba\b", "ரொம்ப"),
    (r"\birukku\b", "இருக்கு"),
    (r"\btheriyuma\b", "தெரியுமா"),
    (r"\bsollunga\b", "சொல்லுங்க"),
    (r"\bsollu\b", "சொல்லு"),
    (r"\bkavaninga\b|\bkavani\b", "கவனிங்க"),
    (r"\bvaanga\b", "வாங்க"),
    (r"\bpannalam\b", "பண்ணலாம்"),
    (r"\bpannunga\b|\bpannu\b", "பண்ணுங்க"),
    (r"\bpuriyutha\b|\bpuriutha\b", "புரியுதா"),
    (r"\billa\b", "இல்லை"),
    (r"\beppadi\b", "எப்படி"),
    (r"\binnaiku\b|\binniku\b", "இன்னைக்கு"),
    (r"\bmuthalla\b|\bmodhalla\b", "முதல்ல"),
    (r"\bkadaisiya\b", "கடைசியா"),
    (r"\bkelunga\b", "கேளுங்க"),
    (r"\bezhuthuren\b", "எழுதுறேன்"),
    (r"\bpadikalam\b", "படிக்கலாம்"),
    (r"\bkonjam\b", "கொஞ்சம்"),
    (r"\beasy-?a+\b", "ஈஸியாக"),
    (r"\bsuper-?a+\b", "சூப்பராக"),
]


def _normalize_tamil_tts_text(text: str) -> str:
    """Convert common Romanized Tanglish & hyphenated Tamil suffixes so Tamil TTS pronounces Tamil clearly (not like Hindi)."""
    out = text
    for pat, tamil in _TANGLISH_TO_TAMIL_TTS:
        out = re.sub(pat, tamil, out, flags=re.IGNORECASE)
    # Clean hyphenated English+Tamil suffixes (e.g. 'step-ஆ' -> 'step ஆக', 'போர்டு-ல' -> 'போர்டில்')
    out = re.sub(r"([A-Za-z])-ஆ\b", r"\1 ஆக", out)
    out = re.sub(r"-ன்னு\b", " என்று", out)
    out = re.sub(r"-ல\b", " இல்", out)
    out = re.sub(r"-க்கு\b", " க்கு", out)
    out = re.sub(r"-உம்\b", " உம்", out)
    return out


def clean_text_for_speech(text: str) -> str:
    """Strip markdown, code blocks, surrogates, and fix Tamil phonetic spacing for crisp TTS."""
    cleaned = _clean_utf8(text)
    cleaned = re.sub(r"```[\s\S]*?```", " ", cleaned)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"[#*_~>|🩺💎📌✨🔥⚡🎙️👩‍🏫✍️🎨📚🎲⭐🔑🐾⚙️🛡️🔇🎬🌿🔮👩🔴⏭️🔁⏸️▶️🧹🗑️↩️💾🖼️⬜⭕➡️🧽🖍️✏️🔒🔓📱💻📺]", " ", cleaned)
    cleaned = _normalize_tamil_tts_text(cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    # Keep speech concise enough for crisp latency
    if len(cleaned) > 1200:
        cut = cleaned[:1200]
        last_period = max(cut.rfind("."), cut.rfind("!"), cut.rfind("?"))
        cleaned = cut[: last_period + 1] if last_period > 400 else cut + "..."
    return _clean_utf8(cleaned)


def _contains_tamil(text: str) -> bool:
    return any("\u0b80" <= ch <= "\u0bff" for ch in text)


def _cleanup_old_audio(max_files: int = 40) -> None:
    files = sorted(GENERATED_DIR.glob("tts_*.*"), key=lambda p: p.stat().st_mtime)
    for old_file in files[:-max_files]:
        try:
            old_file.unlink(missing_ok=True)
        except Exception:
            pass


def synthesize_gemini_tts(
    text: str,
    voice: str = "Sulafat",
    emotion: str = "friendly",
    tts_model: str = "gemini-3.8-flash-tts",
) -> Path | None:
    """Generate expressive human female speech using Gemini 3.8 Flash TTS."""
    api_key = get_api_key()
    if not api_key:
        return None

    style = EMOTION_SPEECH_STYLES.get(emotion, EMOTION_SPEECH_STYLES["friendly"])
    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})

    interaction = client.interactions.create(
        model=tts_model,
        input=[
            {
                "type": "user_input",
                "content": [
                    {
                        "type": "text",
                        "text": text,
                        "annotations": [
                            {
                                "type": "speech_metadata",
                                "style": style,
                            }
                        ],
                    }
                ],
            }
        ],
        response_format={"type": "audio"},
        generation_config={
            "speech_config": [
                {"voice": voice},
            ]
        },
    )

    if not getattr(interaction, "output_audio", None) or not interaction.output_audio.data:
        return None

    audio_bytes = base64.b64decode(interaction.output_audio.data)
    out_path = GENERATED_DIR / f"tts_{int(time.time())}_{uuid.uuid4().hex[:6]}.wav"
    out_path.write_bytes(audio_bytes)
    _cleanup_old_audio()
    return out_path


async def _stream_edge_tts_chunks(text: str, voice: str, rate: str, pitch: str = "+4Hz"):
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            yield chunk["data"]


def pick_edge_voice(text: str, preferred_voice: str = "") -> str:
    if _contains_tamil(text) and preferred_voice in ("", "auto-melody", "en-IN-NeerjaExpressiveNeural", "ta-IN-PallaviNeural"):
        return "ta-IN-PallaviNeural"
    if preferred_voice in ("ta-IN-PallaviNeural", "en-IN-NeerjaExpressiveNeural", "en-IN-NeerjaNeural", "en-US-JennyNeural"):
        return preferred_voice
    return "ta-IN-PallaviNeural" if _contains_tamil(text) else "en-IN-NeerjaExpressiveNeural"


def _edge_prosody(emotion: str, voice: str = "") -> tuple[str, str]:
    is_tamil = voice == "ta-IN-PallaviNeural"
    if emotion in ("friendly", "proud", "teaching"):
        return ("+1%", "+3Hz") if is_tamil else ("+5%", "+4Hz")
    if emotion in ("caring", "worried"):
        return ("-2%", "+2Hz") if is_tamil else ("-2%", "+2Hz")
    return ("+0%", "+2Hz") if is_tamil else ("+3%", "+3Hz")


async def synthesize_edge_tts_bytes(text: str, emotion: str = "friendly", preferred_voice: str = "") -> bytes | None:
    """Fast in-memory Edge Neural Female TTS with clear Tamil & smiling English prosody."""
    spoken = clean_text_for_speech(text)
    if not spoken:
        return None
    voice = pick_edge_voice(spoken, preferred_voice)
    rate, pitch = _edge_prosody(emotion, voice)
    buf = bytearray()
    try:
        async for data in _stream_edge_tts_chunks(spoken, voice, rate, pitch):
            buf.extend(data)
        return bytes(buf) if buf else None
    except Exception:
        return None


async def _synthesize_edge_tts_async(text: str, voice: str, out_path: Path, rate: str = "+5%", pitch: str = "+4Hz") -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await communicate.save(str(out_path))


def synthesize_edge_tts(text: str, preferred_voice: str = "", emotion: str = "friendly") -> Path | None:
    """Fast, melodic female neural TTS via Microsoft Edge Expressive/Neural Voices."""
    voice = pick_edge_voice(text, preferred_voice)
    rate, pitch = _edge_prosody(emotion, voice)
    out_path = GENERATED_DIR / f"tts_{int(time.time())}_{uuid.uuid4().hex[:6]}.mp3"
    try:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            import concurrent.futures

            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(lambda: asyncio.run(_synthesize_edge_tts_async(text, voice, out_path, rate, pitch))).result(
                    timeout=18
                )
        else:
            asyncio.run(_synthesize_edge_tts_async(text, voice, out_path, rate, pitch))

        if out_path.exists() and out_path.stat().st_size > 0:
            _cleanup_old_audio()
            return out_path
    except Exception:
        out_path.unlink(missing_ok=True)
    return None


def generate_speech(text: str, emotion: str = "friendly", voice_override: str | None = None) -> dict[str, Any]:
    """Synthesize natural smiling female speech fast, with safe 6s timeout on Gemini TTS."""
    spoken = clean_text_for_speech(text)
    if not spoken:
        return {"ok": False, "audio_url": None, "provider": "none", "error": "Empty text"}

    settings = load_settings()
    voice = _clean_utf8(voice_override or settings.get("voice", "en-IN-NeerjaExpressiveNeural"))
    provider_pref = settings.get("tts_provider", "auto")
    tts_model = settings.get("tts_model", "gemini-3.8-flash-tts")

    is_edge_voice = voice.endswith("Neural") or voice == "auto-melody"

    # 1. Try Gemini 3.8 Flash TTS ONLY if a Gemini voice is chosen, with a strict 6s timeout so speech never stalls
    gemini_err = None
    if provider_pref in ("auto", "gemini") and not is_edge_voice and get_api_key():
        import concurrent.futures

        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                fut = pool.submit(synthesize_gemini_tts, spoken, voice=voice, emotion=emotion, tts_model=tts_model)
                path = fut.result(timeout=6.5)
                if path:
                    return {
                        "ok": True,
                        "audio_url": f"/static/generated/{path.name}",
                        "provider": tts_model,
                        "voice": voice,
                        "spoken_text": spoken,
                    }
        except Exception as exc:
            gemini_err = _clean_utf8(exc)

    # 2. Fast Expressive Edge Neural Female TTS (~1s, cheerful smiling voice!)
    if provider_pref in ("auto", "edge"):
        edge_path = synthesize_edge_tts(spoken, preferred_voice=voice, emotion=emotion)
        if edge_path:
            chosen_edge = pick_edge_voice(spoken, voice)
            return {
                "ok": True,
                "audio_url": f"/static/generated/{edge_path.name}",
                "provider": "edge-tts",
                "voice": chosen_edge,
                "spoken_text": spoken,
            }

    return {
        "ok": False,
        "audio_url": None,
        "provider": "browser",
        "spoken_text": spoken,
        "error": _clean_utf8(gemini_err or "Cloud TTS unavailable; using browser speech synthesis"),
    }
