# Draws the TV banner, app icon and desktop icon.
Add-Type -AssemblyName System.Drawing
$root = Split-Path $PSScriptRoot
$res = Join-Path $root 'app\res\drawable-nodpi'
$green = [Drawing.Color]::FromArgb(16, 35, 26); $gold = [Drawing.Color]::FromArgb(217, 164, 65)
$chalk = [Drawing.Color]::FromArgb(244, 241, 232); $red = [Drawing.Color]::FromArgb(190, 45, 40)

function New-Canvas($w, $h) {
    $b = New-Object Drawing.Bitmap $w, $h
    $g = [Drawing.Graphics]::FromImage($b)
    $g.SmoothingMode = 'AntiAlias'; $g.TextRenderingHint = 'AntiAliasGridFit'; $g.Clear($green)
    return $b, $g
}
function Add-Ball($g, $x, $y, $d) {
    $g.FillEllipse((New-Object Drawing.SolidBrush $chalk), $x, $y, $d, $d)
    $clip = New-Object Drawing.Drawing2D.GraphicsPath; $clip.AddEllipse($x, $y, $d, $d); $g.SetClip($clip)
    $pen = New-Object Drawing.Pen $red, ($d * 0.035)
    foreach ($side in -1, 1) {
        $cx = $x + $d / 2 + $side * $d * 0.72; $cy = $y + $d / 2; $r = $d * 0.5
        $g.DrawEllipse($pen, $cx - $r, $cy - $r, 2 * $r, 2 * $r)
        for ($a = -50; $a -le 50; $a += 14) {
            $t = [Math]::PI * $a / 180
            $px = $cx - $side * $r * [Math]::Cos($t); $py = $cy + $r * [Math]::Sin($t); $s = $d * 0.055
            $g.DrawLine($pen, $px - $s, $py - $s * 0.5, $px + $s, $py + $s * 0.5)
        }
    }
    $g.ResetClip()
}
$b, $g = New-Canvas 640 360
Add-Ball $g 40 90 180
$big = New-Object Drawing.Font 'Segoe UI', 46, ([Drawing.FontStyle]::Bold), ([Drawing.GraphicsUnit]::Pixel)
$num = New-Object Drawing.Font 'Segoe UI', 96, ([Drawing.FontStyle]::Bold), ([Drawing.GraphicsUnit]::Pixel)
$g.DrawString("COLLEGE`nBASEBALL", $big, (New-Object Drawing.SolidBrush $chalk), 245, 62)
$g.DrawString('24/7', $num, (New-Object Drawing.SolidBrush $gold), 236, 172)
$g.FillRectangle((New-Object Drawing.SolidBrush $gold), 0, 348, 640, 12)
$b.Save((Join-Path $res 'banner.png'), [Drawing.Imaging.ImageFormat]::Png)

$b, $g = New-Canvas 256 256
Add-Ball $g 28 28 200
$b.Save((Join-Path $res 'icon.png'), [Drawing.Imaging.ImageFormat]::Png)
# An .ico file can simply wrap a PNG.
$png = [IO.File]::ReadAllBytes((Join-Path $res 'icon.png'))
$ico = [byte[]](0,0,1,0,1,0,0,0,0,0,1,0,32,0) + [BitConverter]::GetBytes([int]$png.Length) + [BitConverter]::GetBytes([int]22) + $png
[IO.File]::WriteAllBytes((Join-Path $root 'desktop\icon.ico'), $ico)
