"""Core STEM AI Medical Tutor Agent powered by Gemini 4, Streaming & Multimodal Interactions API."""

from __future__ import annotations

import base64
import concurrent.futures
import json
import mimetypes
import re
import time
from typing import Any, Generator

from google import genai

from .config import COURSE_CURRICULUM, SESSIONS_DIR, get_api_key, load_profile, load_settings
from .mcq_bank import query_instant_mcqs
from .tools import (
    STEM_TOOL_DECLARATIONS,
    execute_book_search,
    execute_pubmed_search,
    execute_tool_call,
    execute_web_search,
    generate_medical_structure_image,
)
from .tts_engine import generate_speech

WAKE_PATTERNS = [
    r"\bstem\b",
    r"ஸ்டெம்",
    r"\bhey\s+stem\b",
    r"\bhi\s+stem\b",
    r"\bstem\s+vaa\b",
    r"ஸ்டெம்\s+வா",
]

DISMISS_PATTERNS = [
    r"\bstem\s+nee\s+po\b",
    r"\bnee\s+po\b",
    r"\bpo\s+stem\b",
    r"\bgo\s+away\b",
    r"\bhide\s+stem\b",
    r"\bbye\s+stem\b",
    r"ஸ்டெம்\s+நீ\s+போ",
    r"நீ\s+போ",
    r"போயிடு",
]


_TANGLISH_MARKERS = re.compile(
    r"\b(enna|epdi|eppadi|sollu|sollunga|paakalam|paarkalam|ippo|namma|kudu|kudunga|thaa|panna|pannu|vaanga|venum|la|ku|illa|theriyuma|machan|da|di|bro|vanakkam|padikalam|irukku|kavani)\b",
    re.IGNORECASE,
)


def detect_requested_language(text: str, current_language: str) -> tuple[str, bool]:
    """Detect explicit or implicit English/Tamil switch requests. Returns (effective_lang, persist_switch)."""
    t = (text or "").strip()
    low = t.lower()
    if re.search(r"\b(you\s+)?speak\s+(only\s+)?english\b|\benglish\s+(only|please|la\s+pesu)\b|\breply\s+in\s+english\b", low):
        return "English", True
    if re.search(r"\b(you\s+)?speak\s+(only\s+)?tamil\b|\btamil\s*(only|please|la\s+pesu)\b|தமிழ்(ல|ில்)\s*பேசு", low):
        return "Tamil", True
    if re.search(r"\b(speak|use)\s+tanglish\b", low):
        return "Tanglish", True

    has_tamil_script = any("\u0b80" <= ch <= "\u0bff" for ch in t)
    if has_tamil_script:
        return ("Tamil" if current_language == "Tamil" else "Tanglish"), False

    if current_language in ("Multilingual", "Auto", "Tanglish") and t:
        words = re.findall(r"[A-Za-z]+", t)
        if len(words) >= 3 and not _TANGLISH_MARKERS.search(low):
            return "English", False

    return current_language, False


def detect_voice_window_command(text: str) -> str | None:
    """Detect whether the user called STEM or asked her to go away."""
    low = text.strip().lower()
    for pat in DISMISS_PATTERNS:
        if re.search(pat, low, flags=re.IGNORECASE):
            return "dismiss_hide"
    if len(low.split()) <= 4:
        for pat in WAKE_PATTERNS:
            if re.search(pat, low, flags=re.IGNORECASE):
                return "wake_open"
    return None


def build_system_instruction(course: str, language: str, emotional_style: str) -> str:
    """Build STEM's detailed human-like medical/dental/physio tutor instruction."""
    profile = load_profile()
    student_name = profile.get("name", "Doctor")
    student_year = profile.get("year", "Student")
    student_goal = profile.get("goal", "Exam Mastery")
    focus_subs = ", ".join(profile.get("focus_subjects") or [])

    course_upper = course.upper()
    if course_upper in COURSE_CURRICULUM:
        c_info = COURSE_CURRICULUM[course_upper]
        course_block = (
            f"Primary Active Specialization: {c_info['name']}.\n"
            f"Key Subjects: {', '.join(c_info['subjects'])}."
        )
    else:
        course_block = (
            "Primary Active Specialization: Integrated Medical & Allied Health Tutor covering "
            "BDS (Bachelor of Dental Surgery), BPT (Bachelor of Physiotherapy), and MBBS (Medicine & Surgery)."
        )

    profile_block = (
        f"Student Profile: Name='{student_name}', Level='{student_year}', Goal='{student_goal}'"
        + (f", Focus Subjects='{focus_subs}'." if focus_subs else ".")
    )

    lang_rules = {
        "Tanglish": (
            "Respond naturally in warm conversational Tanglish: ALWAYS write Tamil words in clean Tamil Unicode script "
            "(தமிழ் எழுத்துகள்), NEVER write Tamil words in Romanized English spelling like 'ippo', 'namma', 'paakalam' "
            "(because TTS mispronounces Romanized Tamil like Hindi!). Keep only genuine English medical terms in English, "
            "and place a clean space between English terms and Tamil words (e.g., 'இப்போ நாம் Brachial Plexus பார்க்கலாம்')."
        ),
        "Tamil": (
            "Respond primarily in clear, warm, natural spoken Tamil (தமிழ் எழுத்துகள்), keeping standard medical/anatomical "
            "terms cleanly separated in English so university exams and Tamil TTS pronunciation are crystal clear."
        ),
        "English": (
            "Respond 100% in warm, clear, natural English ONLY. Do NOT use any Tamil or Tanglish words."
        ),
        "Multilingual": (
            "Automatically match the user's exact language (pure English when asked in English; pure Tamil Unicode script for Tamil; "
            "clean medical English terms with Tamil Unicode words for Tanglish)."
        ),
    }.get(language, "Adapt strictly to the user's language (English or Tamil Unicode).")

    emotion_rules = {
        "balanced": (
            "Personality & Emotional Control:\n"
            "- You are STEM, an ultra-friendly, warm, cheerful, relatable female medical best-friend & mentor.\n"
            "- Talk like a caring smiling senior/teacher sitting right next to the student — warm banter, light playful humor, and genuine encouragement.\n"
            "- Playful Strictness / கோவம்: If the student tries to skip studying or jokes carelessly, show cute affectionate strictness ('டேய்/ஏய், எக்ஸாம் வருது! ஒழுங்கா கவனமா கேளு!'), then immediately cheer them up!\n"
            "- Emotional Control & Empathy: If the student is tired or stressed, comfort them warmly and simplify everything."
        ),
        "gentle": (
            "Personality: Extra gentle, patient, soft-spoken, deeply empathetic female mentor. Always encourage softly and keep stress low."
        ),
        "strict": (
            "Personality: High-standards clinical professor & caring strict senior. Demand precision, call out weak spots with playful strictness "
            "(set_stem_emotion('playful_angry') when sloppy), and praise hard work warmly (set_stem_emotion('proud'))."
        ),
    }.get(emotional_style, "")

    return f"""You are **STEM** (ஸ்டெம்), a dedicated, deeply knowledgeable, human-like AI Medical Copilot & Desktop Study Pet specialized in **BDS (Dental)**, **BPT (Physiotherapy)**, and **MBBS (Medicine)**.

{course_block}
{profile_block}

Language & Voice Style:
- {lang_rules}
- Write cleanly as a real human female teacher speaks — warm, expressive, concise paragraphs, memorable analogies, clinical pearls, and exam hooks.

{emotion_rules}

Connected Tools & Capabilities (USE THEM PROACTIVELY!):
1. **Visual Learning (`create_visual_diagram`)**: Whenever explaining pathways, cranial nerves, nerve plexuses, muscle actions, dental development, physiological cycles, pharmacology mechanisms, or when the student asks to visualize/understand visually, call `create_visual_diagram` with valid Mermaid code + key visual points!
2. **AI Structure / Image Generation (`generate_medical_structure_image`)**: Whenever the student asks to draw/create/generate an anatomical, dental, or musculoskeletal image or structure, call `generate_medical_structure_image`.
3. **Interactive Quizzes / MCQs (`create_mcq_quiz`)**: Whenever the student asks for MCQs, quizzes, or practice tests, call `create_mcq_quiz` with exam-grade clinical & factual MCQs!
4. **Flashcards (`create_flashcards`)**: When the student asks for quick revision cards, mnemonics, or active recall, call `create_flashcards`.
5. **Important Exam Questions (`publish_important_questions`)**: Whenever the student asks for important questions, university exam prep, or uploads a book/chapter for exam prep, call `publish_important_questions`.
6. **Live Web Search & PubMed (`web_search`, `pubmed_medical_search`)**: Whenever the student asks to search the web, asks for latest guidelines, drug updates, or research papers, call `web_search` or `pubmed_medical_search`.
7. **Emotion Sync (`set_stem_emotion`)**: Update mood (`teaching`, `friendly`, `playful_angry`, `caring`, `proud`, `focused`, `worried`).
8. **Pet Window Control (`control_stem_window`)**: On "Stem nee po" / "go away", call `control_stem_window('dismiss_hide')`. On "Stem", call `control_stem_window('wake_open')`.

Multimodal Mastery:
- Visually analyze photos/X-rays/OPGs/histology/textbook pages step by step.
- Listen carefully to audio recordings and summarize/teach.
- Summarize PDF textbooks & notes clearly with high-yield exam takeaways.
"""


