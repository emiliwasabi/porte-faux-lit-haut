#!/usr/bin/env python3
"""
Local CMS for the portfolio.

Start it from the site folder:
    python3 cms/server.py

Then open http://localhost:8765/admin (it opens by itself).
Everything stays on this computer: it edits data/projects.json and the
files in assets/projects/. "Publish" commits and pushes with your own git.
Stop it with Ctrl+C.
"""

import json
import os
import re
import shutil
import subprocess
import time
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import optimize  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "projects.json")
MEDIA_ROOT = os.path.join(ROOT, "assets", "projects")
CMS_DIR = os.path.join(ROOT, "cms")
ORIGINALS = os.path.join(ROOT, "originals")
BACKUPS = os.path.join(CMS_DIR, "backups")
TRASH = os.path.join(CMS_DIR, "trash")
PORT = int(os.environ.get("PORT", "8765"))
MEDIA_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".heic", ".tif", ".tiff",
             ".mp4", ".webm", ".mov", ".m4v"}
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
KEEP_BACKUPS = 30


def inside(path, root):
    real, base = os.path.realpath(path), os.path.realpath(root)
    return real == base or real.startswith(base + os.sep)


def safe_filename(name):
    base, ext = os.path.splitext(os.path.basename(name))
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", base).strip("-.") or "file"
    return base + ext.lower()


def media_refs(data):
    """Every published file a project uses: main files plus their small/poster versions."""
    refs = set()
    for p in data.get("projects", []):
        meta = p.get("media", {}) or {}
        for img in p.get("images", []):
            refs.add(img)
            for key in ("small", "poster"):
                if meta.get(img, {}).get(key):
                    refs.add(meta[img][key])
    return refs


def unique_stem(target_dir, stem):
    """A name not used yet by any file in the folder (any extension or variant)."""
    taken = {os.path.splitext(f)[0].split("@")[0].replace(".poster", "") for f in os.listdir(target_dir)}
    candidate, n = stem, 2
    while candidate in taken:
        candidate = f"{stem}-{n}"
        n += 1
    return candidate


def keep_original(src_bytes_or_path, folder_rel, filename):
    """Store the untouched original in originals/ (never published)."""
    dest_dir = os.path.join(ORIGINALS, folder_rel)
    os.makedirs(dest_dir, exist_ok=True)
    base, ext = os.path.splitext(filename)
    dest, n = os.path.join(dest_dir, filename), 2
    while os.path.exists(dest):
        dest = os.path.join(dest_dir, f"{base}-{n}{ext}")
        n += 1
    if isinstance(src_bytes_or_path, bytes):
        with open(dest, "wb") as f:
            f.write(src_bytes_or_path)
    else:
        shutil.move(src_bytes_or_path, dest)
    return dest


def validate(data):
    if not isinstance(data, dict) or not isinstance(data.get("projects"), list):
        raise ValueError("The file must contain a list of projects.")
    seen = set()
    for p in data["projects"]:
        title = p.get("title", "")
        if not isinstance(title, str) or not title.strip():
            raise ValueError("Every project needs a title.")
        slug = p.get("slug", "")
        if not SLUG_RE.match(slug or ""):
            raise ValueError(f"“{title}”: the web address may only use lowercase letters, digits and dashes.")
        if slug in seen:
            raise ValueError(f"Two projects use the web address “{slug}”.")
        seen.add(slug)
        for img in p.get("images", []):
            if not isinstance(img, str) or not img.startswith("/assets/projects/"):
                raise ValueError(f"“{title}”: unexpected media path {img!r}.")


def backup():
    os.makedirs(BACKUPS, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(DATA, os.path.join(BACKUPS, f"projects-{stamp}.json"))
    old = sorted(f for f in os.listdir(BACKUPS) if f.endswith(".json"))
    for f in old[:-KEEP_BACKUPS]:
        os.remove(os.path.join(BACKUPS, f))


def write_json(data):
    tmp = DATA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, DATA)


