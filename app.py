import os, re, tempfile, subprocess
from pathlib import Path
import gradio as gr
from faster_whisper import WhisperModel

APP_TITLE = "ECZ AI Subtitle Studio"
MODEL_SIZE = os.getenv("WHISPER_MODEL", "base")
_model = None

def get_model():
    global _model
    if _model is None:
        _model = WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")
    return _model

def ts_srt(seconds):
    ms = int(round(max(0, seconds) * 1000))
    h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def ts_ass(seconds):
    cs = int(round(max(0, seconds) * 100))
    h, cs = divmod(cs, 360000); m, cs = divmod(cs, 6000); s, cs = divmod(cs, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"

def clean_text(s):
    return (s or "").replace("\n", " ").strip()

def transcribe(media, language, caption_mode, font_size, font_color, position, burn_video, progress=gr.Progress()):
    if not media:
        raise gr.Error("पहले कोई वीडियो या ऑडियो फ़ाइल अपलोड करें।")
    src = Path(media)
    work = Path(tempfile.mkdtemp(prefix="ecz_sub_"))
    audio = work / "audio.wav"
    # Normalize uploaded media audio for consistent decoding.
    cmd = ["ffmpeg", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", str(audio)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise gr.Error("फ़ाइल का ऑडियो पढ़ा नहीं जा सका। कृपया MP4, MOV, MP3 या WAV फ़ाइल आज़माएँ।")

    progress(0.12, desc="AI मॉडल तैयार हो रहा है…")
    model = get_model()
    lang = None if language == "Auto Detect" else ("hi" if language == "Hindi" else "en")
    segments, info = model.transcribe(str(audio), language=lang, vad_filter=True, word_timestamps=True, beam_size=3)
    segments = list(segments)
    if not segments:
        raise gr.Error("इस फ़ाइल में पहचानने योग्य आवाज़ नहीं मिली।")

    srt_lines, txt_lines, ass_events = [], [], []
    for i, seg in enumerate(segments, 1):
        text = clean_text(seg.text)
        srt_lines += [str(i), f"{ts_srt(seg.start)} --> {ts_srt(seg.end)}", text, ""]
        txt_lines.append(text)
        if caption_mode == "Normal Subtitles":
            ass_text = text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")
            ass_events.append(f"Dialogue: 0,{ts_ass(seg.start)},{ts_ass(seg.end)},Main,,0,0,0,,{ass_text}")
        else:
            words = [w for w in (seg.words or []) if clean_text(w.word)]
            if not words:
                ass_events.append(f"Dialogue: 0,{ts_ass(seg.start)},{ts_ass(seg.end)},Main,,0,0,0,,{text}")
                continue
            # ASS karaoke timing is in centiseconds; each spoken word is highlighted as it is spoken.
            karaoke = ""
            for w in words:
                duration = max(1, int(round((w.end - w.start) * 100)))
                token = clean_text(w.word).replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")
                karaoke += f"{{\\k{duration}}}{token} "
            ass_events.append(f"Dialogue: 0,{ts_ass(seg.start)},{ts_ass(seg.end)},Karaoke,,0,0,0,,{karaoke.strip()}")

    srt_path = work / "captions.srt"
    txt_path = work / "transcript.txt"
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8-sig")
    txt_path.write_text("\n".join(txt_lines), encoding="utf-8-sig")
    ass_path = work / "captions.ass"
    color_map = {"White": "&H00FFFFFF", "Yellow": "&H0000FFFF", "Cyan": "&H00FFFF00", "Green": "&H0000FF00"}
    primary = color_map.get(font_color, "&H00FFFFFF")
    alignment = {"Bottom": 2, "Middle": 5, "Top": 8}.get(position, 2)
    ass_header = f'''[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Main,Arial,{int(font_size)},{primary},&H000000FF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,2,1,{alignment},80,80,55,1\nStyle: Karaoke,Arial,{int(font_size)},{primary},&H0000FFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,2,1,{alignment},80,80,55,1\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n'''
    ass_path.write_text(ass_header + "\n".join(ass_events), encoding="utf-8-sig")

    video_path = None
    if burn_video:
        progress(0.72, desc="वीडियो में Captions लगाए जा रहे हैं…")
        video_path = work / "ecz_captioned_video.mp4"
        # Escape path for FFmpeg subtitles filter.
        ass_filter_path = str(ass_path.resolve()).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")
        cmd = ["ffmpeg", "-y", "-i", str(src), "-vf", f"subtitles='{ass_filter_path}'", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(video_path)]
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode != 0:
            raise gr.Error("Captioned वीडियो Export नहीं हो पाया। कृपया छोटी MP4 फ़ाइल से प्रयास करें।")
    progress(1.0, desc="काम पूरा हुआ")
    detected = info.language or "unknown"
    return str(srt_path), str(txt_path), str(video_path) if video_path else None, f"Detected language: {detected} | Segments: {len(segments)} | Model: {MODEL_SIZE}"

with gr.Blocks(theme=gr.themes.Soft(), title=APP_TITLE) as demo:
    gr.Markdown("# 🎬 ECZ AI Subtitle Studio\nअपना वीडियो या ऑडियो अपलोड करें और AI से Subtitles व Captions तैयार करें।")
    with gr.Row():
        with gr.Column(scale=1):
            media = gr.File(label="Video / Audio Upload", file_types=[".mp4", ".mov", ".mkv", ".webm", ".mp3", ".wav", ".m4a", ".aac"], type="filepath")
            language = gr.Dropdown(["Auto Detect", "Hindi", "English"], value="Auto Detect", label="Video Language")
            caption_mode = gr.Radio(["Normal Subtitles", "Word-by-Word Captions"], value="Normal Subtitles", label="Caption Type")
            with gr.Accordion("Caption Design", open=True):
                font_size = gr.Slider(24, 72, value=42, step=2, label="Font Size")
                font_color = gr.Dropdown(["White", "Yellow", "Cyan", "Green"], value="White", label="Font Colour")
                position = gr.Radio(["Bottom", "Middle", "Top"], value="Bottom", label="Position")
            burn = gr.Checkbox(value=True, label="Captions को वीडियो में लगाकर MP4 Export करें")
            run = gr.Button("✨ Generate Captions", variant="primary")
        with gr.Column(scale=1):
            status = gr.Textbox(label="Processing Status", interactive=False)
            srt_out = gr.File(label="Download SRT Subtitles")
            txt_out = gr.File(label="Download TXT Transcript")
            video_out = gr.File(label="Download Captioned MP4")
    run.click(transcribe, inputs=[media, language, caption_mode, font_size, font_color, position, burn], outputs=[srt_out, txt_out, video_out, status])
    gr.Markdown("---\n**नोट:** यह शुरुआती संस्करण है। लंबे वीडियो की Processing में समय लग सकता है। अपलोड की गई फ़ाइल Processing के लिए अस्थायी रूप से सर्वर पर रखी जाती है; इसे सार्वजनिक या संवेदनशील वीडियो के लिए इस्तेमाल करने से पहले अपनी Hosting की Privacy और Storage Settings जाँचें।")

if __name__ == "__main__":
    demo.queue(max_size=5).launch(server_name="0.0.0.0", server_port=int(os.getenv("PORT", "7860")))