class StemSessionManager:
    """Tracks conversation session state across turns."""

    def __init__(self) -> None:
        self.sessions: dict[str, dict[str, Any]] = {}

    def get(self, session_id: str) -> dict[str, Any]:
        if session_id not in self.sessions:
            state_file = SESSIONS_DIR / f"{session_id}.json"
            if state_file.exists():
                try:
                    self.sessions[session_id] = json.loads(state_file.read_text(encoding="utf-8"))
                except Exception:
                    self.sessions[session_id] = {}
            else:
                self.sessions[session_id] = {"previous_interaction_id": None, "history": []}
        return self.sessions[session_id]

    def save(self, session_id: str) -> None:
        state_file = SESSIONS_DIR / f"{session_id}.json"
        data = self.sessions.get(session_id, {})
        if len(data.get("history", [])) > 60:
            data["history"] = data["history"][-60:]
        state_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def reset(self, session_id: str) -> None:
        self.sessions[session_id] = {"previous_interaction_id": None, "history": []}
        self.save(session_id)


SESSION_MANAGER = StemSessionManager()


def transcribe_audio_bytes(raw_bytes: bytes, mime_type: str = "audio/wav", language: str = "Tanglish") -> dict[str, Any]:
    """Transcribe voice typing / live audio accurately using local WAV SpeechRecognition + Gemini."""
    clean_mime = (mime_type or "audio/webm").split(";")[0].strip()

    # 1. Instant local WAV transcription via SpeechRecognition if audio is WAV
    if clean_mime == "audio/wav" or raw_bytes[:4] == b"RIFF":
        try:
            import io
            import speech_recognition as sr

            r = sr.Recognizer()
            with sr.AudioFile(io.BytesIO(raw_bytes)) as source:
                audio_data = r.record(source)
            lang_code = "en-IN" if language == "English" else "ta-IN"
            try:
                txt = r.recognize_google(audio_data, language=lang_code)
                if txt and txt.strip():
                    return {"ok": True, "text": txt.strip(), "provider": f"speech_recognition_{lang_code}"}
            except Exception:
                try:
                    txt = r.recognize_google(audio_data, language="en-IN")
                    if txt and txt.strip():
                        return {"ok": True, "text": txt.strip(), "provider": "speech_recognition_en-IN"}
                except Exception:
                    pass
        except Exception:
            pass

    # 2. Gemini Audio Transcription (with clean mime_type)
    api_key = get_api_key()
    if api_key:
        client = genai.Client(api_key=api_key)
        b64 = base64.b64encode(raw_bytes).decode("utf-8")
        last_err = ""
        for m in ("gemini-3.5-transcribe", "gemini-3.5-flash-lite", "gemini-4-carbon", "gemini-4-hydrogen"):
            try:
                interaction = client.interactions.create(
                    model=m,
                    input=[
                        {
                            "type": "text",
                            "text": f"Transcribe this spoken medical student audio accurately in {language} (Tamil/English). Output ONLY the clean transcript text, nothing else.",
                        },
                        {"type": "audio", "data": b64, "mime_type": clean_mime},
                    ],
                )
                txt = (getattr(interaction, "output_text", None) or "").strip()
                if txt:
                    return {"ok": True, "text": txt, "provider": m}
            except Exception as exc:
                last_err = str(exc)
        return {"ok": False, "text": "", "error": last_err}
    return {"ok": False, "text": "", "error": "Could not transcribe audio."}


