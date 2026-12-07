"""Authentication, Gmail/Password & Phone-OTP security, rate limiting, and hardening for STEM+."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import requests

from .config import BASE_DIR, ENV_PATH, get_api_key, load_settings
from dotenv import set_key

USERS_PATH = BASE_DIR / "data" / "users.json"
SECRET_PATH = BASE_DIR / "data" / ".session_secret"

EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")
COMMON_EMAIL_TYPOS = {"gmial.com", "gmai.com", "gamil.com", "gnail.com", "yaho.com", "hotmal.com", "outlok.com"}
PHONE_RE = re.compile(r"^\+?[0-9]{10,15}$")

_OTP_STORE: dict[str, dict[str, Any]] = {}
_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)
_AUTH_FAILURES: dict[str, list[float]] = defaultdict(list)


def _get_signing_secret() -> bytes:
    if SECRET_PATH.exists():
        raw = SECRET_PATH.read_text(encoding="utf-8").strip()
        if len(raw) >= 32:
            return raw.encode("utf-8")
    new_sec = secrets.token_hex(32)
    SECRET_PATH.parent.mkdir(parents=True, exist_ok=True)
    SECRET_PATH.write_text(new_sec, encoding="utf-8")
    return new_sec.encode("utf-8")


def get_google_client_id() -> str:
    settings = load_settings()
    return (os.getenv("GOOGLE_CLIENT_ID") or settings.get("google_client_id") or "").strip()


def save_env_secret(key_name: str, value: str) -> None:
    cleaned = (value or "").strip()
    if not ENV_PATH.exists():
        ENV_PATH.write_text("", encoding="utf-8")
    set_key(str(ENV_PATH), key_name, cleaned)
    os.environ[key_name] = cleaned


def save_google_client_id(client_id: str) -> None:
    save_env_secret("GOOGLE_CLIENT_ID", client_id)


def get_sms_provider_status() -> dict[str, Any]:
    fast2sms = bool(os.getenv("FAST2SMS_API_KEY", "").strip())
    twilio = bool(
        os.getenv("TWILIO_ACCOUNT_SID", "").strip()
        and os.getenv("TWILIO_AUTH_TOKEN", "").strip()
        and os.getenv("TWILIO_FROM_NUMBER", "").strip()
    )
    webhook = bool(os.getenv("STEM_SMS_WEBHOOK_URL", "").strip())
    fb_cfg = get_firebase_config()
    return {
        "fast2sms": fast2sms,
        "twilio": twilio,
        "webhook": webhook,
        "firebase": bool(fb_cfg.get("apiKey") and fb_cfg.get("authDomain") and fb_cfg.get("projectId")),
        "any_sms_ready": fast2sms or twilio or webhook,
    }


def get_firebase_config() -> dict[str, str]:
    settings = load_settings()
    return {
        "apiKey": (os.getenv("FIREBASE_API_KEY") or settings.get("firebase_api_key") or "").strip(),
        "authDomain": (os.getenv("FIREBASE_AUTH_DOMAIN") or settings.get("firebase_auth_domain") or "").strip(),
        "projectId": (os.getenv("FIREBASE_PROJECT_ID") or settings.get("firebase_project_id") or "").strip(),
    }


def _load_users() -> dict[str, dict[str, Any]]:
    if not USERS_PATH.exists():
        return {}
    try:
        data = json.loads(USERS_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_users(users: dict[str, dict[str, Any]]) -> None:
    USERS_PATH.parent.mkdir(parents=True, exist_ok=True)
    USERS_PATH.write_text(json.dumps(users, indent=2, ensure_ascii=False), encoding="utf-8")


def validate_email_strict(email: str) -> tuple[bool, str]:
    em = (email or "").strip().lower()
    if not em or not EMAIL_RE.match(em):
        return False, "சரியான Email / Gmail முகவரியை உள்ளிடவும் (e.g., name@gmail.com)."
    local, domain = em.rsplit("@", 1)
    if domain in COMMON_EMAIL_TYPOS:
        return False, f"'{domain}' தவறான டொமைன்! சரியான Gmail முகவரியைச் சரிபார்க்கவும்."
    if "." not in domain:
        return False, "சரியான டொமைனை உள்ளிடவும்."
    tld = domain.rsplit(".", 1)[-1]
    if domain.startswith("gmail.") and domain != "gmail.com":
        return False, f"'{domain}' தவறான Gmail முகவரி! '.com' சரியாக உள்ளதா எனப் பார்க்கவும்."
    if tld in ("coom", "con", "ocm", "comm", "cmo", "om"):
        return False, f"'.{tld}' தவறான டொமைன் முடிவு (.com எனச் சரிபார்க்கவும்)."
    if domain in ("gmail.com", "googlemail.com"):
        if len(local) < 4 or len(local) > 30 or local.startswith(".") or local.endswith(".") or ".." in local:
            return False, "தவறான Gmail username! 4-30 எழுத்துகள், '..' இல்லாமல் உள்ளிடவும்."
        if not re.match(r"^[a-z0-9.+]+$", local):
            return False, "Gmail username-இல் தவறான எழுத்துகள் உள்ளன."
    return True, em


def validate_password_strength(password: str) -> tuple[bool, str]:
    pw = password or ""
    if len(pw) < 8:
        return False, "பாஸ்வேர்ட் குறைந்தது 8 எழுத்துகள் இருக்க வேண்டும்."
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"[0-9]", pw):
        return False, "பாஸ்வேர்ட்டில் ஆங்கில எழுத்துகள் (A-Z) மற்றும் எண்கள் (0-9) இரண்டும் இருக்க வேண்டும்."
    return True, ""


def normalize_phone(phone: str) -> tuple[bool, str]:
    digits = re.sub(r"[\s\-()]", "", (phone or "").strip())
    if digits and not digits.startswith("+") and len(digits) == 10:
        digits = "+91" + digits
    if not PHONE_RE.match(digits):
        return False, "சரியான 10-இலக்க மொபைல் எண்ணை உள்ளிடவும் (e.g., 9876543210 or +919876543210)."
    return True, digits


def _hash_password(password: str, salt_hex: str | None = None) -> tuple[str, str]:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return salt.hex(), dk.hex()


def check_rate_limit(key: str, max_hits: int = 120, window_sec: int = 60) -> bool:
    now = time.time()
    bucket = [t for t in _RATE_BUCKETS[key] if now - t < window_sec]
    if len(bucket) >= max_hits:
        _RATE_BUCKETS[key] = bucket
        return False
    bucket.append(now)
    _RATE_BUCKETS[key] = bucket
    return True


def _check_auth_lockout(key: str) -> tuple[bool, int]:
    now = time.time()
    fails = [t for t in _AUTH_FAILURES[key] if now - t < 90]
    _AUTH_FAILURES[key] = fails
    if len(fails) >= 5:
        retry_after = max(1, int(90 - (now - fails[0])))
        return False, retry_after
    return True, 0


def _record_auth_failure(key: str) -> None:
    _AUTH_FAILURES[key].append(time.time())


def _clear_auth_failures(key: str) -> None:
    _AUTH_FAILURES.pop(key, None)


def create_session_token(user: dict[str, Any], ttl_sec: int = 86400 * 7) -> str:
    payload = {
        "uid": user["uid"],
        "email": user.get("email", ""),
        "phone": user.get("phone", ""),
        "name": user.get("name", "Doctor"),
        "provider": user.get("provider", "email"),
        "exp": int(time.time()) + ttl_sec,
        "nonce": secrets.token_hex(8),
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    import base64

    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(_get_signing_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_session_token(token: str | None) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    try:
        b64, sig = token.rsplit(".", 1)
        expected = hmac.new(_get_signing_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        import base64

        pad = "=" * ((4 - len(b64) % 4) % 4)
        payload = json.loads(base64.urlsafe_b64decode(b64 + pad).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def register_email_user(email: str, password: str, name: str = "Doctor", client_ip: str = "local") -> dict[str, Any]:
    ok_em, norm_em = validate_email_strict(email)
    if not ok_em:
        return {"ok": False, "status": 400, "error": norm_em}
    ok_pw, pw_err = validate_password_strength(password)
    if not ok_pw:
        return {"ok": False, "status": 400, "error": pw_err}

    users = _load_users()
    settings = load_settings()
    if len(users) > 0 and not settings.get("allow_open_signup", False):
        return {
            "ok": False,
            "status": 403,
            "error": "புதிய கணக்கு உருவாக்கம் பாதுகாப்புக்காகப் பூட்டப்பட்டுள்ளது! ஏற்கனவே உள்ள கணக்கில் Sign In செய்யவும் (அல்லது Security-இல் அனுமதிக்கவும்).",
        }
    uid = f"email:{norm_em}"
    if uid in users:
        return {"ok": False, "status": 409, "error": "இந்த Gmail / Email ஏற்கனவே பதிவு செய்யப்பட்டுள்ளது! Login செய்யவும்."}

    salt_hex, pw_hash = _hash_password(password)
    user = {
        "uid": uid,
        "email": norm_em,
        "name": (name or norm_em.split("@")[0]).strip()[:40],
        "provider": "email",
        "salt": salt_hex,
        "pw_hash": pw_hash,
        "created_at": int(time.time()),
    }
    users[uid] = user
    _save_users(users)
    _clear_auth_failures(f"{client_ip}:{norm_em}")
    token = create_session_token(user)
    return {"ok": True, "token": token, "user": {"uid": uid, "email": norm_em, "name": user["name"], "provider": "email"}}


def login_email_user(email: str, password: str, client_ip: str = "local") -> dict[str, Any]:
    ok_em, norm_em = validate_email_strict(email)
    if not ok_em:
        return {"ok": False, "status": 400, "error": norm_em}

    lock_key = f"{client_ip}:{norm_em}"
    allowed, retry_after = _check_auth_lockout(lock_key)
    if not allowed:
        return {"ok": False, "status": 429, "error": f"அதிக தவறான முயற்சிகள்! {retry_after} வினாடிகள் கழித்து முயற்சிக்கவும்."}

    users = _load_users()
    uid = f"email:{norm_em}"
    user = users.get(uid)
    if not user or not user.get("pw_hash") or not user.get("salt"):
        _record_auth_failure(lock_key)
        return {"ok": False, "status": 401, "error": "தவறான Gmail அல்லது பாஸ்வேர்ட்! (முதலில் Register செய்யவும்)"}

    _, cand_hash = _hash_password(password or "", user["salt"])
    if not hmac.compare_digest(cand_hash, user["pw_hash"]):
        _record_auth_failure(lock_key)
        return {"ok": False, "status": 401, "error": "தவறான பாஸ்வேர்ட்! சரியான பாஸ்வேர்டை உள்ளிடவும்."}

    _clear_auth_failures(lock_key)
    token = create_session_token(user)
    return {
        "ok": True,
        "token": token,
        "user": {"uid": uid, "email": user["email"], "name": user["name"], "provider": "email"},
    }


def send_phone_otp(phone: str, client_ip: str = "local") -> dict[str, Any]:
    ok_ph, norm_ph = normalize_phone(phone)
    if not ok_ph:
        return {"ok": False, "status": 400, "error": norm_ph}

    if not check_rate_limit(f"otp_send:{client_ip}:{norm_ph}", max_hits=4, window_sec=120):
        return {"ok": False, "status": 429, "error": "OTP வரம்பு முடிந்தது. 2 நிமிடங்கள் கழித்து முயற்சிக்கவும்."}

    fast2sms_key = os.getenv("FAST2SMS_API_KEY", "").strip()
    tw_sid = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    tw_tok = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    tw_from = os.getenv("TWILIO_FROM_NUMBER", "").strip()
    sms_webhook = os.getenv("STEM_SMS_WEBHOOK_URL", "").strip()

    if not (fast2sms_key or (tw_sid and tw_tok and tw_from) or sms_webhook):
        return {
            "ok": False,
            "status": 400,
            "sms_setup_required": True,
            "error": "உங்கள் மொபைல் எண்ணுக்கு நேரடியாக SMS OTP அனுப்ப, கீழே Fast2SMS API Key / Twilio அல்லது Firebase-ஐ இணைக்கவும்.",
        }

    otp = f"{secrets.randbelow(900000) + 100000}"
    _OTP_STORE[norm_ph] = {"otp": otp, "expires_at": time.time() + 300, "attempts": 0}
    delivered_via = ""
    err_detail = ""

    # 1. Fast2SMS (India +91 10-digit)
    if fast2sms_key and not delivered_via:
        try:
            num10 = norm_ph[-10:]
            r = requests.post(
                "https://www.fast2sms.com/dev/bulkV2",
                headers={"authorization": fast2sms_key},
                json={"route": "q", "message": f"Your STEM+ Medical Copilot OTP is {otp}. Valid for 5 minutes.", "numbers": num10},
                timeout=8,
            )
            if r.ok and r.json().get("return", True):
                delivered_via = "fast2sms"
            else:
                err_detail = r.text[:160]
        except Exception as exc:
            err_detail = str(exc)

    # 2. Twilio Programmable SMS
    if tw_sid and tw_tok and tw_from and not delivered_via:
        try:
            r = requests.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{tw_sid}/Messages.json",
                auth=(tw_sid, tw_tok),
                data={"From": tw_from, "To": norm_ph, "Body": f"Your STEM+ Medical Copilot OTP is {otp} (valid 5 min)."},
                timeout=8,
            )
            if r.ok:
                delivered_via = "twilio"
            else:
                err_detail = r.text[:160]
        except Exception as exc:
            err_detail = str(exc)

    # 3. Custom SMS Webhook
    if sms_webhook and not delivered_via:
        try:
            r = requests.post(
                sms_webhook,
                json={"phone": norm_ph, "otp": otp, "message": f"Your STEM+ Medical Copilot OTP is {otp} (valid 5 min)."},
                timeout=8,
            )
            if r.ok:
                delivered_via = "sms_gateway"
            else:
                err_detail = r.text[:160]
        except Exception as exc:
            err_detail = str(exc)

    if not delivered_via:
        _OTP_STORE.pop(norm_ph, None)
        return {
            "ok": False,
            "status": 502,
            "error": f"SMS OTP அனுப்ப முடியவில்லை ({err_detail or 'SMS Gateway error'}). உங்கள் API Key/Number-ஐச் சரிபார்க்கவும்.",
        }

    return {
        "ok": True,
        "phone": norm_ph,
        "delivery": delivered_via,
        "expires_in_sec": 300,
        "message": f"உங்கள் {norm_ph} மொபைல் எண்ணுக்கு SMS OTP அனுப்பப்பட்டது! வந்த 6-இலக்க OTP-ஐ உள்ளிடவும்.",
    }


def verify_phone_otp(phone: str, otp: str, name: str = "Doctor") -> dict[str, Any]:
    ok_ph, norm_ph = normalize_phone(phone)
    if not ok_ph:
        return {"ok": False, "status": 400, "error": norm_ph}

    entry = _OTP_STORE.get(norm_ph)
    if not entry:
        return {"ok": False, "status": 401, "error": "முதலில் Send OTP அழுத்தவும்."}
    if time.time() > entry["expires_at"]:
        _OTP_STORE.pop(norm_ph, None)
        return {"ok": False, "status": 401, "error": "OTP காலாவதியாகிவிட்டது! புதிய OTP பெறவும்."}

    if entry["attempts"] >= 4:
        _OTP_STORE.pop(norm_ph, None)
        return {"ok": False, "status": 429, "error": "தவறான OTP முயற்சிகள் அதிகம்! புதிய OTP அனுப்பவும்."}

    if not hmac.compare_digest((otp or "").strip(), entry["otp"]):
        entry["attempts"] += 1
        return {"ok": False, "status": 401, "error": f"தவறான OTP! ({4 - entry['attempts']} வாய்ப்புகள் உள்ளன)"}

    _OTP_STORE.pop(norm_ph, None)
    users = _load_users()
    uid = f"phone:{norm_ph}"
    user = users.get(uid) or {
        "uid": uid,
        "phone": norm_ph,
        "name": (name or f"Doctor {norm_ph[-4:]}").strip()[:40],
        "provider": "phone",
        "created_at": int(time.time()),
    }
    users[uid] = user
    _save_users(users)
    token = create_session_token(user)
    return {
        "ok": True,
        "token": token,
        "user": {"uid": uid, "phone": norm_ph, "name": user["name"], "provider": "phone"},
    }


def verify_google_id_token(id_token: str) -> dict[str, Any]:
    client_id = get_google_client_id()
    if not client_id:
        return {
            "ok": False,
            "status": 400,
            "error": "Google Client ID இன்னும் Settings-இல் சேர்க்கப்படவில்லை. Google Cloud Console Web Client ID-ஐ சேர்க்கவும்.",
        }
    if not id_token or len(id_token) < 20:
        return {"ok": False, "status": 400, "error": "Invalid Google Sign-In token."}

    try:
        r = requests.get("https://oauth2.googleapis.com/tokeninfo", params={"id_token": id_token}, timeout=7)
        if not r.ok:
            return {"ok": False, "status": 401, "error": "Google Token verification failed."}
        info = r.json()
        if info.get("aud") != client_id:
            return {"ok": False, "status": 401, "error": "Google Token audience mismatch."}
        if str(info.get("email_verified", "")).lower() != "true":
            return {"ok": False, "status": 401, "error": "Google email is not verified."}
        email = info.get("email", "").strip().lower()
        name = info.get("name", email.split("@")[0])
        users = _load_users()
        uid = f"google:{email}"
        user = {
            "uid": uid,
            "email": email,
            "name": name[:40],
            "provider": "google",
            "created_at": users.get(uid, {}).get("created_at", int(time.time())),
        }
        users[uid] = user
        _save_users(users)
        token = create_session_token(user)
        return {"ok": True, "token": token, "user": {"uid": uid, "email": email, "name": user["name"], "provider": "google"}}
    except Exception as exc:
        return {"ok": False, "status": 502, "error": f"Google verification unavailable: {exc}"}


def verify_firebase_id_token(id_token: str) -> dict[str, Any]:
    fb = get_firebase_config()
    api_key = fb.get("apiKey", "")
    if not api_key:
        return {"ok": False, "status": 400, "error": "Firebase Web API Key இன்னும் அமைக்கப்படவில்லை."}
    if not id_token or len(id_token) < 20:
        return {"ok": False, "status": 400, "error": "Invalid Firebase ID token."}
    try:
        r = requests.post(
            f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={api_key}",
            json={"idToken": id_token},
            timeout=7,
        )
        if not r.ok:
            return {"ok": False, "status": 401, "error": "Firebase token verification failed."}
        fb_users = r.json().get("users") or []
        if not fb_users:
            return {"ok": False, "status": 401, "error": "Firebase user not found."}
        uinfo = fb_users[0]
        email = (uinfo.get("email") or "").strip().lower()
        phone = (uinfo.get("phoneNumber") or "").strip()
        name = (uinfo.get("displayName") or (email.split("@")[0] if email else phone) or "Doctor").strip()[:40]
        uid = f"firebase:{uinfo.get('localId', email or phone)}"
        users = _load_users()
        user = {
            "uid": uid,
            "email": email,
            "phone": phone,
            "name": name,
            "provider": "firebase",
            "created_at": users.get(uid, {}).get("created_at", int(time.time())),
        }
        users[uid] = user
        _save_users(users)
        token = create_session_token(user)
        return {"ok": True, "token": token, "user": {"uid": uid, "email": email, "phone": phone, "name": name, "provider": "firebase"}}
    except Exception as exc:
        return {"ok": False, "status": 502, "error": f"Firebase auth unavailable: {exc}"}


def compute_security_status() -> dict[str, Any]:
    settings = load_settings()
    lock_enabled = bool(settings.get("auth_lock_enabled", True))
    open_signup = bool(settings.get("allow_open_signup", False))
    google_ready = bool(get_google_client_id())
    sms_status = get_sms_provider_status()
    api_vault = bool(get_api_key())
    users_count = len(_load_users())

    checks = [
        {"name": "Salted Scrypt Password Hashing", "ok": True, "points": 20},
        {"name": "Signed HMAC-SHA256 HttpOnly Session", "ok": True, "points": 20},
        {"name": "Brute-Force Rate Limit & Lockout", "ok": True, "points": 15},
        {"name": "Strict Security Headers & CSP", "ok": True, "points": 15},
        {"name": "Auth Login Gate Enabled", "ok": lock_enabled, "points": 10},
        {"name": "Owner-Locked Registration (No Random Signups)", "ok": (not open_signup) or users_count == 0, "points": 10},
        {"name": "Local .env API Key Vault", "ok": api_vault, "points": 5},
        {"name": "Google / Firebase OAuth Connected", "ok": google_ready or sms_status["firebase"], "points": 5},
    ]
    score = sum(c["points"] for c in checks if c["ok"])
    return {
        "score": score,
        "max_score": 100,
        "auth_lock_enabled": lock_enabled,
        "allow_open_signup": open_signup,
        "google_client_id": get_google_client_id(),
        "google_ready": google_ready,
        "firebase_config": get_firebase_config(),
        "sms_status": sms_status,
        "sms_gateway_ready": sms_status["any_sms_ready"] or sms_status["firebase"],
        "registered_users": users_count,
        "checks": checks,
    }
