param(
    [string]$Output = (Join-Path $PSScriptRoot '..\artifacts\gallery-desktop'),
    [string]$Python = 'python'
)
$ErrorActionPreference = 'Stop'
$location = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$destination = [IO.Path]::GetFullPath($Output)
New-Item -ItemType Directory -Force -Path $destination | Out-Null
$files = @('live_studio.html', 'share.html')
$argsList = @(
    '-m', 'PyInstaller', '--noconfirm', '--onedir', '--windowed',
    '--name', 'OnlineGallery', '--distpath', $destination,
    '--workpath', (Join-Path $destination 'build'),
    '--specpath', (Join-Path $destination 'spec'),
    '--icon', (Join-Path $location '..\windows-native\assets\app.ico')
)
foreach ($module in @("numpy", "scipy", "cv2", "pandas", "matplotlib", "IPython", "pytest", "pygame", "torch", "notebook", "jupyter")) {
    $argsList += @("--exclude-module", $module)
}
foreach ($file in $files) {
    $argsList += @('--add-data', ((Join-Path $location $file) + ':.'))
}
$argsList += (Join-Path $location 'gallery_desktop.py')
& $Python @argsList
if ($LASTEXITCODE -ne 0) { throw "OnlineGallery build failed with exit code $LASTEXITCODE" }
