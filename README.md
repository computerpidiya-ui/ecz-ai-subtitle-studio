# ECZ AI Subtitle Studio V5
Streamlit entry point: `streamlit_app.py`.

## V5 updates
- Installs Noto fonts for Devanagari rendering in FFmpeg/libass.
- Separates transcript generation and video rendering.
- Allows manual transcript correction before rendering.
- Uses edited transcript for subtitles and word-by-word timing.
- Keeps SRT/TXT downloads and final MP4 preview.

Replace `streamlit_app.py`, `requirements.txt`, and `packages.txt` in the GitHub repository, then commit changes. Streamlit Cloud will rebuild the app.
