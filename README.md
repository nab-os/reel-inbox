# reel-inbox

Share a reel from your phone; your server downloads it, transcribes it with Whisper,
and files it in Nextcloud where it can be browsed and searched.

```
Android Share ─► Reel Inbox app ─► POST https://reels.glargh.fr/share {link, folder}
                                         │  (queued in SQLite, one job at a time)
                                         ▼
                 gallery-dl (Instagram) / yt-dlp (TikTok, YouTube, …)
                                         ▼
                 whisper.cpp on the GPU (Vulkan) ─► transcript + subtitles
                                         ▼
          Nextcloud (WebDAV): Reels/<folder>/<date>_<id>.mp4 + .md + .srt
                              posts with several pages: Reels/<folder>/<date>_<id>/01.jpg …
                              tags: folder, @author, hashtags
                                         ▼
          Nextcloud Full text search (Elasticsearch) indexes the .md notes
```

The `.md` note holds the title, author, date, source link, hashtags, caption and the
transcript, so Nextcloud search finds a reel by anything said in it. Memories /
Files show the media; tags filter by author or hashtag.

## API

| | |
|---|---|
| `POST /share` | `text` or `url` (any text containing a link) and `folder`; JSON or form. → `202 Queued for <folder>` |
| `GET /folders` | folders under the Reels root |
| `GET /jobs`, `GET /jobs/<id>` | recent jobs and their status/result/error |
| `GET /health` | no auth |

Auth: `Authorization: Bearer <TOKEN>`. Re-sharing a link already saved in that folder
answers `Already saved`; a failed job is retried 3 times (15 min apart), and re-sharing
re-queues it.

## Deploy (glargh)

The image is built by CI and published on Docker Hub (`.github/workflows/docker.yml`), so
the server only needs the compose file and `.env`:

```
mkdir -p /storage/containers/reels && cd /storage/containers/reels
curl -fLO https://raw.githubusercontent.com/nab-os/reel-inbox/main/deploy/compose.yml
curl -fL -o .env https://raw.githubusercontent.com/nab-os/reel-inbox/main/deploy/.env.example
chmod 600 .env                       # fill it in
mkdir -p data elasticsearch          # owned by uid 1000
docker compose up -d
```

Update to the latest release: `docker compose pull && docker compose up -d`.

- **Instagram login:** on a machine where you're logged in to Instagram in Firefox, export
  only Instagram's cookies and copy them over (refresh when Instagram logs you out):
  `gallery-dl --cookies-from-browser firefox/.instagram.com --cookies-export cookies.txt -s https://www.instagram.com/p/<any post>/`
  then `scp cookies.txt glargh:/storage/containers/reels/data/ && chmod 600`.
- **nginx:** `deploy/reels.glargh.fr.conf` into the proxy's conf dir, a certificate for
  `reels.glargh.fr` via the certbot container, reload nginx.
- **Nextcloud full-text search:**
  ```
  occ app:install fulltextsearch fulltextsearch_elasticsearch files_fulltextsearch
  occ fulltextsearch:configure '{"search_platform":"OCA\\FullTextSearch_Elasticsearch\\Platform\\ElasticSearchPlatform"}'
  occ fulltextsearch_elasticsearch:configure '{"elastic_host":"http://elasticsearch:9200","elastic_index":"nextcloud"}'
  occ files_fulltextsearch:configure '{"files_local":"1"}'
  occ fulltextsearch:index          # first full index; afterwards Nextcloud's cron keeps it up to date
  ```
- **Phone:** install the Reel Inbox app with Obtainium, see [android/README.md](android/README.md).

## Notes

- Whisper model: `small` by default (multilingual, ~0.5 GB). `medium` is more accurate on
  French but needs ~1.5 GB of RAM/VRAM.
- gallery-dl and yt-dlp are updated at each container start (`AUTO_UPDATE=1`), since sites break them often.
- Tests: `python3 -m unittest discover -s tests` (needs `requests`).
- Releases: pushing a `vX.Y.Z` tag builds the signed Android APK (GitHub release, for
  Obtainium) and the server image (Docker Hub) in one go.
