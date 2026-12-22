import os, subprocess, tempfile, json
from pathlib import Path
import streamlit as st
from faster_whisper import WhisperModel

APP_TITLE = "ECZ AI Subtitle Studio"
MODEL_SIZE = os.getenv("WHISPER_MODEL", "small")
st.set_page_config(page_title=APP_TITLE, page_icon="🎬", layout="wide")
st.title("🎬 ECZ AI Subtitle Studio")
st.caption("Hindi/English subtitles • editable transcript • animated word-by-word captions")

@st.cache_resource(show_spinner="Loading speech model…")
def get_model():
    return WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")

def srt_ts(x):
    ms=max(0,int(round(x*1000))); h,ms=divmod(ms,3600000); m,ms=divmod(ms,60000); s,ms=divmod(ms,1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"
def ass_ts(x):
    cs=max(0,int(round(x*100))); h,cs=divmod(cs,360000); m,cs=divmod(cs,6000); s,cs=divmod(cs,100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"
def esc(s):
    return (s or "").replace("\\",r"\\").replace("{",r"\{").replace("}",r"\}").replace("\n"," ").strip()
def ass_color(n):
    return {"White":"&H00FFFFFF","Yellow":"&H0000FFFF","Cyan":"&H00FFFF00","Green":"&H0000FF00","Pink":"&H00C0A0FF"}.get(n,"&H00FFFFFF")
def contains_urdu(text):
    return any("\u0600" <= c <= "\u06ff" for c in text)

with st.sidebar:
    st.header("Caption Settings")
    language=st.selectbox("Speech language / भाषा",["Hindi (Devanagari)","English","Auto Detect"],index=0)
    mode=st.radio("Caption type",["Animated Word-by-Word","Normal Subtitles"],index=0)
    style=st.selectbox("Animation preset",["Pop Bounce","Karaoke Highlight","Zoom In","Fade In","Neon Pulse","Word Rise"])
    font=st.selectbox("Font",["Noto Sans Devanagari","Arial"],index=0)
    size=st.slider("Font size",28,84,54,2)
    color_name=st.selectbox("Text colour",["White","Yellow","Cyan","Green","Pink"])
    highlight_name=st.selectbox("Highlight colour",["Yellow","White","Cyan","Green","Pink"])
    pos=st.selectbox("Position",["Bottom","Middle","Top"])
    vertical=st.checkbox("9:16 vertical output",False)

up=st.file_uploader("Upload video or audio",type=["mp4","mov","mkv","webm","mp3","wav","m4a","aac"])
if up:
    st.info(f"{up.name} · {up.size/1024/1024:.1f} MB")
    if st.button("① Generate transcript",type="primary"):
        with st.spinner("Audio सुनकर transcript बनाया जा रहा है…"):
            with tempfile.TemporaryDirectory(prefix="ecz_asr_") as td:
                d=Path(td); src=d/("input"+(Path(up.name).suffix or ".mp4")); src.write_bytes(up.getbuffer()); wav=d/"audio.wav"
                p=subprocess.run(["ffmpeg","-y","-i",str(src),"-vn","-ac","1","-ar","16000",str(wav)],capture_output=True,text=True)
                if p.returncode:
                    st.error("Audio extraction failed: "+(p.stderr[-1000:] if p.stderr else "Unknown error")); st.stop()
                model=get_model(); lang="hi" if language=="Hindi (Devanagari)" else ("en" if language=="English" else None)
                prompt="यह हिंदी भाषा है। हिंदी शब्द देवनागरी लिपि में लिखें।" if lang=="hi" else None
                it,info=model.transcribe(str(wav),language=lang,initial_prompt=prompt,condition_on_previous_text=False,vad_filter=True,word_timestamps=True,beam_size=5)
                segs=list(it)
                if not segs: st.error("Speech was not detected."); st.stop()
                st.session_state["ecz_segments"]=[{"start":float(s.start),"end":float(s.end),"text":s.text.strip()} for s in segs]
                st.session_state["ecz_transcript"]="\n".join(s.text.strip() for s in segs)
                st.session_state["ecz_filename"]=up.name
                st.session_state["ecz_detected_lang"]=info.language or "unknown"
                st.session_state["ecz_video_bytes"]=up.getvalue()
                st.session_state["ecz_suffix"]=Path(up.name).suffix or ".mp4"

if "ecz_segments" in st.session_state:
    st.subheader("② Transcript सुधारें")
    st.caption("हर लाइन एक बोले गए हिस्से (segment) से जुड़ी है। गलत शब्द ठीक करें; लाइनें हटाएँ या जोड़ें नहीं, ताकि timing सही रहे।")
    edited=st.text_area("Editable Hindi / English transcript",value=st.session_state["ecz_transcript"],height=260,key="ecz_edit_box")
    raw_lines=edited.splitlines()
    if len(raw_lines)!=len(st.session_state["ecz_segments"]):
        st.warning(f"अभी {len(raw_lines)} लाइनें हैं, जबकि original timing में {len(st.session_state['ecz_segments'])} लाइनें हैं। कृपया लाइनें जोड़ें/हटाएँ नहीं; केवल शब्द सुधारें।")
    if contains_urdu(edited):
        st.warning("इस टेक्स्ट में Urdu/Arabic Unicode अक्षर हैं। इन्हें देवनागरी हिंदी में manually बदलें; यह ऐप अपने-आप Urdu को Hindi में transliterate नहीं करता।")
    st.caption(f"Detected language: {st.session_state.get('ecz_detected_lang','unknown')} · Segments: {len(st.session_state['ecz_segments'])}")
    if st.button("③ Render final video",type="primary",disabled=(len(raw_lines)!=len(st.session_state["ecz_segments"]) or not edited.strip())):
        with tempfile.TemporaryDirectory(prefix="ecz_render_") as td:
            d=Path(td); src=d/("input"+st.session_state["ecz_suffix"]); src.write_bytes(st.session_state["ecz_video_bytes"]); out=d/"ecz_captioned_video.mp4"
            alignment={"Bottom":2,"Middle":5,"Top":8}[pos]; resx,resy=(1080,1920) if vertical else (1920,1080)
            primary,secondary=ass_color(color_name),ass_color(highlight_name); events=[]; srt=[]
            segments=st.session_state["ecz_segments"]
            for idx,(seg,line) in enumerate(zip(segments,raw_lines),1):
                line=line.strip(); start=float(seg["start"]); end=max(start+0.2,float(seg["end"]))
                srt.extend([str(idx),f"{srt_ts(start)} --> {srt_ts(end)}",line,""])
                if mode=="Normal Subtitles":
                    events.append(f"Dialogue: 0,{ass_ts(start)},{ass_ts(end)},Main,,0,0,0,,{esc(line)}"); continue
                words=line.split()
                if not words: continue
                span=max(0.25,end-start); step=span/len(words)
                for j,word in enumerate(words):
                    ws=start+j*step; we=end if j==len(words)-1 else min(end,ws+max(0.18,step))
                    if style=="Pop Bounce": anim=r"{\fscx55\fscy55\alpha&H20&\t(0,110,\fscx118\fscy118\alpha&H00&)\t(110,210,\fscx100\fscy100)}"
                    elif style=="Karaoke Highlight": anim=r"{\1c"+secondary+r"\fscx92\fscy92\t(0,100,\fscx108\fscy108)\t(100,180,\fscx100\fscy100)}"
                    elif style=="Zoom In": anim=r"{\fscx15\fscy15\alpha&HFF&\t(0,180,\fscx100\fscy100\alpha&H00&)}"
                    elif style=="Fade In": anim=r"{\alpha&HFF&\t(0,170,\alpha&H00&)}"
                    elif style=="Neon Pulse": anim=r"{\blur4\bord5\t(0,140,\blur0\bord3)\t(140,300,\blur3\bord5)}"
                    else: anim=r"{\fscy55\t(0,160,\fscy110)\t(160,260,\fscy100)}"
                    events.append(f"Dialogue: 0,{ass_ts(ws)},{ass_ts(we)},Animated,,0,0,0,,{anim}{esc(word)}")
            header=f"""[Script Info]\nScriptType: v4.00+\nPlayResX: {resx}\nPlayResY: {resy}\nWrapStyle: 2\nScaledBorderAndShadow: yes\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Main,{font},{size},{primary},{secondary},&H00101010,&H80000000,1,0,0,0,100,100,0,0,1,3,2,{alignment},70,70,90,1\nStyle: Animated,{font},{size},{primary},{secondary},&H00101010,&H80000000,1,0,0,0,100,100,0,0,1,3,2,{alignment},70,70,90,1\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"""
            ass=d/"captions.ass"; ass.write_text(header+"\n".join(events),encoding="utf-8-sig")
            ass_arg=str(ass.resolve()).replace("\\","/").replace(":","\\:").replace("'","\\'")
            vf=f"subtitles='{ass_arg}'"
            if vertical: vf="scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,"+vf
            with st.spinner("Captions render हो रहे हैं…"):
                render=subprocess.run(["ffmpeg","-y","-i",str(src),"-vf",vf,"-c:v","libx264","-preset","veryfast","-crf","23","-c:a","aac","-b:a","128k","-movflags","+faststart",str(out)],capture_output=True,text=True)
            if render.returncode==0 and out.exists():
                video=out.read_bytes(); st.success("Render complete — preview:"); st.video(video)
                st.download_button("⬇ Download captioned MP4",video,"ecz_captioned_video.mp4","video/mp4")
                st.download_button("Download corrected SRT","\n".join(srt).encode("utf-8-sig"),"captions_corrected.srt")
                st.download_button("Download corrected TXT",edited.encode("utf-8-sig"),"transcript_corrected.txt")
            else: st.error("FFmpeg render failed"); st.code(render.stderr[-3000:])
else:
    st.write("Upload a short clip (30–60 seconds recommended for first test).")
st.caption("ECZ AI Subtitle Studio · V5 · Temporary processing; do not upload sensitive videos.")
