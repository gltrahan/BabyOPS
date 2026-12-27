#!/usr/bin/with-contenv bashio

export BABY_OS_PORT=8099
export BABY_OS_DATA_FILE="/data/baby_os_state.json"
export BABY_OS_OPTIONS_FILE="/data/options.json"
export HA_SUPERVISOR_TOKEN="${SUPERVISOR_TOKEN:-}"
export HA_API_URL="http://supervisor/core/api"

bashio::log.info "Starting Baby OS server on port ${BABY_OS_PORT}..."
exec python3 /app/server.py