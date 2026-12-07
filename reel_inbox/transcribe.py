"""Speech to text with whisper.cpp (Vulkan build, runs on the GPU)."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

WHISPER_BIN = "whisper-cli"


@dataclass
class Transcript:
    language: str
    text: str
    srt: str


def has_audio(video: Path) -> bool:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
         "stream=index", "-of", "csv=p=0", str(video)],
        capture_output=True, text=True).stdout
    return bool(out.strip())


def transcribe(video: Path, model: Path, language: str = "auto") -> Transcript | None:
    """Transcribe a video's audio track; None if it has no audio or no speech."""
    if not has_audio(video):
        return None
    wav = video.with_suffix(".16k.wav")
    out = video.with_suffix(".whisper")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vn",
                    "-ac", "1", "-ar", "16000", str(wav)], check=True)
    try:
        p = subprocess.run(
            [WHISPER_BIN, "-m", str(model), "-f", str(wav), "-l", language,
             "-otxt", "-osrt", "-of", str(out)],
            capture_output=True, text=True, timeout=1800)
        if p.returncode != 0:
            raise RuntimeError(f"whisper-cli failed: {(p.stderr or p.stdout)[-800:]}")
        m = re.search(r"auto-detected language: (\w+)", p.stderr or "")
        lang = m.group(1) if m else language
        text = Path(f"{out}.txt").read_text().strip()
        srt = Path(f"{out}.srt").read_text().strip()
    finally:
        wav.unlink(missing_ok=True)
    # Whisper marks music/silence like "[Music]" or "(applause)"; treat as no speech.
    if not re.sub(r"\[[^\]]*\]|\([^)]*\)|♪", "", text).strip():
        return None
    return Transcript(language=lang, text=text, srt=srt)
