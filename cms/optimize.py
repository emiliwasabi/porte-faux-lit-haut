"""
Web versions of images and videos for the portfolio, keeping quality and sound.

- Images: a large version (max 2800 px, for Retina screens) and a small one
  (max 1400 px). The browser picks the right one. JPEG quality 85, PNG kept as PNG.
- Videos: H.264 at good quality (CRF 21), max 1920 px wide, sound kept (AAC 160k),
  "faststart" so playback begins before the download ends, plus a poster image
  of the first frame shown while the video loads.
- Originals are kept untouched in originals/ (never published).

Tools: macOS `sips` for images (ImageMagick as a fallback), `ffmpeg` for videos.
Without them, files are used as they are.
"""

import json
import os
import shutil
import subprocess

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".tif", ".tiff"}
PASSTHROUGH_EXT = {".gif", ".svg"}
VIDEO_EXT = {".mp4", ".mov", ".webm", ".m4v"}

LARGE = 2800
SMALL = 1400
JPEG_QUALITY = 85
VIDEO_MAX_W = 1920
VIDEO_CRF = "21"
AUDIO_BITRATE = "160k"
# keep an image as it is when it is already web-sized
KEEP_IMAGE_BYTES = 1_500_000
# keep a video as it is when it is already light, H.264 and not too wide
KEEP_VIDEO_MBPS = 5.0


def have(tool):
    return shutil.which(tool) is not None


def run(*cmd, timeout=1800):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


# ---------------------------------------------------------------- images

def image_size(path):
    if have("sips"):
        r = run("sips", "-g", "pixelWidth", "-g", "pixelHeight", path)
        vals = {}
        for line in r.stdout.splitlines():
            line = line.strip()
            if line.startswith("pixelWidth:"):
                vals["w"] = int(line.split(":")[1])
            if line.startswith("pixelHeight:"):
                vals["h"] = int(line.split(":")[1])
        if "w" in vals and "h" in vals:
            return vals["w"], vals["h"]
    tool = "magick" if have("magick") else "identify" if have("identify") else None
    if tool:
        cmd = [tool, "identify"] if tool == "magick" else [tool]
        r = run(*cmd, "-format", "%w %h", path + "[0]")
        try:
            w, h = r.stdout.split()[:2]
            return int(w), int(h)
        except ValueError:
            pass
    return None


def resize_image(src, dest, max_edge, fmt):
    """Write `src` to `dest` fitting in max_edge (never upscaled)."""
    size = image_size(src)
    target = max_edge if size and max(size) > max_edge else None
    if have("sips"):
        cmd = ["sips"]
        if target:
            cmd += ["-Z", str(target)]
        cmd += ["-s", "format", fmt]
        if fmt == "jpeg":
            cmd += ["-s", "formatOptions", str(JPEG_QUALITY)]
        r = run(*cmd, src, "--out", dest)
        if r.returncode == 0 and os.path.exists(dest):
            return True
    if have("magick") or have("convert"):
        tool = ["magick"] if have("magick") else ["convert"]
        cmd = tool + [src + "[0]", "-auto-orient"]
        if target:
            cmd += ["-resize", f"{target}x{target}>"]
        if fmt == "jpeg":
            cmd += ["-quality", str(JPEG_QUALITY)]
        r = run(*cmd, dest)
        if r.returncode == 0 and os.path.exists(dest):
            return True
    return False


def optimize_image(src, out_dir, stem):
    """Returns (main_file, small_file_or_None, (w, h) or None) as absolute paths."""
    ext = os.path.splitext(src)[1].lower()
    fmt = "png" if ext == ".png" else "jpeg"
    out_ext = ".png" if fmt == "png" else ".jpg"
    main = os.path.join(out_dir, stem + out_ext)
    small = os.path.join(out_dir, f"{stem}@{SMALL}{out_ext}")
    size = image_size(src)

    already_web = (
        ext in {".jpg", ".jpeg", ".png"}
        and size is not None
        and max(size) <= LARGE
        and os.path.getsize(src) <= KEEP_IMAGE_BYTES
    )
    if already_web or not resize_image(src, main, LARGE, fmt):
        if os.path.abspath(src) != os.path.abspath(main):
            shutil.copy2(src, main)
    size = image_size(main) or size

    small_file = None
    if size and max(size) > SMALL * 1.15 and resize_image(main, small, SMALL, fmt):
        small_file = small
    return main, small_file, size


