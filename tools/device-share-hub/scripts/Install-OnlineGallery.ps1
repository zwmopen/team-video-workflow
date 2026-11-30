param([switch]$NoLaunch)
$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'OnlineGallery'
$version = '0.1.0'
$programs = Join-Path $env:LOCALAPPDATA 'Programs\DeviceShareHub'
$destination = Join-Path $programs "OnlineGallery-$version"
$executable = Join-Path $destination 'OnlineGallery.exe'
$incoming = Join-Path $source 'OnlineGallery.exe'
if (!(Test-Path -LiteralPath $incoming -PathType Leaf)) {
    throw '请先完整解压轻量包，再运行安装。'
}

New-Item -ItemType Directory -Force -Path $programs | Out-Null
if ((Test-Path -LiteralPath $destination) -and !(Test-Path -LiteralPath $executable)) {
    throw "已有未完成的安装目录 $destination，请将该目录改名后重新安装。"
}
if (!(Test-Path -LiteralPath $executable)) {
    $stage = Join-Path $programs (".gallery-install-" + [guid]::NewGuid().ToString('N'))
    Copy-Item -LiteralPath $source -Destination $stage -Recurse
    Move-Item -LiteralPath $stage -Destination $destination
} elseif ((Get-FileHash -LiteralPath $incoming).Hash -ne (Get-FileHash -LiteralPath $executable).Hash) {
    throw '这台电脑已有内容不同的同版本相册。请使用新版本安装包进行升级。'
}
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path $desktop '电脑在线相册.lnk'))
$link.TargetPath = $executable
$link.WorkingDirectory = $destination
$link.IconLocation = "$executable,0"
$link.Description = '设置相册目录、手机访问和图片加工'
$link.Save()
if (!$NoLaunch) { Start-Process -FilePath $executable -WorkingDirectory $destination -WindowStyle Normal }
Write-Output $executable
