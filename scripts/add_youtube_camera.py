
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import yt_dlp
from yt_dlp.utils import download_range_func
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))

from findback_common.config import get_settings  # noqa: E402
from findback_common.db import session_scope  # noqa: E402
from findback_common.orm import Camera  # noqa: E402

cfg = get_settings()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # video titles contain emojis


def seconds(t: str) -> int:
    parts = [int(p) for p in t.split(":")]
    total = 0
    for p in parts:
        total = total * 60 + p
    return total


def ffmpeg_dir() -> str:
    """yt-dlp looks for a file called ffmpeg(.exe): give it a copy of the one bundled by imageio-ffmpeg."""
    bundled = Path(imageio_ffmpeg.get_ffmpeg_exe())
    named = bundled.with_name("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
    if not named.exists():
        shutil.copy2(bundled, named)
    os.environ["PATH"] = str(named.parent) + os.pathsep + os.environ.get("PATH", "")  # partial downloads look on PATH
    return str(named.parent)


def download(url: str, dest: Path, start: int, minutes: float) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    opts = {
        "format": "bv*[height<=720][vcodec^=avc1]/bv*[height<=720]/b[height<=720]",
        "outtmpl": str(dest.with_suffix(".%(ext)s")),
        "download_ranges": download_range_func(None, [(start, start + minutes * 60)]),
        "force_keyframes_at_cuts": True,
        "ffmpeg_location": ffmpeg_dir(),
        "js_runtimes": {"node": {}},
        "merge_output_format": "mp4",
        "remux_video": "mp4",
        "overwrites": True,
        "quiet": False,
        "noprogress": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
    print(f"downloaded '{info.get('title')}' -> {dest}")
    to_camera_fps(dest)


def to_camera_fps(path: Path, fps: int = 15) -> None:
    """Re-encode to 15 fps like a real CCTV camera: a 60 fps clip costs the worker 4x more decoding
    for frames it never analyses (it looks at ~5 per second)."""
    tmp = path.with_name(path.stem + ".tmp.mp4")
    subprocess.run([str(Path(ffmpeg_dir()) / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")),
                    "-y", "-loglevel", "error", "-i", str(path), "-an", "-r", str(fps),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-g", str(fps * 2),
                    "-movflags", "+faststart", str(tmp)], check=True)
    tmp.replace(path)
    print(f"re-encoded to {fps} fps -> {path}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("code", help="camera code, e.g. CAM04")
    ap.add_argument("--name")
    ap.add_argument("--address")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--start", default="0:30", help="where the clip starts in the video (m:ss)")
    ap.add_argument("--minutes", type=float, default=3, help="clip length")
    a = ap.parse_args()

    code = a.code.upper()
    rel = f"videos/cameras/{code}.mp4"
    download(a.url, cfg.data_dir / rel, seconds(a.start), a.minutes)

    with session_scope() as s:
        cam = s.scalar(select(Camera).where(Camera.camera_code == code))
        if cam is None:
            cam = Camera(camera_code=code)
            s.add(cam)
        cam.source_url = rel
        cam.active = True
        for field in ("name", "address", "lat", "lon"):
            if getattr(a, field) is not None:
                setattr(cam, field, getattr(a, field))
    print(f"camera {code} -> {rel} (place it on the Map page if you did not give --lat/--lon)")


if __name__ == "__main__":
    main()
