FROM postgres:17-alpine3.23

ARG PGVECTOR_VERSION=v0.8.0

# Patch all Alpine packages to eliminate OS-level CVEs before adding build tools
RUN apk upgrade --no-cache

# Build pgvector from source
RUN apk add --no-cache \
        build-base \
        git \
        clang \
        llvm-dev \
    && cd /tmp \
    && git clone --branch ${PGVECTOR_VERSION} --depth 1 \
         https://github.com/pgvector/pgvector.git \
    && cd pgvector \
    && make \
    && make install \
    && cd / \
    && rm -rf /tmp/pgvector \
    && apk del --no-cache build-base git clang llvm-dev
