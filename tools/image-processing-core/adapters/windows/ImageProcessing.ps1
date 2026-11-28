param([string]$Cli = (Join-Path $PSScriptRoot 'image-process.exe'))

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$Cli = (Resolve-Path -LiteralPath $Cli -ErrorAction Stop).Path
$form = New-Object Windows.Forms.Form
$form.Text = 'Image Processing Core'
$form.Width = 1024
$form.Height = 740
$bar = New-Object Windows.Forms.FlowLayoutPanel
$bar.Dock = 'Top'
$bar.Height = 42
$form.Controls.Add($bar)
$status = New-Object Windows.Forms.Label
$status.Dock = 'Bottom'
$status.Height = 26
$form.Controls.Add($status)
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
$layout.Controls.Add($list, 0, 1)
$views = @()
foreach ($column in 1..2) {
    $label = New-Object Windows.Forms.Label
    $label.Text = @('Original', 'Processed')[$column - 1]
    $layout.Controls.Add($label, $column, 0)
    $box = New-Object Windows.Forms.PictureBox
    $box.Dock = 'Fill'
    $box.SizeMode = 'Zoom'
    $layout.Controls.Add($box, $column, 1)
    $views += $box
}

$state = @{ files = @(); preset = $null; directory = $null; rows = @(); process = $null }
function Show-Preview($box, $path) {
    if ($box.Image) { $box.Image.Dispose(); $box.Image = $null }
    if ($path -and (Test-Path -LiteralPath $path -PathType Leaf)) {
        try {
            $image = [Drawing.Image]::FromFile($path)
            try { $box.Image = [Drawing.Bitmap]::new($image) } finally { $image.Dispose() }
        } catch { $status.Text = 'Preview unavailable for this format. The CLI uses its own codecs.' }
    }
}
$list.add_SelectedIndexChanged({
    $index = $list.SelectedIndex
    if ($index -lt 0) { return }
    Show-Preview $views[0] $state.files[$index]
    $output = $null
    if ($index -lt $state.rows.Count -and $state.rows[$index].output) {
        $output = Join-Path $state.directory $state.rows[$index].output
    }
    Show-Preview $views[1] $output
})

function Add-Button($title, $action) {
    $button = New-Object Windows.Forms.Button
    $button.Text = $title
    $button.AutoSize = $true
    $button.add_Click($action)
    $bar.Controls.Add($button)
}

Add-Button 'Add images' {
    $picker = New-Object Windows.Forms.OpenFileDialog
    $picker.Multiselect = $true
    $picker.Filter = 'Images|*.jpg;*.jpeg;*.png;*.webp'
    if ($picker.ShowDialog($form) -eq 'OK') {
        $state.files = @($picker.FileNames)
        $state.rows = @()
        $list.Items.Clear()
        foreach ($path in $state.files) { $list.Items.Add([IO.Path]::GetFileName($path)) | Out-Null }
        $list.SelectedIndex = 0
    }
    $picker.Dispose()
}
Add-Button 'Preset' {
    $picker = New-Object Windows.Forms.OpenFileDialog
    $picker.Filter = 'JSON preset|*.json'
    if ($picker.ShowDialog($form) -eq 'OK') {
        $state.preset = $picker.FileName
        $status.Text = [IO.Path]::GetFileName($state.preset)
    }
    $picker.Dispose()
}

$timer = New-Object Windows.Forms.Timer
$timer.Interval = 200
$timer.add_Tick({
    if (!$state.process.HasExited) { return }
    $timer.Stop()
    $bar.Enabled = $true
    $list.Enabled = $true
    $manifest = Join-Path $state.directory 'image-processing-manifest.json'
    if (Test-Path -LiteralPath $manifest) {
        $report = Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 | ConvertFrom-Json
        $state.rows = @($report.files)
        $ok = @($state.rows | Where-Object status -eq 'ok').Count
        $status.Text = "Exported $ok of $($state.rows.Count) - $($state.directory)"
        $selection = $list.SelectedIndex
        $list.SelectedIndex = -1
        $list.SelectedIndex = [Math]::Max(0, $selection)
    } else { $status.Text = "Processing failed (exit $($state.process.ExitCode))." }
    $state.process.Dispose()
    $state.process = $null
})
Add-Button 'Process and export' {
    if (!$state.files.Count -or !$state.preset) {
        $status.Text = 'Choose images and a JSON preset first.'
        return
    }
    $picker = New-Object Windows.Forms.FolderBrowserDialog
    if ($picker.ShowDialog($form) -ne 'OK') { $picker.Dispose(); return }
    $state.directory = Join-Path $picker.SelectedPath ('image-processing-' + [Guid]::NewGuid().ToString('N'))
    $picker.Dispose()
    $argsForCli = @('--preset', $state.preset, '--output', $state.directory) + $state.files
    $commandLine = ($argsForCli | ForEach-Object { '"' + $_ + '"' }) -join ' '
    try {
        $state.process = Start-Process -FilePath $Cli -ArgumentList $commandLine -WindowStyle Hidden -PassThru -ErrorAction Stop
        $bar.Enabled = $false
        $list.Enabled = $false
        $status.Text = "Processing $($state.files.Count) images..."
        $timer.Start()
    } catch { $status.Text = 'Could not launch the offline processor.' }
}
$form.add_FormClosing({
    param($sender, $event)
    if ($state.process -and !$state.process.HasExited) {
        $status.Text = 'Wait for the active batch to finish before closing.'
        $event.Cancel = $true
    }
})
[void]$form.ShowDialog()
foreach ($box in $views) { if ($box.Image) { $box.Image.Dispose() } }
$timer.Dispose()
$form.Dispose()
