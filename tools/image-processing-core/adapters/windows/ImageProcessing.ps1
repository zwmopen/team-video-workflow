param([string]$Cli)

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
if (!$Cli) {
    $candidates = @((Join-Path $PSScriptRoot 'image-process.exe'),
        (Join-Path $PSScriptRoot '../../../../image-processing-build/Release/image-process.exe'))
    $Cli = $candidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
    if (!$Cli) { throw '找不到 image-process.exe。请解压完整候选包或通过 -Cli 指定本地构建。' }
}
$Cli = (Resolve-Path -LiteralPath $Cli -ErrorAction Stop).Path
$builtInPreset = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'presets/natural-detail.json'
$previewRoot = Join-Path ([IO.Path]::GetTempPath()) ('image-studio-' + [Guid]::NewGuid().ToString('N'))
$form = New-Object Windows.Forms.Form
$form.Text = '图片加工工作台'
$form.Width = 1024
$form.Height = 740
$form.MinimumSize = [Drawing.Size]::new(800, 540)
$form.AutoScaleMode = 'Dpi'
$form.Font = [Drawing.Font]::new('Microsoft YaHei UI', 9)
$form.BackColor = [Drawing.Color]::FromArgb(240, 240, 242)
$bar = New-Object Windows.Forms.FlowLayoutPanel
$bar.Dock = 'Top'
$bar.Height = 48
$bar.Padding = [Windows.Forms.Padding]::new(8, 4, 8, 4)
$bar.AutoScroll = $true
$form.Controls.Add($bar)
$status = New-Object Windows.Forms.Label
$status.Dock = 'Bottom'
$status.Height = 30
$status.TextAlign = 'MiddleLeft'
$status.Text = '打开一张或多张本地图片。'
$form.Controls.Add($status)
$actions = New-Object Windows.Forms.FlowLayoutPanel
$actions.Dock = 'Bottom'
$actions.Height = 46
$actions.Padding = [Windows.Forms.Padding]::new(8, 4, 8, 4)
$form.Controls.Add($actions)
$status.BringToFront()
$layout = New-Object Windows.Forms.TableLayoutPanel
$layout.Dock = 'Fill'
$layout.ColumnCount = 3
$layout.RowCount = 2
$layout.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new('Absolute', 205)) | Out-Null
foreach ($i in 1..2) { $layout.ColumnStyles.Add([Windows.Forms.ColumnStyle]::new('Percent', 50)) | Out-Null }
$layout.RowStyles.Add([Windows.Forms.RowStyle]::new('Absolute', 26)) | Out-Null
$layout.RowStyles.Add([Windows.Forms.RowStyle]::new('Percent', 100)) | Out-Null
$form.Controls.Add($layout)
$layout.BringToFront()
$list = New-Object Windows.Forms.ListBox
$list.Dock = 'Fill'
$list.HorizontalScrollbar = $true
$layout.Controls.Add($list, 0, 1)
$views = @()
$labels = @()
foreach ($column in 1..2) {
    $label = New-Object Windows.Forms.Label
    $label.Text = @('原图', '加工后')[$column - 1]
    $label.Dock = 'Fill'
    $label.TextAlign = 'MiddleCenter'
    $layout.Controls.Add($label, $column, 0)
    $labels += $label
    $box = New-Object Windows.Forms.PictureBox
    $box.Dock = 'Fill'
    $box.SizeMode = 'Zoom'
    $box.BackColor = [Drawing.Color]::Black
    $layout.Controls.Add($box, $column, 1)
    $views += $box
}

$state = @{
    files = @(); preset = $builtInPreset; directory = $null; rows = @(); process = $null
    job = $null; preview = $null; activeOutput = $null; nextView = 0
}
function Get-ImageOrientation($image) {
    if (0x0112 -in $image.PropertyIdList) {
        $value = $image.GetPropertyItem(0x0112).Value
        if ($value.Length -ge 2) {
            $orientation = [BitConverter]::ToUInt16($value, 0)
            if ($orientation -gt 8) { $orientation = $value[1] }
            if ($orientation -ge 1 -and $orientation -le 8) { return $orientation }
        }
    }
    return 1
}

