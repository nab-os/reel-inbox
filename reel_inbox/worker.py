"""Process queued shares one at a time: download, transcribe, upload, tag."""

from __future__ import annotations

import logging
import shutil
import threading
from pathlib import Path

import requests

from . import fetch, transcribe
from .config import Settings
from .nextcloud import Nextcloud
from .store import Store

log = logging.getLogger("reel-inbox")


def note(post: fetch.Post, folder: str,
         transcripts: list[tuple[int, transcribe.Transcript]]) -> str:
    """Markdown written next to the media: what full-text search indexes."""
    title = post.title or next((l.strip() for l in post.caption.splitlines() if l.strip()), post.id)
    lines = [f"# {title[:120]}", ""]
    meta = [("Author", f"@{post.author}" if post.author else ""), ("Posted", post.date),
            ("Source", post.url), ("Folder", folder), ("Location", post.location),
            ("Hashtags", " ".join(f"#{t}" for t in post.tags))]
    lines += [f"- **{k}:** {v}" for k, v in meta if v]
    lines += ["", "## Caption", "", post.caption.strip() or "_(no caption)_"]
    for page, t in transcripts:
        head = "## Transcript" + (f" (page {page})" if post.multi else "")
        lines += ["", f"{head} [{t.language}]", "", t.text]
    if not transcripts and any(f.suffix.lower() in fetch.VIDEO_EXT for f in post.files):
        lines += ["", "## Transcript", "", "_(no speech)_"]
    return "\n".join(lines) + "\n"


def tags_for(post: fetch.Post, folder: str, limit: int) -> list[str]:
    tags = [folder]
    if post.author:
        tags.append(f"@{post.author}")
    tags += post.tags
    return [t[:64] for t in tags[:limit]]


class Worker(threading.Thread):
    def __init__(self, cfg: Settings, store: Store):
        super().__init__(daemon=True, name="worker")
        self.cfg, self.store = cfg, store
        self.nc = Nextcloud(cfg.nc_url, cfg.nc_user, cfg.nc_password, cfg.nc_host)

    def run(self) -> None:
        while True:
            job = self.store.claim()
            if job is None:
                self.store.wake.wait(timeout=60)
                self.store.wake.clear()
                continue
            log.info("job %s: %s -> %s", job.id, job.url, job.folder)
            try:
                path = self.process(job.id, job.url, job.folder)
            except fetch.AuthError as e:
                log.error("job %s: %s", job.id, e)
                self.store.fail(job.id, str(e), retry=False)
                self.notify(f"Login needed: {e}", job.url, failed=True)
            except Exception as e:  # noqa: BLE001 - any failure is recorded on the job
                log.exception("job %s failed", job.id)
                if not self.store.fail(job.id, f"{type(e).__name__}: {e}"):
                    self.notify(f"Failed: {e}", job.url, failed=True)
            else:
                log.info("job %s: done -> %s", job.id, path)
                self.store.finish(job.id, path)
                self.notify(f"Saved to {path}", job.url)
            finally:
                shutil.rmtree(self.cfg.work / str(job.id), ignore_errors=True)

    def process(self, job_id: int, url: str, folder: str) -> str:
        cfg = self.cfg
        work = cfg.work / str(job_id)
        shutil.rmtree(work, ignore_errors=True)
        post = fetch.fetch(fetch.normalize(url), work, cfg.cookies)

        base = f"{cfg.nc_root}/{folder}"
        if post.multi:
            target_dir = f"{base}/{post.stem}"
            remote = [f"{target_dir}/{i:02}{f.suffix.lower()}" for i, f in enumerate(post.files, 1)]
        else:
            target_dir = base
            remote = [f"{base}/{post.stem}{post.files[0].suffix.lower()}"]
            post.files = post.files[:1]
        note_path = f"{target_dir}/{post.stem}.md"

        transcripts = []
        for page, f in enumerate(post.files, 1):
            if f.suffix.lower() in fetch.VIDEO_EXT:
                t = transcribe.transcribe(f, cfg.whisper_model, cfg.whisper_language)
                if t:
                    transcripts.append((page, t))
        note_file = work / "note.md"
        note_file.write_text(note(post, folder, transcripts))

        self.nc.makedirs(target_dir)
        uploads = list(zip(post.files, remote)) + [(note_file, note_path)]
        for page, t in transcripts:  # subtitles beside each video
            srt = work / f"{page}.srt"
            srt.write_text(t.srt + "\n")
            uploads.append((srt, remote[page - 1].rsplit(".", 1)[0] + ".srt"))
        for local, dest in uploads:
            if not self.nc.exists(dest):   # a retry resumes where it stopped
                self.nc.upload(local, dest)

        tags = tags_for(post, folder, cfg.max_tags)
        for dest in remote + [note_path]:
            fid = self.nc.file_id(dest)
            for tag in tags:
                self.nc.tag(fid, tag)
        return remote[0] if not post.multi else target_dir

    def notify(self, message: str, url: str, failed: bool = False) -> None:
        if not self.cfg.ntfy_url:
            return
        try:
            requests.post(self.cfg.ntfy_url, data=message.encode(), timeout=10, headers={
                "Title": "Reel failed" if failed else "Reel saved",
                "Tags": "warning" if failed else "white_check_mark",
                "Click": url,
            })
        except requests.RequestException:
            log.warning("ntfy notification failed", exc_info=True)