# ---------------------------------------------------------------- videos

def probe(path):
    if not have("ffprobe"):
        return None
    r = run("ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path)
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return None


def video_info(path):
    info = probe(path) or {}
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    try:
        duration = float(info.get("format", {}).get("duration") or 0)
    except ValueError:
        duration = 0
    return {
        "w": int(v.get("width") or 0),
        "h": int(v.get("height") or 0),
        "codec": v.get("codec_name"),
        "audio": a is not None,
        "duration": duration,
    }


def optimize_video(src, out_dir, stem):
    """Returns (main_file, poster_or_None, (w, h) or None, has_audio)."""
    main = os.path.join(out_dir, stem + ".mp4")
    poster = os.path.join(out_dir, stem + ".poster.jpg")
    if not have("ffmpeg"):
        # no ffmpeg: use the file as it is
        dest = os.path.join(out_dir, stem + os.path.splitext(src)[1].lower())
        if os.path.abspath(src) != os.path.abspath(dest):
            shutil.copy2(src, dest)
        return dest, None, None, None

    info = video_info(src)
    mbps = (os.path.getsize(src) * 8 / 1e6 / info["duration"]) if info["duration"] else 99
    already_web = (
        src.lower().endswith(".mp4")
        and info["codec"] == "h264"
        and info["w"] <= VIDEO_MAX_W
        and mbps <= KEEP_VIDEO_MBPS
    )
    if already_web:
        if os.path.abspath(src) != os.path.abspath(main):
            shutil.copy2(src, main)
    else:
        tmp = main + ".tmp.mp4"
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error", "-i", src,
            "-map", "0:v:0", "-map", "0:a:0?",
            "-vf", f"scale='min({VIDEO_MAX_W},iw)':-2",
            "-c:v", "libx264", "-preset", "slow", "-crf", VIDEO_CRF,
            "-pix_fmt", "yuv420p", "-profile:v", "high",
            "-c:a", "aac", "-b:a", AUDIO_BITRATE,
            "-movflags", "+faststart",
            tmp,
        ]
        r = run(*cmd)
        if r.returncode != 0 or not os.path.exists(tmp):
            raise RuntimeError(f"ffmpeg could not convert {os.path.basename(src)}: {r.stderr.strip()[-400:]}")
        # an already-compressed web video gains nothing from re-encoding: keep it if lighter
        source_is_web = src.lower().endswith(".mp4") and info["codec"] == "h264"
        if source_is_web and os.path.getsize(tmp) >= os.path.getsize(src):
            os.remove(tmp)
            if os.path.abspath(src) != os.path.abspath(main):
                shutil.copy2(src, main)
        else:
            os.replace(tmp, main)

    run("ffmpeg", "-y", "-loglevel", "error", "-ss", "0", "-i", main,
        "-frames:v", "1", "-vf", "scale='min(1400,iw)':-2", "-q:v", "3", poster)
    out = video_info(main)
    return main, poster if os.path.exists(poster) else None, (out["w"], out["h"]) if out["w"] else None, out["audio"]


# ---------------------------------------------------------------- entry point

def process(src, out_dir, stem, root):
    """Optimise one file into out_dir. Returns public paths and media info."""
    os.makedirs(out_dir, exist_ok=True)
    ext = os.path.splitext(src)[1].lower()
    pub = lambda p: "/" + os.path.relpath(p, root).replace(os.sep, "/") if p else None

    if ext in VIDEO_EXT:
        main, poster, size, audio = optimize_video(src, out_dir, stem)
        meta = {"poster": pub(poster)} if poster else {}
        if audio is not None:
            meta["audio"] = audio
    elif ext in IMAGE_EXT:
        main, small, size = optimize_image(src, out_dir, stem)
        meta = {"small": pub(small)} if small else {}
    else:  # gif, svg: as they are
        main = os.path.join(out_dir, stem + ext)
        if os.path.abspath(src) != os.path.abspath(main):
            shutil.copy2(src, main)
        size, meta = None, {}

    if size:
        meta["w"], meta["h"] = size
    return pub(main), meta