function Show-Preview($box, $path) {
    if ($box.Image) { $box.Image.Dispose(); $box.Image = $null }
    if ($path -and (Test-Path -LiteralPath $path -PathType Leaf)) {
        try {
            $image = [Drawing.Image]::FromFile($path)
            try {
                $rotations = @('RotateNoneFlipNone', 'RotateNoneFlipX', 'Rotate180FlipNone',
                    'Rotate180FlipX', 'Rotate90FlipX', 'Rotate90FlipNone', 'Rotate270FlipX', 'Rotate270FlipNone')
                $image.RotateFlip([Drawing.RotateFlipType]($rotations[(Get-ImageOrientation $image) - 1]))
                $scale = [Math]::Min(1, 1600.0 / [Math]::Max($image.Width, $image.Height))
                $width = [Math]::Max(1, [int]($image.Width * $scale))
                $height = [Math]::Max(1, [int]($image.Height * $scale))
                $box.Image = [Drawing.Bitmap]::new($image, $width, $height)
            } finally { $image.Dispose() }
        } catch { $status.Text = 'Windows 无法预览此图。加工结果以实际检测和导出状态为准。' }
    }
}
function Select-Preview {
    $index = $list.SelectedIndex
    $source = $null
    $output = $null
    $labels[1].Text = '加工后'
    if ($index -ge 0) {
        $source = $state.files[$index]
        if ($state.preview -and $state.preview.source -eq $source) {
            $output = $state.preview.path
            $labels[1].Text = '临时预览'
        } elseif ($index -lt $state.rows.Count -and $state.rows[$index].status -eq 'ok') {
            $output = Join-Path $state.directory $state.rows[$index].output
        }
    }
    $state.activeOutput = $output
    Show-Preview $views[0] $source
    Show-Preview $views[1] $output
    $viewButton.Enabled = [bool]$output
}
$list.add_SelectedIndexChanged({ Select-Preview })

function Clear-TemporaryPreview($directory) {
    if (!$directory) { return }
    $basePath = [IO.Path]::GetFullPath($previewRoot)
    $target = [IO.Path]::GetFullPath($directory)
    if ([string]::Equals([IO.Path]::GetDirectoryName($target), $basePath, 'OrdinalIgnoreCase') -and
        [IO.Path]::GetFileName($target) -match '^[0-9a-f]{32}$' -and [IO.Directory]::Exists($target)) {
        try { [IO.Directory]::Delete($target, $true) } catch [IO.IOException] {}
    }
}

function Clear-Preview {
    if (!$state.preview) { return }
    $directory = [IO.Path]::GetDirectoryName($state.preview.path)
    $state.preview = $null
    Clear-TemporaryPreview $directory
}

function Add-Button($title, $action, $parent = $bar) {
    $button = New-Object Windows.Forms.Button
    $button.Text = $title
    $button.AutoSize = $true
    $button.MinimumSize = [Drawing.Size]::new(80, 32)
    $button.add_Click($action)
    $parent.Controls.Add($button)
    return $button
}

$null = Add-Button '打开图片…' {
    $picker = New-Object Windows.Forms.OpenFileDialog
    $picker.Multiselect = $true
    $picker.Filter = 'Images|*.jpg;*.jpeg;*.png;*.webp'
    if ($picker.ShowDialog($form) -eq 'OK') {
        $state.files = @($picker.FileNames)
        $state.rows = @()
        Clear-Preview
        $list.Items.Clear()
        foreach ($path in $state.files) { $list.Items.Add([IO.Path]::GetFileName($path)) | Out-Null }
        $list.SelectedIndex = 0
    }
    $picker.Dispose()
}
$null = Add-Button '更换预设…' {
    $picker = New-Object Windows.Forms.OpenFileDialog
    $picker.Filter = 'JSON preset|*.json'
    if ($picker.ShowDialog($form) -eq 'OK') {
        $state.preset = $picker.FileName
        Clear-Preview
        Select-Preview
        $status.Text = [IO.Path]::GetFileName($state.preset)
    }
    $picker.Dispose()
}

$strengthLabel = [Windows.Forms.Label]::new()
$strengthLabel.AutoSize = $true
$strengthLabel.Padding = [Windows.Forms.Padding]::new(4, 9, 0, 0)
$strengthLabel.Text = '强度沿用预设'
$bar.Controls.Add($strengthLabel)
$strength = [Windows.Forms.TrackBar]::new()
$strength.AccessibleName = '图片加工强度'
$strength.Minimum = 0
$strength.Maximum = 100
$strength.TickFrequency = 10
$strength.Value = 45
$strength.Size = [Drawing.Size]::new(125, 32)
$strength.AutoSize = $false
$strengthOverride = [Windows.Forms.CheckBox]::new()
$strengthOverride.Text = '调整'
$strengthOverride.AutoSize = $true
$strengthOverride.Padding = [Windows.Forms.Padding]::new(0, 6, 1, 0)
$strength.Enabled = $false
$strength.add_ValueChanged({
    $strengthLabel.Text = "强度 $($strength.Value)%"
    Clear-Preview
    Select-Preview
})
$strengthOverride.add_CheckedChanged({
    $strength.Enabled = $strengthOverride.Checked
    $strengthLabel.Text = if ($strength.Enabled) { "强度 $($strength.Value)%" } else { '强度沿用预设' }
    Clear-Preview
    Select-Preview
})
$bar.Controls.Add($strengthOverride)
$bar.Controls.Add($strength)

