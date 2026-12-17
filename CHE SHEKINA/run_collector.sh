#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOCK_FILE="/tmp/dbaops_monitor_collector.lock"
LOG_DIR="${PROJECT_DIR}/logs"
LOG_FILE="${LOG_DIR}/collector.log"

mkdir -p "$LOG_DIR"
cd "$PROJECT_DIR"

exec 9>"$LOCK_FILE"
if ! flock -n 9; then
  echo "$(date -u +"%Y-%m-%dT%H:%M:%SZ") Another collector run is active; exiting." >> "$LOG_FILE"
  exit 0
fi

{
  echo "$(date -u +"%Y-%m-%dT%H:%M:%SZ") Starting collector run..."
  python -m app.collectors
  echo "$(date -u +"%Y-%m-%dT%H:%M:%SZ") Collector run completed."
} >> "$LOG_FILE" 2>&1