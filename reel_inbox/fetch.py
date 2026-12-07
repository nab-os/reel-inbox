"""Download a shared post into a scratch directory.

Instagram goes through gallery-dl (posts, reels and multi-page posts, with the
account's cookies); anything else through yt-dlp (TikTok, YouTube Shorts, ...).
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

import requests

URL_RE = re.compile(r"https?://[^\s<>\"']+")
MEDIA_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif",
             ".mp4", ".mov", ".webm", ".mkv", ".m4v"}
VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
GDL_AUTH_FAILED = 16  # gallery-dl exit status bit


class FetchError(Exception):
    pass


class AuthError(FetchError):
    """The site rejected our login; retrying won't help until cookies are refreshed."""


@dataclass
class Post:
    id: str
    date: str                  # YYYY-MM-DD
    author: str
    caption: str
    tags: list[str]
    url: str
    site: str
    files: list[Path] = field(default_factory=list)   # in page order
    multi: bool = False                                # several pages
    location: str = ""
    title: str = ""                                    # video title, if the site has one

    @property
    def stem(self) -> str:
        return f"{self.date}_{self.id}"


def extract_url(text: str) -> str | None:
    """First http(s) link in shared text (apps often add a sentence around it)."""
    m = URL_RE.search(text or "")
    return m.group(0).rstrip(".,;)") if m else None


def canonical(url: str) -> str:
    """Drop tracking parameters (igsh=, utm_..., si=), so re-shares match."""
    parts = urllib.parse.urlsplit(url)
    host = parts.netloc.lower()
    if host.endswith("instagram.com"):
        path = re.sub(r"^/(reels?|tv)/", "/p/", parts.path)  # same post, several URL forms
        return urllib.parse.urlunsplit(("https", "www.instagram.com", path.rstrip("/") + "/", "", ""))
    if "youtube.com" in host or "youtu.be" in host:
        keep = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query) if k in ("v", "list")]
        return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path,
                                        urllib.parse.urlencode(keep), ""))
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def normalize(url: str) -> str:
    """canonical(), plus resolving Instagram's /share/ redirect links."""
    parts = urllib.parse.urlsplit(url)
    if parts.netloc.lower().endswith("instagram.com") and parts.path.startswith("/share/"):
        r = requests.get(url, allow_redirects=True, timeout=20,
                         headers={"User-Agent": "Mozilla/5.0"})
        url = r.url
    return canonical(url)


def _run(cmd: list[str], timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _tail(p: subprocess.CompletedProcess) -> str:
    return (p.stderr or p.stdout or "").strip()[-800:]


def _media(work: Path) -> list[Path]:
    return sorted(f for f in work.rglob("*")
                  if f.is_file() and f.suffix.lower() in MEDIA_EXT
                  and ".meta" not in f.parts)


# --- Instagram ---------------------------------------------------------------

def gallery_dl_config(work: Path, cookies: Path) -> dict:
    multi = "'sidecar_media_id' in locals()"   # only multi-page posts have it
    return {"extractor": {
        "base-directory": str(work),
        "cookies": str(cookies),
        "directory": {multi: ["{post_date:%Y-%m-%d}_{post_shortcode}"], "": []},
        "filename": {multi: "{num:>02}.{extension}",
                     "": "{post_date:%Y-%m-%d}_{post_shortcode}.{extension}"},
        "postprocessors": [{
            "name": "metadata", "event": "post",
            "base-directory": str(work), "directory": ".meta",
            "filename": "post.json",
        }],
    }}


def fetch_instagram(url: str, work: Path, cookies: Path) -> Post:
    if not cookies.exists():
        raise AuthError(f"no Instagram cookies at {cookies} (see README: export them)")
    conf = work / ".gallery-dl.json"
    conf.write_text(json.dumps(gallery_dl_config(work, cookies)))
    p = _run([sys.executable, "-m", "gallery_dl", "--config", str(conf), url])
    if p.returncode & GDL_AUTH_FAILED:
        raise AuthError("Instagram rejected the cookies: " + _tail(p))
    meta = work / ".meta" / "post.json"
    if p.returncode or not meta.exists():
        raise FetchError(f"gallery-dl exited with {p.returncode}: {_tail(p)}")
    m = json.loads(meta.read_text())
    files = _media(work)
    if not files:
        raise FetchError("gallery-dl downloaded no media")
    return Post(
        id=m.get("post_shortcode") or m.get("shortcode") or "post",
        date=str(m.get("post_date") or m.get("date") or "")[:10] or "undated",
        author=m.get("username") or "",
        caption=m.get("description") or "",
        tags=[t.lstrip("#") for t in m.get("tags") or []],
        url=m.get("post_url") or url,
        site="instagram",
        files=files,
        multi="sidecar_media_id" in m,
        location=m.get("location_name") or "",
    )


# --- everything else ---------------------------------------------------------

def fetch_ytdlp(url: str, work: Path) -> Post:
    p = _run([sys.executable, "-m", "yt_dlp", "--no-playlist", "--no-progress",
              # MP4/H.264 plays everywhere (phones, Nextcloud's viewer)
              "-S", "vcodec:h264,res:1080,acodec:m4a", "--merge-output-format", "mp4",
              "--write-info-json", "-o", str(work / "%(id)s.%(ext)s"), url])
    infos = list(work.glob("*.info.json"))
    if p.returncode or not infos:
        raise FetchError(f"yt-dlp exited with {p.returncode}: {_tail(p)}")
    info = json.loads(infos[0].read_text())
    d = info.get("upload_date") or ""
    files = _media(work)
    if not files:
        raise FetchError("yt-dlp downloaded no media")
    caption = info.get("description") or info.get("title") or ""
    return Post(
        id=str(info.get("id") or "video"),
        date=f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) == 8 else "undated",
        author=info.get("uploader_id") or info.get("uploader") or info.get("channel") or "",
        caption=caption,
        tags=list(info.get("tags") or []) + re.findall(r"#(\w+)", caption),
        url=info.get("webpage_url") or url,
        site=(info.get("extractor_key") or "web").lower(),
        files=files,
        title=info.get("title") or "",
    )


def fetch(url: str, work: Path, cookies: Path) -> Post:
    work.mkdir(parents=True, exist_ok=True)
    if "instagram.com" in urllib.parse.urlsplit(url).netloc:
        post = fetch_instagram(url, work, cookies)
    else:
        post = fetch_ytdlp(url, work)
    post.id = re.sub(r"[^\w.-]", "_", post.id)
    post.author = post.author.lstrip("@")
    seen, tags = set(), []
    for t in post.tags:  # dedupe hashtags, keep order
        k = t.strip().lstrip("#").lower()
        if k and k not in seen:
            seen.add(k)
            tags.append(k)
    post.tags = tags
    return post
