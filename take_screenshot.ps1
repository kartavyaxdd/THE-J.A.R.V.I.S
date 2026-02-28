Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$screen = [System.Windows.Forms.Screen]::PrimaryScreen
$top    = $screen.Bounds.Top
$left   = $screen.Bounds.Left
$width  = $screen.Bounds.Width
$height = $screen.Bounds.Height
$bitmap = New-Object System.Drawing.Bitmap($width, $height)
$target = [System.Drawing.Graphics]::FromImage($bitmap)
$target.CopyFromScreen($left, $top, 0, 0, $bitmap.Size)
$bitmap.Save("test_screen.png")
$target.Dispose()
$bitmap.Dispose()
write-host "Screenshot saved to test_screen.png"
