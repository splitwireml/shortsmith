"""Free stand-ins for paid media (V5): coloured clips and pictures, and a tone for speech.

Made with ffmpeg on this laptop: no network, no money. Google's practice path uses them
directly; other providers get them from the dry-run fake (providers/dry_run.py), so this
file imports neither `media` nor `voice`. All three block on ffmpeg: callers run them in
`asyncio.to_thread`.
"""

import tempfile
from pathlib import Path

from app.stitch import run_ffmpeg

_COLOURS = ("0x2a9d8f", "0xe9c46a", "0xf4a261", "0xe76f51", "0x6a8eae", "0xbc6c25")


def clip(prompt: str, seconds: int) -> bytes:
    """A coloured MP4 of `seconds` with a silent sound track, like a real clip's."""
    colour = _COLOURS[hash(prompt) % len(_COLOURS)]
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        run_ffmpeg(
            [
                "-f", "lavfi", "-i", f"color=c={colour}:s=360x640:r=24:d={seconds}",
                "-f", "lavfi", "-i", "anullsrc=cl=stereo:r=48000",
                "-t", str(seconds),
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest", str(path),
            ],
            "Making the practice clip",
        )
        return path.read_bytes()
    finally:
        path.unlink(missing_ok=True)


def image(prompt: str) -> bytes:
    """A coloured vertical PNG."""
    colour = _COLOURS[hash(prompt) % len(_COLOURS)]
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        run_ffmpeg(
            ["-f", "lavfi", "-i", f"color=c={colour}:s=720x1280:d=0.04", "-frames:v", "1", str(path)],
            "Making the practice picture",
        )
        return path.read_bytes()
    finally:
        path.unlink(missing_ok=True)


def tone(seconds: float) -> bytes:
    """A tone of `seconds` as a WAV: a voice sample, or a spoken line."""
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        run_ffmpeg(
            [
                "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
                "-ar", "24000", "-ac", "1", str(path),
            ],
            "Making the practice voice",
        )
        return path.read_bytes()
    finally:
        path.unlink(missing_ok=True)


def spoken_seconds(line: str) -> float:
    """About as long as the line would take to say, so a practice mix is honest."""
    return len(line.split()) / 2.5