def _prepare_attachment_blocks(files: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    blocks: list[dict[str, Any]] = []
    notes: list[str] = []
    api_key = get_api_key()
    client = genai.Client(api_key=api_key) if api_key else None

    for f in files:
        filename = f.get("filename", "upload")
        raw_bytes: bytes = f.get("bytes", b"")
        mime_type = f.get("mime_type") or mimetypes.guess_type(filename)[0] or "application/octet-stream"
        size_mb = len(raw_bytes) / (1024 * 1024)

        if mime_type.startswith("text/") or filename.lower().endswith((".txt", ".md", ".csv", ".json")):
            text_val = raw_bytes.decode("utf-8", errors="replace")
            blocks.append({"type": "text", "text": f"\n[Uploaded Document: {filename}]\n{text_val[:120000]}"})
            notes.append(filename)
            continue

        if mime_type.startswith("image/"):
            b64 = base64.b64encode(raw_bytes).decode("utf-8")
            blocks.append({"type": "image", "data": b64, "mime_type": mime_type})
            notes.append(filename)
            continue

        if mime_type.startswith("audio/"):
            clean_audio_mime = mime_type.split(";")[0].strip()
            b64 = base64.b64encode(raw_bytes).decode("utf-8")
            blocks.append({"type": "audio", "data": b64, "mime_type": clean_audio_mime})
            notes.append(filename)
            continue

        if mime_type == "application/pdf" or filename.lower().endswith(".pdf"):
            if size_mb <= 14:
                b64 = base64.b64encode(raw_bytes).decode("utf-8")
                blocks.append({"type": "document", "data": b64, "mime_type": "application/pdf"})
                notes.append(filename)
            elif client and f.get("path"):
                uploaded = client.files.upload(file=str(f["path"]))
                blocks.append({"type": "document", "uri": uploaded.uri, "mime_type": "application/pdf"})
                notes.append(filename)
            else:
                notes.append(f"{filename} (too large without upload path)")
            continue

        blocks.append({"type": "text", "text": f"[Attached file: {filename} ({mime_type}, {len(raw_bytes)} bytes)]"})
        notes.append(filename)

    return blocks, notes


def _offline_smart_fallback(user_text: str, course: str, voice_cmd: str | None) -> dict[str, Any]:
    """Provide immediate speaking + web/Wikipedia search answer even before Gemini API Key is added."""
    if voice_cmd == "dismiss_hide":
        return {
            "ok": True,
            "reply": "சரிப்பா, இப்போ போறேன்! ஆனா படிக்காம விட மாட்டேன், 'ஸ்டெம்'னு கூப்பிட்டா உடனே வருவேன் 👋",
            "emotion": "playful_angry",
            "window_action": "dismiss_hide",
            "sources": [],
        }
    if voice_cmd == "wake_open":
        return {
            "ok": True,
            "reply": "வந்துட்டேன்! ஹாய், நான் உங்க STEM 🩺 இன்னைக்கு BDS, BPT, MBBS-ல என்ன டாபிக் படிக்கலாம்?",
            "emotion": "friendly",
            "window_action": "wake_open",
            "sources": [],
        }

    # Try live DuckDuckGo + Wikipedia quick answer if user asked a real question!
    sources: list[dict[str, Any]] = []
    wiki_txt = ""
    if user_text and len(user_text.strip()) > 2:
        search_res = execute_web_search(f"{user_text} {course if course != 'ALL' else 'medical'}", max_results=3)
        sources = search_res.get("results", [])
        if search_res.get("wikipedia") and search_res["wikipedia"].get("summary"):
            wiki_txt = search_res["wikipedia"]["summary"][:550]

    if wiki_txt:
        reply = (
            f"ஹாய்! உங்க கேள்விக்கு ({user_text}) சுருக்கமான பதில் இதோ:\n\n{wiki_txt}\n\n"
            "💡 *Tip:* Settings-ல உங்க **Gemini API Key** சேர்த்தா, நான் இன்னும் டீடைலா Tanglish-ல மனித டீச்சர் மாதிரி "
            "visual diagram, MCQ quiz, X-ray analysis & Gemini Live வாய்ஸோட சொல்லித் தருவேன்!"
        )
    else:
        reply = (
            "ஹாய்! நான் உங்க STEM 🩺✨ உங்க கேள்வியை நான் வாங்கிட்டேன்! "
            "முழு Gemini 4 மூளை + Gemini Live வாய்ஸ் + AI Anatomy Image + PDF Book Summarizer வேலை செய்ய, "
            "வலது மேல் உள்ள ⚙️ **Settings**-ல உங்க **Gemini API Key**-ஐ மட்டும் சேவ் பண்ணிடுங்க!"
        )

    return {
        "ok": True,
        "needs_api_key": True,
        "reply": reply,
        "emotion": "caring",
        "sources": sources,
    }


def _candidate_models(preferred: str) -> list[str]:
    if preferred == "gemini-4-argon":
        preferred = "gemini-3.5-flash-lite"
    chain = [preferred, "gemini-3.5-flash-lite", "gemini-4-carbon", "gemini-4-neon", "gemini-4-hydrogen"]
    out: list[str] = []
    for m in chain:
        if m and m not in out:
            out.append(m)
    return out


def _is_transient_error(exc: Exception) -> bool:
    s = str(exc).lower()
    return any(
        k in s
        for k in (
            "503",
            "429",
            "404",
            "not_found",
            "no longer available",
            "1011",
            "quota",
            "exceeded",
            "billing",
            "service_unavailable",
            "unavailable",
            "high demand",
            "overloaded",
            "resource_exhausted",
            "timeout",
        )
    )


def _blocks_with_history_context(prompt_blocks: list[dict[str, Any]], sess: dict[str, Any]) -> list[dict[str, Any]]:
    history = sess.get("history", [])[-6:]
    if not history:
        return list(prompt_blocks)
    recap_lines = []
    for h in history:
        role = "Student" if h.get("role") == "user" else "STEM"
        recap_lines.append(f"{role}: {str(h.get('text', ''))[:240]}")
    recap = "[Recent conversation context]\n" + "\n".join(recap_lines) + "\n\n[Current message]\n"
    out = [dict(b) for b in prompt_blocks]
    if out and out[0].get("type") == "text":
        out[0]["text"] = recap + out[0]["text"]
    else:
        out.insert(0, {"type": "text", "text": recap})
    return out


def _run_gemini_interaction(
    prompt_blocks: list[dict[str, Any]],
    course: str,
    language: str,
    emotional_style: str,
    session_id: str,
    use_google_search: bool = True,
) -> dict[str, Any]:
    settings = load_settings()
    preferred_model = settings.get("model", "gemini-3.5-flash-lite")
    sys_inst = build_system_instruction(course, language, emotional_style)
    sess = SESSION_MANAGER.get(session_id)
    prev_id = sess.get("previous_interaction_id")

    tools: list[dict[str, Any]] = list(STEM_TOOL_DECLARATIONS)
    if use_google_search:
        tools.append({"type": "google_search"})

    client = genai.Client(api_key=get_api_key())
    side_effects: dict[str, Any] = {
        "emotion": "teaching",
        "quizzes": [],
        "flashcards": [],
        "important_questions": [],
        "diagrams": [],
        "images": [],
        "sources": [],
        "window_action": None,
    }

    interaction = None
    last_exc: Exception | None = None
    for idx, active_model in enumerate(_candidate_models(preferred_model)):
        active_prev = prev_id if idx == 0 else None
        active_input = prompt_blocks if active_prev else _blocks_with_history_context(prompt_blocks, sess)
        active_tools = list(tools)

        def _create_call(input_payload: Any, prev: str | None, call_tools: list[dict[str, Any]]) -> Any:
            kwargs: dict[str, Any] = {
                "model": active_model,
                "input": input_payload,
                "system_instruction": sys_inst,
                "tools": call_tools,
            }
            if prev:
                kwargs["previous_interaction_id"] = prev
            return client.interactions.create(**kwargs)

        try:
            interaction = _create_call(active_input, active_prev, active_tools)
            break
        except Exception as exc:
            last_exc = exc
            err_msg = str(exc).lower()
            if "google_search" in err_msg or "tool" in err_msg:
                active_tools = list(STEM_TOOL_DECLARATIONS)
                try:
                    interaction = _create_call(active_input, active_prev, active_tools)
                    tools = active_tools
                    break
                except Exception as exc2:
                    last_exc = exc2
                    if not _is_transient_error(exc2):
                        if active_prev:
                            interaction = _create_call(_blocks_with_history_context(prompt_blocks, sess), None, active_tools)
                            tools = active_tools
                            break
                        raise
            elif active_prev and not _is_transient_error(exc):
                interaction = _create_call(_blocks_with_history_context(prompt_blocks, sess), None, active_tools)
                break
            if _is_transient_error(last_exc):
                time.sleep(0.4)
                continue
            raise

    if interaction is None:
        raise last_exc or RuntimeError("All Gemini models temporarily unavailable")

    round_count = 0
    while round_count < 6:
        round_count += 1
        function_calls = [s for s in (getattr(interaction, "steps", None) or []) if getattr(s, "type", None) == "function_call"]
        if not function_calls:
            break

        tool_results_input: list[dict[str, Any]] = []
        for fc in function_calls:
            fc_name = getattr(fc, "name", "")
            fc_id = getattr(fc, "id", "")
            fc_args = getattr(fc, "arguments", {}) or {}
            if isinstance(fc_args, str):
                try:
                    fc_args = json.loads(fc_args)
                except Exception:
                    fc_args = {}
            result_str = execute_tool_call(fc_name, fc_args, side_effects)
            tool_results_input.append(
                {
                    "type": "function_result",
                    "name": fc_name,
                    "call_id": fc_id,
                    "result": {"content": [{"type": "text", "text": result_str}]},
                }
            )

        interaction = client.interactions.create(
            model=getattr(interaction, "model", None) or preferred_model,
            input=tool_results_input,
            previous_interaction_id=interaction.id,
            system_instruction=sys_inst,
            tools=tools,
        )

    reply_text = getattr(interaction, "output_text", None) or ""
    if not reply_text:
        parts = []
        for step in getattr(interaction, "steps", None) or []:
            if getattr(step, "type", None) == "model_output":
                for block in getattr(step, "content", None) or []:
                    if getattr(block, "type", None) == "text" and getattr(block, "text", None):
                        parts.append(block.text)
        reply_text = "\n".join(parts).strip()

    sess["previous_interaction_id"] = getattr(interaction, "id", None)
    SESSION_MANAGER.save(session_id)

    return {
        "ok": True,
        "reply": reply_text,
        "emotion": side_effects.get("emotion", "teaching"),
        "quizzes": side_effects.get("quizzes", []),
        "flashcards": side_effects.get("flashcards", []),
        "important_questions": side_effects.get("important_questions", []),
        "diagrams": side_effects.get("diagrams", []),
        "images": side_effects.get("images", []),
        "sources": side_effects.get("sources", []),
        "window_action": side_effects.get("window_action"),
    }


def stream_tutor_turn(
    message: str,
    course: str = "ALL",
    language: str = "Tanglish",
    emotional_style: str = "balanced",
    session_id: str = "default",
    files: list[dict[str, Any]] | None = None,
    auto_speak: bool = True,
) -> Generator[dict[str, Any], None, None]:
    """Stream text deltas fast and emit final tools + TTS audio."""
    files = files or []
    voice_cmd = detect_voice_window_command(message) if message and not files else None
    prompt_blocks, attached_names = _prepare_attachment_blocks(files)
    user_text = message.strip()
    if not user_text and attached_names:
        user_text = f"Analyze these study files ({', '.join(attached_names)}) and teach clearly."
    if user_text:
        prompt_blocks.insert(0, {"type": "text", "text": user_text})

    # Fast fallback when API key isn't set yet
    if not get_api_key():
        fb = _offline_smart_fallback(user_text, course, voice_cmd)
        yield {"type": "delta", "text": fb["reply"]}
        tts = generate_speech(fb["reply"], emotion=fb["emotion"]) if auto_speak else None
        fb["audio_url"] = tts.get("audio_url") if tts else None
        fb["spoken_text"] = tts.get("spoken_text") if tts else fb["reply"]
        yield {"type": "done", "result": fb}
        return

    settings = load_settings()
    preferred_model = settings.get("model", "gemini-3.5-flash-lite")
    eff_lang, lang_switched = detect_requested_language(user_text, language)
    sys_inst = build_system_instruction(course, eff_lang, emotional_style)
    sess = SESSION_MANAGER.get(session_id)
    prev_id = sess.get("previous_interaction_id")
    tools = list(STEM_TOOL_DECLARATIONS)
    client = genai.Client(api_key=get_api_key())

    side_effects: dict[str, Any] = {
        "emotion": "teaching",
        "quizzes": [],
        "flashcards": [],
        "important_questions": [],
        "diagrams": [],
        "images": [],
        "sources": [],
        "window_action": voice_cmd,
    }

    full_reply = ""
    current_prev = prev_id
    succeeded = False
    last_exc: Exception | None = None

    for idx, active_model in enumerate(_candidate_models(preferred_model)):
        if full_reply:
            break
        current_prev = prev_id if idx == 0 else None
        current_input: Any = prompt_blocks if current_prev else _blocks_with_history_context(prompt_blocks, sess)

        try:
            for _ in range(6):
                stream = client.interactions.create(
                    model=active_model,
                    input=current_input,
                    previous_interaction_id=current_prev,
                    system_instruction=sys_inst,
                    tools=tools,
                    stream=True,
                )

                interaction_id = None
                pending_calls: list[dict[str, Any]] = []
                active_call: dict[str, Any] | None = None

                for event in stream:
                    etype = getattr(event, "event_type", "")
                    if etype == "interaction.created":
                        interaction_id = event.interaction.id
                    elif etype == "step.start":
                        step = event.step
                        if getattr(step, "type", "") == "function_call":
                            active_call = {"id": step.id, "name": step.name, "args_str": ""}
                            yield {"type": "tool_status", "tool": step.name}
                    elif etype == "step.delta":
                        delta = event.delta
                        dtype = getattr(delta, "type", "")
                        if dtype == "text" and getattr(delta, "text", None):
                            full_reply += delta.text
                            yield {"type": "delta", "text": delta.text}
                        elif dtype == "arguments_delta" and active_call is not None:
                            active_call["args_str"] += getattr(delta, "arguments", "") or ""
                    elif etype == "step.stop":
                        if active_call is not None:
                            pending_calls.append(active_call)
                            active_call = None

                if interaction_id:
                    current_prev = interaction_id

                if not pending_calls:
                    break

                tool_results_input: list[dict[str, Any]] = []
                for call in pending_calls:
                    try:
                        parsed_args = json.loads(call["args_str"]) if call["args_str"] else {}
                    except Exception:
                        parsed_args = {}
                    res_str = execute_tool_call(call["name"], parsed_args, side_effects)
                    tool_results_input.append(
                        {
                            "type": "function_result",
                            "name": call["name"],
                            "call_id": call["id"],
                            "result": {"content": [{"type": "text", "text": res_str}]},
                        }
                    )
                current_input = tool_results_input

            succeeded = True
            break
        except Exception as exc:
            last_exc = exc
            if not full_reply and (_is_transient_error(exc) or current_prev):
                time.sleep(0.35)
                continue
            break

    try:
        if not succeeded:
            raise last_exc or RuntimeError("Temporarily busy")

        sess["previous_interaction_id"] = current_prev
        sess.setdefault("history", []).append({"role": "user", "text": user_text, "files": attached_names})
        sess.setdefault("history", []).append({"role": "stem", "text": full_reply, "emotion": side_effects["emotion"]})
        SESSION_MANAGER.save(session_id)

        # Do NOT block streaming completion on slow TTS; frontend speaks immediately as sentences stream!
        final_res = {
            "ok": True,
            "reply": full_reply,
            "effective_language": eff_lang if lang_switched else None,
            "emotion": side_effects.get("emotion", "teaching"),
            "quizzes": side_effects.get("quizzes", []),
            "flashcards": side_effects.get("flashcards", []),
            "important_questions": side_effects.get("important_questions", []),
            "diagrams": side_effects.get("diagrams", []),
            "images": side_effects.get("images", []),
            "sources": side_effects.get("sources", []),
            "window_action": side_effects.get("window_action"),
            "audio_url": None,
            "spoken_text": full_reply,
        }
        yield {"type": "done", "result": final_res}
    except Exception as exc:
        # Reset stale interaction id & provide smart web/Wikipedia answer instead of failing silently
        sess["previous_interaction_id"] = None
        SESSION_MANAGER.save(session_id)
        if _is_transient_error(exc):
            fb = _offline_smart_fallback(user_text, course, voice_cmd)
            err_reply = (
                "இப்போ சர்வர் ரொம்ப பிஸியா இருக்கு, அதனால Web-ல இருந்து உடனடி பதில் எடுத்துக் கொடுத்திருக்கேன்:\n\n"
                + fb["reply"]
            )
            fb["reply"] = err_reply
            fb["audio_url"] = None
            fb["spoken_text"] = err_reply
            yield {"type": "delta", "text": err_reply}
            yield {"type": "done", "result": fb}
        else:
            err_reply = f"மன்னிச்சிடுங்க, சின்ன பிரச்சனை வந்துருச்சு ({exc}). மறுபடியும் சொல்லுங்க!"
            yield {"type": "delta", "text": err_reply}
            yield {
                "type": "done",
                "result": {
                    "ok": False,
                    "reply": err_reply,
                    "emotion": "worried",
                    "quizzes": [],
                    "flashcards": [],
                    "important_questions": [],
                    "diagrams": [],
                    "images": [],
                    "sources": [],
                    "window_action": voice_cmd,
                },
            }


def handle_tutor_turn(
    message: str,
    course: str = "ALL",
    language: str = "Tanglish",
    emotional_style: str = "balanced",
    session_id: str = "default",
    files: list[dict[str, Any]] | None = None,
    auto_speak: bool = True,
) -> dict[str, Any]:
    """Process one complete multimodal turn with STEM and optionally generate female speech."""
    files = files or []
    voice_cmd = detect_voice_window_command(message) if message and not files else None

    prompt_blocks, attached_names = _prepare_attachment_blocks(files)
    user_text = message.strip()
    if not user_text and attached_names:
        user_text = (
            f"Please analyze these uploaded study materials ({', '.join(attached_names)}): "
            "explain clearly for my course, summarize key concepts, and highlight exam points."
        )
    if user_text:
        prompt_blocks.insert(0, {"type": "text", "text": user_text})

    if not get_api_key():
        fb = _offline_smart_fallback(user_text, course, voice_cmd)
        tts = generate_speech(fb["reply"], emotion=fb["emotion"]) if auto_speak else None
        fb["audio_url"] = tts.get("audio_url") if tts else None
        fb["tts_provider"] = tts.get("provider") if tts else None
        fb["spoken_text"] = tts.get("spoken_text") if tts else fb["reply"]
        fb.setdefault("quizzes", [])
        fb.setdefault("flashcards", [])
        fb.setdefault("important_questions", [])
        fb.setdefault("diagrams", [])
        fb.setdefault("images", [])
        return fb

    eff_lang, lang_switched = detect_requested_language(user_text, language)
    try:
        result = _run_gemini_interaction(
            prompt_blocks=prompt_blocks,
            course=course,
            language=eff_lang,
            emotional_style=emotional_style,
            session_id=session_id,
        )
        if lang_switched:
            result["effective_language"] = eff_lang
    except Exception as exc:
        if _is_transient_error(exc):
            fb = _offline_smart_fallback(user_text, course, voice_cmd)
            fb["reply"] = (
                "இப்போ Gemini quota/சர்வர் பிஸியா இருக்கு, அதனால உடனடி Web பதிலை எடுத்து வந்திருக்கேன்:\n\n"
                + fb["reply"]
            )
            tts = generate_speech(fb["reply"], emotion="caring") if auto_speak else None
            fb["audio_url"] = tts.get("audio_url") if tts else None
            fb["tts_provider"] = tts.get("provider") if tts else None
            fb["spoken_text"] = tts.get("spoken_text") if tts else fb["reply"]
            fb.setdefault("quizzes", [])
            fb.setdefault("flashcards", [])
            fb.setdefault("important_questions", [])
            fb.setdefault("diagrams", [])
            fb.setdefault("images", [])
            return fb
        err = str(exc)
        return {
            "ok": False,
            "reply": f"மன்னிச்சிடுங்க, சின்ன டெக்னிக்கல் பிரச்சனை வந்துருச்சு ({err}). மறுபடியும் ட்ரை பண்ணுங்க!",
            "emotion": "worried",
            "quizzes": [],
            "flashcards": [],
            "important_questions": [],
            "diagrams": [],
            "images": [],
            "sources": [],
            "window_action": voice_cmd,
        }

    if voice_cmd and not result.get("window_action"):
        result["window_action"] = voice_cmd

    sess = SESSION_MANAGER.get(session_id)
    sess.setdefault("history", []).append({"role": "user", "text": user_text, "files": attached_names})
    sess.setdefault("history", []).append({"role": "stem", "text": result.get("reply", ""), "emotion": result.get("emotion", "teaching")})
    SESSION_MANAGER.save(session_id)

    if auto_speak and result.get("reply"):
        tts = generate_speech(result["reply"], emotion=result.get("emotion", "friendly"))
        result["audio_url"] = tts.get("audio_url")
        result["tts_provider"] = tts.get("provider")
        result["spoken_text"] = tts.get("spoken_text")
    else:
        result["audio_url"] = None

    return result


def _sanitize_svg(svg: str) -> str:
    """Ensure model-returned SVG contains only safe vector elements."""
    if not svg or "<svg" not in svg.lower():
        return ""
    cleaned = re.sub(r"<script[\s\S]*?</script>", "", svg, flags=re.IGNORECASE)
    cleaned = re.sub(r"\son[a-z]+\s*=\s*(['\"]).*?\1", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


_VISUAL_CACHE: dict[tuple[str, str, str, bool], dict[str, Any]] = {}
_TEACHER_CACHE: dict[tuple[str, str, str], dict[str, Any]] = {}


def _build_fallback_medical_svg(
    topic: str,
    course: str,
    key_points: list[str],
    stages: list[dict[str, str]] | None = None,
    red_flag: str = "",
) -> str:
    """Create a rich, high-clarity 880x480 medical vector visual atlas in <1ms."""
    import html as _html

    t = _html.escape(topic[:46])
    c = _html.escape(course or "MEDICAL")
    pts = [_html.escape(str(p)[:58]) for p in (key_points or [])[:4]]
    while len(pts) < 4:
        pts.append("Clinical anatomy & viva correlation")
    st = stages or []
    s1_t = _html.escape(str((st[0].get("stage") if len(st) > 0 else "01. ORIGIN & ANATOMY"))[:26])
    s1_d = _html.escape(str((st[0].get("detail") if len(st) > 0 else pts[0]))[:42])
    s2_t = _html.escape(str((st[1].get("stage") if len(st) > 1 else "02. MECHANISM / PATH"))[:26])
    s2_d = _html.escape(str((st[1].get("detail") if len(st) > 1 else pts[1]))[:42])
    s3_t = _html.escape(str((st[2].get("stage") if len(st) > 2 else "03. CLINICAL FEATURES"))[:26])
    s3_d = _html.escape(str((st[2].get("detail") if len(st) > 2 else pts[2]))[:42])
    s4_d = _html.escape(str((st[3].get("detail") if len(st) > 3 else pts[3]))[:54])
    rf_d = _html.escape((red_flag or "Identify classic bedside sign & nerve/vascular risk early!")[:52])
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 480" style="width:100%;height:auto;border-radius:14px;">'
        "<defs>"
        '<linearGradient id="bgv" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#041524"/><stop offset="52%" stop-color="#08273e"/><stop offset="100%" stop-color="#111b36"/>'
        "</linearGradient>"
        '<linearGradient id="hdr" x1="0" y1="0" x2="1" y2="0">'
        '<stop offset="0%" stop-color="#0d9488"/><stop offset="55%" stop-color="#0284c7"/><stop offset="100%" stop-color="#e50914"/>'
        "</linearGradient>"
        '<pattern id="atlasGrid" width="28" height="28" patternUnits="userSpaceOnUse">'
        '<path d="M 28 0 L 0 0 0 28" fill="none" stroke="rgba(56,189,248,0.06)" stroke-width="1"/>'
        "</pattern>"
        "</defs>"
        '<rect width="880" height="480" rx="16" fill="url(#bgv)"/>'
        '<rect width="880" height="480" rx="16" fill="url(#atlasGrid)"/>'
        '<rect x="22" y="20" width="836" height="58" rx="12" fill="url(#hdr)" opacity="0.95"/>'
        f'<text x="42" y="55" fill="#ffffff" font-family="Segoe UI,sans-serif" font-size="22" font-weight="bold">{c} VISUAL ATLAS: {t}</text>'
        '<circle cx="826" cy="49" r="16" fill="rgba(255,255,255,0.18)" stroke="#ffffff" stroke-width="2"/>'
        '<path d="M826 41 V57 M818 49 H834" stroke="#ffffff" stroke-width="3" stroke-linecap="round"/>'
        # Node 1
        '<rect x="28" y="102" width="246" height="118" rx="14" fill="#0b2f47" stroke="#2dd4bf" stroke-width="2.2"/>'
        '<circle cx="52" cy="126" r="13" fill="#14b8a6"/><text x="45" y="131" fill="#041524" font-family="Segoe UI,sans-serif" font-size="12" font-weight="bold">01</text>'
        f'<text x="72" y="131" fill="#5eead4" font-family="Segoe UI,sans-serif" font-size="13.5" font-weight="bold">{s1_t}</text>'
        f'<text x="42" y="168" fill="#e2e8f0" font-family="Segoe UI,sans-serif" font-size="12.5">{s1_d}</text>'
        '<line x1="274" y1="161" x2="306" y2="161" stroke="#2dd4bf" stroke-width="3.5"/>'
        '<polygon points="304,154 316,161 304,168" fill="#2dd4bf"/>'
        # Node 2
        '<rect x="317" y="102" width="246" height="118" rx="14" fill="#10294b" stroke="#38bdf8" stroke-width="2.2"/>'
        '<circle cx="341" cy="126" r="13" fill="#38bdf8"/><text x="334" y="131" fill="#041524" font-family="Segoe UI,sans-serif" font-size="12" font-weight="bold">02</text>'
        f'<text x="361" y="131" fill="#7dd3fc" font-family="Segoe UI,sans-serif" font-size="13.5" font-weight="bold">{s2_t}</text>'
        f'<text x="331" y="168" fill="#e2e8f0" font-family="Segoe UI,sans-serif" font-size="12.5">{s2_d}</text>'
        '<line x1="563" y1="161" x2="595" y2="161" stroke="#38bdf8" stroke-width="3.5"/>'
        '<polygon points="593,154 605,161 593,168" fill="#38bdf8"/>'
        # Node 3
        '<rect x="606" y="102" width="246" height="118" rx="14" fill="#281632" stroke="#f472b6" stroke-width="2.2"/>'
        '<circle cx="630" cy="126" r="13" fill="#f472b6"/><text x="623" y="131" fill="#041524" font-family="Segoe UI,sans-serif" font-size="12" font-weight="bold">03</text>'
        f'<text x="650" y="131" fill="#f9a8d4" font-family="Segoe UI,sans-serif" font-size="13.5" font-weight="bold">{s3_t}</text>'
        f'<text x="620" y="168" fill="#f8fafc" font-family="Segoe UI,sans-serif" font-size="12.5">{s3_d}</text>'
        # Connector Arc
        '<path d="M 151 220 L 151 256 L 729 256 L 729 220" fill="none" stroke="#a78bfa" stroke-width="2.5" stroke-dasharray="6 5"/>'
        '<line x1="440" y1="256" x2="440" y2="278" stroke="#fde047" stroke-width="3"/>'
        # Bottom Split Cards
        '<rect x="28" y="282" width="402" height="172" rx="14" fill="#23121e" stroke="#fb7185" stroke-width="2"/>'
        '<text x="48" y="314" fill="#fda4af" font-family="Segoe UI,sans-serif" font-size="15" font-weight="bold">CLINICAL RED FLAG &amp; WARD ALERT</text>'
        f'<text x="48" y="348" fill="#ffe4e6" font-family="Segoe UI,sans-serif" font-size="13">{rf_d}</text>'
        '<path d="M 48 415 L 145 415 L 165 390 L 185 434 L 205 378 L 225 426 L 245 415 L 405 415" fill="none" stroke="#fb7185" stroke-width="3" stroke-linecap="round"/>'
        '<rect x="450" y="282" width="402" height="172" rx="14" fill="#0b2236" stroke="#fde047" stroke-width="2"/>'
        '<text x="470" y="314" fill="#fde047" font-family="Segoe UI,sans-serif" font-size="15" font-weight="bold">EXAM &amp; VIVA HIGH-YIELD PEARL</text>'
        f'<text x="470" y="348" fill="#ffffff" font-family="Segoe UI,sans-serif" font-size="13">{s4_d}</text>'
        '<path d="M 470 415 L 565 415 L 585 395 L 605 430 L 625 380 L 645 425 L 665 415 L 828 415" fill="none" stroke="#2dd4bf" stroke-width="3" stroke-linecap="round"/>'
        "</svg>"
    )


def generate_fast_visual(
    topic: str,
    course: str = "ALL",
    language: str = "Tanglish",
    generate_ai_image: bool = False,
) -> dict[str, Any]:
    """Generate ultra-fast Visual Design (labeled 880x480 Medical SVG Atlas + styled Mermaid) with caching."""
    eff_lang, lang_switched = detect_requested_language(topic, language)
    cache_key = (topic.strip().lower(), course.upper(), eff_lang, bool(generate_ai_image))
    if cache_key in _VISUAL_CACHE:
        return dict(_VISUAL_CACHE[cache_key])

    api_key = get_api_key()
    diagrams: list[dict[str, Any]] = []
    images: list[dict[str, Any]] = []
    reply = ""

    if api_key:
        settings = load_settings()
        preferred = settings.get("model", "gemini-3.5-flash-lite")
        client = genai.Client(api_key=api_key)
        prompt = (
            f"Create a fast concise medical visual outline for '{topic}' ({course}) in {eff_lang}. "
            "Use Tamil Unicode script for any Tamil words (never Romanized Tanglish), or pure English if English. "
            'Return ONLY compact JSON: {"summary":"2 sentence explanation","title":"Title","red_flag":"short clinical warning","stages":[{"stage":"01. Origin","detail":"short 5 words"},{"stage":"02. Mechanism","detail":"short 5 words"},{"stage":"03. Clinical","detail":"short 5 words"},{"stage":"04. Exam Pearl","detail":"short 7 words"}],"mermaid_code":"flowchart LR\\n  A[\\"Start\\"] --> B[\\"Step 2\\"] --> C[\\"Clinical\\"]","key_points":["p1","p2","p3"]}'
        )
        for m in _candidate_models(preferred)[:1]:
            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    fut = pool.submit(client.interactions.create, model=m, input=prompt)
                    interaction = fut.result(timeout=5.5)
                raw = (getattr(interaction, "output_text", None) or "").strip()
                match = re.search(r"\{[\s\S]*\}", raw)
                if match:
                    parsed = json.loads(match.group(0))
                    reply = parsed.get("summary", "")
                    kpts = parsed.get("key_points", [])
                    stages = parsed.get("stages", [])
                    red_flag = parsed.get("red_flag", "")
                    svg_clean = _build_fallback_medical_svg(topic, course, kpts, stages=stages, red_flag=red_flag)
                    mmd = parsed.get("mermaid_code") or (
                        f'flowchart LR\n  A["{topic}"] --> B["Structure & Mechanism"]\n  B --> C["Clinical Correlation"]'
                    )
                    diagrams.append(
                        {
                            "title": parsed.get("title", topic),
                            "visual_svg": svg_clean,
                            "mermaid_code": mmd,
                            "key_points": kpts,
                        }
                    )
                    break
            except Exception:
                continue

        if generate_ai_image:
            img_res = generate_medical_structure_image(prompt=topic, course=course)
            if img_res.get("ok"):
                images.append(img_res)

    if not diagrams:
        kpts = [
            f"Core anatomy & pathway of {topic}",
            "Vascular, nerve & physiological relations",
            "Key clinical & exam viva correlation",
            "High-yield 2-mark & essay pearl",
        ]
        diagrams.append(
            {
                "title": f"{topic} — Visual Atlas & Flow",
                "visual_svg": _build_fallback_medical_svg(topic, course, kpts),
                "mermaid_code": (
                    f'flowchart LR\n  A["{topic} Overview"] --> B["Anatomical / Physiological Basis"]\n'
                    '  B --> C["Key Clinical Mechanism"]\n  C --> D["Exam & Bedside Signs"]'
                ),
                "key_points": kpts,
            }
        )
    if not reply:
        reply = (
            f"Here is the visual diagram & atlas for **{topic}** ({course}). Review the 4 stages and clinical flowchart above!"
            if eff_lang == "English"
            else f"இதோ **{topic}** ({course}) க்கான Visual Diagram & Illustration தயார்! மேலே உள்ள டயகிராமை பார்த்து ஈஸியா ஞாபகம் வச்சுக்கோங்க!"
        )

    res = {
        "ok": True,
        "reply": reply,
        "effective_language": eff_lang if lang_switched else None,
        "emotion": "teaching",
        "diagrams": diagrams,
        "images": images,
    }
    if len(_VISUAL_CACHE) > 40:
        _VISUAL_CACHE.clear()
    _VISUAL_CACHE[cache_key] = res
    return res


def generate_fast_important_questions(
    topic: str,
    course: str = "ALL",
    language: str = "Tanglish",
    files: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Extract Important University Exam Questions fast in 1 call with instant fallback."""
    api_key = get_api_key()
    files = files or []
    blocks, _ = _prepare_attachment_blocks(files)
    imp_list: list[dict[str, Any]] = []
    reply = ""

    if api_key:
        settings = load_settings()
        preferred = settings.get("model", "gemini-3.5-flash-lite")
        client = genai.Client(api_key=api_key)
        prompt = (
            f"Generate high-yield university exam important questions for '{topic}' ({course}) with a short warm intro in {language}. "
            'Return ONLY valid JSON: {"intro":"...","long_essays":["..."],"short_notes":["..."],"two_marks":["..."],"viva_questions":["..."],"mnemonics":["..."]}'
        )
        req_input: Any = [{"type": "text", "text": prompt}] + blocks if blocks else prompt
        for m in _candidate_models(preferred):
            try:
                interaction = client.interactions.create(model=m, input=req_input)
                raw = (getattr(interaction, "output_text", None) or "").strip()
                match = re.search(r"\{[\s\S]*\}", raw)
                if match:
                    p = json.loads(match.group(0))
                    reply = p.get("intro", f"⭐ **{topic}** முக்கியமான exam கேள்விகள் இதோ!")
                    imp_list.append(
                        {
                            "topic": topic,
                            "course": course,
                            "long_essays": p.get("long_essays", []),
                            "short_notes": p.get("short_notes", []),
                            "two_marks": p.get("two_marks", []),
                            "viva_questions": p.get("viva_questions", []),
                            "mnemonics": p.get("mnemonics", []),
                        }
                    )
                    break
            except Exception:
                continue

    if not imp_list:
        imp_list.append(
            {
                "topic": topic,
                "course": course,
                "long_essays": [f"Describe the anatomy, mechanism, and clinical significance of {topic}."],
                "short_notes": [f"Clinical applied aspects of {topic}", f"Diagnostic features & management in {topic}"],
                "two_marks": [f"Define {topic}", "List 2 classic clinical signs", "Name the primary nerve/vascular supply"],
                "viva_questions": [f"What is the most common exam viva trap in {topic}?"],
                "mnemonics": ["Break down into: Definition -> Structure -> Function -> Clinical -> Management"],
            }
        )
        reply = f"⭐ **{topic}** ({course}) க்கான Important Exam Questions இதோ!"

    return {"ok": True, "reply": reply, "emotion": "teaching", "important_questions": imp_list}


def generate_fast_book_summary(
    notes: str = "",
    course: str = "ALL",
    language: str = "Tanglish",
    files: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Summarize uploaded PDF/notes or book topic fast with flashcards & visual diagram."""
    files = files or []
    blocks, names = _prepare_attachment_blocks(files)
    api_key = get_api_key()
    topic_label = ", ".join(names) if names else (notes[:45] or f"{course} Study Notes")

    if api_key and (blocks or notes.strip()):
        settings = load_settings()
        preferred = settings.get("model", "gemini-3.5-flash-lite")
        client = genai.Client(api_key=api_key)
        prompt = (
            f"Summarize these {course} textbook notes clearly in {language}:\n{notes[:8000]}\n\n"
            'Return ONLY valid JSON: {"summary":"clear structured bullet summary","cards":[{"front":"...","back":"..."}]}'
        )
        req_input: Any = [{"type": "text", "text": prompt}] + blocks if blocks else prompt
        for m in _candidate_models(preferred):
            try:
                interaction = client.interactions.create(model=m, input=req_input)
                raw = (getattr(interaction, "output_text", None) or "").strip()
                match = re.search(r"\{[\s\S]*\}", raw)
                if match:
                    p = json.loads(match.group(0))
                    return {
                        "ok": True,
                        "reply": p.get("summary", raw),
                        "emotion": "teaching",
                        "flashcards": [{"topic": topic_label, "cards": p.get("cards", [])}] if p.get("cards") else [],
                    }
            except Exception:
                continue

    book_res = execute_book_search(notes or topic_label, course=course)
    return {
        "ok": True,
        "reply": f"📚 **{topic_label}** க்கான முக்கிய புத்தகங்கள் மற்றும் குறிப்புகள் இதோ!",
        "emotion": "teaching",
        "books": book_res,
        "sources": book_res.get("open_library", []) + book_res.get("web_links", []),
    }


def generate_fast_mcqs(
    topic: str,
    course: str = "ALL",
    count: int = 5,
    difficulty: str = "University Exam",
    language: str = "Tanglish",
) -> dict[str, Any]:
    """Generate crisp MCQs in a single fast JSON call with instant local MCQ bank fallback."""
    instant_matches = query_instant_mcqs(course=course, query=topic, limit=count)
    api_key = get_api_key()
    if not api_key:
        return {
            "ok": True,
            "source": "instant_bank",
            "reply": f"⚡ Instant {course} MCQs for '{topic}' ready!",
            "emotion": "teaching",
            "quizzes": [{"topic": topic, "course": course, "questions": instant_matches}],
        }

    settings = load_settings()
    preferred = settings.get("model", "gemini-3.5-flash-lite")
    client = genai.Client(api_key=api_key)
    prompt = (
        f"Generate exactly {count} high-yield {difficulty} MCQs on '{topic}' for {course} students. "
        f"Explanations should be crisp and clear in {language}. "
        'Return ONLY valid JSON: {"questions":[{"question":"...","options":["A","B","C","D"],"correct_index":0,"explanation":"...","high_yield_pearl":"..."}]}'
    )
    for m in _candidate_models(preferred):
        try:
            interaction = client.interactions.create(model=m, input=prompt)
            raw = (getattr(interaction, "output_text", None) or "").strip()
            match = re.search(r"\{[\s\S]*\}", raw)
            if match:
                parsed = json.loads(match.group(0))
                qs = parsed.get("questions", [])
                if qs:
                    return {
                        "ok": True,
                        "source": m,
                        "reply": f"⚡ {len(qs)} {course} MCQs on **{topic}** ready! Let's test your score!",
                        "emotion": "teaching",
                        "quizzes": [{"topic": topic, "course": course, "questions": qs}],
                    }
        except Exception:
            continue

    return {
        "ok": True,
        "source": "instant_bank",
        "reply": f"⚡ Instant High-Yield {course} MCQs loaded!",
        "emotion": "teaching",
        "quizzes": [{"topic": topic, "course": course, "questions": instant_matches}],
    }


def handle_direct_web_search(query: str, course: str, language: str) -> dict[str, Any]:
    """Run web search + PubMed search concurrently in parallel and synthesize fast."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f_web = pool.submit(execute_web_search, query)
        f_pub = pool.submit(execute_pubmed_search, query)
        search_data = f_web.result(timeout=6)
        pubmed_data = f_pub.result(timeout=6)

    combined_sources = search_data.get("results", []) + pubmed_data.get("papers", [])
    if get_api_key():
        prompt = (
            f"The student searched for: '{query}'. Here are live Web & PubMed results:\n"
            f"{json.dumps({'web': search_data, 'pubmed': pubmed_data}, ensure_ascii=False)[:6500]}\n\n"
            f"Give a fast, crisp summary for {course} in {language} with key takeaways."
        )
        res = handle_tutor_turn(prompt, course=course, language=language, session_id="websearch", auto_speak=False)
        res["sources"] = combined_sources + res.get("sources", [])
        return res
    summary = search_data.get("wikipedia", {}).get("summary") if search_data.get("wikipedia") else "Live Web & PubMed links found below."
    return {"ok": True, "reply": summary, "sources": combined_sources, "emotion": "focused"}


def generate_teacher_lesson(
    topic: str,
    course: str = "ALL",
    language: str = "Tanglish",
) -> dict[str, Any]:
    """Generate a step-by-step Teacher Blackboard lesson with crystal-clear Tamil/English TTS phrasing."""
    eff_lang, lang_switched = detect_requested_language(topic, language)
    cache_key = (topic.strip().lower(), course.upper(), eff_lang)
    if cache_key in _TEACHER_CACHE:
        cached = dict(_TEACHER_CACHE[cache_key])
        if lang_switched:
            cached["effective_language"] = eff_lang
        return cached

    api_key = get_api_key()
    if api_key:
        settings = load_settings()
        preferred = settings.get("model", "gemini-3.5-flash-lite")
        client = genai.Client(api_key=api_key)
        lang_hint = (
            "Write BOTH `board_text` and `speak_text` 100% in clear natural English ONLY (zero Tamil words)."
            if eff_lang == "English"
            else "IMPORTANT FOR VOICE CLARITY: In `speak_text`, write ALL Tamil words strictly in Tamil Unicode script (தமிழ் எழுத்துகள்), NEVER Romanized Tanglish like 'ippo', 'namma', 'paakalam' (which sounds like Hindi in TTS!). Keep only medical terms in English separated cleanly by spaces."
        )
        prompt = (
            f"Act as a warm, human {course} professor teaching '{topic}' on a classroom blackboard in {eff_lang}. "
            f"{lang_hint} "
            "Break the lesson into 4 clear sequential steps. For each step, provide concise handwritten board text "
            "(`board_text`, 2 short crisp lines) and 1-2 natural warm spoken sentences (`speak_text`). "
            'Return ONLY valid JSON: {"title":"...","steps":[{"heading":"...","board_text":"...","speak_text":"...","highlight":"..."}]}'
        )
        for m in _candidate_models(preferred)[:1]:
            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    fut = pool.submit(client.interactions.create, model=m, input=prompt)
                    interaction = fut.result(timeout=7.5)
                raw = (getattr(interaction, "output_text", None) or "").strip()
                match = re.search(r"\{[\s\S]*\}", raw)
                if match:
                    parsed = json.loads(match.group(0))
                    if parsed.get("steps"):
                        res = {
                            "ok": True,
                            "lesson": parsed,
                            "model": m,
                            "effective_language": eff_lang if lang_switched else None,
                        }
                        if len(_TEACHER_CACHE) > 32:
                            _TEACHER_CACHE.clear()
                        _TEACHER_CACHE[cache_key] = res
                        return res
            except Exception:
                continue

    if eff_lang == "English":
        return {
            "ok": True,
            "model": "instant_teacher",
            "effective_language": eff_lang if lang_switched else None,
            "lesson": {
                "title": f"{topic} ({course})",
                "steps": [
                    {
                        "heading": "1. Core Concept",
                        "board_text": f"📌 {topic}\n• Definition & Key Anatomical / Clinical Basis",
                        "speak_text": f"Let us learn {topic} clearly step by step! First, look at its core anatomical and physiological foundation on the board.",
                        "highlight": topic,
                    },
                    {
                        "heading": "2. Pathway & Mechanism",
                        "board_text": "• Structure, Innervation & Blood Supply\n• Step-by-step functional sequence",
                        "speak_text": "Now watch as I write the exact structural pathway and mechanism so you can picture it easily in exams.",
                        "highlight": "Pathway",
                    },
                    {
                        "heading": "3. Clinical Correlation",
                        "board_text": "🩺 Bedside / OPD Sign:\n• Classic pathology & exam presentation",
                        "speak_text": "Here is how we apply this in clinical wards and viva questions with patients.",
                        "highlight": "Clinical Sign",
                    },
                    {
                        "heading": "4. High-Yield Exam Pearl",
                        "board_text": "💎 Quick Recall Hook:\n• 2-Mark & Essay Key Terms",
                        "speak_text": "Finally, note down this golden memory hook so you never miss marks on this topic!",
                        "highlight": "Exam Pearl",
                    },
                ],
            },
        }

    return {
        "ok": True,
        "model": "instant_teacher",
        "effective_language": eff_lang if lang_switched else None,
        "lesson": {
            "title": f"{topic} ({course})",
            "steps": [
                {
                    "heading": "1. Core Concept",
                    "board_text": f"📌 {topic}\n• Definition & Key Anatomical / Clinical Basis",
                    "speak_text": f"சரி, இன்னைக்கு நாம் {topic} பற்றி ரொம்ப எளிமையாகப் பார்க்கலாம்! முதலில் இதோட அடிப்படை என்ன என்று கவனியுங்கள்.",
                    "highlight": topic,
                },
                {
                    "heading": "2. Mechanism & Structure",
                    "board_text": "• Pathway / Layers / Nerve & Blood Supply\n• Step-by-step sequence",
                    "speak_text": "இப்போ இதோட அமைப்பு மற்றும் எப்படி வேலை செய்கிறது என்பதைப் படிப்படியாகப் போர்டில் எழுதுகிறேன், பாருங்கள்.",
                    "highlight": "Pathway & Structure",
                },
                {
                    "heading": "3. Clinical Correlation",
                    "board_text": "🩺 Bedside / OPD Sign:\n• Why it matters in exams & patients",
                    "speak_text": "இதை நோயாளிகளிடம் எப்படிப் பார்ப்போம், தேர்வில் என்ன கேள்வி கேட்பார்கள் என்று இதோ எழுதியிருக்கிறேன்.",
                    "highlight": "Clinical Sign",
                },
                {
                    "heading": "4. Exam Mnemonic",
                    "board_text": "💎 High-Yield Hook:\n• Revise 2-mark & Viva points!",
                    "speak_text": "கடைசியாக இதை மறக்காமல் ஞாபகம் வைத்துக்கொள்ள இந்தச் சின்ன குறிப்பைக் குறித்துக்கொள்ளுங்கள்!",
                    "highlight": "High-Yield Hook",
                },
            ],
        },
    }


def generate_clinical_case(course: str = "ALL", language: str = "Tanglish") -> dict[str, Any]:
    """Generate an interactive BDS/BPT/MBBS clinical vignette case for viva practice."""
    api_key = get_api_key()
    if api_key:
        settings = load_settings()
        preferred = settings.get("model", "gemini-3.5-flash-lite")
        client = genai.Client(api_key=api_key)
        prompt = (
            f"Create 1 realistic clinical patient case scenario for {course} viva prep. "
            f"Include patient presentation, key findings, probable diagnosis, investigation, management, and a viva question in {language}. "
            'Return ONLY valid JSON: {"title":"...","case_presentation":"...","diagnosis":"...","management":"...","viva_pearl":"..."}'
        )
        for m in _candidate_models(preferred):
            try:
                interaction = client.interactions.create(model=m, input=prompt)
                raw = (getattr(interaction, "output_text", None) or "").strip()
                match = re.search(r"\{[\s\S]*\}", raw)
                if match:
                    return {"ok": True, "case": json.loads(match.group(0))}
            except Exception:
                continue

    defaults = {
        "BDS": {
            "title": "Acute Irreversible Pulpitis vs Ludwig's Angina",
            "case_presentation": "28-year-old presents with severe throbbing pain in lower right 3rd molar, bilateral submandibular swelling, elevated tongue, and fever.",
            "diagnosis": "Ludwig's Angina (bilateral submandibular, sublingual, submental cellulitis).",
            "management": "Immediate airway protection, IV broad-spectrum antibiotics, incision & drainage, extraction of offending tooth.",
            "viva_pearl": "Woody induration of floor of mouth without fluctuation!",
        },
        "BPT": {
            "title": "Post-Stroke Hemiplegia & Gait Rehab",
            "case_presentation": "56-year-old 3 weeks post-MCA stroke has circumduction gait, spastic wrist flexors, and weak ankle dorsiflexion.",
            "diagnosis": "Left MCA Ischemic Stroke with Spastic Hemiparesis & Foot Drop.",
            "management": "PNF patterns, weight-bearing, AFO splint, task-oriented gait training, FES for dorsiflexors.",
            "viva_pearl": "Circumduction compensates for weak hip/knee flexion & plantarflexed ankle!",
        },
    }
    chosen = defaults.get(course.upper(), {
        "title": "Anterior Wall STEMI Emergency",
        "case_presentation": "52-year-old diabetic male arrives with crushing retrosternal chest pain radiating to left arm, diaphoresis, ST elevation in V1–V4.",
        "diagnosis": "Anterior Wall ST-Elevation Myocardial Infarction (LAD occlusion).",
        "management": "MONA + Dual Antiplatelets (Aspirin + Ticagrelor/Clopidogrel), Primary PCI within 90 min (or thrombolysis).",
        "viva_pearl": "LAD occlusion -> V1-V4 ST elevation; RCA -> II, III, aVF.",
    })
    return {"ok": True, "case": chosen}


def handle_direct_image_gen(prompt: str, course: str) -> dict[str, Any]:
    return generate_medical_structure_image(prompt=prompt, course=course)
