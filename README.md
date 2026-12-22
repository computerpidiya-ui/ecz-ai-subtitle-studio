# ECZ AI Subtitle Studio — MVP

A web UI for speech-to-text subtitles using open-source faster-whisper, with SRT/TXT downloads and optional burned-in MP4 export via FFmpeg.

## Run locally

Requirements: Python 3.10/3.11 and FFmpeg installed and available on PATH.

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open http://localhost:7860.

## Deploy as a web app

This repository includes a Dockerfile and can be deployed to a Docker-based host such as Hugging Face Spaces (Docker SDK) or another container host. Create a Space, select Docker, upload these files, and let it build. The first launch downloads the Whisper model, so allow time and disk space.

## Notes / limitations

- The default `base` model runs on CPU using int8 quantization. Set `WHISPER_MODEL=tiny` for lower resource use or `small` for potentially better accuracy with higher resource use.
- CPU-only free hosting can be slow, and host sleep/storage/upload limits may apply. No hosted service can be promised to be unlimited or permanently free.
- Word-by-word mode uses Whisper word timestamps and ASS karaoke highlighting; alignment quality depends on audio quality and language.
- This MVP supports automatic language detection, Hindi, and English. Translation and editing the transcript before export are planned follow-ups.
- Uploaded files are processed on the server in a temporary folder. Configure a suitable privacy policy and file-size limits before public use.
