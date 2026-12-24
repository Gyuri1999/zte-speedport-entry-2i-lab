# Build environment for NetBSD on the Speedport Entry 2i; see README.md.
FROM debian:12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      build-essential git ca-certificates python3 zlib1g-dev \
 && rm -rf /var/lib/apt/lists/*

ENV WORK=/work
CMD ["sh", "/repo/build/build-all.sh"]
