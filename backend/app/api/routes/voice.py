import os
import re
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

BACKEND_DIR = Path(__file__).resolve().parents[3]
load_dotenv(BACKEND_DIR / ".env", override=False)

router = APIRouter(prefix="/voice", tags=["voice"])

ALLOWED_AUDIO_MIME: dict[str, str] = {
    "audio/webm": "audio/webm",
    "audio/webm; codecs=opus": "audio/webm",
    "audio/wav": "audio/wav",
    "audio/wave": "audio/wav",
    "audio/x-wav": "audio/wav",
    "audio/mp3": "audio/mpeg",
    "audio/mpeg": "audio/mpeg",
    "audio/ogg": "audio/ogg",
    "audio/ogg; codecs=opus": "audio/ogg",
    "audio/mp4": "audio/mp4",
    "audio/m4a": "audio/mp4",
}

DEFAULT_STT_MODEL = "gemini-3.5-flash-lite"
_env_stt_model = os.getenv("GEMINI_STT_MODEL", "").strip()
if _env_stt_model and _env_stt_model != "gemini-2.5-flash":
    DEFAULT_STT_MODEL = _env_stt_model
DEFAULT_TTS_MODEL = os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")
TTS_VOICE_NAME = "Kore"  # Female voice (alternatives: Aoede, Leda, Zephyr)
DEFAULT_VOICE_NAME = TTS_VOICE_NAME
_TTS_QUOTA_COOLDOWN: dict[str, float] = {}


def _wrap_pcm_as_wav(pcm_bytes: bytes, sample_rate: int = 24000, channels: int = 1, sampwidth: int = 2) -> bytes:
    import io
    import wave
    if len(pcm_bytes) >= 12 and pcm_bytes[:4] == b"RIFF" and pcm_bytes[8:12] == b"WAVE":
        return pcm_bytes
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    voice_name: Optional[str] = Field(default=None)


_GEMINI_CLIENT: Optional[genai.Client] = None
_GEMINI_BETA_CLIENT: Optional[genai.Client] = None


def _read_api_key() -> str:
    load_dotenv(BACKEND_DIR / ".env", override=False)
    api_key = (
        os.getenv("GEMINI_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
        or ""
    ).strip()
    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="GEMINI_API_KEY or GOOGLE_API_KEY is not configured in backend/.env.",
        )
    return api_key


def get_gemini_client() -> genai.Client:
    global _GEMINI_CLIENT
    if _GEMINI_CLIENT is None:
        _GEMINI_CLIENT = genai.Client(api_key=_read_api_key())
    return _GEMINI_CLIENT


def get_gemini_beta_client() -> genai.Client:
    global _GEMINI_BETA_CLIENT
    if _GEMINI_BETA_CLIENT is None:
        _GEMINI_BETA_CLIENT = genai.Client(api_key=_read_api_key(), http_options={"api_version": "v1beta"})
    return _GEMINI_BETA_CLIENT


def clean_for_speech(text: str) -> str:
    cleaned = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"[*_#>-]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def resolve_audio_mime(content_type: Optional[str], filename: Optional[str]) -> str:
    if content_type:
        normalized = content_type.lower().strip()
        if normalized in ALLOWED_AUDIO_MIME:
            return ALLOWED_AUDIO_MIME[normalized]
        base_mime = normalized.split(";")[0].strip()
        if base_mime in ALLOWED_AUDIO_MIME:
            return ALLOWED_AUDIO_MIME[base_mime]

    if filename:
        ext = Path(filename).suffix.lower()
        ext_map = {
            ".wav": "audio/wav",
            ".mp3": "audio/mpeg",
            ".ogg": "audio/ogg",
            ".webm": "audio/webm",
            ".m4a": "audio/mp4",
            ".mp4": "audio/mp4",
        }
        if ext in ext_map:
            return ext_map[ext]

    return "audio/wav"