def move_to_trash(public_path):
    """Files no project uses any more go to cms/trash (never deleted)."""
    src = os.path.join(ROOT, public_path.lstrip("/"))
    if not inside(src, MEDIA_ROOT) or not os.path.isfile(src):
        return
    dest_dir = os.path.join(TRASH, time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(dest_dir, exist_ok=True)
    shutil.move(src, os.path.join(dest_dir, os.path.basename(src)))


def git(*args, timeout=60):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    def send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        return self.rfile.read(int(self.headers.get("Content-Length", "0") or 0))

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/admin", "/admin/"):
            self.path = "/cms/admin.html"
        elif path == "/api/projects":
            with open(DATA, encoding="utf-8") as f:
                return self.send_json(json.load(f))
        elif path == "/api/sizes":
            with open(DATA, encoding="utf-8") as f:
                refs = media_refs(json.load(f))
            sizes = {}
            for ref in refs:
                fp = os.path.join(ROOT, ref.lstrip("/"))
                if inside(fp, MEDIA_ROOT) and os.path.isfile(fp):
                    sizes[ref] = os.path.getsize(fp)
            return self.send_json(sizes)
        elif path == "/api/changes":
            code, out = git("status", "--porcelain", "--", "data", "assets")
            return self.send_json({"changes": out.splitlines() if code == 0 else []})
        elif self.headers.get("Range"):
            return self.send_range()
        return super().do_GET()

    def send_range(self):
        """Partial content (HTTP 206): browsers need it to play and seek videos."""
        fs_path = self.translate_path(self.path)
        if not os.path.isfile(fs_path):
            return super().do_GET()
        size = os.path.getsize(fs_path)
        m = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range", "").strip())
        if not m or (not m.group(1) and not m.group(2)):
            return super().do_GET()
        if m.group(1):
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else size - 1
        else:  # suffix range: last N bytes
            start = max(0, size - int(m.group(2)))
            end = size - 1
        end = min(end, size - 1)
        if start > end or start >= size:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return
        length = end - start + 1
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(fs_path))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(length))
        self.end_headers()
        with open(fs_path, "rb") as f:
            f.seek(start)
            remaining = length
            while remaining > 0:
                chunk = f.read(min(1 << 16, remaining))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    break
                remaining -= len(chunk)

    def do_POST(self):
        url = urlparse(self.path)
        try:
            if url.path == "/api/projects":
                return self.save_projects()
            if url.path == "/api/upload":
                return self.upload(parse_qs(url.query).get("folder", [""])[0])
            if url.path == "/api/publish":
                return self.publish()
            if url.path == "/api/optimize-all":
                return self.optimize_all()
        except ValueError as e:
            return self.send_json({"error": str(e)}, 400)
        except Exception as e:  # keep the server alive, show the reason
            return self.send_json({"error": f"{type(e).__name__}: {e}"}, 500)
        self.send_json({"error": "Unknown request."}, 404)

    def save_projects(self):
        data = json.loads(self.body().decode("utf-8"))
        validate(data)
        with open(DATA, encoding="utf-8") as f:
            before = json.load(f)
        backup()
        write_json(data)
        for unused in media_refs(before) - media_refs(data):
            move_to_trash(unused)
        self.send_json({"ok": True})

    def upload(self, folder):
        folder = folder.strip("/")
        target_dir = os.path.join(ROOT, folder)
        if not folder or not inside(target_dir, MEDIA_ROOT) or os.path.realpath(target_dir) == os.path.realpath(MEDIA_ROOT):
            raise ValueError("Uploads go into a project folder inside assets/projects.")
        name = safe_filename(unquote(self.headers.get("X-Filename", "")))
        base, ext = os.path.splitext(name)
        if ext not in MEDIA_EXT:
            raise ValueError(f"{name}: only images and videos ({', '.join(sorted(MEDIA_EXT))}).")
        os.makedirs(target_dir, exist_ok=True)
        folder_rel = os.path.relpath(target_dir, MEDIA_ROOT)
        original = keep_original(self.body(), folder_rel, name)
        stem = unique_stem(target_dir, base)
        path, meta = optimize.process(original, target_dir, stem, ROOT)
        self.send_json({"path": path, "meta": meta})

    def optimize_all(self):
        """Optimise every file that has no web versions yet. Originals go to originals/."""
        with open(DATA, encoding="utf-8") as f:
            data = json.load(f)
        done, skipped, errors = 0, 0, []
        for p in data.get("projects", []):
            media = p.setdefault("media", {})
            new_images = []
            for path in p.get("images", []):
                fp = os.path.join(ROOT, path.lstrip("/"))
                if path in media or not inside(fp, MEDIA_ROOT) or not os.path.isfile(fp):
                    new_images.append(path)
                    skipped += 1
                    continue
                target_dir = os.path.dirname(fp)
                stem = os.path.splitext(os.path.basename(fp))[0]
                original = None
                try:
                    original = keep_original(fp, os.path.relpath(target_dir, MEDIA_ROOT), os.path.basename(fp))
                    new_path, meta = optimize.process(original, target_dir, stem, ROOT)
                except Exception as e:  # put the file back and keep going with the others
                    if original and os.path.exists(original) and not os.path.exists(fp):
                        shutil.copy2(original, fp)
                    errors.append(f"{path}: {e}")
                    new_images.append(path)
                    continue
                media[new_path] = meta
                if new_path != path and p.get("focus", {}).get(path):
                    p["focus"][new_path] = p["focus"].pop(path)
                new_images.append(new_path)
                done += 1
            p["images"] = new_images
            if not media:
                p.pop("media", None)
        backup()
        write_json(data)
        self.send_json({"ok": not errors, "done": done, "skipped": skipped, "errors": errors})

    def publish(self):
        message = (json.loads(self.body().decode("utf-8") or "{}").get("message") or "").strip()
        message = message or "Update projects"
        log = []
        code, out = git("add", "-A", "--", "data", "assets")
        log.append(out)
        code, out = git("commit", "-m", message)
        log.append(out)
        if code != 0 and "nothing to commit" in out:
            return self.send_json({"ok": True, "log": "Nothing new to publish."})
        if code != 0:
            return self.send_json({"ok": False, "log": "\n".join(filter(None, log))})
        code, out = git("push", timeout=180)
        log.append(out)
        return self.send_json({"ok": code == 0, "pushed": code == 0, "log": "\n".join(filter(None, log))})


def main():
    url = f"http://localhost:{PORT}/admin"
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"\n  Portfolio CMS running: {url}")
    print(f"  Site preview:          http://localhost:{PORT}/")
    print("  Stop with Ctrl+C\n")
    try:
        webbrowser.open(url)
    except Exception:
        pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Stopped.")


if __name__ == "__main__":
    main()
