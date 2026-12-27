#!/bin/bash
set -euo pipefail
cd /opt/cmiss
case "${1:-}" in
    stop) systemctl disable --now cmiss-pilot.timer
          systemctl stop cmiss-pilot.service
          exit ;;
    start|flush|check) ;;
    *) echo 'check | start | stop | flush'; exit 2 ;;
esac
set -a
source /etc/cmiss-pilot.env
set +a
export HOME=/var/lib/cmiss CMISS_DATA_DIR=/var/lib/cmiss/data
owner() {
    runuser -u cmiss -- env HOME="$HOME" CMISS_DATA_DIR="$CMISS_DATA_DIR" \
      CMISS_DRIVE_FOLDER="$CMISS_DRIVE_FOLDER" CMISS_REVISION="$CMISS_REVISION" \
      RCLONE_CONFIG="$RCLONE_CONFIG" "$@"
}
case "$1" in
    check) owner python3 -B -m tools.api_keys
           owner python3 -B local.py ;;
    start) if [[ ! -e "$CMISS_DATA_DIR/pilot/window.json" ]]; then
               owner python3 -B -m tools.vps arm
           fi
           systemctl enable --now cmiss-pilot.timer
           systemctl list-timers cmiss-pilot.timer ;;
    flush) owner python3 -B -m tools.vps flush ;;
esac
