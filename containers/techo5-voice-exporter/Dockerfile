# syntax=docker/dockerfile:1.29
# techo5-voice-exporter — Home Assistant side Prometheus metrics for the
# household voice assistants (TECHO5 Echo Shows + Dot). Stdlib only, no pip.
# Reads HA REST + websocket with a dedicated token; never contacts the devices.
#
# Build:
#   docker buildx build -t ghcr.io/nachtschatt3n/techo5-voice-exporter:dev \
#     -f containers/techo5-voice-exporter/Dockerfile .

ARG PYTHON_VERSION=3.12

FROM python:${PYTHON_VERSION}-slim-bookworm

RUN apt-get update && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 exporter \
    && useradd --uid 1000 --gid 1000 --shell /usr/sbin/nologin --no-create-home exporter

COPY --chown=1000:1000 containers/techo5-voice-exporter/app /app

LABEL org.opencontainers.image.source="https://github.com/nachtschatt3n/cberg-home-nextgen" \
      org.opencontainers.image.description="HA-side metrics for the TECHO5 voice assistants"

USER 1000:1000
EXPOSE 9104
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python", "/app/exporter.py"]
