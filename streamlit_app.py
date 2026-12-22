import os, subprocess, tempfile
from pathlib import Path
import streamlit as st
from faster_whisper import WhisperModel

APP_TITLE = "ECZ AI Subtitle Studio"
MODEL_SIZE = os.getenv("WHISPER_MODEL", "small")

st.set_page_config(page_title=APP_TITLE, page_icon="🎬", layout="wide")
st.title("🎬 ECZ AI Subtitle Studio")
st.caption("Hindi/English subtitles • word-by-word animated captions • final video preview")

@st.cache_resource(show_spinner="Loading speech model…")
def get_model():
    return WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")

def srt_ts(x):
    ms = max(0, int(round(x * 1000)))
    h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def ass_ts(x):
    cs = max(0, int(round(x * 100)))
    h, cs = divmod(cs, 360000); m, cs = divmod(cs, 6000); s, cs = divmod(cs, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"

def esc(s):
    return (s or "").replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}").replace("\n", " ").strip()

def ass_color(n):
    return {"White":"&H00FFFFFF","Yellow":"&H0000FFFF","Cyan":"&H00FFFF00",
            "Green":"&H0000FF00","Pink":"&H00C0A0FF"}.get(n, "&H00FFFFFF")

with st.sidebar:
    st.header("Caption Settings")
    language = st.selectbox("Speech language / लहजा", ["Hindi (Devanagari)", "English", "Auto Detect"], index=0)
    mode = st.radio("Caption type", ["Animated Word-by-Word", "Normal Subtitles"], index=0)
    style = st.selectbox("Animation preset", ["Pop Bounce", "Karaoke Highlight", "Zoom In", "Fade In", "Neon Pulse", "Word Rise"])
    font = st.selectbox("Font", ["Noto Sans Devanagari", "Arial"])
    size = st.slider("Font size", 28, 84, 54, 2)
    color_name = st.selectbox("Text colour", ["White", "Yellow", "Cyan", "Green", "Pink"])
    highlight_name = st.selectbox("Highlight colour", ["Yellow", "White", "Cyan", "Green", "Pink"])
    pos = st.selectbox("Position", ["Bottom", "Middle", "Top"])
    vertical = st.checkbox("9:16 vertical output", False)

up = st.file_uploader("Upload video or audio", type=["mp4","mov","mkv","webm","mp3","wav","m4a","aac"])
if up:
    st.info(f"{up.name} · {up.size/1024/1024:.1f} MB")
    if st.button("✨ Generate animated captions", type="primary"):
        with tempfile.TemporaryDirectory(prefix="ecz_v4_") as td:
            d = Path(td); src = d / ("input" + (Path(up.name).suffix or ".mp4")); src.write_bytes(up.getbuffer())
            wav = d / "audio.wav"
            p = subprocess.run(["ffmpeg","-y","-i",str(src),"-vn","-ac","1","-ar","16000",str(wav)],capture_output=True,text=True)
            if p.returncode:
                st.error("Audio extraction failed: " + (p.stderr[-1200:] if p.stderr else "Unknown error")); st.stop()
            model = get_model()
            lang = "hi" if language == "Hindi (Devanagari)" else ("en" if language == "English" else None)
            # Strong script hint: this improves Devanagari output, but ASR cannot guarantee script in every clip.
            prompt = "यह हिंदी भाषा है। हिंदी शब्दों को केवल देवनागरी लिपि में लिखें। उर्दू या अरबी लिपि का उपयोग न करें। नमस्ते, आप कैसे हैं, जिंदगी बहुत खूबसूरत है।" if lang == "hi" else None
            it, info = model.transcribe(str(wav), language=lang, initial_prompt=prompt,
                                        condition_on_previous_text=False, vad_filter=True,
                                        word_timestamps=True, beam_size=5)
            segs = list(it)
            if not segs:
                st.error("Speech was not detected."); st.stop()

            events, srt_rows, transcript = [], [], []
            alignment = {"Bottom":2,"Middle":5,"Top":8}[pos]
            resx, resy = (1080,1920) if vertical else (1920,1080)
            primary, secondary = ass_color(color_name), ass_color(highlight_name)
            for idx, seg in enumerate(segs, 1):
                transcript.append(seg.text.strip())
                srt_rows += [str(idx), f"{srt_ts(seg.start)} --> {srt_ts(seg.end)}", seg.text.strip(), ""]
                if mode == "Normal Subtitles":
                    events.append(f"Dialogue: 0,{ass_ts(seg.start)},{ass_ts(seg.end)},Main,,0,0,0,,{esc(seg.text)}")
                    continue
                words = [w for w in (seg.words or []) if (w.word or "").strip()]
                if not words:
                    events.append(f"Dialogue: 0,{ass_ts(seg.start)},{ass_ts(seg.end)},Main,,0,0,0,,{esc(seg.text)}")
                    continue
                # One event per timed word. This avoids relying on karaoke tags that some renderers display as static text.
                for w in words:
                    token = esc(w.word)
                    start = max(seg.start, float(w.start or seg.start))
                    end = max(start + 0.16, float(w.end or (start + 0.25)))
                    if style == "Pop Bounce":
                        anim = r"{\fscx55\fscy55\alpha&H20&\t(0,110,\fscx118\fscy118\alpha&H00&)\t(110,210,\fscx100\fscy100)}"
                    elif style == "Karaoke Highlight":
                        anim = r"{\1c" + secondary + r"\fscx92\fscy92\t(0,100,\fscx108\fscy108)\t(100,180,\fscx100\fscy100)}"
                    elif style == "Zoom In":
                        anim = r"{\fscx15\fscy15\alpha&HFF&\t(0,180,\fscx100\fscy100\alpha&H00&)}"
                    elif style == "Fade In":
                        anim = r"{\alpha&HFF&\t(0,170,\alpha&H00&)}"
                    elif style == "Neon Pulse":
                        anim = r"{\blur4\bord5\t(0,140,\blur0\bord3)\t(140,300,\blur3\bord5)}"
                    else:
                        anim = r"{\fscy55\t(0,160,\fscy110)\t(160,260,\fscy100)}"
                    events.append(f"Dialogue: 0,{ass_ts(start)},{ass_ts(end)},Animated,,0,0,0,,{anim}{token}")

            header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {resx}
