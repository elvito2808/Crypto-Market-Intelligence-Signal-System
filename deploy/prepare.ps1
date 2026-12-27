# From a clean local clone. Sends only tracked files at the checked revision.
param([Parameter(Mandatory=$true)][string]$Server,
      [Parameter(Mandatory=$true)][string]$Folder,
      [switch]$Resume)
$ErrorActionPreference = 'Stop'
if ($Server -notmatch '^[a-zA-Z0-9.-]+$' -or $Folder -cnotmatch '^[a-zA-Z0-9_-]{10,128}$') { throw 'Invalid target' }
$revision = git rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $revision -notmatch '^[0-9a-f]{40}$') { throw 'Git revision' }
$remote = git rev-parse origin/main
if ($LASTEXITCODE -ne 0 -or $remote -ne $revision) { throw 'Sync main first' }
$archive = Join-Path $env:TEMP "cmiss-$revision.tar.gz"
git -c core.autocrlf=false -c core.eol=lf archive --format=tar.gz "--output=$archive" $revision
if ($LASTEXITCODE -ne 0) { throw 'Archive failed' }
$digest = (Get-FileHash -Algorithm SHA256 $archive).Hash.ToLowerInvariant()
scp $archive "root@${Server}:/root/cmiss-$revision.tar.gz"
if ($LASTEXITCODE -ne 0) { throw 'Transfer failed' }
$stage = "/opt/cmiss-stage-$([guid]::NewGuid().ToString('N'))"
$steps = @(
    'cd /root',
    "echo '$digest  cmiss-$revision.tar.gz' | sha256sum -c -",
    'test ! -e /etc/cmiss-pilot.env',
    'test ! -e /etc/systemd/system/cmiss-pilot.timer',
    'test ! -e /etc/systemd/system/cmiss-pilot.service',
    "mkdir -m 755 $stage",
    "tar --no-same-owner -xzf cmiss-$revision.tar.gz -C $stage",
    "cd $stage",
    'chmod 755 .',
    "python3 -B -c 'import pathlib,sys; sys.exit(any(13 in p.read_bytes() for p in map(pathlib.Path,sys.argv[1:])))' deploy/*.sh deploy/*.timer deploy/*.service",
    'bash -n deploy/install.sh',
    'bash -n deploy/control.sh',
    'echo LINUX_FILES_OK'
)
if ($Resume) {
    $backup = "$stage-previous"
    $steps += @(
        'test -d /opt/cmiss',
        'test ! -L /opt/cmiss',
        'test ! -e /opt/cmiss/.git',
        'diff -q --strip-trailing-cr /opt/cmiss/tools/vps.py tools/vps.py',
        'diff -q --strip-trailing-cr /opt/cmiss/deploy/install.sh deploy/install.sh',
        "mv -T -n /opt/cmiss $backup",
        "echo PREVIOUS_EXPORT=$backup"
    )
}
$steps += @(
    'test ! -e /opt/cmiss',
    "mv -T $stage /opt/cmiss",
    'cd /opt/cmiss',
    "bash deploy/install.sh $revision $Folder",
    'bash deploy/control.sh check'
)
$cmd = $steps -join ' && '
ssh "root@$Server" $cmd
if ($LASTEXITCODE -ne 0) { throw 'Inspect VPS output. No automatic retry.' }