@router.post("/stt")
async def speech_to_text(
    response: Response,
    audio: UploadFile = File(...),
    language_hint: str = Form(default="auto"),
) -> dict:
    import time as _time
    t_start = _time.perf_counter()

    audio_bytes = await audio.read()
    t_read = _time.perf_counter()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty.")

    mime_type = resolve_audio_mime(audio.content_type, audio.filename)
    client = get_gemini_client()

    prompt = (
        "Transcribe verbatim in the exact language spoken: English, Malayalam (Malayalam script U+0D00-U+0D7F only), "
        "or Manglish (Malayalam words spoken in casual English/Malayalam mix — keep Manglish verbatim). "
        "NEVER output Hindi, Hinglish, or Devanagari. "
        "If silent or noise-only, return empty string. Return only transcript."
    )
    if language_hint and language_hint.lower() != "auto":
        prompt = (
            f"Transcribe verbatim (hint: {language_hint}). Use Malayalam script U+0D00-U+0D7F for Malayalam, "
            "keep Manglish/English verbatim, never output Hindi. Return only transcript."
        )

    t_model_start = _time.perf_counter()
    stt_resp = None
    last_exc: Optional[Exception] = None
    stt_candidates: list[tuple[genai.Client, str, types.GenerateContentConfig]] = [
        (
            client,
            DEFAULT_STT_MODEL,
            types.GenerateContentConfig(temperature=0.0),
        ),
        (
            get_gemini_beta_client(),
            "gemini-3.5-transcribe",
            types.GenerateContentConfig(temperature=0.0),
        ),
    ]
    import anyio
    for stt_client, stt_model, stt_cfg in stt_candidates:
        try:
            stt_resp = await anyio.to_thread.run_sync(
                lambda _c=stt_client, _m=stt_model, _cfg=stt_cfg: _c.models.generate_content(
                    model=_m,
                    contents=[
                        types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
                        prompt,
                    ],
                    config=_cfg,
                )
            )
            break
        except Exception as exc:
            last_exc = exc
            print(f"[NX STT ERROR] model={stt_model} mime={mime_type} bytes={len(audio_bytes)} err={exc}")
            continue

    if stt_resp is None:
        raise HTTPException(
            status_code=502,
            detail=f"Upstream STT error: {last_exc}",
        )
    t_model_end = _time.perf_counter()

    transcript = (getattr(stt_resp, "text", None) or "").strip()
    if (
        transcript.lower() in {"", "[silence]", "(silence)", "[inaudible]", "(inaudible)", "[noise]", "(noise)", "..."}
        or re.fullmatch(r"\d{1,2}:\d{2}(?::\d{2})?", transcript)
    ):
        transcript = ""
    t_end = _time.perf_counter()

    read_ms = round((t_read - t_start) * 1000, 1)
    model_ms = round((t_model_end - t_model_start) * 1000, 1)
    post_ms = round((t_end - t_model_end) * 1000, 1)
    total_ms = round((t_end - t_start) * 1000, 1)

    response.headers["X-STT-Read-Ms"] = str(read_ms)
    response.headers["X-STT-Model-Ms"] = str(model_ms)
    response.headers["X-STT-Post-Ms"] = str(post_ms)
    response.headers["X-STT-Total-Ms"] = str(total_ms)

    return {
        "transcript": transcript,
        "language_hint": language_hint,
        "latency_ms": {
            "upload_read": read_ms,
            "model": model_ms,
            "post_process": post_ms,
            "total": total_ms,
        },
    }


