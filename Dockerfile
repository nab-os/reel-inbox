# --- whisper.cpp with the Vulkan backend (AMD/Intel GPUs through Mesa) ---------
FROM debian:trixie-slim AS whisper
ARG WHISPER_VERSION=v1.9.6
RUN apt-get update && apt-get install -y --no-install-recommends \
        git ca-certificates cmake build-essential libvulkan-dev glslc spirv-headers \
    && rm -rf /var/lib/apt/lists/*
RUN git clone --depth 1 --branch ${WHISPER_VERSION} https://github.com/ggml-org/whisper.cpp /src
WORKDIR /src
RUN cmake -B build -DCMAKE_BUILD_TYPE=Release -DGGML_VULKAN=ON -DGGML_NATIVE=OFF \
        -DBUILD_SHARED_LIBS=OFF -DWHISPER_BUILD_TESTS=OFF \
    && cmake --build build -j"$(nproc)" --target whisper-cli

# --- runtime -------------------------------------------------------------------
FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 python3-venv ca-certificates curl ffmpeg libvulkan1 mesa-vulkan-drivers libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=whisper /src/build/bin/whisper-cli /usr/local/bin/whisper-cli
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir gallery-dl yt-dlp requests
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 DATA_DIR=/data
COPY reel_inbox /app/reel_inbox
COPY deploy/entrypoint.sh /entrypoint.sh
WORKDIR /app
# Same uid as the host user owning the data directory; GPU access comes from
# the render group added in compose (group_add).
RUN useradd -u 1000 -m app && mkdir -p /data && chown app /data /opt/venv -R
USER app
EXPOSE 8095
ENTRYPOINT ["/entrypoint.sh"]
