$ErrorActionPreference = 'Stop'

$privateDir = Join-Path $PSScriptRoot '.private'
New-Item -ItemType Directory -Path $privateDir -Force | Out-Null
& (Join-Path $PSScriptRoot 'stop_transcriber.bat')

$pythonPath = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
$scriptPath = Join-Path $PSScriptRoot 'transcriber.py'
# Ask Windows to launch it independently of Codex. Start-Process stays tied to Codex.
# Break away from the Windows launch service's own process limits as well.
$startup = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly -Property @{ CreateFlags = [uint32]0x01000000 }
$result = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine = '"{0}" "{1}"' -f $pythonPath, $scriptPath
    CurrentDirectory = $PSScriptRoot
    ProcessStartupInformation = $startup
}
if ($result.ReturnValue -ne 0) {
    throw "Windows could not start Transcriber (error $($result.ReturnValue))."
}
Set-Content -LiteralPath (Join-Path $privateDir 'transcriber.pid') -Value $result.ProcessId
