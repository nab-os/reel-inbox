"""HTTP API the phone talks to.

POST /share     url (or text containing a link), folder   -> queue it
GET  /folders   folders that already exist under the Reels root
GET  /jobs      recent jobs;  GET /jobs/<id>  one job
GET  /health    liveness (no auth)

Auth: "Authorization: Bearer <TOKEN>" header. Accepts JSON or form bodies.
Responses are short plain text (shown as a toast by HTTP Shortcuts) unless the
client asks for application/json.
"""

from __future__ import annotations

import hmac
import json
import logging
import re
import sys
import urllib.parse
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import config, fetch
from .store import Store
from .worker import Worker

log = logging.getLogger("reel-inbox")
MAX_BODY = 16 * 1024


def clean_folder(name: str, default: str) -> str:
    name = re.sub(r"[/\\\x00-\x1f]", "-", (name or "").strip()).strip(". -")
    return name[:80] or default


class Handler(BaseHTTPRequestHandler):
    cfg: config.Settings
    store: Store
    worker: Worker
    server_version = "reel-inbox"

    def log_message(self, fmt, *args):  # route access logs through logging
        log.info("%s %s", self.address_string(), fmt % args)

    def _send(self, code: int, text: str, data: dict | list | None = None) -> None:
        wants_json = "application/json" in self.headers.get("Accept", "")
        if wants_json or (data is not None and self.command == "GET"):
            body = json.dumps(data if data is not None else {"message": text}).encode()
            ctype = "application/json"
        else:
            body, ctype = (text + "\n").encode(), "text/plain; charset=utf-8"
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        got = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if got and hmac.compare_digest(got.encode(), self.cfg.token.encode()):
            return True
        self._send(401, "unauthorized")
        return False

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("body too large")
        raw = self.rfile.read(n).decode("utf-8", "replace")
        if "json" in self.headers.get("Content-Type", ""):
            return json.loads(raw or "{}")
        return {k: v[0] for k, v in urllib.parse.parse_qs(raw).items()}

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path.rstrip("/")
        if path == "/health":
            return self._send(200, "ok")
        if not self._authorized():
            return
        if path == "/folders":
            names = self.worker.nc.list_dirs(self.cfg.nc_root)
            return self._send(200, "\n".join(names), names)
        if path == "/jobs":
            return self._send(200, "", [asdict(j) for j in self.store.recent()])
        if m := re.fullmatch(r"/jobs/(\d+)", path):
            job = self.store.get(int(m.group(1)))
            return self._send(200, "", asdict(job)) if job else self._send(404, "no such job")
        self._send(404, "not found")

    def do_POST(self):
        if urllib.parse.urlsplit(self.path).path.rstrip("/") != "/share":
            return self._send(404, "not found")
        if not self._authorized():
            return
        try:
            body = self._body()
        except (ValueError, json.JSONDecodeError) as e:
            return self._send(400, f"bad request: {e}")
        url = fetch.extract_url(str(body.get("url") or body.get("text") or ""))
        if not url:
            return self._send(400, "no link found in what was shared")
        url = fetch.canonical(url)
        folder = clean_folder(str(body.get("folder") or ""), self.cfg.default_folder)
        job, created = self.store.add(url, folder)
        if created:
            msg = f"Queued for {folder}"
        elif job.status == "done":
            msg = f"Already saved in {folder}"
        else:
            msg = f"Already {job.status} for {folder}"
        self._send(202 if created else 200, msg, asdict(job))


def main() -> None:
    logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                        format="%(asctime)s %(levelname)s %(message)s")
    cfg = config.load()
    store = Store(cfg.db)
    worker = Worker(cfg, store)
    worker.start()
    Handler.cfg, Handler.store, Handler.worker = cfg, store, worker
    host, port = cfg.listen.rsplit(":", 1)
    log.info("listening on %s", cfg.listen)
    ThreadingHTTPServer((host, int(port)), Handler).serve_forever()


if __name__ == "__main__":
    main()
