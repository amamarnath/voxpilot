param(
    [string]$Bin = "var/tools/postgresql-test-16.15/bin",
    [switch]$Full
)
$ErrorActionPreference = "Stop"
$project = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Push-Location $project
$names = @('VOXPILOT_PG_BASE','VOXPILOT_PG_TEST_URL','VOXPILOT_PG_CALENDAR_TEST_URL','VOXPILOT_PG_DEPLOY_TEST_URL','VOXPILOT_REAL_ASR','VOXPILOT_REAL_TTS')
$previous = @{}
foreach ($name in $names) { $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
$started = $false
$pw = $null
$testCode = 1
try {
    $binPath = (Resolve-Path $Bin).Path
    $root = Join-Path (Resolve-Path 'var').Path ('pg-check-'+[guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $root | Out-Null
    $data = Join-Path $root 'data'
    $pw = Join-Path $root 'password.tmp'
    $secret = [guid]::NewGuid().ToString('N')+[guid]::NewGuid().ToString('N')
    [IO.File]::WriteAllText($pw,$secret)
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
    $listener.Start()
    $port = $listener.LocalEndpoint.Port
    $listener.Stop()
    & (Join-Path $binPath 'initdb.exe') -D $data -U vp_test --pwfile=$pw --auth=scram-sha-256 --encoding=UTF8 --locale=C | Select-Object -Last 3
    if ($LASTEXITCODE -ne 0) { throw 'initdb failed' }
    Remove-Item -LiteralPath $pw
    & (Join-Path $binPath 'pg_ctl.exe') -D $data -l (Join-Path $root 'pg.log') -o "-h 127.0.0.1 -p $port -c shared_buffers=32MB -c max_connections=20" -w -t 30 start
    if ($LASTEXITCODE -ne 0) { throw 'pg start failed' }
    $started = $true
    $env:VOXPILOT_PG_BASE = "postgresql://vp_test:${secret}@127.0.0.1:${port}/postgres"
    uv run --locked --offline --extra deploy --extra agent --extra media python -c 'import os, psycopg; c=psycopg.connect(os.environ["VOXPILOT_PG_BASE"],autocommit=True); [c.execute("CREATE DATABASE "+db) for db in ("vp_legacy","vp_calendar","vp_deploy")]; c.close(); print("3 isolated databases ready")'
    if ($LASTEXITCODE -ne 0) { throw 'test DB creation failed' }
    $base = "postgresql+psycopg://vp_test:${secret}@127.0.0.1:${port}"
    $env:VOXPILOT_PG_TEST_URL = "$base/vp_legacy"
    $env:VOXPILOT_PG_CALENDAR_TEST_URL = "$base/vp_calendar"
    $env:VOXPILOT_PG_DEPLOY_TEST_URL = "$base/vp_deploy"
    $pytestArgs = @('tests/integration/test_postgres.py','tests/integration/test_postgres_calendar.py','tests/integration/test_postgres_deployment.py')
    if ($Full) {
        $pytestArgs = @()
        $env:VOXPILOT_REAL_ASR = '1'
        $env:VOXPILOT_REAL_TTS = '1'
    }
    uv run --locked --offline --extra deploy --extra agent --extra media python -m pytest @pytestArgs -q --tb=short
    $testCode = $LASTEXITCODE
} finally {
    if ($started) { & (Join-Path $binPath 'pg_ctl.exe') -D $data -w -t 30 stop -m fast }
    if ($pw -and (Test-Path -LiteralPath $pw)) { Remove-Item -LiteralPath $pw }
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name,$previous[$name],'Process') }
    Pop-Location
}
exit $testCode
