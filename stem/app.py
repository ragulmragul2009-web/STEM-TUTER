"""Desktop Launcher for STEM AI Medical Tutor (Floating Pet + Tutor Studio + Voice Wake)."""

from __future__ import annotations

import argparse
import socket
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from backend import server
from backend.config import load_settings
from backend.tutor_agent import detect_voice_window_command


def find_free_port(preferred: int = 8765) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def start_api_server(port: int) -> None:
    config = uvicorn.Config(server.app, host="127.0.0.1", port=port, log_level="warning")
    srv = uvicorn.Server(config)
    srv.run()


def wait_for_server(base_url: str, timeout: float = 12.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/api/health", timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.2)
    return False


class DesktopBridge:
    """JS-to-Python bridge controlling STEM's floating pet and tutor studio windows."""

    def __init__(self) -> None:
        self.pet_window = None
        self.studio_window = None
        self.studio_visible = True
        self.pet_visible = True

    def open_studio(self) -> dict:
        if self.pet_window and not self.pet_visible:
            self.pet_window.show()
            self.pet_visible = True
        if self.studio_window:
            self.studio_window.show()
            try:
                self.studio_window.restore()
            except Exception:
                pass
            self.studio_visible = True
        server.LIVE_STATE["studio_open"] = True
        server.LIVE_STATE["pet_visible"] = True
        return {"ok": True, "studio_open": True}

    def minimize_to_pet(self) -> dict:
        if self.studio_window:
            self.studio_window.hide()
            self.studio_visible = False
        if self.pet_window:
            self.pet_window.show()
            self.pet_visible = True
        server.LIVE_STATE["studio_open"] = False
        server.LIVE_STATE["pet_visible"] = True
        return {"ok": True, "studio_open": False}

    def dismiss_tutor(self) -> dict:
        if self.studio_window:
            self.studio_window.hide()
            self.studio_visible = False
        if self.pet_window:
            self.pet_window.hide()
            self.pet_visible = False
        server.LIVE_STATE["studio_open"] = False
        server.LIVE_STATE["pet_visible"] = False
        return {"ok": True, "dismissed": True}

    def toggle_studio(self) -> dict:
        if self.studio_visible:
            return self.minimize_to_pet()
        return self.open_studio()


def start_global_hotkey_and_voice_wake(bridge: DesktopBridge, base_url: str) -> None:
    """Enable Ctrl+Shift+S hotkey and optional background 'Stem' / 'Stem nee po' mic listener."""
    try:
        import keyboard

        keyboard.add_hotkey("ctrl+shift+s", lambda: bridge.toggle_studio())
    except Exception:
        pass

    def _voice_loop() -> None:
        settings = load_settings()
        if not settings.get("wake_word_enabled", True):
            return
        try:
            import speech_recognition as sr

            recognizer = sr.Recognizer()
            mic = sr.Microphone()
            with mic as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.8)
        except Exception:
            return

        while True:
            try:
                with mic as source:
                    audio = recognizer.listen(source, timeout=4, phrase_time_limit=4)
                # Try Indian English / Tamil recognition via Google Speech Web API when online
                transcript = ""
                try:
                    transcript = recognizer.recognize_google(audio, language="en-IN")
                except Exception:
                    try:
                        transcript = recognizer.recognize_google(audio, language="ta-IN")
                    except Exception:
                        transcript = ""

                if transcript:
                    cmd = detect_voice_window_command(transcript)
                    if cmd == "wake_open":
                        bridge.open_studio()
                    elif cmd == "dismiss_hide":
                        bridge.dismiss_tutor()
            except Exception:
                time.sleep(0.5)

    t = threading.Thread(target=_voice_loop, daemon=True)
    t.start()


def main() -> None:
    parser = argparse.ArgumentParser(description="STEM — AI Medical Tutor (BDS/BPT/MBBS)")
    parser.add_argument("--browser", action="store_true", help="Open STEM in default web browser instead of desktop pet")
    args = parser.parse_args()

    settings = load_settings()
    port = find_free_port(int(settings.get("port", 8765)))
    base_url = f"http://127.0.0.1:{port}"

    api_thread = threading.Thread(target=start_api_server, args=(port,), daemon=True)
    api_thread.start()

    if not wait_for_server(base_url):
        raise RuntimeError("Failed to start STEM backend server.")

    if args.browser:
        print(f"STEM AI Tutor running at {base_url}")
        webbrowser.open(base_url)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            return

    import webview

    bridge = DesktopBridge()
    server.DESKTOP_BRIDGE = bridge

    # Determine screen size for bottom-right pet placement
    pet_x, pet_y = 1040, 500
    try:
        screens = webview.screens
        if screens:
            s = screens[0]
            pet_x = max(20, s.width - 245)
            pet_y = max(20, s.height - 295)
    except Exception:
        pass

    pet_window = webview.create_window(
        "STEM Pet",
        url=f"{base_url}/pet",
        js_api=bridge,
        width=225,
        height=245,
        x=pet_x,
        y=pet_y,
        frameless=True,
        transparent=True,
        shadow=False,
        on_top=True,
        easy_drag=True,
        resizable=False,
    )

    studio_window = webview.create_window(
        "STEM — AI Medical Tutor (BDS / BPT / MBBS)",
        url=base_url,
        js_api=bridge,
        width=1200,
        height=780,
        min_size=(880, 600),
        resizable=True,
    )

    bridge.pet_window = pet_window
    bridge.studio_window = studio_window

    # Closing studio window hides to Pet instead of killing STEM
    def on_studio_closing() -> bool:
        bridge.minimize_to_pet()
        return False

    studio_window.events.closing += on_studio_closing

    start_global_hotkey_and_voice_wake(bridge, base_url)
    webview.start(debug=False)


if __name__ == "__main__":
    main()
