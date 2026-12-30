param([switch]$UseExisting, [switch]$LocalChat)
$ErrorActionPreference = 'Stop'
$dest = Join-Path $env:LOCALAPPDATA 'OrbitAssistant'
New-Item -ItemType Directory -Force -Path $dest | Out-Null
$python = Join-Path $dest 'venv\Scripts\python.exe'
function Get-OrbitAsset($url,$name,$digest) {
    $path = Join-Path $dest $name
    if (!(Test-Path -LiteralPath $path)) {
        curl.exe -fsSL --retry 2 $url -o $path
        if ($LASTEXITCODE) {throw "Download failed for $name"}
    }
    if ((Get-FileHash -LiteralPath $path).Hash -ne $digest) {throw "Check failed for $name"}
}
if (!$UseExisting) {
    if (!(Test-Path $python)) {py -3.13 -m venv "$dest\venv"}
    & $python -m pip install -r "$PSScriptRoot\requirements.txt"
    if ($LASTEXITCODE) {throw 'Dependency installation failed'}
    Get-OrbitAsset 'https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip' 'model.zip' '30F26242C4EB449F948E42CB302DD7A686CB29A3423A8367F99FF41780942498'
    Expand-Archive -LiteralPath "$dest\model.zip" -DestinationPath $dest -Force
    $voice = 'https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_GB/alan/medium/en_GB-alan-medium'
    Get-OrbitAsset "$voice.onnx" 'alan.onnx' '149984FF0AEDB53D9D5A0051F5CE5D0532BCA5237D7A8F16EC624D4D98904DD1'
    Get-OrbitAsset "$voice.onnx.json" 'alan.onnx.json' '7031E69A78C5341023DE991664157704ABC5C2E1E8068CDF0E91C7338FCFE685'
}
Get-OrbitAsset 'https://github.com/cloudflare/cloudflared/releases/download/2026.12.2/cloudflared-windows-amd64.exe' 'cloudflared.exe' '6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264'
foreach ($name in 'orbit.py','services.py','speech.py','brain.py','online.py','dashboard.py','eleven_voice.py','research.py','phone.py','phone.html') {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination $dest
}
if ($LocalChat) {
    $zip = 'ollama-windows-amd64.zip'
    $folder = Join-Path $dest 'ollama'
    $exe = Join-Path $folder 'ollama.exe'
    if (!(Test-Path $exe)) {
        Get-OrbitAsset "https://github.com/ollama/ollama/releases/download/v0.40.26/$zip" $zip '29af00634c3e9122d0c48bc4973b96b5a1fd62ce359b0a25043c36c522bfc891'
        New-Item -ItemType Directory -Force $folder | Out-Null
        tar.exe -xf (Join-Path $dest $zip) -C $folder
        if ($LASTEXITCODE) {throw 'Ollama extraction failed'}
        Remove-Item -LiteralPath (Join-Path $dest $zip)
    }
    Push-Location $dest
    try {
        & $python -c "import brain,requests,subprocess,os; s=requests.Session(); s.trust_env=False; brain.ensure_server(s); subprocess.run([str(brain.ROOT/'ollama'/'ollama.exe'),'pull',brain.MODEL],env=dict(os.environ,OLLAMA_HOST=brain.HOST),check=True)"
        if ($LASTEXITCODE) {throw 'Qwen setup failed'}
    } finally {Pop-Location}
}
$launcher=Join-Path $dest 'venv\Scripts\pythonw.exe'
$ws=New-Object -ComObject WScript.Shell
foreach ($folder in 'Startup','Programs') {
    $link=$ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath($folder)) 'Orbit Assistant.lnk'))
    $link.TargetPath=$launcher
    $link.Arguments='"'+$dest+'\orbit.py"'
    $link.WorkingDirectory=$dest
    $link.Save()
}
Start-Process -FilePath $launcher -WorkingDirectory $dest -ArgumentList ('"'+$dest+'\orbit.py"') -WindowStyle Hidden
