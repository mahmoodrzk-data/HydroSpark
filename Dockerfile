# HydroSight Reflex web app: production image (used by Render's free tier).
# Build the frontend once at image build time, then serve frontend + backend
# from a single small Uvicorn process (~90 MB RAM) on $PORT.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    REFLEX_TELEMETRY_ENABLED=false \
    REFLEX_USE_NPM=true

# Reflex needs Node.js (>= 22.22) and npm to build the web frontend.
COPY --from=node:24-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:24-slim /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && node --version

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Compile the app and build the static frontend into .web/build/client.
RUN reflex export --frontend-only --no-zip --env prod

# Serve the prebuilt frontend from the backend on one port. Skipping the runtime
# build keeps memory well under the 512 MB free-tier limit.
ENV __REFLEX_MOUNT_FRONTEND_COMPILED_APP=true \
    __REFLEX_SKIP_COMPILE=true \
    REFLEX_ENV_MODE=prod
EXPOSE 10000
CMD ["sh", "-c", "python -m uvicorn --factory reflex.utils.exec:_backend_app --host 0.0.0.0 --port ${PORT:-10000}"]
