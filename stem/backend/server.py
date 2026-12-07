"""FastAPI server for STEM AI Medical Tutor (Desktop Pet + Gemini Live + Copilot Studio)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, Query, Request, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import (
    BASE_DIR,
    COURSE_CURRICULUM,
    FEMALE_VOICE_OPTIONS,
    UPLOADS_DIR,
    get_api_key,
    load_profile,
    load_settings,
    save_api_key,
    save_profile,
    save_settings,
)
from .live_bridge import handle_gemini_live_ws
from .mcq_bank import CURATED_TOPICS_CATALOG, SPECIALIZATIONS, query_instant_mcqs
from .security import (
    _load_users,
    check_rate_limit,
    compute_security_status,
    get_google_client_id,
    login_email_user,
    register_email_user,
    save_env_secret,
    save_google_client_id,
    send_phone_otp,
    verify_firebase_id_token,
    verify_google_id_token,
    verify_phone_otp,
    verify_session_token,
)
from .tools import execute_book_search
from .tts_engine import generate_speech, synthesize_edge_tts_bytes
from .tutor_agent import (
    SESSION_MANAGER,
    detect_voice_window_command,
    generate_clinical_case,
    generate_fast_book_summary,
    generate_fast_important_questions,
    generate_fast_mcqs,
    generate_fast_visual,
    generate_teacher_lesson,
    handle_direct_image_gen,
    handle_direct_web_search,
    handle_tutor_turn,
    stream_tutor_turn,
    transcribe_audio_bytes,
)

STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="STEM — AI Medical Copilot (BDS / BPT / MBBS)")

ALLOWED_ORIGINS = [
    "http://127.0.0.1:8765",
    "http://localhost:8765",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)

_PUBLIC_PATHS = {
    "/",
    "/pet",
    "/api/health",
    "/api/state",
    "/api/security/status",
    "/api/auth/register",
    "/api/auth/login",
    "/api/auth/logout",
    "/api/auth/phone/send-otp",
    "/api/auth/phone/verify-otp",
    "/api/auth/google",
    "/api/auth/firebase",
    "/api/auth/setup-providers",
}


@app.middleware("http")
async def security_and_auth_middleware(request: Request, call_next):
    path = request.url.path
    client_ip = request.client.host if request.client else "local"

    if path.startswith("/api/") and not check_rate_limit(f"api:{client_ip}", max_hits=180, window_sec=60):
        return JSONResponse({"ok": False, "error": "Too many requests. Please slow down."}, status_code=429)

    token = request.cookies.get("stem_session")
    if not token:
        auth_hdr = request.headers.get("Authorization", "")
        if auth_hdr.startswith("Bearer "):
            token = auth_hdr[7:].strip()
    user = verify_session_token(token)
    request.state.user = user

    settings = load_settings()
    if settings.get("auth_lock_enabled", True) and path.startswith("/api/") and path not in _PUBLIC_PATHS:
        if not user:
            return JSONResponse(
                {"ok": False, "auth_required": True, "error": "Authentication required. Please log in to continue."},
                status_code=401,
            )

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), geolocation=(), microphone=(self)"
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

LIVE_STATE: dict[str, Any] = {
    "emotion": "friendly",
    "bubble_text": "ஹாய்! நான் STEM 🩺 டபுள்-டேப் பண்ணுங்க அல்லது பேசுங்க!",
    "speaking": False,
    "studio_open": True,
    "pet_visible": True,
    "listening": False,
}

DESKTOP_BRIDGE: Any = None


class ConnectionHub:
    """Broadcast live state changes to both Pet and Studio windows."""

    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.clients.add(ws)
        await ws.send_json({"type": "state", "state": LIVE_STATE})

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self.clients):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)


HUB = ConnectionHub()


def _trigger_desktop_action(action: str | None) -> None:
    if not action or not DESKTOP_BRIDGE:
        return
    try:
        if action == "wake_open":
            LIVE_STATE["studio_open"] = True
            LIVE_STATE["pet_visible"] = True
            DESKTOP_BRIDGE.open_studio()
        elif action == "dismiss_hide":
            LIVE_STATE["studio_open"] = False
            DESKTOP_BRIDGE.dismiss_tutor()
        elif action == "minimize_to_pet":
            LIVE_STATE["studio_open"] = False
            DESKTOP_BRIDGE.minimize_to_pet()
    except Exception:
        pass


class SettingsPayload(BaseModel):
    api_key: str | None = None
    google_client_id: str | None = None
    firebase_api_key: str | None = None
    firebase_auth_domain: str | None = None
    firebase_project_id: str | None = None
    allow_open_signup: bool | None = None
    model: str | None = None
    voice: str | None = None
    tts_provider: str | None = None
    default_course: str | None = None
    default_language: str | None = None
    emotional_style: str | None = None
    auto_speak: bool | None = None
    wake_word_enabled: bool | None = None
    auth_lock_enabled: bool | None = None
    privacy_blur_enabled: bool | None = None


class ProviderSetupPayload(BaseModel):
    google_client_id: str | None = None
    fast2sms_api_key: str | None = None
    twilio_sid: str | None = None
    twilio_token: str | None = None
    twilio_from: str | None = None
    sms_webhook_url: str | None = None
    firebase_api_key: str | None = None
    firebase_auth_domain: str | None = None
    firebase_project_id: str | None = None


class EmailAuthPayload(BaseModel):
    email: str
    password: str
    name: str = "Doctor"


class PhoneOtpRequestPayload(BaseModel):
    phone: str


class PhoneOtpVerifyPayload(BaseModel):
    phone: str
    otp: str
    name: str = "Doctor"


class GoogleAuthPayload(BaseModel):
    credential: str


class PetCommandPayload(BaseModel):
    action: str | None = None
    emotion: str | None = None
    bubble_text: str | None = None
    speaking: bool | None = None
    transcript: str | None = None
    speak: bool = False


class TtsPayload(BaseModel):
    text: str
    emotion: str = "friendly"
    voice: str | None = None


class WebSearchPayload(BaseModel):
    query: str
    course: str = "ALL"
    language: str = "Tanglish"


class ImageGenPayload(BaseModel):
    prompt: str
    course: str = "ALL"


class ProfilePayload(BaseModel):
    name: str | None = None
    course: str | None = None
    year: str | None = None
    goal: str | None = None
    focus_subjects: list[str] | None = None
    mcq_answered: int | None = None
    mcq_correct: int | None = None
    streak: int | None = None
    recent_topics: list[str] | None = None


@app.get("/")
async def serve_studio() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/pet")
async def serve_pet() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "pet.html"))


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {"status": "ok", "name": "STEM", "api_key_configured": bool(get_api_key())}


def _set_auth_cookie(resp: JSONResponse, token: str) -> None:
    resp.set_cookie(
        key="stem_session",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=86400 * 7,
        path="/",
    )


@app.post("/api/auth/register")
async def auth_register(payload: EmailAuthPayload, request: Request) -> JSONResponse:
    ip = request.client.host if request.client else "local"
    res = register_email_user(payload.email, payload.password, payload.name, client_ip=ip)
    status = res.pop("status", 200 if res.get("ok") else 400)
    resp = JSONResponse(res, status_code=status)
    if res.get("ok") and res.get("token"):
        _set_auth_cookie(resp, res["token"])
    return resp


@app.post("/api/auth/login")
async def auth_login(payload: EmailAuthPayload, request: Request) -> JSONResponse:
    ip = request.client.host if request.client else "local"
    res = login_email_user(payload.email, payload.password, client_ip=ip)
    status = res.pop("status", 200 if res.get("ok") else 401)
    resp = JSONResponse(res, status_code=status)
    if res.get("ok") and res.get("token"):
        _set_auth_cookie(resp, res["token"])
    return resp


@app.post("/api/auth/phone/send-otp")
async def auth_phone_send(payload: PhoneOtpRequestPayload, request: Request) -> JSONResponse:
    ip = request.client.host if request.client else "local"
    res = send_phone_otp(payload.phone, client_ip=ip)
    status = res.pop("status", 200 if res.get("ok") else 400)
    return JSONResponse(res, status_code=status)


@app.post("/api/auth/phone/verify-otp")
async def auth_phone_verify(payload: PhoneOtpVerifyPayload) -> JSONResponse:
    res = verify_phone_otp(payload.phone, payload.otp, payload.name)
    status = res.pop("status", 200 if res.get("ok") else 401)
    resp = JSONResponse(res, status_code=status)
    if res.get("ok") and res.get("token"):
        _set_auth_cookie(resp, res["token"])
    return resp


@app.post("/api/auth/google")
async def auth_google(payload: GoogleAuthPayload) -> JSONResponse:
    res = await asyncio.to_thread(verify_google_id_token, payload.credential)
    status = res.pop("status", 200 if res.get("ok") else 401)
    resp = JSONResponse(res, status_code=status)
    if res.get("ok") and res.get("token"):
        _set_auth_cookie(resp, res["token"])
    return resp


@app.post("/api/auth/firebase")
async def auth_firebase(payload: GoogleAuthPayload) -> JSONResponse:
    res = await asyncio.to_thread(verify_firebase_id_token, payload.credential)
    status = res.pop("status", 200 if res.get("ok") else 401)
    resp = JSONResponse(res, status_code=status)
    if res.get("ok") and res.get("token"):
        _set_auth_cookie(resp, res["token"])
    return resp


@app.post("/api/auth/setup-providers")
async def auth_setup_providers(payload: ProviderSetupPayload, request: Request) -> JSONResponse:
    users = _load_users()
    user = getattr(request.state, "user", None)
    if len(users) > 0 and not user:
        return JSONResponse(
            {"ok": False, "error": "உரிமையாளர் கணக்கு ஏற்கனவே உள்ளது — Login செய்த பிறகுதான் Auth Provider-களை மாற்ற முடியும்."},
            status_code=403,
        )
    if payload.google_client_id is not None and payload.google_client_id.strip():
        save_google_client_id(payload.google_client_id)
    if payload.fast2sms_api_key is not None and payload.fast2sms_api_key.strip():
        save_env_secret("FAST2SMS_API_KEY", payload.fast2sms_api_key)
    if payload.twilio_sid is not None and payload.twilio_sid.strip():
        save_env_secret("TWILIO_ACCOUNT_SID", payload.twilio_sid)
    if payload.twilio_token is not None and payload.twilio_token.strip():
        save_env_secret("TWILIO_AUTH_TOKEN", payload.twilio_token)
    if payload.twilio_from is not None and payload.twilio_from.strip():
        save_env_secret("TWILIO_FROM_NUMBER", payload.twilio_from)
    if payload.sms_webhook_url is not None and payload.sms_webhook_url.strip():
        save_env_secret("STEM_SMS_WEBHOOK_URL", payload.sms_webhook_url)
    if payload.firebase_api_key is not None and payload.firebase_api_key.strip():
        save_env_secret("FIREBASE_API_KEY", payload.firebase_api_key)
    if payload.firebase_auth_domain is not None and payload.firebase_auth_domain.strip():
        save_env_secret("FIREBASE_AUTH_DOMAIN", payload.firebase_auth_domain)
    if payload.firebase_project_id is not None and payload.firebase_project_id.strip():
        save_env_secret("FIREBASE_PROJECT_ID", payload.firebase_project_id)
    return {"ok": True, "security": compute_security_status()}


@app.post("/api/auth/logout")
async def auth_logout() -> JSONResponse:
    resp = JSONResponse({"ok": True})
    resp.delete_cookie("stem_session", path="/")
    return resp


@app.get("/api/security/status")
async def security_status(request: Request) -> dict[str, Any]:
    status = compute_security_status()
    status["authenticated"] = bool(getattr(request.state, "user", None))
    status["user"] = getattr(request.state, "user", None)
    return {"ok": True, **status}


@app.get("/api/state")
async def get_state(request: Request) -> dict[str, Any]:
    settings = load_settings()
    key = get_api_key()
    user = getattr(request.state, "user", None)
    return {
        "live": LIVE_STATE,
        "settings": settings,
        "profile": load_profile(),
        "catalog": CURATED_TOPICS_CATALOG,
        "specializations": SPECIALIZATIONS,
        "api_key_configured": bool(key),
        "api_key_masked": f"{key[:6]}...{key[-4:]}" if len(key) > 10 else ("configured" if key else ""),
        "voices": FEMALE_VOICE_OPTIONS,
        "curriculum": COURSE_CURRICULUM,
        "authenticated": bool(user),
        "auth_user": user,
        "auth_lock_enabled": bool(settings.get("auth_lock_enabled", True)),
        "google_client_id": get_google_client_id(),
        "security": compute_security_status(),
    }


@app.get("/api/profile")
async def get_profile() -> dict[str, Any]:
    return {"ok": True, "profile": load_profile()}


@app.post("/api/profile")
async def update_profile(payload: ProfilePayload) -> dict[str, Any]:
    updated = save_profile(payload.model_dump(exclude_none=True))
    return {"ok": True, "profile": updated}


@app.get("/api/mcqs/instant")
async def get_instant_mcqs(course: str = "ALL", q: str = "", subject: str = "", limit: int = 12) -> dict[str, Any]:
    return {"ok": True, "questions": query_instant_mcqs(course=course, query=q, subject=subject, limit=limit)}


@app.post("/api/quiz-fast")
async def quiz_fast_endpoint(
    topic: str = Form("High-Yield Medical"),
    course: str = Form("ALL"),
    language: str = Form("Tanglish"),
    count: int = Form(5),
    difficulty: str = Form("University Exam"),
) -> JSONResponse:
    result = await asyncio.to_thread(generate_fast_mcqs, topic, course, count, difficulty, language)
    return JSONResponse(result)


@app.post("/api/settings")
async def update_settings(payload: SettingsPayload) -> dict[str, Any]:
    if payload.api_key is not None and payload.api_key.strip():
        save_api_key(payload.api_key.strip())
    if payload.google_client_id is not None:
        save_google_client_id(payload.google_client_id.strip())
    updates = payload.model_dump(exclude={"api_key"}, exclude_none=True)
    updated = save_settings(updates)
    return {"ok": True, "settings": updated, "api_key_configured": bool(get_api_key()), "security": compute_security_status()}


@app.post("/api/transcribe")
async def transcribe_endpoint(
    audio: UploadFile = File(...),
    language: str = Form("Tanglish"),
) -> JSONResponse:
    raw = await audio.read()
    res = await asyncio.to_thread(
        transcribe_audio_bytes,
        raw,
        audio.content_type or "audio/webm",
        language,
    )
    return JSONResponse(res)


@app.post("/api/chat")
async def chat_endpoint(
    message: str = Form(""),
    course: str = Form("ALL"),
    language: str = Form("Tanglish"),
    emotional_style: str = Form("balanced"),
    session_id: str = Form("default"),
    auto_speak: bool = Form(True),
    files: list[UploadFile] = File(default=[]),
) -> JSONResponse:
    prepared_files: list[dict[str, Any]] = []
    for f in files:
        raw = await f.read()
        save_path = UPLOADS_DIR / Path(f.filename or "upload.bin").name
        save_path.write_bytes(raw)
        prepared_files.append(
            {
                "filename": f.filename or "upload.bin",
                "mime_type": f.content_type,
                "bytes": raw,
                "path": save_path,
            }
        )

    result = await asyncio.to_thread(
        handle_tutor_turn,
        message=message,
        course=course,
        language=language,
        emotional_style=emotional_style,
        session_id=session_id,
        files=prepared_files,
        auto_speak=auto_speak,
    )

    LIVE_STATE["emotion"] = result.get("emotion", "teaching")
    if result.get("reply"):
        LIVE_STATE["bubble_text"] = result["reply"].strip().splitlines()[0][:95]
    if result.get("window_action"):
        _trigger_desktop_action(result["window_action"])

    await HUB.broadcast({"type": "state", "state": LIVE_STATE, "turn": result})
    return JSONResponse(result)


@app.post("/api/chat-stream")
async def chat_stream_endpoint(
    message: str = Form(""),
    course: str = Form("ALL"),
    language: str = Form("Tanglish"),
    emotional_style: str = Form("balanced"),
    session_id: str = Form("default"),
    auto_speak: bool = Form(True),
    files: list[UploadFile] = File(default=[]),
) -> StreamingResponse:
    prepared_files: list[dict[str, Any]] = []
    for f in files:
        raw = await f.read()
        save_path = UPLOADS_DIR / Path(f.filename or "upload.bin").name
        save_path.write_bytes(raw)
        prepared_files.append(
            {
                "filename": f.filename or "upload.bin",
                "mime_type": f.content_type,
                "bytes": raw,
                "path": save_path,
            }
        )

    async def event_gen():
        loop = asyncio.get_running_loop()
        q: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        def _worker() -> None:
            try:
                for item in stream_tutor_turn(
                    message=message,
                    course=course,
                    language=language,
                    emotional_style=emotional_style,
                    session_id=session_id,
                    files=prepared_files,
                    auto_speak=auto_speak,
                ):
                    loop.call_soon_threadsafe(q.put_nowait, item)
            finally:
                loop.call_soon_threadsafe(q.put_nowait, None)

        asyncio.create_task(asyncio.to_thread(_worker))

        while True:
            item = await q.get()
            if item is None:
                break
            if item.get("type") == "done":
                res = item.get("result", {})
                LIVE_STATE["emotion"] = res.get("emotion", "teaching")
                if res.get("reply"):
                    LIVE_STATE["bubble_text"] = res["reply"].strip().splitlines()[0][:95]
                if res.get("window_action"):
                    _trigger_desktop_action(res["window_action"])
                await HUB.broadcast({"type": "state", "state": LIVE_STATE, "action": res.get("window_action")})
            yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@app.post("/api/quiz")
async def quiz_endpoint(
    topic: str = Form(...),
    course: str = Form("ALL"),
    language: str = Form("Tanglish"),
    count: int = Form(5),
    difficulty: str = Form("University & PG Exam"),
) -> JSONResponse:
    prompt = (
        f"Create an interactive {count}-question MCQ quiz on '{topic}' for {course} ({difficulty} level). "
        f"YOU MUST call `create_mcq_quiz` with {count} clinical/exam questions, 4 options each, "
        "`correct_index`, detailed explanation, and high-yield exam pearl. "
        f"Then give a short warm encouragement in {language}."
    )
    result = await asyncio.to_thread(
        handle_tutor_turn, message=prompt, course=course, language=language, session_id="quiz", auto_speak=True
    )
    return JSONResponse(result)


@app.post("/api/important-questions")
async def important_questions_endpoint(
    topic: str = Form("High-Yield Medical Topics"),
    course: str = Form("ALL"),
    language: str = Form("Tanglish"),
    files: list[UploadFile] = File(default=[]),
) -> JSONResponse:
    prepared_files: list[dict[str, Any]] = []
    for f in files:
        raw = await f.read()
        if not raw:
            continue
        save_path = UPLOADS_DIR / Path(f.filename or "doc.pdf").name
        save_path.write_bytes(raw)
        prepared_files.append({"filename": f.filename or "doc", "mime_type": f.content_type, "bytes": raw, "path": save_path})

    result = await asyncio.to_thread(generate_fast_important_questions, topic, course, language, prepared_files)
    return JSONResponse(result)


@app.post("/api/summarize-book")
async def summarize_book_endpoint(
    notes: str = Form(""),
    course: str = Form("ALL"),
    language: str = Form("Tanglish"),
    files: list[UploadFile] = File(default=[]),
) -> JSONResponse:
    prepared_files: list[dict[str, Any]] = []
    for f in files:
        raw = await f.read()
        if not raw:
            continue
        save_path = UPLOADS_DIR / Path(f.filename or "book.pdf").name
        save_path.write_bytes(raw)
        prepared_files.append({"filename": f.filename or "book", "mime_type": f.content_type, "bytes": raw, "path": save_path})

    result = await asyncio.to_thread(generate_fast_book_summary, notes, course, language, prepared_files)
    return JSONResponse(result)


@app.get("/api/book-search")
async def book_search_endpoint(q: str = "", course: str = "ALL") -> JSONResponse:
    result = await asyncio.to_thread(execute_book_search, q, course)
    return JSONResponse(result)


@app.post("/api/visual-learn")
async def visual_learn_endpoint(
    topic: str = Form(...),
    course: str = Form("ALL"),
    language: str = Form("Tanglish"),
    generate_ai_image: bool = Form(False),
) -> JSONResponse:
    result = await asyncio.to_thread(generate_fast_visual, topic, course, language, generate_ai_image)
    return JSONResponse(result)


@app.post("/api/web-search")
async def web_search_endpoint(payload: WebSearchPayload) -> JSONResponse:
    result = await asyncio.to_thread(handle_direct_web_search, payload.query, payload.course, payload.language)
    return JSONResponse(result)


@app.post("/api/generate-image")
async def generate_image_endpoint(payload: ImageGenPayload) -> JSONResponse:
    result = await asyncio.to_thread(handle_direct_image_gen, payload.prompt, payload.course)
    return JSONResponse(result)


@app.post("/api/tts")
async def tts_endpoint(payload: TtsPayload) -> JSONResponse:
    res = await asyncio.to_thread(generate_speech, payload.text, payload.emotion, payload.voice)
    return JSONResponse(res)


@app.get("/api/tts-stream")
async def tts_stream_endpoint(
    text: str = Query(...),
    emotion: str = Query("teaching"),
    voice: str = Query(""),
) -> Response:
    """Fast in-memory Edge Neural Female MP3 streaming for instant sentence-by-sentence speech."""
    mp3 = await synthesize_edge_tts_bytes(text=text, emotion=emotion, preferred_voice=voice)
    if not mp3:
        return Response(status_code=404)
    return Response(content=mp3, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@app.post("/api/teacher-lesson")
async def teacher_lesson_endpoint(
    topic: str = Form(...),
    course: str = Form("ALL"),
    language: str = Form("Tanglish"),
) -> JSONResponse:
    res = await asyncio.to_thread(generate_teacher_lesson, topic, course, language)
    return JSONResponse(res)


@app.post("/api/clinical-case")
async def clinical_case_endpoint(
    course: str = Form("ALL"),
    language: str = Form("Tanglish"),
) -> JSONResponse:
    res = await asyncio.to_thread(generate_clinical_case, course, language)
    return JSONResponse(res)


@app.post("/api/reset-session")
async def reset_session(session_id: str = Form("default")) -> dict[str, Any]:
    SESSION_MANAGER.reset(session_id)
    return {"ok": True}


@app.post("/api/pet-command")
async def pet_command(payload: PetCommandPayload) -> dict[str, Any]:
    action = payload.action
    if payload.transcript:
        detected = detect_voice_window_command(payload.transcript)
        if detected:
            action = detected

    if payload.emotion:
        LIVE_STATE["emotion"] = payload.emotion
    if payload.bubble_text is not None:
        LIVE_STATE["bubble_text"] = payload.bubble_text
    if payload.speaking is not None:
        LIVE_STATE["speaking"] = payload.speaking

    audio_url = None
    if action == "wake_open":
        LIVE_STATE["emotion"] = "friendly"
        LIVE_STATE["bubble_text"] = "வந்துட்டேன்! என்ன படிக்கலாம்? 🩺✨"
        _trigger_desktop_action("wake_open")
    elif action == "dismiss_hide":
        LIVE_STATE["emotion"] = "playful_angry"
        LIVE_STATE["bubble_text"] = "சரி போறேன்! ஆனா கூப்பிட்டா வருவேன் 👋"
        _trigger_desktop_action("dismiss_hide")
    elif action == "minimize_to_pet":
        _trigger_desktop_action("minimize_to_pet")
    elif action == "toggle" and DESKTOP_BRIDGE:
        try:
            DESKTOP_BRIDGE.toggle_studio()
        except Exception:
            pass

    if payload.speak and LIVE_STATE.get("bubble_text"):
        tts = await asyncio.to_thread(generate_speech, LIVE_STATE["bubble_text"], LIVE_STATE["emotion"])
        audio_url = tts.get("audio_url")

    await HUB.broadcast({"type": "state", "state": LIVE_STATE, "action": action})
    return {"ok": True, "action": action, "state": LIVE_STATE, "audio_url": audio_url}


@app.websocket("/ws/state")
async def websocket_state(ws: WebSocket) -> None:
    await HUB.connect(ws)
    try:
        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
                if isinstance(data, dict) and data.get("type") == "ping":
                    await ws.send_json({"type": "pong"})
            except Exception:
                pass
    except WebSocketDisconnect:
        HUB.disconnect(ws)


@app.websocket("/ws/live")
async def websocket_gemini_live(
    ws: WebSocket,
    course: str = Query("ALL"),
    language: str = Query("Tanglish"),
    emotional_style: str = Query("balanced"),
    voice: str | None = Query(None),
) -> None:
    settings = load_settings()
    if settings.get("auth_lock_enabled", True):
        token = ws.cookies.get("stem_session")
        if not verify_session_token(token):
            await ws.close(code=4401)
            return
    await handle_gemini_live_ws(
        ws=ws,
        course=course,
        language=language,
        emotional_style=emotional_style,
        voice=voice,
    )
