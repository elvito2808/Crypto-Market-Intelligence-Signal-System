# From a clean local clone. Sends only tracked files at the checked revision.
param([Parameter(Mandatory=$true)][string]$Server,
      [Parameter(Mandatory=$true)][string]$Folder)
$ErrorActionPreference = 'Stop'
if ($Server -notmatch '^[a-zA-Z0-9.-]+$' -or $Folder -cnotmatch '^[a-zA-Z0-9_-]{10,128}$') { throw 'Invalid target' }
$revision = git rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $revision -notmatch '^[0-9a-f]{40}$') { throw 'Git revision' }
$remote = git rev-parse origin/main
if ($LASTEXITCODE -ne 0 -or $remote -ne $revision) { throw 'Sync main first' }
$archive = Join-Path $env:TEMP "cmiss-$revision.tar.gz"
git archive --format=tar.gz "--output=$archive" $revision
if ($LASTEXITCODE -ne 0) { throw 'Archive failed' }
$digest = (Get-FileHash -Algorithm SHA256 $archive).Hash.ToLowerInvariant()
scp $archive "root@${Server}:/root/cmiss-$revision.tar.gz"
if ($LASTEXITCODE -ne 0) { throw 'Transfer failed' }
$cmd = "cd /root && echo '$digest  cmiss-$revision.tar.gz' | sha256sum -c - && mkdir -m 755 /opt/cmiss && tar --no-same-owner -xzf cmiss-$revision.tar.gz -C /opt/cmiss && cd /opt/cmiss && bash deploy/install.sh $revision $Folder && bash deploy/control.sh check"
ssh "root@$Server" $cmd
if ($LASTEXITCODE -ne 0) { throw 'Inspect VPS output. No automatic retry.' }
