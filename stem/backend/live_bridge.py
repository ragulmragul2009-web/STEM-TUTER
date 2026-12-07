"""Real-time Gemini 3.8 Live WebSocket bridge for STEM Copilot."""

from __future__ import annotations

import asyncio
import base64
import json
import time
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from google import genai
from google.genai import types

from .config import get_api_key, load_settings
from .tools import STEM_TOOL_DECLARATIONS, execute_tool_call
from .tutor_agent import build_system_instruction

# Avoid wasting 2s per Live click when the API key has exhausted Gemini Live quota
_LIVE_QUOTA_COOLDOWN_UNTIL: float = 0.0


def _build_live_tools() -> list[types.Tool]:
    """Convert STEM tool declarations into Live API NON_BLOCKING FunctionDeclarations."""
    decls: list[types.FunctionDeclaration] = []
    for t in STEM_TOOL_DECLARATIONS:
        decls.append(
            types.FunctionDeclaration(
                name=t["name"],
                description=t.get("description", ""),
                parameters_json_schema=t.get("parameters"),
                behavior="NON_BLOCKING",
            )
        )
    return [
        types.Tool(function_declarations=decls),
        types.Tool(google_search=types.GoogleSearch()),
    ]


async def handle_gemini_live_ws(
    ws: WebSocket,
    course: str = "ALL",
    language: str = "Tanglish",
    emotional_style: str = "balanced",
    voice: str | None = None,
) -> None:
    """Bridge browser 16kHz PCM audio/text/frames <-> Gemini 3.8 Live 24kHz audio + tools."""
    global _LIVE_QUOTA_COOLDOWN_UNTIL
    await ws.accept()
    api_key = get_api_key()
    if not api_key or time.time() < _LIVE_QUOTA_COOLDOWN_UNTIL:
        await ws.send_json(
            {
                "type": "fallback_voice_mode",
                "reason": "fast_streaming_voice",
                "message": "⚡ Fast Live Voice Ready! பேசுங்க, முடிச்ச உடனே பதில் சொல்றேன் 🎙️",
            }
        )
        await ws.close()
        return

    settings = load_settings()
    chosen_voice = voice or settings.get("voice", "Sulafat")
    if chosen_voice.endswith("Neural"):
        chosen_voice = "Sulafat"

    sys_inst = build_system_instruction(course, language, emotional_style) + (
        "\n\nLIVE VOICE CALL MODE:\n"
        "- Speak naturally, warmly, and concisely like a real human female tutor on a live voice call.\n"
        "- Respond quickly without long bullet walls; pause for the student to interact.\n"
        "- When explaining visually or quizzing, trigger create_visual_diagram / create_mcq_quiz / create_flashcards / generate_medical_structure_image in the background while keeping your voice conversational!"
    )

    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=chosen_voice)
            )
        ),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        system_instruction=types.Content(parts=[types.Part(text=sys_inst)]),
        tools=_build_live_tools(),
    )

    try:
        conn_cm = client.aio.live.connect(model="gemini-3.8-live", config=config)
        session = await asyncio.wait_for(conn_cm.__aenter__(), timeout=4.5)
        try:
            await ws.send_json({"type": "ready", "model": "gemini-3.8-live", "voice": chosen_voice})

            # Warm instant greeting from STEM when Live Call starts
            await asyncio.wait_for(
                session.send_realtime_input(
                    text=f"Greet the student warmly in 1-2 short sentences in {language} as STEM, ready to teach {course} live!"
                ),
                timeout=4.5,
            )

            async def _recv_from_browser() -> None:
                try:
                    while True:
                        raw = await ws.receive_text()
                        msg = json.loads(raw)
                        mtype = msg.get("type")
                        if mtype == "audio" and msg.get("data"):
                            pcm = base64.b64decode(msg["data"])
                            await session.send_realtime_input(
                                audio=types.Blob(data=pcm, mime_type="audio/pcm;rate=16000")
                            )
                        elif mtype == "audio_end":
                            await session.send_realtime_input(audio_stream_end=True)
                        elif mtype == "text" and msg.get("text"):
                            await session.send_realtime_input(text=msg["text"])
                        elif mtype == "image" and msg.get("data"):
                            img_bytes = base64.b64decode(msg["data"])
                            await session.send_realtime_input(
                                video=types.Blob(data=img_bytes, mime_type=msg.get("mime_type", "image/jpeg"))
                            )
                except WebSocketDisconnect:
                    pass
                except Exception:
                    pass

            async def _recv_from_gemini() -> None:
                async for response in session.receive():
                    content = getattr(response, "server_content", None)
                    if content:
                        if getattr(content, "interrupted", False) is True:
                            await ws.send_json({"type": "interrupted"})

                        if getattr(content, "input_transcription", None) and content.input_transcription.text:
                            await ws.send_json(
                                {"type": "input_transcript", "text": content.input_transcription.text}
                            )

                        if getattr(content, "output_transcription", None) and content.output_transcription.text:
                            await ws.send_json(
                                {"type": "output_transcript", "text": content.output_transcription.text}
                            )

                        model_turn = getattr(content, "model_turn", None)
                        if model_turn and getattr(model_turn, "parts", None):
                            for part in model_turn.parts:
                                inline = getattr(part, "inline_data", None)
                                if inline and getattr(inline, "data", None):
                                    b64_audio = base64.b64encode(inline.data).decode("ascii")
                                    await ws.send_json({"type": "audio", "data": b64_audio})

                        if getattr(content, "turn_complete", False):
                            await ws.send_json({"type": "turn_complete"})

                    tool_call = getattr(response, "tool_call", None)
                    if tool_call and getattr(tool_call, "function_calls", None):
                        side_effects: dict[str, Any] = {}
                        fn_responses: list[types.FunctionResponse] = []
                        for fc in tool_call.function_calls:
                            fc_name = getattr(fc, "name", "")
                            fc_id = getattr(fc, "id", "")
                            fc_args = getattr(fc, "args", None) or {}
                            if isinstance(fc_args, str):
                                try:
                                    fc_args = json.loads(fc_args)
                                except Exception:
                                    fc_args = {}
                            res_json = await asyncio.to_thread(execute_tool_call, fc_name, fc_args, side_effects)
                            try:
                                parsed_res = json.loads(res_json)
                            except Exception:
                                parsed_res = {"result": res_json}
                            fn_responses.append(
                                types.FunctionResponse(id=fc_id, name=fc_name, response=parsed_res)
                            )

                        if side_effects:
                            await ws.send_json({"type": "tool_artifacts", "artifacts": side_effects})
                        await session.send_tool_response(function_responses=fn_responses)

            t_browser = asyncio.create_task(_recv_from_browser())
            t_gemini = asyncio.create_task(_recv_from_gemini())
            done, pending = await asyncio.wait([t_browser, t_gemini], return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
        finally:
            try:
                await asyncio.wait_for(conn_cm.__aexit__(None, None, None), timeout=2.0)
            except Exception:
                pass
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        err_low = str(exc).lower()
        is_quota = isinstance(exc, asyncio.TimeoutError) or any(
            k in err_low for k in ("1011", "quota", "exceeded", "billing", "429", "resource_exhausted", "503", "unavailable", "timeout")
        )
        try:
            if is_quota:
                _LIVE_QUOTA_COOLDOWN_UNTIL = time.time() + 600
                await ws.send_json(
                    {
                        "type": "fallback_voice_mode",
                        "reason": str(exc),
                        "message": "⚡ Fast Live Voice Ready! பேசுங்க, முடிச்ச உடனே பதில் சொல்றேன் 🎙️",
                    }
                )
            else:
                await ws.send_json({"type": "error", "message": f"Gemini Live error: {exc}"})
        except Exception:
            pass