PlayResY: {resy}
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,{font},{size},{primary},{secondary},&H00101010,&H80000000,1,0,0,0,100,100,0,0,1,3,2,{alignment},70,70,90,1
Style: Animated,{font},{size},{primary},{secondary},&H00101010,&H80000000,1,0,0,0,100,100,0,0,1,3,2,{alignment},70,70,90,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
            ass = d/"captions.ass"; ass.write_text(header + "\n".join(events), encoding="utf-8-sig")
            st.success(f"Recognized · detected language: {info.language or 'unknown'} · {len(segs)} segments")
            if lang == "hi" and any("\u0600" <= c <= "\u06ff" for c in "\n".join(transcript)):
                st.warning("Whisper ने कुछ टेक्स्ट Urdu/Arabic लिपि में दिया है। Language को Hindi रखें और जरूरत हो तो transcript को सुधारें; केवल prompt से 100% script guarantee नहीं होती।")
            st.text_area("Transcript (review)", "\n".join(transcript), height=130)
            st.download_button("Download SRT", "\n".join(srt_rows).encode("utf-8-sig"), "captions.srt")
            st.download_button("Download TXT", "\n".join(transcript).encode("utf-8-sig"), "transcript.txt")
            st.subheader("Rendering final MP4…")
            out = d/"ecz_captioned_video.mp4"
            ass_arg = str(ass.resolve()).replace("\\","/").replace(":","\\:").replace("'","\\'")
            vf = f"subtitles='{ass_arg}'"
            if vertical:
                vf = "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2," + vf
            render = subprocess.run(["ffmpeg","-y","-i",str(src),"-vf",vf,"-c:v","libx264","-preset","veryfast","-crf","23","-c:a","aac","-b:a","128k","-movflags","+faststart",str(out)],capture_output=True,text=True)
            if render.returncode == 0 and out.exists():
                video = out.read_bytes()
                st.success("Render complete — preview:")
                st.video(video)
                st.download_button("⬇ Download captioned MP4", video, "ecz_captioned_video.mp4", "video/mp4")
            else:
                st.error("FFmpeg render failed"); st.code(render.stderr[-3500:])
else:
    st.write("Upload a short clip (30–60 seconds recommended for first test).")

st.caption("ECZ AI Subtitle Studio · V4 · Temporary processing; do not upload sensitive videos.")
