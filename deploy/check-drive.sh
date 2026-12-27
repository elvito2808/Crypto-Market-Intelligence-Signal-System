#!/bin/bash
# Stream from the owner's computer to bash on the paired server.
set -euo pipefail
cd /opt/cmiss
source /etc/cmiss-pilot.env
[[ "$CMISS_DRIVE_FOLDER" =~ ^[A-Za-z0-9_-]{10,128}$ ]]
[[ "$RCLONE_CONFIG" == /var/lib/cmiss/rclone.conf ]]
if systemctl is-active --quiet cmiss-pilot.timer; then
    echo TIMER_ALREADY_ACTIVE
    exit 1
fi
echo TIMER_INACTIVE
runuser -u cmiss -- env HOME=/var/lib/cmiss RCLONE_CONFIG="$RCLONE_CONFIG" \
    python3 -B - "$CMISS_DRIVE_FOLDER" <<'PY'
from datetime import datetime, timezone
import json
import subprocess
import sys
import uuid

identity = uuid.uuid4().hex
name = 'CMISS-service-' + identity[:12] + '.json'
payload = json.dumps(dict(project='CMISS', source='cmiss', test_id=identity,
                          timestamp_utc=datetime.now(timezone.utc).isoformat(),
                          status='SERVICE_DRIVE_CHECK')).encode()
for action in ('rcat', 'cat'):
    result = subprocess.run(['rclone', action, 'cmiss:' + name,
                             '--drive-root-folder-id', sys.argv[1],
                             '--retries', '1', '--low-level-retries', '1'],
                            input=payload if action == 'rcat' else b'',
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
    if result.returncode:
        reason = next((s for s in ('invalid_grant','401','403','429','not found','timeout')
                       if s.encode() in result.stderr.lower()), 'RCLONE_FAILED')
        sys.exit(f'{action} {reason} exit={result.returncode}')
    if action == 'cat' and result.stdout != payload:
        sys.exit('READBACK_MISMATCH')
print('SERVICE_DRIVE_OK', name)
PY
date -u '+UTC %FT%TZ'
