$ErrorActionPreference = 'Stop'
$version = (Get-Content -Raw VERSION).Trim()
$exe = Resolve-Path "windows/out/dist/BankSmsLedger-windows-x64-v$version.exe"
$env:LOCALAPPDATA = Join-Path $env:RUNNER_TEMP 'BankSmsLedgerSmoke'
$log = Join-Path $env:LOCALAPPDATA 'BankSmsLedger/log/bank-sms-ledger.log'
$db = Join-Path $env:LOCALAPPDATA 'BankSmsLedger/ledger.db'
$process = Start-Process -FilePath $exe.Path -ArgumentList '--smoke-test' -PassThru
try {
    if (-not $process.WaitForExit(60000)) { throw 'Packaged app did not exit within 60 seconds.' }
    if ($process.ExitCode -ne 0) { throw "Packaged app exited with code $($process.ExitCode)." }
    if (-not (Test-Path $db) -or -not (Test-Path $log)) {
        throw 'Packaged app did not create its ledger and log in LocalAppData.'
    }
    Write-Host 'Packaged app initialized the Tk window and created per-user data.'
} finally {
    if (Test-Path $log) { Get-Content -Tail 30 $log }
    if (-not $process.HasExited) { taskkill /PID $process.Id /T /F }
}
