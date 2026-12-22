import os, subprocess, tempfile, re
from pathlib import Path
import streamlit as st
from faster_whisper import WhisperModel

APP_TITLE = "ECZ AI Subtitle Studio"
MODEL_SIZE = os.getenv("WHISPER_MODEL", "base")

st.set_page_config(page_title=APP_TITLE, page_icon="🎬", layout="wide")
st.title("🎬 ECZ AI Subtitle Studio")
st.caption("AI subtitles, animated word captions, style presets and MP4 preview.")

@st.cache_resource(show_spinner="Loading AI speech model…")
def get_model():
    return WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")

def srt_ts(seconds):
    ms = int(round(max(0, seconds) * 1000))
    h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def ass_ts(seconds):
    cs = int(round(max(0, seconds) * 100))
    h, cs = divmod(cs, 360000); m, cs = divmod(cs, 6000); s, cs = divmod(cs, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"

def esc_ass(s):
    return (s or "").replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}").replace("\n", " ").strip()

def ass_color(name):
    return {"White":"&H00FFFFFF", "Yellow":"&H0000FFFF", "Cyan":"&H00FFFF00",
            "Green":"&H0000FF00", "Pink":"&H00C0A0FF"}.get(name, "&H00FFFFFF")

with st.sidebar:
    st.header("Caption Settings")
    language = st.selectbox("Video language", ["Hindi (Devanagari)", "English", "Auto Detect"], index=0)
    caption_mode = st.radio("Caption type", ["Animated Word-by-Word", "Normal Subtitles"], index=0)
    style = st.selectbox("Animation style", [
        "Karaoke Highlight", "Pop / Bounce", "Fade In", "Zoom In", "Neon Pulse", "Clean Bold"
    ])
    font_size = st.slider("Font size", 24, 84, 52, 2)
    font_color = st.selectbox("Caption colour", ["White", "Yellow", "Cyan", "Green", "Pink"])
    highlight_color = st.selectbox("Highlight colour", ["Yellow", "White", "Cyan", "Green", "Pink"])
    position = st.selectbox("Position", ["Bottom", "Middle", "Top"])
    vertical = st.checkbox("Vertical video (9:16)", value=False)
    burn_video = st.checkbox("Render captioned MP4", value=True)

uploaded = st.file_uploader("Upload video or audio", type=["mp4","mov","mkv","webm","mp3","wav","m4a","aac"])
if uploaded:
    st.info(f"Selected: {uploaded.name} · {uploaded.size / 1024 / 1024:.1f} MB")
    if uploaded.size > 200 * 1024 * 1024:
        st.error("File is larger than the 200 MB app limit.")
        st.stop()
    if st.button("✨ Generate Captions & Preview", type="primary"):
        with tempfile.TemporaryDirectory(prefix="ecz_sub_") as tmp:
            work = Path(tmp)
            suffix = Path(uploaded.name).suffix or ".mp4"
            src = work / ("source" + suffix)
            src.write_bytes(uploaded.getbuffer())
            audio = work / "audio.wav"
            progress = st.progress(3, text="Extracting audio…")
            proc = subprocess.run(["ffmpeg","-y","-i",str(src),"-vn","-ac","1","-ar","16000",str(audio)],
                                  capture_output=True, text=True)
            if proc.returncode:
                st.error("Audio extraction failed. Try a standard MP4, MOV, MP3 or WAV file.")
                st.stop()
            progress.progress(15, text="Loading speech recognition model…")
            model = get_model()
            lang = "hi" if language == "Hindi (Devanagari)" else ("en" if language == "English" else None)
            prompt = "हिंदी भाषा। कृपया देवनागरी लिपि में लिखें।" if lang == "hi" else None
            segments_iter, info = model.transcribe(str(audio), language=lang, initial_prompt=prompt,
                                                   vad_filter=True, word_timestamps=True, beam_size=5)
            segments = list(segments_iter)
            if not segments:
                st.error("No recognizable speech was found.")
                st.stop()

            srt, txt, events = [], [], []
            align = {"Bottom":2, "Middle":5, "Top":8}[position]
            playres = (1080,1920) if vertical else (1920,1080)
            for i, seg in enumerate(segments, 1):
                phrase = esc_ass(seg.text)
                srt.extend([str(i), f"{srt_ts(seg.start)} --> {srt_ts(seg.end)}", seg.text.strip(), ""])
                txt.append(seg.text.strip())
                if caption_mode == "Normal Subtitles":
                    events.append(f"Dialogue: 0,{ass_ts(seg.start)},{ass_ts(seg.end)},Main,,0,0,0,,{phrase}")
                    continue
                words = [w for w in (seg.words or []) if (w.word or "").strip()]
                if not words:
                    events.append(f"Dialogue: 0,{ass_ts(seg.start)},{ass_ts(seg.end)},Main,,0,0,0,,{phrase}")
                    continue
                for w in words:
                    token = esc_ass(w.word)
                    start, end = max(seg.start, w.start), max(w.start + 0.08, w.end)
                    dur = max(8, int((end-start)*100))
                    if style == "Karaoke Highlight":
                        text = r"{\kf" + str(dur) + "}" + token
                    elif style == "Pop / Bounce":
                        text = r"{\fscx65\fscy65\t(0,120,\fscx112\fscy112)\t(120,220,\fscx100\fscy100)\fad(60,90)}" + token
                    elif style == "Fade In":
                        text = r"{\alpha&HFF&\t(0,180,\alpha&H00&)\fad(0,80)}" + token
                    elif style == "Zoom In":
                        text = r"{\fscx30\fscy30\t(0,180,\fscx100\fscy100)\fad(30,80)}" + token
                    elif style == "Neon Pulse":
                        text = r"{\blur3\bord4\3c&H00FFFF&\t(0,160,\blur0\bord2)\t(160,320,\blur3\bord4)}" + token
                    else:
                        text = r"{\fad(50,80)}" + token
                    events.append(f"Dialogue: 0,{ass_ts(start)},{ass_ts(end)},Animated,,0,0,0,,{text}")

            color = ass_color(font_color)
            secondary = ass_color(highlight_color)
            margin_v = 100 if vertical else 55
            header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {playres[0]}
