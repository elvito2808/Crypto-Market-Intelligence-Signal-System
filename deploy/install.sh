#!/bin/bash
# Run as root inside a fresh /opt/cmiss export. Never start the live timer here.
set -euo pipefail
cd /opt/cmiss
[[ $EUID == 0 && $1 =~ ^[0-9a-f]{40}$ && $2 =~ ^[a-zA-Z0-9_-]{10,128}$ ]]
command -v rclone >/dev/null
test -r /root/.config/rclone/rclone.conf
test ! -e /etc/cmiss-pilot.env
test ! -e /etc/systemd/system/cmiss-pilot.timer
test ! -e /etc/systemd/system/cmiss-pilot.service
test -r tests/test_vps.py
python3 -B -m tools.api_keys
python3 -B -m unittest discover -s tests -p test_vps.py
systemd-analyze verify deploy/cmiss-pilot.service deploy/cmiss-pilot.timer
if id cmiss >/dev/null 2>&1; then
    test "$(getent passwd cmiss | cut -d: -f6,7)" = /var/lib/cmiss:/usr/sbin/nologin
else
    useradd --system --user-group --home-dir /var/lib/cmiss --shell /usr/sbin/nologin cmiss
fi
install -d -o cmiss -g cmiss -m 700 /var/lib/cmiss /var/lib/cmiss/data
export HOME=/var/lib/cmiss CMISS_DATA_DIR=/var/lib/cmiss/data
runuser -u cmiss -- env HOME="$HOME" CMISS_DATA_DIR="$CMISS_DATA_DIR" python3 -B local.py
# Copy only the Google Drive remote. Preserve refreshed tokens on subsequent runs.
python3 -B - <<'PY'
import configparser, os, pwd
from pathlib import Path
src = configparser.RawConfigParser()
src.read('/root/.config/rclone/rclone.conf')
if src.get('cmiss','type') != 'drive' or not src.get('cmiss','token'):
    raise SystemExit('MISSING_DRIVE')
user = pwd.getpwnam('cmiss')
dest = Path('/var/lib/cmiss/rclone.conf')
if not dest.exists():
    out = configparser.RawConfigParser()
    out['cmiss'] = dict(src['cmiss'])
    os.umask(0o077)
    with dest.open('x') as f:
        out.write(f)
        os.fchown(f.fileno(), user.pw_uid, user.pw_gid)
PY
install -m 644 deploy/cmiss-pilot.{service,timer} /etc/systemd/system/
printf 'CMISS_REVISION=%s\nCMISS_DRIVE_FOLDER=%s\nRCLONE_CONFIG=/var/lib/cmiss/rclone.conf\n' "$1" "$2" > /etc/cmiss-pilot.env
systemctl daemon-reload
echo 'OFFLINE INSTALL OK - TIMER NOT STARTED'
