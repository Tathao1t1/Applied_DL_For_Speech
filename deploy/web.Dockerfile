# Builds the recorder and serves it from Caddy, which also proxies /api/* to the backend.
# Build context is the repository root: src/data/prompts.ts imports the phase4 prompt registry.

FROM node:22-alpine AS build

WORKDIR /build/Recording_pipeline
COPY Recording_pipeline/package.json Recording_pipeline/package-lock.json ./
RUN npm ci

COPY Recording_pipeline/ ./
COPY phase4/config/prompt_registry.reference.json /build/phase4/config/

ARG VITE_BACKEND_URL
ARG VITE_CONSENT_PUBLIC_KEY
ENV VITE_UPLOAD_MODE=backend \
    VITE_BACKEND_URL=${VITE_BACKEND_URL} \
    VITE_CONSENT_PUBLIC_KEY=${VITE_CONSENT_PUBLIC_KEY}
RUN test -n "$VITE_BACKEND_URL" && test -n "$VITE_CONSENT_PUBLIC_KEY" && npm run build

FROM caddy:2-alpine
COPY --from=build /build/Recording_pipeline/dist /srv