PlayResY: {playres[1]}
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Arial,{font_size},{color},{secondary},&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,3,2,{align},70,70,{margin_v},1
Style: Animated,Arial,{font_size},{color},{secondary},&H00101010,&H80000000,1,0,0,0,100,100,0,0,1,3,2,{align},70,70,{margin_v},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
            ass = work / "captions.ass"
            ass.write_text(header + "\n".join(events), encoding="utf-8-sig")
            st.success(f"Speech recognized · Language: {info.language or 'unknown'} · Segments: {len(segments)}")
            st.subheader("Transcript")
            st.text_area("Recognized text", "\n".join(txt), height=150)
            st.download_button("⬇ Download SRT", "\n".join(srt).encode("utf-8-sig"), "captions.srt", "application/x-subrip")
            st.download_button("⬇ Download TXT", "\n".join(txt).encode("utf-8-sig"), "transcript.txt", "text/plain")

            if burn_video:
                progress.progress(65, text="Rendering animated captions…")
                out = work / "ecz_captioned_video.mp4"
                ass_arg = str(ass.resolve()).replace("\\","/").replace(":","\\:").replace("'","\\'")
                vf = f"subtitles='{ass_arg}'"
                if vertical:
                    vf = "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2," + vf
                render = subprocess.run(["ffmpeg","-y","-i",str(src),"-vf",vf,"-c:v","libx264","-preset","veryfast",
                                         "-crf","23","-c:a","aac","-b:a","128k","-movflags","+faststart",str(out)],
                                        capture_output=True, text=True)
                if render.returncode == 0 and out.exists():
                    data = out.read_bytes()
                    st.success("Video rendered successfully. Preview is ready below.")
                    st.subheader("🎥 Final Video Preview")
                    st.video(data)
                    st.download_button("⬇ Download Captioned MP4", data, "ecz_captioned_video.mp4", "video/mp4")
                else:
                    st.error("MP4 rendering failed. SRT and TXT are still available.")
                    st.code(render.stderr[-3000:] if render.stderr else "Unknown FFmpeg error")
            progress.progress(100, text="Complete")
else:
    st.write("Upload a short clip (under 1 minute for the first test).")

st.divider()
st.caption("ECZ AI Subtitle Studio · Preview and export · Upload only videos you have permission to process.")