$timer = New-Object Windows.Forms.Timer
$timer.Interval = 200

function Reset-Run {
    $timer.Stop()
    if ($state.process) { $state.process.Dispose() }
    if ($state.job -and $state.job.tempPreset) {
        try { [IO.File]::Delete($state.job.tempPreset) } catch [IO.IOException] {}
    }
    $state.process = $null
    $state.job = $null
    $bar.Enabled = $true
    $actions.Enabled = $true
    $list.Enabled = $true
}

function Confirm-Output($row, $directory) {
    if ($row.status -ne 'ok') { return $null }
    if ([IO.Path]::GetFileName($row.output) -ne $row.output) { throw '输出文件名无效' }
    $path = Join-Path $directory $row.output
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256 -ErrorAction Stop).Hash -ne $row.outputSha256) {
        throw '输出文件校验失败'
    }
    return $path
}

$timer.add_Tick({
    if (!$state.process.HasExited) { return }
    $job = $state.job
    $exitCode = $state.process.ExitCode
    Reset-Run
    try {
        $manifest = Join-Path $job.directory 'image-processing-manifest.json'
        if (!(Test-Path -LiteralPath $manifest -PathType Leaf)) { throw "处理器退出，代码 $exitCode" }
        $report = Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
        $rows = @($report.files)
        if ($rows.Count -ne $job.files.Count) { throw '处理清单不完整' }
        if ($job.preview) {
            $path = Confirm-Output $rows[0] $job.directory
            if (!$path) { throw $rows[0].error }
            Clear-Preview
            $state.preview = @{ source = $job.files[0]; path = $path; row = $rows[0] }
            $status.Text = '临时预览已生成。导出会从原文件重新加工。'
        } else {
            Clear-Preview
            $state.rows = $rows
            $state.directory = $job.directory
            $ok = @($rows | Where-Object status -eq 'ok').Count
            $status.Text = "已导出 $ok / $($rows.Count) 张。"
            if ($ok -lt $rows.Count) { $status.Text += ' 失败原因可在对应图片的详情中查看。' }
        }
        Select-Preview
    } catch {
        if ($job.preview) { Clear-TemporaryPreview $job.directory }
        $status.Text = "加工未完成。$($_.Exception.Message)"
    }
})

function Start-ImageRun($files, $directory, [bool]$preview) {
    try {
        if (!(Test-Path -LiteralPath $state.preset -PathType Leaf)) { throw '请选择一个可用的预设。' }
        $processPreset = $state.preset
        $state.job = @{ files = @($files); directory = $directory; preview = $preview; tempPreset = $null }
        if ($preview -or $strengthOverride.Checked) {
            [IO.Directory]::CreateDirectory($previewRoot) | Out-Null
            $recipe = Get-Content -LiteralPath $state.preset -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
            if ($strengthOverride.Checked) {
                $recipe | Add-Member -MemberType NoteProperty -Name strength -Value $strength.Value -Force
            }
            if ($preview) {
                $recipe | Add-Member -MemberType NoteProperty -Name format -Value 'png' -Force
            }
            $processPreset = Join-Path $previewRoot ([Guid]::NewGuid().ToString('N') + '.json')
            $state.job.tempPreset = $processPreset
            [IO.File]::WriteAllText($processPreset, ($recipe | ConvertTo-Json -Depth 32), [Text.UTF8Encoding]::new($false))
        }
        $argsForCli = @('--preset', $processPreset, '--output', $directory) + @($files)
        $commandLine = ($argsForCli | ForEach-Object { '"' + $_ + '"' }) -join ' '
        $state.process = Start-Process -FilePath $Cli -ArgumentList $commandLine -WindowStyle Hidden -PassThru -ErrorAction Stop
        $bar.Enabled = $false
        $actions.Enabled = $false
        $list.Enabled = $false
        $status.Text = if ($preview) { '正在从原文件生成预览…' } else { "正在从原文件加工 $($files.Count) 张…" }
        $timer.Start()
    } catch {
        Reset-Run
        $status.Text = "无法启动加工。$($_.Exception.Message)"
    }
}

