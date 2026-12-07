#!/bin/sh
set -e
model="${WHISPER_MODEL:-/data/models/ggml-small.bin}"
if [ ! -s "$model" ]; then
    mkdir -p "$(dirname "$model")"
    name=$(basename "$model")
    echo "downloading Whisper model $name"
    curl -fL --retry 3 -o "$model.part" \
        "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/$name"
    mv "$model.part" "$model"
fi
# Instagram/TikTok change often; the downloaders follow quickly. Update on start.
if [ "${AUTO_UPDATE:-1}" = "1" ]; then
    pip install --quiet --no-cache-dir -U gallery-dl yt-dlp || echo "update failed; using installed versions"
fi
exec python3 -m reel_inbox