@router.post("/tts")
def text_to_speech(payload: TTSRequest):
    import re as _re
    import shutil
    import subprocess
    import tempfile

    def _fallback_clean(txt: str) -> str:
        c = _re.sub(r"```[\s\S]*?```", " Code snippet omitted. ", txt)
        c = _re.sub(r"`([^`]+)`", r"\1", c)
        c = _re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", c)
        c = _re.sub(r"[#*_~>\-]+", " ", c)
        return _re.sub(r"\s+", " ", c).strip()[:2500]

    cleaner = globals().get("clean_text_for_speech") or globals().get("clean_for_speech") or _fallback_clean
    spoken_text = cleaner(payload.text)
    if not spoken_text:
        raise HTTPException(status_code=400, detail="No speakable text found after formatting cleanup.")

    load_dotenv(BACKEND_DIR / ".env", override=True)
    _env_tts = (os.getenv("GEMINI_TTS_MODEL") or "").strip()
    tts_model = "gemini-3.8-flash-tts"
    if _env_tts and _env_tts not in ("gemini-2.5-flash-preview-tts", "gemini-2.5-flash"):
        tts_model = _env_tts
    voice_name = (
        payload.voice_name
        or TTS_VOICE_NAME
    ).strip() or TTS_VOICE_NAME

    # 1. Try Gemini native AUDIO on v1beta if a TTS/audio model is configured
    gemini_tts_error = None
    if "tts" in tts_model.lower():
        try:
            api_key = (
                os.getenv("GEMINI_API_KEY")
                or os.getenv("GOOGLE_API_KEY")
                or ""
            ).strip()
            if not api_key:
                raise HTTPException(
                    status_code=500,
                    detail="GEMINI_API_KEY or GOOGLE_API_KEY is not configured in backend/.env.",
                )
            import time as _time
            tts_client = get_gemini_beta_client()
            candidate_models = [tts_model, "gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts"]
            seen_models = set()
            now_ts = _time.monotonic()
            for cand_model in candidate_models:
                if not cand_model or cand_model in seen_models:
                    continue
                seen_models.add(cand_model)
                if _TTS_QUOTA_COOLDOWN.get(cand_model, 0.0) > now_ts:
                    continue
                try:
                    resp = tts_client.models.generate_content(
                        model=cand_model,
                        contents=spoken_text,
                        config=types.GenerateContentConfig(
                            response_modalities=["AUDIO"],
                            speech_config=types.SpeechConfig(
                                voice_config=types.VoiceConfig(
                                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                                )
                            ),
                        ),
                    )
                    for cand in (getattr(resp, "candidates", None) or []):
                        for part in (getattr(getattr(cand, "content", None), "parts", None) or []):
                            inline = getattr(part, "inline_data", None)
                            data = getattr(inline, "data", None) if inline else None
                            if isinstance(data, (bytes, bytearray)) and len(data) > 0:
                                mime = (getattr(inline, "mime_type", None) or "audio/wav").lower().strip()
                                raw_audio = bytes(data)
                                if "pcm" in mime or "l16" in mime or not (len(raw_audio) >= 4 and raw_audio[:4] == b"RIFF"):
                                    rate = 24000
                                    m_rate = _re.search(r"rate=(\d+)", mime)
                                    if m_rate:
                                        rate = int(m_rate.group(1))
                                    raw_audio = _wrap_pcm_as_wav(raw_audio, sample_rate=rate)
                                return Response(
                                    content=raw_audio,
                                    media_type="audio/wav",
                                    headers={"X-Voice-Name": voice_name, "X-TTS-Model": cand_model},
                                )
                except Exception as inner_exc:
                    err_str = str(inner_exc)
                    if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                        _TTS_QUOTA_COOLDOWN[cand_model] = now_ts + 600.0
                    gemini_tts_error = err_str
                    continue
            gemini_tts_error = gemini_tts_error or "Gemini TTS returned no audio data."
        except HTTPException:
            raise
        except Exception as exc:
            gemini_tts_error = str(exc)

    # 2. Fallback to macOS `say` -> WAV so local TTS works reliably
    if shutil.which("say") and shutil.which("afconvert"):
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                aiff_path = Path(tmpdir) / "speech.aiff"
                wav_path = Path(tmpdir) / "speech.wav"
                is_english = not _re.search(r"[^\x00-\x7F]", spoken_text)
                say_cmd = (
                    ["say", "-v", "Samantha", "-o", str(aiff_path), spoken_text]
                    if is_english
                    else ["say", "-o", str(aiff_path), spoken_text]
                )
                say_voice_label = "Samantha" if is_english else "macOS-say"
                subprocess.run(
                    say_cmd,
                    check=True,
                    timeout=25,
                )
                subprocess.run(
                    ["afconvert", "-f", "WAVE", "-d", "LEI16@22050", str(aiff_path), str(wav_path)],
                    check=True,
                    timeout=25,
                )
                wav_bytes = wav_path.read_bytes()
                if len(wav_bytes) > 0:
                    return Response(
                        content=wav_bytes,
                        media_type="audio/wav",
                        headers={"X-Voice-Name": say_voice_label, "X-TTS-Model": "macos-say-wav"},
                    )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Fallback TTS failed: {exc}") from exc

    # 3. Cross-platform Linux/Render fallback via gTTS (supports English & Malayalam)
    try:
        import io as _io
        from gtts import gTTS
        is_ml = bool(_re.search(r"[\u0D00-\u0D7F]", spoken_text))
        lang_code = "ml" if is_ml else "en"
        mp3_buf = _io.BytesIO()
        gTTS(text=spoken_text, lang=lang_code, timeout=10).write_to_fp(mp3_buf)
        mp3_bytes = mp3_buf.getvalue()
        if len(mp3_bytes) > 0:
            return Response(
                content=mp3_bytes,
                media_type="audio/mpeg",
                headers={"X-Voice-Name": f"gTTS-{lang_code}", "X-TTS-Model": "gtts-mp3"},
            )
    except Exception:
        pass

    raise HTTPException(
        status_code=502,
        detail="Text-to-speech service is temporarily unavailable. Please try again shortly.",
    )
