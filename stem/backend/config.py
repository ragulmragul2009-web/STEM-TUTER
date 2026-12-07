"""Configuration, curriculum taxonomy, and persistent settings for STEM."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv, set_key

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"
SETTINGS_PATH = BASE_DIR / "data" / "settings.json"
PROFILE_PATH = BASE_DIR / "data" / "profile.json"
GENERATED_DIR = BASE_DIR / "static" / "generated"
UPLOADS_DIR = BASE_DIR / "data" / "uploads"
SESSIONS_DIR = BASE_DIR / "data" / "sessions"

for _dir in (SETTINGS_PATH.parent, GENERATED_DIR, UPLOADS_DIR, SESSIONS_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

load_dotenv(ENV_PATH)

DEFAULT_SETTINGS: dict[str, Any] = {
    "model": os.getenv("STEM_MODEL", "gemini-3.5-flash-lite"),
    "tts_model": os.getenv("STEM_TTS_MODEL", "gemini-3.8-flash-tts"),
    "image_model": os.getenv("STEM_IMAGE_MODEL", "gemini-nano-banana-2.1"),
    "voice": os.getenv("STEM_VOICE", "en-IN-NeerjaExpressiveNeural"),
    "tts_provider": "auto",  # auto | gemini | edge | browser
    "default_course": "ALL",  # ALL | BDS | BPT | MBBS
    "default_language": "Tanglish",  # Tanglish | Tamil | English | Multilingual
    "emotional_style": "balanced",  # balanced | gentle | strict
    "auto_speak": True,
    "wake_word_enabled": True,
    "auth_lock_enabled": True,
    "allow_open_signup": False,
    "privacy_blur_enabled": False,
    "google_client_id": os.getenv("GOOGLE_CLIENT_ID", ""),
    "firebase_api_key": os.getenv("FIREBASE_API_KEY", ""),
    "firebase_auth_domain": os.getenv("FIREBASE_AUTH_DOMAIN", ""),
    "firebase_project_id": os.getenv("FIREBASE_PROJECT_ID", ""),
    "port": int(os.getenv("STEM_PORT", "8765")),
}

FEMALE_VOICE_OPTIONS = [
    {"id": "en-IN-NeerjaExpressiveNeural", "label": "Melody Smiling Girl (Neerja + Pallavi — Instant & Warm)", "provider": "edge"},
    {"id": "ta-IN-PallaviNeural", "label": "Pallavi — Sweet Tamil Woman (Edge Neural)", "provider": "edge"},
    {"id": "en-IN-NeerjaNeural", "label": "Neerja — Clear Indian English Woman (Edge Neural)", "provider": "edge"},
    {"id": "Aoede", "label": "Aoede — Playful Woman (Gemini 3.8 TTS)", "provider": "gemini"},
    {"id": "Leda", "label": "Leda — Sweet & Youthful Woman (Gemini 3.8 TTS)", "provider": "gemini"},
    {"id": "Sulafat", "label": "Sulafat — Warm & Caring Woman (Gemini 3.8 TTS)", "provider": "gemini"},
    {"id": "Achernar", "label": "Achernar — Soft & Gentle Woman (Gemini 3.8 TTS)", "provider": "gemini"},
    {"id": "Kore", "label": "Kore — Clear Teacher Woman (Gemini 3.8 TTS)", "provider": "gemini"},
    {"id": "Vindemiatrix", "label": "Vindemiatrix — Calm & Gentle Woman (Gemini 3.8 TTS)", "provider": "gemini"},
]

COURSE_CURRICULUM = {
    "BDS": {
        "name": "Bachelor of Dental Surgery (BDS)",
        "subjects": [
            "General Human Anatomy & Embryology (Head & Neck)",
            "General Human Physiology & Biochemistry",
            "Dental Anatomy, Embryology & Oral Histology (DADH)",
            "Dental Materials",
            "General Pathology & Microbiology",
            "General & Dental Pharmacology",
            "Oral Pathology & Oral Microbiology",
            "General Medicine & General Surgery",
            "Oral Medicine & Radiology (OMDR)",
            "Periodontology",
            "Orthodontics & Dentofacial Orthopedics",
            "Conservative Dentistry & Endodontics",
            "Prosthodontics & Crown & Bridge",
            "Oral & Maxillofacial Surgery (OMFS)",
            "Pediatric & Preventive Dentistry (Pedodontics)",
            "Public Health Dentistry",
        ],
    },
    "BPT": {
        "name": "Bachelor of Physiotherapy (BPT)",
        "subjects": [
            "Human Anatomy (Musculoskeletal, Neuroanatomy)",
            "Human Physiology & Exercise Physiology",
            "Biochemistry",
            "Biomechanics & Kinesiology",
            "Exercise Therapy",
            "Electrotherapy & Physical Agents",
            "Pathology & Microbiology",
            "Pharmacology",
            "Orthopedics & Traumatology",
            "Neurology & Neurosurgery",
            "Cardiopulmonary & Intensive Care Conditions",
            "Physiotherapy in Orthopedics & Sports",
            "Physiotherapy in Neurology & Neurosurgery",
            "Physiotherapy in Cardiopulmonary Conditions",
            "Community-Based Rehabilitation (CBR) & Geriatrics",
            "Obstetrics, Gynecology & Pediatric Physiotherapy",
        ],
    },
    "MBBS": {
        "name": "Bachelor of Medicine, Bachelor of Surgery (MBBS)",
        "subjects": [
            "Human Anatomy (Gross, Histology, Embryology, Neuroanatomy)",
            "Physiology",
            "Biochemistry",
            "Pathology",
            "Pharmacology",
            "Microbiology",
            "Forensic Medicine & Toxicology (FMT)",
            "Community Medicine (PSM)",
            "Ophthalmology",
            "Otorhinolaryngology (ENT)",
            "General Medicine",
            "General Surgery",
            "Obstetrics & Gynecology (OBG)",
            "Pediatrics",
            "Orthopedics, Dermatology, Psychiatry & Radiology",
        ],
    },
}


def get_api_key() -> str:
    """Return the active Gemini API key from environment or .env."""
    load_dotenv(ENV_PATH, override=True)
    return (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()


def save_api_key(api_key: str) -> None:
    """Persist GEMINI_API_KEY into local .env and current process env."""
    cleaned = api_key.strip()
    if not ENV_PATH.exists():
        ENV_PATH.write_text("", encoding="utf-8")
    set_key(str(ENV_PATH), "GEMINI_API_KEY", cleaned)
    os.environ["GEMINI_API_KEY"] = cleaned


def load_settings() -> dict[str, Any]:
    """Load persisted user settings merged with defaults."""
    settings = dict(DEFAULT_SETTINGS)
    if SETTINGS_PATH.exists():
        try:
            stored = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                settings.update(stored)
        except Exception:
            pass
    return settings


def save_settings(updates: dict[str, Any]) -> dict[str, Any]:
    """Update and persist settings to disk."""
    current = load_settings()
    for k, v in updates.items():
        if k in DEFAULT_SETTINGS and v is not None:
            current[k] = v
    SETTINGS_PATH.write_text(json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8")
    return current


DEFAULT_PROFILE: dict[str, Any] = {
    "name": "Doctor",
    "course": "ALL",
    "year": "2nd Year",
    "goal": "University & PG Mastery",
    "focus_subjects": ["Anatomy", "Physiology", "Pharmacology"],
    "mcq_answered": 0,
    "mcq_correct": 0,
    "streak": 1,
    "recent_topics": [],
}


def load_profile() -> dict[str, Any]:
    """Load personalized student profile."""
    profile = dict(DEFAULT_PROFILE)
    if PROFILE_PATH.exists():
        try:
            stored = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                profile.update(stored)
        except Exception:
            pass
    return profile


def save_profile(updates: dict[str, Any]) -> dict[str, Any]:
    """Update and persist personalized student profile."""
    current = load_profile()
    for k, v in updates.items():
        if k in DEFAULT_PROFILE and v is not None:
            current[k] = v
    PROFILE_PATH.write_text(json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8")
    return current
