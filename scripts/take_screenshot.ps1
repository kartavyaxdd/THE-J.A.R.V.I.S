Add-Type -AssemblyName System.Windows.Forms, System.Drawing

$projectRoot = Split-Path -Parent $PSScriptRoot
$outputDir = Join-Path $projectRoot "runtime\\screenshots"
if (-not (Test-Path $outputDir)) {
    New-Item -ItemType Directory -Path $outputDir -Force | Out-Null
}

$screen = [System.Windows.Forms.Screen]::PrimaryScreen
$top = $screen.Bounds.Top
$left = $screen.Bounds.Left
$width = $screen.Bounds.Width
$height = $screen.Bounds.Height
$bitmap = New-Object System.Drawing.Bitmap($width, $height)
$target = [System.Drawing.Graphics]::FromImage($bitmap)
$target.CopyFromScreen($left, $top, 0, 0, $bitmap.Size)
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$outputPath = Join-Path $outputDir "screen-$timestamp.png"
$bitmap.Save($outputPath)
$target.Dispose()
$bitmap.Dispose()
Write-Host "Screenshot saved to $outputPath"
