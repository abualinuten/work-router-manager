# شاشة QR المحل — برنامج صغير للحاسبة يعرض QR شبكة الضيوف في زاوية الشاشة.
# يستقبل الرمز من تطبيق «مدير راوتر العمل» على الهاتف عبر واي فاي المحل (منفذ 8799).
# لا يحتاج تثبيت شيء: يعمل بـ PowerShell الموجود في ويندوز 10.

$ErrorActionPreference = 'Stop'
$PORT = 8799

# ---------- منطق بلا واجهة (يُختبر وحده) ----------
function New-Token { return (Get-Random -Minimum 10000 -Maximum 99999).ToString() }

function Test-QrRows($rows) {
    if ($null -eq $rows) { return $false }
    $rows = @($rows)
    $n = $rows.Count
    if ($n -lt 21 -or $n -gt 177) { return $false }
    foreach ($r in $rows) {
        $s = [string]$r
        if ($s.Length -ne $n -or $s -notmatch '^[01]+$') { return $false }
    }
    return $true
}

# يرجع @{code; text; data} — data موجودة عند وصول رمز صحيح
function Invoke-ShopRequest([string]$method, [string]$path, [string]$body, [string]$token) {
    if ($method -eq 'GET' -and $path -like '/ping*') { return @{ code = 200; text = 'ok' } }
    if ($method -ne 'POST' -or $path -notlike '/qr*') { return @{ code = 404; text = 'not found' } }
    $t = ''
    if ($path -match '[?&]t=([0-9]+)') { $t = $Matches[1] }
    if ($t -ne $token) { return @{ code = 403; text = 'bad token' } }
    try { $d = $body | ConvertFrom-Json } catch { return @{ code = 400; text = 'bad json' } }
    if (-not $d.ssid -or -not (Test-QrRows $d.qr)) { return @{ code = 400; text = 'bad qr' } }
    return @{ code = 200; text = 'ok'; data = @{ ssid = [string]$d.ssid; qr = @($d.qr | ForEach-Object { [string]$_ }) } }
}

function Read-HttpRequest($client) {
    $client.ReceiveTimeout = 3000
    $st = $client.GetStream()
    $buf = New-Object byte[] 65536
    $ms = New-Object System.IO.MemoryStream
    $headEnd = -1
    $len = 0
    while ($true) {
        $n = $st.Read($buf, 0, $buf.Length)
        if ($n -le 0) { break }
        $ms.Write($buf, 0, $n)
        $all = $ms.ToArray()
        if ($headEnd -lt 0) {
            for ($i = 0; $i -le $all.Length - 4; $i++) {
                if ($all[$i] -eq 13 -and $all[$i + 1] -eq 10 -and $all[$i + 2] -eq 13 -and $all[$i + 3] -eq 10) { $headEnd = $i + 4; break }
            }
            if ($headEnd -ge 0) {
                $head = [System.Text.Encoding]::ASCII.GetString($all, 0, $headEnd)
                if ($head -match '(?im)^Content-Length:\s*(\d+)') { $len = [int]$Matches[1] }
            }
        }
        if ($headEnd -ge 0 -and $all.Length -ge $headEnd + $len) { break }
        if ($all.Length -gt 1048576) { break }
    }
    $all = $ms.ToArray()
    if ($headEnd -lt 0) { return $null }
    $head = [System.Text.Encoding]::ASCII.GetString($all, 0, $headEnd)
    $first = ($head -split "`r`n")[0] -split ' '
    $body = ''
    if ($len -gt 0) { $body = [System.Text.Encoding]::UTF8.GetString($all, $headEnd, [Math]::Min($len, $all.Length - $headEnd)) }
    return @{ method = $first[0]; path = $first[1]; body = $body; stream = $st }
}

function Send-HttpResponse($st, [int]$code, [string]$text) {
    $b = [System.Text.Encoding]::UTF8.GetBytes($text)
    $reason = @{ 200 = 'OK'; 400 = 'Bad Request'; 403 = 'Forbidden'; 404 = 'Not Found' }[$code]
    $h = "HTTP/1.1 $code $reason`r`nContent-Type: text/plain; charset=utf-8`r`nContent-Length: $($b.Length)`r`nConnection: close`r`n`r`n"
    $hb = [System.Text.Encoding]::ASCII.GetBytes($h)
    $st.Write($hb, 0, $hb.Length)
    $st.Write($b, 0, $b.Length)
    $st.Flush()
}

