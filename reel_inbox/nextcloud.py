"""Minimal Nextcloud WebDAV client: folders, uploads, and system tags."""

from __future__ import annotations

import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

NS = {"d": "DAV:", "oc": "http://owncloud.org/ns"}


class NextcloudError(Exception):
    pass


class Nextcloud:
    def __init__(self, url: str, user: str, password: str, host: str = ""):
        self.dav = f"{url}/remote.php/dav"
        self.user = user
        self.s = requests.Session()
        self.s.auth = (user, password)
        if host:  # reach Nextcloud on the LAN while presenting its public name
            self.s.headers["Host"] = host
        self._tags: dict[str, str] | None = None

    # --- helpers -------------------------------------------------------------

    def _files_url(self, path: str) -> str:
        quoted = "/".join(urllib.parse.quote(p) for p in path.strip("/").split("/") if p)
        return f"{self.dav}/files/{urllib.parse.quote(self.user)}/{quoted}"

    def _req(self, method: str, url: str, ok: tuple[int, ...], **kw) -> requests.Response:
        r = self.s.request(method, url, timeout=kw.pop("timeout", 120), **kw)
        if r.status_code not in ok:
            raise NextcloudError(f"{method} {url} -> {r.status_code}: {r.text[:300]}")
        return r

    # --- files ---------------------------------------------------------------

    def exists(self, path: str) -> bool:
        r = self._req("PROPFIND", self._files_url(path), (207, 404), headers={"Depth": "0"})
        return r.status_code == 207

    def makedirs(self, path: str) -> None:
        cur = ""
        for part in path.strip("/").split("/"):
            cur = f"{cur}/{part}"
            # 201 created, 405 already exists
            self._req("MKCOL", self._files_url(cur), (201, 405))

    def upload(self, local: Path, path: str) -> None:
        with local.open("rb") as fh:
            self._req("PUT", self._files_url(path), (201, 204), data=fh, timeout=600)

    def file_id(self, path: str) -> str:
        body = ('<?xml version="1.0"?><d:propfind xmlns:d="DAV:" '
                'xmlns:oc="http://owncloud.org/ns"><d:prop><oc:fileid/></d:prop></d:propfind>')
        r = self._req("PROPFIND", self._files_url(path), (207,),
                      headers={"Depth": "0", "Content-Type": "application/xml"}, data=body)
        el = ET.fromstring(r.content).find(".//oc:fileid", NS)
        if el is None or not el.text:
            raise NextcloudError(f"no file id for {path}")
        return el.text

    def list_dirs(self, path: str) -> list[str]:
        r = self._req("PROPFIND", self._files_url(path), (207, 404), headers={"Depth": "1"})
        if r.status_code == 404:
            return []
        names = []
        for resp in ET.fromstring(r.content).findall("d:response", NS)[1:]:
            if resp.find(".//d:collection", NS) is not None:
                href = resp.find("d:href", NS).text.rstrip("/")
                names.append(urllib.parse.unquote(href.rsplit("/", 1)[-1]))
        return sorted(names)

    # --- system tags -----------------------------------------------------------

    def _load_tags(self) -> dict[str, str]:
        body = ('<?xml version="1.0"?><d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns">'
                '<d:prop><oc:id/><oc:display-name/></d:prop></d:propfind>')
        r = self._req("PROPFIND", f"{self.dav}/systemtags/", (207,),
                      headers={"Depth": "1", "Content-Type": "application/xml"}, data=body)
        tags = {}
        for resp in ET.fromstring(r.content).findall("d:response", NS):
            tid, name = resp.find(".//oc:id", NS), resp.find(".//oc:display-name", NS)
            if tid is not None and name is not None and tid.text and name.text:
                tags[name.text.lower()] = tid.text
        return tags

    def tag_id(self, name: str) -> str:
        if self._tags is None:
            self._tags = self._load_tags()
        key = name.lower()
        if key not in self._tags:
            r = self._req("POST", f"{self.dav}/systemtags/", (201, 409),
                          json={"name": name, "userVisible": True, "userAssignable": True})
            if r.status_code == 201:
                self._tags[key] = r.headers["Content-Location"].rstrip("/").rsplit("/", 1)[-1]
            else:  # created meanwhile, or differs only in case
                self._tags = self._load_tags()
        return self._tags[key]

    def tag(self, file_id: str, name: str) -> None:
        url = f"{self.dav}/systemtags-relations/files/{file_id}/{self.tag_id(name)}"
        self._req("PUT", url, (201, 409))  # 409: already tagged
