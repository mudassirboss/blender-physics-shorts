# Finishes any Short: frames + sound + captions -> <folder>\short.mp4, at YouTube's loudness (-14 LUFS).
# Run:  powershell -File lib\make_short.ps1 -Folder examples\pendulum-wave
# ffmpeg is taken from -Ffmpeg, then the FFMPEG environment variable, then PATH.
# The folder needs frames\frame_####.png, sound.wav and captions.json:
#   { "captions": [ { "lines": ["First line", "Second line"], "from": 0.2, "to": 3.0 }, ... ] }
# A caption may also set "y" (top of its first line, as a fraction of the height; default 0.08) and "size" (74).
# "trim": seconds to cut from the start (a slow opening). Caption and counter "from" times are in the trimmed video.
# "length": seconds to keep after the trim (cuts a slow ending); the sound fades out over the last 0.4 s.
param([Parameter(Mandatory = $true)][string]$Folder, [string]$Ffmpeg = $env:FFMPEG)
if (-not $Ffmpeg) { $Ffmpeg = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source }
if (-not $Ffmpeg -or -not (Test-Path $Ffmpeg)) { "ffmpeg not found: install it, or pass -Ffmpeg C:\path\to\ffmpeg.exe"; exit 1 }
$dir = (Resolve-Path $Folder).Path
$font = "C\:/Windows/Fonts/seguibl.ttf"     # Segoe UI Black, part of Windows

function Caption([string[]]$lines, [double]$from, [double]$to, [double]$y = 0.08, [int]$size = 74) {
    # fades in and out; sits in the upper part of the frame, clear of the Shorts buttons and title
    $alpha = "if(lt(t,$from),0,if(lt(t,$($from + 0.3)),(t-$from)/0.3,if(lt(t,$($to - 0.3)),1,if(lt(t,$to),($to-t)/0.3,0))))"
    $parts = for ($i = 0; $i -lt $lines.Count; $i++) {
        $text = $lines[$i] -replace ':', '\:' -replace "'", ([char]0x2019)   # colons end options; quotes end text
        # expansion=none: the text is printed as it is, so % needs no escaping
        "drawtext=fontfile='$font':expansion=none:text='$text':fontsize=$($size):fontcolor=white:borderw=$([math]::Round($size / 12)):" +
            "bordercolor=black@0.55:x=(w-text_w)/2:y=h*$($y)+$([math]::Round($i * $size * 1.3)):alpha='$alpha'"
    }
    $parts -join ","
}

$spec = Get-Content "$dir\captions.json" -Raw -Encoding UTF8 | ConvertFrom-Json    # UTF-8: ° … and emoji survive
$skip = if ($null -ne $spec.trim) { [int][math]::Round([double]$spec.trim * 30) } else { 0 }   # whole frames
$trim = $skip / 30
$keep = if ($null -ne $spec.length) { [int][math]::Round([double]$spec.length * 30) } else { 0 }   # whole frames
# every caption line must fit the 1080 px frame with a margin: measure it in the real font first
Add-Type -AssemblyName System.Drawing
$measure = [System.Drawing.Graphics]::FromImage((New-Object System.Drawing.Bitmap 1, 1))
foreach ($c in $spec.captions) {
    $size = if ($null -ne $c.size) { [int]$c.size } else { 74 }
    $face = New-Object System.Drawing.Font("Segoe UI Black", [single]$size, [System.Drawing.GraphicsUnit]::Pixel)
    foreach ($line in $c.lines) {
        $w = 0.945 * $measure.MeasureString($line, $face).Width        # MeasureString pads by about 6 %
        if ($w -gt 1000) { "WARNING: caption line is about $([int]$w) px wide (over 1000 it touches the edges): $line" }
    }
}
$filter = ($spec.captions | ForEach-Object {
    $y = if ($null -ne $_.y) { [double]$_.y } else { 0.08 }
    $size = if ($null -ne $_.size) { [int]$_.size } else { 74 }
    Caption $_.lines $_.from $_.to $y $size
}) -join ","

