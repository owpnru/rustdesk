# Renders every branded icon into owpn/assets, mirroring the repository layout.
# The geometry is the OWPN favicon.svg (64x64 grid). Run from the repository root:
#   powershell -File owpn/make-icons.ps1 -Logo <folder with favicon.svg and logo-*@2x.webp>
param([Parameter(Mandatory)][string]$Logo)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing, PresentationCore, WindowsBase
$out = Join-Path (Get-Location) 'owpn\assets'

function Get-OutPath($rel) {
  $p = Join-Path $out $rel
  [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($p)) | Out-Null
  $p
}
function Get-Rgb($hex, $alpha = 255) {
  [Drawing.Color]::FromArgb($alpha, [Drawing.ColorTranslator]::FromHtml($hex))
}
function New-RoundRect($x, $y, $w, $r) {
  $p = New-Object Drawing.Drawing2D.GraphicsPath
  $d = 2 * $r
  $p.AddArc($x, $y, $d, $d, 180, 90)
  $p.AddArc($x + $w - $d, $y, $d, $d, 270, 90)
  $p.AddArc($x + $w - $d, $y + $w - $d, $d, $d, 0, 90)
  $p.AddArc($x, $y + $w - $d, $d, $d, 90, 90)
  $p.CloseFigure()
  $p
}
# $scale: logo size relative to the canvas. $style: full | glyph | mono
function New-Logo([int]$size, [double]$scale, [string]$style, [string]$mono = '#ffffff') {
  $bmp = New-Object Drawing.Bitmap $size, $size, ([Drawing.Imaging.PixelFormat]::Format32bppArgb)
  $g = [Drawing.Graphics]::FromImage($bmp)
  $g.SmoothingMode = 'AntiAlias'
  $g.PixelOffsetMode = 'HighQuality'
  $k = $size * $scale / 64
  $o = $size * (1 - $scale) / 2
  $g.TranslateTransform($o, $o)
  $g.ScaleTransform($k, $k)
  if ($style -eq 'full') {
    $g.FillPath((New-Object Drawing.SolidBrush (Get-Rgb '#111317')), (New-RoundRect 0 0 64 16))
    $b = New-Object Drawing.Drawing2D.LinearGradientBrush (New-Object Drawing.PointF 2, 2), (New-Object Drawing.PointF 62, 62), (Get-Rgb '#ff9900' 153), (Get-Rgb '#ff5500' 26)
    $b.WrapMode = 'TileFlipXY'
    $g.DrawPath((New-Object Drawing.Pen $b, 2), (New-RoundRect 2 2 60 14))
  } else {
    # The glyph spans x 9..55.5; center it when it stands alone
    $g.TranslateTransform(-0.25, 0)
  }
  $ring = New-Object Drawing.Drawing2D.GraphicsPath
  $ring.AddBezier(12, 20, 12, 15, 16, 12, 22, 12)
  $ring.AddLine(22, 12, 28, 12)
  $ring.AddBezier(28, 12, 34, 12, 38, 15, 38, 20)
  $ring.AddLine(38, 20, 38, 44)
  $ring.AddBezier(38, 44, 38, 49, 34, 52, 28, 52)
  $ring.AddLine(28, 52, 22, 52)
  $ring.AddBezier(22, 52, 16, 52, 12, 49, 12, 44)
  $ring.CloseFigure()
  $vee = [Drawing.PointF[]]@((New-Object Drawing.PointF 34, 14), (New-Object Drawing.PointF 42, 50), (New-Object Drawing.PointF 52, 14))
  if ($style -eq 'mono') {
    $ringBrush = New-Object Drawing.SolidBrush (Get-Rgb $mono)
    $veeBrush = $ringBrush
  } else {
    $ringBrush = New-Object Drawing.SolidBrush (Get-Rgb '#ffffff')
    # SVG pads the gradient outside y 14..50; GDI+ repeats it, so spell the padding out
    $veeBrush = New-Object Drawing.Drawing2D.LinearGradientBrush (New-Object Drawing.PointF 0, 4), (New-Object Drawing.PointF 0, 60), (Get-Rgb '#ff9900'), (Get-Rgb '#ff5500')
    $blend = New-Object Drawing.Drawing2D.ColorBlend 4
    $blend.Colors = [Drawing.Color[]]@((Get-Rgb '#ff9900'), (Get-Rgb '#ff9900'), (Get-Rgb '#ff5500'), (Get-Rgb '#ff5500'))
    $blend.Positions = [single[]]@(0, (10 / 56), (46 / 56), 1)
    $veeBrush.InterpolationColors = $blend
  }
  $g.DrawPath((New-Object Drawing.Pen $ringBrush, 6), $ring)
  $pen = New-Object Drawing.Pen $veeBrush, 7
  $pen.StartCap = 'Round'; $pen.EndCap = 'Round'; $pen.LineJoin = 'Round'
  if ($style -eq 'mono') {
    # One color would merge both letters: cut a gap around the V first
    $g.CompositingMode = 'SourceCopy'
    $cut = New-Object Drawing.Pen ([Drawing.Color]::Transparent), 11
    $cut.StartCap = 'Round'; $cut.EndCap = 'Round'; $cut.LineJoin = 'Round'
    $g.DrawLines($cut, $vee)
    $g.CompositingMode = 'SourceOver'
  }
  $g.DrawLines($pen, $vee)
  $g.Dispose()
  $bmp
}
function Get-PngBytes($bmp) {
  $m = New-Object IO.MemoryStream
  $bmp.Save($m, [Drawing.Imaging.ImageFormat]::Png)
  , $m.ToArray()
}
function Save-Png($rel, $size, $scale, $style, $mono = '#ffffff') {
  [IO.File]::WriteAllBytes((Get-OutPath $rel), (Get-PngBytes (New-Logo $size $scale $style $mono)))
}
# 32-bit DIB with an empty AND mask: what every ICO reader accepts for small sizes
function Get-DibBytes($bmp) {
  $s = $bmp.Width
  $m = New-Object IO.MemoryStream
  $w = New-Object IO.BinaryWriter $m
  $w.Write([int]40); $w.Write([int]$s); $w.Write([int](2 * $s)); $w.Write([int16]1); $w.Write([int16]32)
  $w.Write([int]0); $w.Write([int]($s * $s * 4)); 1..4 | ForEach-Object { $w.Write([int]0) }
  $data = $bmp.LockBits((New-Object Drawing.Rectangle 0, 0, $s, $s), 'ReadOnly', 'Format32bppArgb')
  $row = New-Object byte[] ($s * 4)
  for ($y = $s - 1; $y -ge 0; $y--) {
    [Runtime.InteropServices.Marshal]::Copy([IntPtr]($data.Scan0.ToInt64() + $y * $data.Stride), $row, 0, $row.Length)
    $w.Write($row)
  }
  $bmp.UnlockBits($data)
  $w.Write((New-Object byte[] ([int][Math]::Ceiling($s / 32) * 4 * $s)))
  , $m.ToArray()
}
function Save-Ico($rel, [int[]]$sizes) {
  $blobs = @($sizes | ForEach-Object {
      $b = New-Logo $_ 1 'full'
      , $(if ($_ -ge 256) { Get-PngBytes $b } else { Get-DibBytes $b })
    })
  $m = New-Object IO.MemoryStream
  $w = New-Object IO.BinaryWriter $m
  $w.Write([int16]0); $w.Write([int16]1); $w.Write([int16]$sizes.Count)
  $off = 6 + 16 * $sizes.Count
  for ($i = 0; $i -lt $sizes.Count; $i++) {
    $d = [byte]($sizes[$i] % 256)
    $w.Write($d); $w.Write($d); $w.Write([int16]0); $w.Write([int16]1); $w.Write([int16]32)
    $w.Write([int]$blobs[$i].Length); $w.Write([int]$off)
    $off += $blobs[$i].Length
  }
  foreach ($b in $blobs) { $w.Write([byte[]]$b) }
  [IO.File]::WriteAllBytes((Get-OutPath $rel), $m.ToArray())
}
function Write-BigEndian($w, [int]$v) { $b = [BitConverter]::GetBytes($v); [Array]::Reverse($b); $w.Write($b) }
function Save-Icns($rel) {
  $m = New-Object IO.MemoryStream
  $w = New-Object IO.BinaryWriter $m
  foreach ($e in @(@('ic11', 32), @('ic12', 64), @('ic07', 128), @('ic13', 256), @('ic08', 256), @('ic14', 512), @('ic09', 512), @('ic10', 1024))) {
    $png = Get-PngBytes (New-Logo $e[1] 0.8047 'full')
    $w.Write([Text.Encoding]::ASCII.GetBytes($e[0])); Write-BigEndian $w ($png.Length + 8); $w.Write([byte[]]$png)
  }
  $body = $m.ToArray()
  $f = New-Object IO.MemoryStream
  $w = New-Object IO.BinaryWriter $f
  $w.Write([Text.Encoding]::ASCII.GetBytes('icns')); Write-BigEndian $w ($body.Length + 8); $w.Write($body)
  [IO.File]::WriteAllBytes((Get-OutPath $rel), $f.ToArray())
}

