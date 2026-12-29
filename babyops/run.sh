#!/usr/bin/with-contenv bashio

export babyops_PORT=8099
export babyops_DATA_FILE="/data/babyops_state.json"
export babyops_LEGACY_DATA_FILE="/data/baby_os_state.json"
export babyops_OPTIONS_FILE="/data/options.json"
export HA_SUPERVISOR_TOKEN="${SUPERVISOR_TOKEN:-}"
export HA_API_URL="http://supervisor/core/api"

bashio::log.info "Starting babyOPS server on port ${babyops_PORT}..."
exec python3 /app/server.py