# optional live counter: "counter": { "file": "counter.txt", "from": 2.4, "lines": [ { "y": 0.2, "size": 92 }, ... ] }
# The file has one row per frame: seconds, then each line's text, tab-separated. ffmpeg's sendcmd swaps the text.
if ($spec.counter) {
    $rows = Get-Content (Join-Path $dir $spec.counter.file) -Encoding UTF8 | Where-Object { $_ } | ForEach-Object { , ($_ -split "`t") }
    if ($skip) {
        # shift to the trimmed timeline; the row in effect at the cut becomes the one at 0 s
        $kept = @($rows | Where-Object { [double]$_[0] -ge $trim - 1e-6 })
        $before = @($rows | Where-Object { [double]$_[0] -lt $trim - 1e-6 })
        if ($before.Count) { $kept = , $before[-1] + $kept }
        $rows = foreach ($r in $kept) {
            $t = [math]::Max(0, [double]$r[0] - $trim)
            , (@($t.ToString("0.0000", [Globalization.CultureInfo]::InvariantCulture)) + $r[1..($r.Count - 1)])
        }
    }
    $n = @($spec.counter.lines).Count
    $cmds = foreach ($r in $rows) {
        "$($r[0]) " + ((0..($n - 1) | ForEach-Object { "drawtext@c$_ reinit 'text=$($r[$_ + 1])'" }) -join ", ") + ";"
    }
    [IO.File]::WriteAllLines("$dir\counter.cmd", [string[]]$cmds)
    $from = [double]$spec.counter.from
    $alpha = "if(lt(t,$from),0,min(1,(t-$from)/0.3))"
    $parts = @("sendcmd=f='$(("$dir\counter.cmd" -replace '\\', '/') -replace ':', '\:')'")
    $i = 0
    foreach ($line in $spec.counter.lines) {
        $parts += "drawtext@c$i=fontfile='$font':expansion=none:text='$($rows[0][$i + 1])':fontsize=$($line.size):fontcolor=white:" +
            "borderw=$([math]::Round($line.size / 12)):bordercolor=black@0.55:x=(w-text_w)/2:y=h*$($line.y):alpha='$alpha'"
        $i++
    }
    $filter = (@($parts -join ",") + @($filter) | Where-Object { $_ }) -join ","
}
if (-not $filter) { $filter = "null" }
$frames = Get-ChildItem "$dir\frames" -Filter "frame_*.png" | Sort-Object Name
$first = [int]($frames[0].BaseName -replace "frame_", "")

# loudness: one fixed gain to -14 LUFS (YouTube's level), so the dynamics stay natural. If that would push peaks
# past -2 dBFS (struck notes, a final crash), a brickwall limiter after the gain catches just those peaks, and
# the gain is corrected for the little loudness the limiter takes away.
function Get-Level([string]$chain) {
    $text = (& $ffmpeg -hide_banner -nostats -i "$dir\sound.wav" -af "$($chain)ebur128=peak=true" -f null - 2>&1 |
        ForEach-Object { "$_" }) -join "`n"
    @{ I = [double]([regex]::Matches($text, 'I:\s+(-?[\d.]+) LUFS') | Select-Object -Last 1).Groups[1].Value
       Peak = [double]([regex]::Matches($text, 'Peak:\s+(-?[\d.]+) dBFS') | Select-Object -Last 1).Groups[1].Value }
}
$limiter = "alimiter=limit=0.708:attack=1:release=80:level=0"           # 0.708 = -3 dBFS, room for peaks between samples
function Fit([string]$pre) {
    # the gain that lands at -14 LUFS through $pre, then (only if peaks need it) the limiter
    $m = Get-Level $pre
    $gain = -14 - $m.I
    if ($m.Peak + $gain -le -3) { return @{ Chain = "$($pre)volume=$([math]::Round($gain, 2))dB"; I = -14.0; Over = 0 } }
    foreach ($pass in 1, 2) {
        $after = Get-Level "$($pre)volume=$([math]::Round($gain, 2))dB,$limiter,"
        $gain += -14 - $after.I
    }
    $after = Get-Level "$($pre)volume=$([math]::Round($gain, 2))dB,$limiter,"
    @{ Chain = "$($pre)volume=$([math]::Round($gain, 2))dB,$limiter"; I = $after.I; Over = $m.Peak + $gain + 3 }
}
# a trimmed Short starts its sound at the cut, with a short fade so it doesn't click; a shortened one fades out
$inv = [Globalization.CultureInfo]::InvariantCulture
$cut = if ($skip) { "atrim=start=$($trim.ToString('0.0000', $inv)),asetpts=PTS-STARTPTS,afade=t=in:d=0.12," } else { "" }
if ($keep) {
    $end = $keep / 30
    $cut += "atrim=end=$($end.ToString('0.0000', $inv)),afade=t=out:st=$(($end - 0.4).ToString('0.0000', $inv)):d=0.4,"
}
$limitFrames = if ($keep) { @("-frames:v", $keep) } else { @() }
$fit = Fit $cut
if ($fit.I -lt -15) {
    # too peaky for the limiter alone (a big crash dominates the loudness): squeeze only the loud moments, 3:1 above -24 dB
    $fit = Fit "$($cut)acompressor=threshold=0.063:ratio=3:attack=10:release=250,"
    "compressed the loud moments 3:1 first"
}
$loud = $fit.Chain
if ($fit.Over -gt 0) { "loudness $([math]::Round($fit.I, 1)) LUFS; the limiter catches peaks up to $([math]::Round($fit.Over, 1)) dB over -3 dBFS" }
& $ffmpeg -hide_banner -loglevel error -y -framerate 30 -start_number ($first + $skip) -i "$dir\frames\frame_%04d.png" `
    -i "$dir\sound.wav" -vf $filter -af $loud -ar 48000 -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p `
    -c:a aac -b:a 192k @limitFrames -shortest -movflags +faststart "$dir\short.mp4"
$cutNote = if ($skip) { ", first $trim s cut" } else { "" }
$made = if ($keep) { [math]::Min($keep, $frames.Count - $skip) } else { $frames.Count - $skip }
if ($keep) { $cutNote += ", ending cut" }
if ($LASTEXITCODE -eq 0) { "made $dir\short.mp4 ($([math]::Round($made / 30, 1)) s$cutNote)" } else { "ffmpeg failed" }
