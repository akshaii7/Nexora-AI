import hashlib
import io
import wave

import requests
import streamlit as st

BASE = "https://nexora-ai-am5y.onrender.com"
CHAT_URL = BASE + "/api/chat"  # change to your real chat route


def call(step, url, **kwargs):
    try:
        r = requests.post(url, timeout=90, **kwargs)
    except requests.RequestException as e:
        st.error(f"{step}: backend not reachable ({e})")
        st.stop()
    if not r.ok:
        st.error(f"{step}: HTTP {r.status_code} - {r.text[:500]}")
        st.stop()
    return r


def to_wav(data):
    if data[:4] in (b"RIFF", b"OggS") or data[:3] == b"ID3":
        return data
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(data)
    return buf.getvalue()


st.title("Nexora Live Talk")
audio = st.audio_input("Record your message")

if audio:
    raw = audio.getvalue()
    digest = hashlib.md5(raw).hexdigest()

    if st.session_state.get("last") != digest:
        stt = call(
            "STT",
            BASE + "/api/voice/stt",
            files={"audio": ("speech.wav", raw, "audio/wav")},
            data={"language_hint": "auto"},
        ).json()
        heard = stt.get("transcript") or stt.get("text")
        if not heard:
            st.error(f"STT returned no text: {stt}")
            st.stop()
        st.write("You:", heard)

        chat = call("Chat", CHAT_URL, json={"message": heard}).json()
        reply = chat.get("response") or chat.get("reply") or chat.get("answer")
        if not reply:
            st.error(f"Unknown chat response: {chat}")
            st.stop()
        st.write("Nexora:", reply)

        tts = call("TTS", BASE + "/api/voice/tts", json={"text": reply[:4000]})
        st.audio(to_wav(tts.content), format="audio/wav", autoplay=True)
        st.session_state["last"] = digest
