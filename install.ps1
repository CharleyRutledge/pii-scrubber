# PII Scrubber installer for Windows (PowerShell 5.1 or later).
#
#   Install or update:  irm https://raw.githubusercontent.com/CharleyRutledge/pii-scrubber/main/install.ps1 | iex
#   Uninstall:          pii-scrubber uninstall
#
# No admin rights and no existing Python needed. Everything goes in
# %LOCALAPPDATA%\pii-scrubber.

param([switch]$Uninstall)

& {
    param([bool]$Remove)

    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'

    $root = Join-Path $env:LOCALAPPDATA 'pii-scrubber'
    $bin = Join-Path $root 'bin'
    $exe = Join-Path $bin 'pii-scrubber.exe'
    $uvInstaller = 'https://github.com/astral-sh/uv/releases/latest/download/uv-installer.ps1'
    $package = if ($env:PII_SCRUBBER_PACKAGE) { $env:PII_SCRUBBER_PACKAGE } else { 'pii-scrubber>=0.5' }
    $model = 'en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl'

    foreach ($i in 1..10) {
        $open = Get-Process | Where-Object { ([string]$_.Path).StartsWith("$root\", 'OrdinalIgnoreCase') }
        if (-not $open) { break }
        Start-Sleep -Milliseconds 500
    }
    if ($open) { throw 'PII Scrubber is open. Press Ctrl+C in its window, then try again.' }

    if ($Remove) {
        if (Test-Path $root) { Remove-Item $root -Recurse -Force }
        $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
        $saved = [string]$key.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
        $kept = ($saved -split ';' | Where-Object { $_ -and $_ -ne $bin }) -join ';'
        if ($saved -and $kept -ne $saved) { $key.SetValue('Path', $kept, 'ExpandString') }
        $key.Close()
        Write-Host 'PII Scrubber has been removed.'
        return
    }

    $tmp = Join-Path $root ('tmp-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $tmp, $bin | Out-Null

    $settings = @{
        UV_TOOL_DIR           = Join-Path $root 'tools'
        UV_TOOL_BIN_DIR       = $bin
        UV_PYTHON_INSTALL_DIR = Join-Path $root 'python'
        UV_CACHE_DIR          = Join-Path $tmp 'cache'
        UV_UNMANAGED_INSTALL  = Join-Path $tmp 'uv'
    }
    $previous = @{}
    foreach ($name in $settings.Keys) {
        $previous[$name] = [Environment]::GetEnvironmentVariable($name)
        [Environment]::SetEnvironmentVariable($name, $settings[$name])
    }

    try {
        Write-Host 'Installing PII Scrubber. This can take a minute or two...'

        $uv = (Get-Command uv -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
        if (-not $uv) {
            [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
            $script = Join-Path $tmp 'uv-installer.ps1'
            Invoke-WebRequest $uvInstaller -OutFile $script -UseBasicParsing
            powershell.exe -NoProfile -ExecutionPolicy Bypass -File $script | Out-Null
            $uv = Join-Path $tmp 'uv\uv.exe'
            if (-not (Test-Path $uv)) { throw 'Could not set up the uv package manager.' }
        }

        # The PDF library asks for page-layout models that PII Scrubber never uses, so they are left out.
        # Image reading is downloaded when first needed. Keep it if this copy already has it.
        $leaveOut = @('pymupdf-layout', 'pymupdf4llm')
        $with = @('--with', $model)
        if (Test-Path (Join-Path $root 'tools\pii-scrubber\Lib\site-packages\rapidocr')) {
            $with += '--with', 'rapidocr>=3.0', '--with', 'onnxruntime>=1.17'
        }
        else { $leaveOut += 'onnxruntime', 'networkx' }
        $overrides = Join-Path $tmp 'leave-out.txt'
        $leaveOut | ForEach-Object { "$_ ; sys_platform == 'never'" } | Set-Content $overrides -Encoding ascii

        & $uv tool install --quiet --force --python cpython-3.12-windows-x86_64 --managed-python --overrides $overrides @with $package
        if ($LASTEXITCODE -ne 0) { throw 'Installation failed (details above).' }

        $version = & $exe --version
        if ($LASTEXITCODE -ne 0) { throw 'PII Scrubber was installed but does not start.' }

        if (($env:Path -split ';') -notcontains $bin) {
            & $uv tool update-shell --quiet
            if ($LASTEXITCODE -ne 0) { Write-Host "Note: add $bin to your PATH." }
            $env:Path = "$bin;$env:Path"
        }

        Write-Host ''
        Write-Host "Installed: $version"
        Get-Command pii-scrubber -All -CommandType Application -ErrorAction SilentlyContinue |
            Where-Object { $_.Source -ne $exe } |
            ForEach-Object { Write-Host "Note: there is another copy at $($_.Source). To keep only this one, run: pip uninstall pii-scrubber" }
        Write-Host 'Start it with:  pii-scrubber'
    }
    finally {
        foreach ($name in $previous.Keys) {
            [Environment]::SetEnvironmentVariable($name, $previous[$name])
        }
        Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
} $Uninstall.IsPresent
