# Google Antigravity 客户端一键汉化脚本 (PowerShell)
# Project: https://github.com/Jet-0920/Antigravity-Chinese-Locale

$passArgs = @($args)
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Google Antigravity 客户端一键中文汉化安装器" -ForegroundColor Cyan
Write-Host "  项目主页: https://github.com/Jet-0920/Antigravity-Chinese-Locale" -ForegroundColor DarkGray
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

# 1. 检查 Python
try {
    $pyVer = python --version 2>&1
    Write-Host "[✓] 检测到 Python: $pyVer" -ForegroundColor Green
} catch {
    Write-Host "[错误] 未检测到 Python，请先安装 Python 3.8+ 并添加至环境变量！" -ForegroundColor Red
    exit 1
}

# 2. 检查 Node.js
try {
    $nodeVer = node -v 2>&1
    Write-Host "[✓] 检测到 Node.js: $nodeVer" -ForegroundColor Green
} catch {
    Write-Host "[错误] 未检测到 Node.js，汉化封包依赖 npx，请前往 https://nodejs.org 安装！" -ForegroundColor Red
    exit 1
}

# 3. 定位脚本目录，若为在线管道执行 (irm ... | iex)，则自动拉取最新核心文件至临时沙箱
$scriptDir = $PSScriptRoot
$isTemp = $false
$tempDir = $null

try {
    if (-not $scriptDir -or -not (Test-Path (Join-Path $scriptDir "scripts\deploy_chinese.py"))) {
        Write-Host "[*] 检测到在线运行模式，正在从 GitHub 下载最新汉化文件..." -ForegroundColor Yellow
        $tempDir = Join-Path $env:TEMP "antigravity_installer_$(Get-Random)"
        $scriptsDir = Join-Path $tempDir "scripts"
        New-Item -ItemType Directory -Path $scriptsDir -Force | Out-Null
        $isTemp = $true

        $rawBase = "https://raw.githubusercontent.com/Jet-0920/Antigravity-Chinese-Locale/main/scripts"
        foreach ($fileName in @("deploy_chinese.py", "i18n_runner.js", "i18n_data.json")) {
            Invoke-WebRequest -Uri "$rawBase/$fileName" -OutFile (Join-Path $scriptsDir $fileName) -UseBasicParsing -ErrorAction Stop
        }

        $scriptDir = $tempDir
    }

    $deployScript = Join-Path $scriptDir "scripts\deploy_chinese.py"
    if (-not (Test-Path $deployScript)) {
        Write-Host "[错误] 未找到 deploy_chinese.py: $deployScript" -ForegroundColor Red
        exit 1
    }

    Write-Host "[*] 正在执行汉化部署脚本..." -ForegroundColor Yellow
    python $deployScript @passArgs
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[错误] 部署脚本执行失败（退出码: $LASTEXITCODE）。" -ForegroundColor Red
        exit $LASTEXITCODE
    }
} finally {
    if ($isTemp -and $tempDir -and (Test-Path $tempDir)) {
        Remove-Item -Path $tempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
