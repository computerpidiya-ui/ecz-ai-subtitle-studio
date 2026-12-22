import os, subprocess, tempfile
from pathlib import Path
import streamlit as st
from faster_whisper import WhisperModel

APP_TITLE = "ECZ AI Subtitle Studio"
MODEL_SIZE = os.getenv("WHISPER_MODEL", "base")

st.set_page_config(page_title=APP_TITLE, page_icon="🎬", layout="wide")
st.title("🎬 ECZ AI Subtitle Studio")
st.caption("Upload a video or audio file and generate Hindi/English subtitles and captions.")

@st.cache_resource(show_spinner="Loading AI speech model…")
def get_model():
    return WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")

def ts_srt(seconds):
    ms = int(round(max(0, seconds) * 1000))
    h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def ts_ass(seconds):
    cs = int(round(max(0, seconds) * 100))
    h, cs = divmod(cs, 360000); m, cs = divmod(cs, 6000); s, cs = divmod(cs, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"

def clean_text(value):
    return (value or "").replace("\n", " ").strip()

with st.sidebar:
    st.header("Caption Settings")
    language = st.selectbox("Video language", ["Auto Detect", "Hindi", "English"])
    caption_mode = st.radio("Caption type", ["Normal Subtitles", "Word-by-Word Captions"])
    font_size = st.slider("Font size", 24, 72, 42, 2)
    font_color = st.selectbox("Font colour", ["White", "Yellow", "Cyan", "Green"])
    position = st.selectbox("Position", ["Bottom", "Middle", "Top"])
    burn_video = st.checkbox("Burn captions into video and export MP4", value=True)

uploaded = st.file_uploader("Choose video or audio", type=["mp4", "mov", "mkv", "webm", "mp3", "wav", "m4a", "aac"])
if uploaded:
    st.info(f"Selected: {uploaded.name} · {uploaded.size / (1024*1024):.1f} MB")
    if st.button("✨ Generate Captions", type="primary"):
        with tempfile.TemporaryDirectory(prefix="ecz_sub_") as tmp:
            work = Path(tmp)
            src = work / uploaded.name
            src.write_bytes(uploaded.getbuffer())
            audio = work / "audio.wav"
            progress = st.progress(5, text="Extracting audio…")
            cmd = ["ffmpeg", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", str(audio)]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode != 0:
                st.error("Could not read audio from this file. Try MP4, MOV, MP3 or WAV.")
                st.stop()
            progress.progress(15, text="Loading AI model…")
            model = get_model()
            lang = None if language == "Auto Detect" else ("hi" if language == "Hindi" else "en")
            segments, info = model.transcribe(str(audio), language=lang, vad_filter=True, word_timestamps=True, beam_size=3)
            segments = list(segments)
            if not segments:
                st.error("No recognizable speech was found in this file.")
                st.stop()
            srt_lines, txt_lines, ass_events = [], [], []
            for i, seg in enumerate(segments, 1):
                text = clean_text(seg.text)
                srt_lines += [str(i), f"{ts_srt(seg.start)} --> {ts_srt(seg.end)}", text, ""]
                txt_lines.append(text)
                if caption_mode == "Normal Subtitles":
                    safe = text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")
                    ass_events.append(f"Dialogue: 0,{ts_ass(seg.start)},{ts_ass(seg.end)},Main,,0,0,0,,{safe}")
                else:
                    words = [w for w in (seg.words or []) if clean_text(w.word)]
                    if not words:
                        ass_events.append(f"Dialogue: 0,{ts_ass(seg.start)},{ts_ass(seg.end)},Main,,0,0,0,,{text}")
                        continue
                    karaoke = ""
                    for w in words:
                        duration = max(1, int(round((w.end - w.start) * 100)))
                        token = clean_text(w.word).replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")
                        karaoke += f"{{\\k{duration}}}{token} "
                    ass_events.append(f"Dialogue: 0,{ts_ass(seg.start)},{ts_ass(seg.end)},Karaoke,,0,0,0,,{karaoke.strip()}")
            srt_data = "\n".join(srt_lines).encode("utf-8-sig")
            txt_data = "\n".join(txt_lines).encode("utf-8-sig")
            color_map = {"White": "&H00FFFFFF", "Yellow": "&H0000FFFF", "Cyan": "&H00FFFF00", "Green": "&H0000FF00"}
            alignment = {"Bottom": 2, "Middle": 5, "Top": 8}[position]
            ass_header = f'''[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Main,Arial,{font_size},{color_map[font_color]},&H000000FF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,2,1,{alignment},80,80,55,1\nStyle: Karaoke,Arial,{font_size},{color_map[font_color]},&H0000FFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,2,1,{alignment},80,80,55,1\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n'''
            ass_path = work / "captions.ass"
            ass_path.write_text(ass_header + "\n".join(ass_events), encoding="utf-8-sig")
            st.success(f"Speech recognized. Language detected: {info.language or 'unknown'} · Segments: {len(segments)}")
            st.download_button("⬇ Download SRT", srt_data, "captions.srt", "application/x-subrip")
            st.download_button("⬇ Download TXT", txt_data, "transcript.txt", "text/plain")
            if burn_video:
                progress.progress(75, text="Rendering captioned MP4…")
                out = work / "ecz_captioned_video.mp4"
                ass_filter_path = str(ass_path.resolve()).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")
                cmd = ["ffmpeg", "-y", "-i", str(src), "-vf", f"subtitles='{ass_filter_path}'", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)]
                p = subprocess.run(cmd, capture_output=True, text=True)
                if p.returncode == 0 and out.exists():
                    st.download_button("⬇ Download Captioned MP4", out.read_bytes(), "ecz_captioned_video.mp4", "video/mp4")
                else:
                    st.warning("Subtitles were generated, but MP4 rendering failed. You can still download the SRT and TXT files.")
            progress.progress(100, text="Complete")
else:
    st.write("Choose a video or audio file to begin. For the first test, use a short clip (under 1 minute).")

st.divider()
st.caption("MVP · Files are processed temporarily during the session. Avoid uploading private or sensitive videos.")
