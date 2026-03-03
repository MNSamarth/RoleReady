# Video Audio Generator (PDF → Narrated Video)

This folder contains `video_presentation.py`, a Python script that turns a PDF into a narrated slideshow-style video (MP4). It supports:
- Scripted narration generation (targets a duration range)
- Text-to-speech narration (Edge TTS)
- Slide rendering with Pillow + MoviePy
- Optional images from Pexels (stock) or Gemini (generated infographic images)

## Prerequisites

- **Python**: 3.10+ (tested with 3.12)
- **ffmpeg**: required for MP4 encoding (MoviePy uses it)
  - Verify: `ffmpeg -version`
- **Windows**: recommended to run inside a virtual environment

### API keys (optional)

- **Gemini** (for generated images): `GEMINI_API_KEY`
- **Pexels** (for stock photos): `PEXELS_API_KEY`

The script supports a local `.env` file in the project root (loaded automatically).

Create a `.env` file (example):

```dotenv
GEMINI_API_KEY=your_key_here
PEXELS_API_KEY=your_key_here
```

## Install

From the project root (where this repo is checked out):

### 1) Create + activate a virtual environment

**PowerShell (Windows):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2) Install Python packages

```powershell
pip install -U pip
pip install edge-tts moviepy pypdf pillow google-genai
```

Optional (only if using PDF page backgrounds):

```powershell
pip install pymupdf
```

## Run

The script is invoked from the project root. Example:

```powershell
python video_audio/video_presentation.py "Chapter 13-14.pdf" --output out.mp4
```

### Common modes

**A) Elegant title-only + big images (infographic layout)**

```powershell
python video_audio/video_presentation.py "Chapter 13-14.pdf" \
  --output chapter_titleonly.mp4 \
  --visual infographic --collage \
  --image-provider gemini --gemini-style hybrid --images-per-slide 4 \
  --target-minutes 8 --narration-mode scripted
```

**B) Image-only full-bleed (title is generated inside the image)**

```powershell
python video_audio/video_presentation.py "Chapter 13-14.pdf" \
  --output chapter_fullbleed.mp4 \
  --visual image-only \
  --image-provider gemini --gemini-style hybrid --gemini-text-mode title \
  --target-minutes 8 --narration-mode scripted
```

**C) Stock photos via Pexels**

```powershell
python video_audio/video_presentation.py "Chapter 13-14.pdf" \
  --output chapter_pexels.mp4 \
  --visual pillow \
  --use-images --image-provider pexels \
  --target-minutes 8 --narration-mode scripted
```

### Useful flags

- `--assets-dir <dir>`: persist generated audio/images/slides for reuse
- `--tts-concurrency 6`: faster TTS (may be less stable if too high)
- `--encode-preset ultrafast|veryfast|fast` and `--crf 18-28`: encoding speed/quality tradeoff
- `--fetch-images-only`: generate images then exit (no audio/video)

## Troubleshooting

- **ffmpeg not found**: install ffmpeg and ensure it’s on PATH.
- **Gemini key not found**: set `GEMINI_API_KEY` in `.env` or environment.
- **Long/slow narration**: use `--narration-mode scripted` and set `--target-minutes`.

## Security

Do not commit your `.env` file. Keep API keys private and rotate them if exposed.