$null = Add-Button '加工预览' {
    $index = $list.SelectedIndex
    if ($index -lt 0) { $status.Text = '请先选择要预览的图片。'; return }
    $directory = Join-Path $previewRoot ([Guid]::NewGuid().ToString('N'))
    Start-ImageRun @($state.files[$index]) $directory $true
}

$null = Add-Button '批量导出…' {
    if (!$state.files.Count) { $status.Text = '请先打开要导出的图片。'; return }
    $picker = New-Object Windows.Forms.FolderBrowserDialog
    if ($picker.ShowDialog($form) -ne 'OK') { $picker.Dispose(); return }
    $directory = Join-Path $picker.SelectedPath ('image-processing-' + [Guid]::NewGuid().ToString('N'))
    $picker.Dispose()
    Start-ImageRun $state.files $directory $false
}

$viewButton = Add-Button '切换对比' {
    $state.nextView = ($state.nextView + 1) % 3
    $layout.ColumnStyles[1].Width = @(50, 100, 0)[$state.nextView]
    $layout.ColumnStyles[2].Width = @(50, 0, 100)[$state.nextView]
    $viewButton.Text = @('切换对比', '仅看原图', '仅看结果')[$state.nextView]
} $actions
$viewButton.Enabled = $false

$null = Add-Button '详情' {
    $index = $list.SelectedIndex
    if ($index -lt 0) { return }
    $source = $state.files[$index]
    $item = Get-Item -LiteralPath $source
    $dimensions = '尺寸未读取'
    try {
        $image = [Drawing.Image]::FromFile($source)
        try {
            $icc = if (0x8773 -in $image.PropertyIdList) { '检测到 ICC' } else { 'ICC 未读取' }
            $dimensions = "$($image.Width) × $($image.Height) px · 方向 $(Get-ImageOrientation $image) · $($image.PixelFormat) · $icc"
        } finally { $image.Dispose() }
    } catch {}
    $description = "原图：$($item.Name)`n$($item.Length) 字节 · $dimensions"
    $row = $null
    if ($state.preview -and $state.preview.source -eq $source) {
        $row = $state.preview.row
        $origin = '临时预览'
    } elseif ($index -lt $state.rows.Count) {
        $row = $state.rows[$index]
        $origin = '导出副本'
    }
    if ($row -and $row.status -eq 'ok') {
        $description += "`n`n${origin}：$($row.width) × $($row.height) px · $($row.format) · $($row.outputBytes) 字节"
        $description += "`n管线版本：$($row.pipelineVersion)`n源 SHA-256：$($row.sourceSha256)`n派生 SHA-256：$($row.outputSha256)"
    } elseif ($row) { $description += "`n`n处理失败：$($row.error)" }
    else { $description += "`n`n待加工" }
    [void][Windows.Forms.MessageBox]::Show($form, $description, '图片详情', 'OK', 'Information')
} $actions

function Copy-ImageFile($path) {
    try {
        if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw '文件已不可用。' }
        $paths = [Collections.Specialized.StringCollection]::new()
        [void]$paths.Add($path)
        [Windows.Forms.Clipboard]::SetFileDropList($paths)
        $status.Text = '已复制文件，可以粘贴到支持文件的窗口。'
    } catch { $status.Text = "未复制。$($_.Exception.Message)" }
}

$null = Add-Button '复制原图文件' {
    if ($list.SelectedIndex -ge 0) { Copy-ImageFile $state.files[$list.SelectedIndex] }
} $actions
$null = Add-Button '复制导出副本' {
    $index = $list.SelectedIndex
    if ($index -lt 0 -or $index -ge $state.rows.Count) { $status.Text = '请先导出图片。'; return }
    try {
        $path = Confirm-Output $state.rows[$index] $state.directory
        if ($path) { Copy-ImageFile $path } else { $status.Text = '这张图片还未成功导出。' }
    } catch { $status.Text = "未复制。$($_.Exception.Message)" }
} $actions
$form.add_FormClosing({
    param($sender, $event)
    if ($state.process -and !$state.process.HasExited) {
        if ($state.job.preview) {
            try {
                $state.process.Kill()
                if (!$state.process.WaitForExit(1500)) { throw 'preview cancellation pending' }
                Reset-Run
            }
            catch { $event.Cancel = $true; $status.Text = '正在等待预览结束。' }
        } else {
            $status.Text = '请等待导出完成后再关闭。'
            $event.Cancel = $true
        }
    }
})
[void]$form.ShowDialog()
foreach ($box in $views) { if ($box.Image) { $box.Image.Dispose() } }
$timer.Dispose()
$form.Dispose()
if (Test-Path -LiteralPath $previewRoot -PathType Container) {
    [IO.Directory]::Delete($previewRoot, $true)
}