# Desktop
Save-Png 'res/icon.png' 1024 1 'full'
Save-Png 'res/mac-icon.png' 1024 0.8047 'full'
Save-Png 'res/32x32.png' 32 1 'full'
Save-Png 'res/128x128.png' 128 1 'full'
Save-Png 'res/128x128@2x.png' 256 1 'full'
Save-Png 'res/mac-tray-dark-x2.png' 60 1 'mono' '#000000'
Save-Png 'res/mac-tray-light-x2.png' 48 1 'mono' '#ffffff'
$sizes = 16, 20, 24, 32, 40, 48, 64, 96, 128, 256
Save-Ico 'res/icon.ico' $sizes
Save-Ico 'res/tray-icon.ico' @(32)
Save-Ico 'flutter/windows/runner/resources/app_icon.ico' $sizes
Save-Ico 'flutter/assets/icon.ico' $sizes
Save-Icns 'flutter/macos/Runner/AppIcon.icns'
# In-app
Save-Png 'flutter/assets/icon.png' 256 1 'full'
foreach ($rel in 'flutter/assets/icon.svg', 'res/scalable.svg', 'res/logo.svg') {
  Copy-Item (Join-Path $Logo 'favicon.svg') (Get-OutPath $rel) -Force
}
foreach ($t in 'light', 'dark') {
  $s = [IO.File]::OpenRead((Resolve-Path (Join-Path $Logo "logo-$t@2x.webp")))
  $frame = [Windows.Media.Imaging.BitmapDecoder]::Create($s, 'PreservePixelFormat', 'OnLoad').Frames[0]
  $s.Close()
  $enc = New-Object Windows.Media.Imaging.PngBitmapEncoder
  $enc.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($frame))
  $f = [IO.File]::Create((Get-OutPath "flutter/assets/logo_$t.png")); $enc.Save($f); $f.Close()
}
# Android
$dpi = [ordered]@{ mdpi = 1; hdpi = 1.5; xhdpi = 2; xxhdpi = 3; xxxhdpi = 4 }
foreach ($d in $dpi.Keys) {
  $m = "flutter/android/app/src/main/res/mipmap-$d"; $k = $dpi[$d]
  Save-Png "$m/ic_launcher.png" (48 * $k) 1 'full'
  Save-Png "$m/ic_launcher_round.png" (48 * $k) 1 'full'
  Save-Png "$m/ic_launcher_foreground.png" (108 * $k) 0.62 'glyph'
  Save-Png "$m/ic_stat_logo.png" (24 * $k) 1 'mono'
}
"done: $((Get-ChildItem $out -Recurse -File).Count) files"
