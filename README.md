# Image Text Editor

A local, offline multi-tool suite built with Tkinter:

- **Image Text Editor** - detect text in an image, replace it with an edit that matches the original's colours and typography, and export a clean PDF.
- **PDF to Word** - convert text-based PDFs to editable .docx.
- **Text to Voice** - read text aloud with the OS voice and save to WAV.
- **Voice to Text** - transcribe microphone speech with an offline Vosk model.
- **MP4 to MP3** - extract audio from video with ffmpeg.

## Install

    pip install -r requirements.txt

- ffmpeg must be on PATH for MP4 to MP3:
  - Windows: winget install ffmpeg
  - macOS: brew install ffmpeg
  - Linux: sudo apt install ffmpeg
- Voice to Text needs a Vosk model (one-time download, ~50 MB):
  https://alphacephei.com/vosk/models - e.g. vosk-model-small-en-us-0.15.
  Unzip it and point the app at the folder.

## Run

    python image_text_editor.py

## Notes

- Everything runs locally. No accounts, no quotas, no cloud calls.
- The image editor's corrections are composited silently: the original text is
  inpainted out from surrounding paper (no flat background patch), and the
  replacement is drawn in the sampled ink colour with a font fitted to the box.
  Exported PDFs contain no detection boxes or UI chrome.