function Get-WifiIP {
    $best = $null
    foreach ($n in [System.Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces()) {
        if ($n.OperationalStatus -ne 'Up' -or $n.NetworkInterfaceType -eq 'Loopback') { continue }
        foreach ($a in $n.GetIPProperties().UnicastAddresses) {
            if ($a.Address.AddressFamily -ne 'InterNetwork') { continue }
            $ip = $a.Address.ToString()
            if ($ip.StartsWith('169.254.')) { continue }
            if ($n.NetworkInterfaceType -eq 'Wireless80211') { return $ip }
            if (-not $best) { $best = $ip }
        }
    }
    return $best
}

if ($env:SHOPQR_TEST) { return }   # للاختبار: تحميل الدوال فقط

# ---------- البرنامج ----------
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$created = $false
$mutex = New-Object System.Threading.Mutex($true, 'Local\ShopQR_RouterManager', [ref]$created)
if (-not $created) { exit }

$Dir = Join-Path $env:APPDATA 'ShopQR'
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
$CfgPath = Join-Path $Dir 'settings.json'
$State = @{ token = ''; ssid = ''; qr = @(); visible = $true; x = -1; y = -1 }
if (Test-Path $CfgPath) {
    try {
        $c = Get-Content $CfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($k in @('token', 'ssid', 'visible', 'x', 'y')) { if ($null -ne $c.$k) { $State[$k] = $c.$k } }
        if (Test-QrRows $c.qr) { $State.qr = @($c.qr | ForEach-Object { [string]$_ }) }
    } catch {}
}
if (-not $State.token) { $State.token = New-Token }
function Save-State { [pscustomobject]$State | ConvertTo-Json -Depth 4 | Set-Content -Path $CfgPath -Encoding UTF8 }
Save-State

function Get-PairCode { $ip = Get-WifiIP; if (-not $ip) { return '' }; return ($ip.Split('.')[3] + '-' + $State.token) }

function New-QrBitmap($rows, [int]$px) {
    $n = $rows.Count; $q = 2
    $size = ($n + 2 * $q) * $px
    $bmp = New-Object System.Drawing.Bitmap $size, $size
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.Clear([System.Drawing.Color]::White)
    $br = [System.Drawing.Brushes]::Black
    for ($y = 0; $y -lt $n; $y++) {
        $row = [string]$rows[$y]
        for ($x = 0; $x -lt $n; $x++) {
            if ($row[$x] -eq [char]'1') { $g.FillRectangle($br, ($x + $q) * $px, ($y + $q) * $px, $px, $px) }
        }
    }
    $g.Dispose()
    return $bmp
}

$font = New-Object System.Drawing.Font('Segoe UI', 9)
$fontBig = New-Object System.Drawing.Font('Segoe UI', 16, [System.Drawing.FontStyle]::Bold)

# النافذة الصغيرة في الزاوية
$small = New-Object System.Windows.Forms.Form
$small.FormBorderStyle = 'None'
$small.TopMost = $true
$small.ShowInTaskbar = $false
$small.StartPosition = 'Manual'
$small.BackColor = [System.Drawing.Color]::White
$small.Size = New-Object System.Drawing.Size(170, 205)
$small.RightToLeft = 'Yes'
$pic = New-Object System.Windows.Forms.PictureBox
$pic.Dock = 'Top'; $pic.Height = 165; $pic.SizeMode = 'Zoom'
$lbl = New-Object System.Windows.Forms.Label
$lbl.Dock = 'Fill'; $lbl.TextAlign = 'MiddleCenter'; $lbl.Font = $font
$small.Controls.Add($lbl); $small.Controls.Add($pic)
$wa = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
if ($State.x -lt 0 -or $State.x -gt $wa.Right - 50 -or $State.y -lt 0 -or $State.y -gt $wa.Bottom - 50) {
    $State.x = $wa.Right - $small.Width - 12; $State.y = $wa.Top + 12
}
$small.Location = New-Object System.Drawing.Point([int]$State.x, [int]$State.y)

# السحب لتحريك النافذة
$script:dragging = $false; $script:dx = 0; $script:dy = 0
$down = { param($s, $e) if ($e.Button -eq 'Left') { $script:dragging = $true; $p = [System.Windows.Forms.Cursor]::Position; $script:dx = $p.X - $small.Left; $script:dy = $p.Y - $small.Top } }
$move = { param($s, $e) if ($script:dragging) { $p = [System.Windows.Forms.Cursor]::Position; $small.Location = New-Object System.Drawing.Point(($p.X - $script:dx), ($p.Y - $script:dy)) } }
$up = { param($s, $e) if ($script:dragging) { $script:dragging = $false; $State.x = $small.Left; $State.y = $small.Top; Save-State } }
foreach ($ctl in @($small, $pic, $lbl)) { $ctl.Add_MouseDown($down); $ctl.Add_MouseMove($move); $ctl.Add_MouseUp($up) }

# النافذة الكبيرة (دبل كلك)
function Show-Big {
    if ($State.qr.Count -eq 0) { Show-Pair; return }
    $f = New-Object System.Windows.Forms.Form
    $side = [int]([Math]::Min($wa.Width, $wa.Height) * 0.8)
    $f.Size = New-Object System.Drawing.Size($side, ($side + 70))
    $f.StartPosition = 'CenterScreen'; $f.TopMost = $true; $f.BackColor = [System.Drawing.Color]::White
    $f.FormBorderStyle = 'FixedToolWindow'; $f.Text = 'QR شبكة الضيوف'; $f.KeyPreview = $true; $f.RightToLeft = 'Yes'
    $bp = New-Object System.Windows.Forms.PictureBox
    $bp.Dock = 'Fill'; $bp.SizeMode = 'Zoom'; $bp.Image = New-QrBitmap $State.qr 12
    $bl = New-Object System.Windows.Forms.Label
    $bl.Dock = 'Bottom'; $bl.Height = 60; $bl.TextAlign = 'MiddleCenter'; $bl.Font = $fontBig
    $bl.Text = 'صوّر الرمز بالكاميرا للاتصال بـ «' + $State.ssid + '»'
    $f.Controls.Add($bp); $f.Controls.Add($bl)
    $f.Add_KeyDown({ param($s, $e) if ($e.KeyCode -eq 'Escape') { $s.Close() } })
    $bp.Add_Click({ param($s, $e) $s.FindForm().Close() })
    $f.Show()
}

function Show-Pair {
    $code = Get-PairCode
    [System.Windows.Forms.MessageBox]::Show(
        "رمز الربط: $code`n`nفي تطبيق مدير راوتر العمل: الزبائن ← الحاسبة ← اكتب الرمز ← ربط.`nالهاتف والحاسبة لازم يكونون على واي فاي المحل نفسه.",
        'ربط الحاسبة بالتطبيق', 'OK', 'Information') | Out-Null
}

function Update-View {
    if ($State.qr.Count -gt 0) {
        $pic.Visible = $true
        if ($pic.Image) { $pic.Image.Dispose() }
        $pic.Image = New-QrBitmap $State.qr 4
        $lbl.Text = $State.ssid + "`nدبل كلك للتكبير"
        $small.Height = 205
    } else {
        $pic.Visible = $false
        $lbl.Text = "اربطني بالتطبيق`nرمز الربط:`n" + (Get-PairCode) + "`n(الزبائن ← الحاسبة)"
        $small.Height = 110
    }
}
foreach ($ctl in @($small, $pic, $lbl)) { $ctl.Add_DoubleClick({ Show-Big }) }

# أيقونة جنب الساعة
$tray = New-Object System.Windows.Forms.NotifyIcon
$tray.Icon = [System.Drawing.SystemIcons]::Information
$tray.Text = 'QR المحل'
$menu = New-Object System.Windows.Forms.ContextMenuStrip
$miShow = $menu.Items.Add('إظهار / إخفاء الـQR')
$miBig = $menu.Items.Add('تكبير الـQR')
$miPair = $menu.Items.Add('رمز الربط بالتطبيق')
$miStart = New-Object System.Windows.Forms.ToolStripMenuItem('تشغيل مع ويندوز')
$menu.Items.Add($miStart) | Out-Null
$menu.Items.Add('-') | Out-Null
$miExit = $menu.Items.Add('خروج')
$menu.RightToLeft = 'Yes'
$tray.ContextMenuStrip = $menu
$tray.Visible = $true

function Set-Shown([bool]$v) { $State.visible = $v; if ($v) { $small.Show() } else { $small.Hide() }; Save-State }
$miShow.Add_Click({ Set-Shown (-not $small.Visible) })
$tray.Add_DoubleClick({ Set-Shown (-not $small.Visible) })
$miBig.Add_Click({ Show-Big })
$miPair.Add_Click({ Show-Pair })

$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'ShopQR.lnk'
$miStart.Checked = (Test-Path $lnk)
$miStart.Add_Click({
    if (Test-Path $lnk) { Remove-Item $lnk -Force; $miStart.Checked = $false }
    else {
        $ws = New-Object -ComObject WScript.Shell
        $sc = $ws.CreateShortcut($lnk)
        $sc.TargetPath = Join-Path $env:WINDIR 'System32\wscript.exe'
        $sc.Arguments = '"' + (Join-Path $PSScriptRoot 'Start-ShopQR.vbs') + '"'
        $sc.WorkingDirectory = $PSScriptRoot
        $sc.Save()
        $miStart.Checked = $true
    }
})

# الاستقبال من الهاتف
$listener = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Any, $PORT)
try { $listener.Start() } catch {
    [System.Windows.Forms.MessageBox]::Show("المنفذ $PORT مستعمل. ربما البرنامج يعمل أصلاً.", 'QR المحل') | Out-Null
}
$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 300
$timer.Add_Tick({
    try {
        while ($listener.Pending()) {
            $client = $listener.AcceptTcpClient()
            try {
                $req = Read-HttpRequest $client
                if ($req) {
                    $res = Invoke-ShopRequest $req.method $req.path $req.body $State.token
                    Send-HttpResponse $req.stream $res.code $res.text
                    if ($res.data) {
                        $State.ssid = $res.data.ssid; $State.qr = $res.data.qr; Save-State; Update-View
                        if (-not $small.Visible) { Set-Shown $true }
                        $tray.ShowBalloonTip(3000, 'QR المحل', 'وصل QR جديد لشبكة «' + $State.ssid + '»', 'Info')
                    }
                }
            } catch {} finally { $client.Close() }
        }
    } catch {}
})
$timer.Start()

$ctx = New-Object System.Windows.Forms.ApplicationContext
$miExit.Add_Click({
    $timer.Stop(); try { $listener.Stop() } catch {}
    $tray.Visible = $false; $tray.Dispose(); $small.Close(); $ctx.ExitThread()
})
Update-View
if ($State.visible) { $small.Show() }
[System.Windows.Forms.Application]::Run($ctx)
