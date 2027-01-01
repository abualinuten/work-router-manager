# صنع مفتاح توقيع «مدير راوتر العمل» على حاسبتك.
# المفتاح وباسورده يبقون عندك فقط: تلصقهم بأسرار GitHub المخفية، ونسخة احتياطية تنحفظ بمجلد المستندات.

$ErrorActionPreference = 'Stop'
$REPO = 'abualinuten/work-router-manager'

function New-KeyPassword {
    $a = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789'
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $b = New-Object byte[] 28
    $rng.GetBytes($b)
    return -join ($b | ForEach-Object { $a[$_ % $a.Length] })
}

# يرجع بايتات ملف PKCS12 (pfx) فيه مفتاح RSA وشهادة صالحة 30 سنة
function New-SigningPfx([string]$password) {
    $rsa = [System.Security.Cryptography.RSA]::Create(3072)
    $dn = New-Object System.Security.Cryptography.X509Certificates.X500DistinguishedName('CN=Work Router Manager')
    $req = New-Object System.Security.Cryptography.X509Certificates.CertificateRequest($dn, $rsa,
        [System.Security.Cryptography.HashAlgorithmName]::SHA256, [System.Security.Cryptography.RSASignaturePadding]::Pkcs1)
    $now = [DateTimeOffset]::UtcNow.AddDays(-1)
    $cert = $req.CreateSelfSigned($now, $now.AddYears(30))
    try { $cert.FriendlyName = 'wr' } catch {}
    return $cert.Export([System.Security.Cryptography.X509Certificates.X509ContentType]::Pfx, $password)
}

if ($env:WRKEY_TEST) { return }

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$docs = [Environment]::GetFolderPath('MyDocuments')
$dir = Join-Path $docs 'مفتاح مدير راوتر العمل'
$ksPath = Join-Path $dir 'work-router-manager.p12'
$pwPath = Join-Path $dir 'باسورد المفتاح.txt'

if (Test-Path $ksPath) {
    # موجود من قبل: نستعمله نفسه، حتى تبقى التحديثات تتنصّب فوق التطبيق
    $pw = (Get-Content $pwPath -Raw -Encoding UTF8).Trim()
    $bytes = [System.IO.File]::ReadAllBytes($ksPath)
    $note = 'المفتاح موجود من قبل بحاسبتك، فاستعملته نفسه.'
} else {
    $pw = New-KeyPassword
    $bytes = New-SigningPfx $pw
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    [System.IO.File]::WriteAllBytes($ksPath, $bytes)
    Set-Content -Path $pwPath -Value $pw -Encoding UTF8
    $note = 'انسوّى مفتاح جديد، ونسخة احتياطية منه انحفظت بالمستندات ← «مفتاح مدير راوتر العمل». لا تمسحها ولا تعطيها لأحد.'
}
$b64 = [Convert]::ToBase64String($bytes)

$f = New-Object System.Windows.Forms.Form
$f.Text = 'مفتاح توقيع مدير راوتر العمل'
$f.RightToLeft = 'Yes'; $f.RightToLeftLayout = $true
$f.Size = New-Object System.Drawing.Size(560, 470)
$f.StartPosition = 'CenterScreen'; $f.FormBorderStyle = 'FixedDialog'; $f.MaximizeBox = $false
$font = New-Object System.Drawing.Font('Segoe UI', 10)
$f.Font = $font

$lbl = New-Object System.Windows.Forms.Label
$lbl.Location = New-Object System.Drawing.Point(16, 12); $lbl.Size = New-Object System.Drawing.Size(510, 200)
$lbl.Text = $note + "`r`n`r`n" +
    "الخطوات (مرة وحدة بس):`r`n" +
    "1) اضغط «افتح صفحة GitHub» وسجّل دخول إذا طلب.`r`n" +
    "2) بالاسم Name اكتب:  SIGN_PASSWORD   ثم اضغط «نسخ الباسورد» والصقه بـ Secret، واضغط Add secret.`r`n" +
    "3) اضغط New repository secret مرة ثانية. بالاسم اكتب:  SIGN_KEYSTORE_B64   ثم اضغط «نسخ المفتاح» والصقه، واضغط Add secret.`r`n" +
    "4) ارجع گول لـClaude: «حطيت الأسرار».`r`n`r`n" +
    "لا ترسل الباسورد أو المفتاح بالمحادثة."
$f.Controls.Add($lbl)

function Add-Btn([string]$text, [int]$y, [scriptblock]$onClick) {
    $b = New-Object System.Windows.Forms.Button
    $b.Text = $text; $b.Location = New-Object System.Drawing.Point(16, $y); $b.Size = New-Object System.Drawing.Size(510, 42)
    $b.Add_Click($onClick); $f.Controls.Add($b); return $b
}
$null = Add-Btn 'افتح صفحة GitHub' 222 { Start-Process ('https://github.com/' + $REPO + '/settings/secrets/actions/new') }
$null = Add-Btn 'نسخ الباسورد  (SIGN_PASSWORD)' 272 { [System.Windows.Forms.Clipboard]::SetText($pw); [System.Windows.Forms.MessageBox]::Show('انسخ الباسورد. الصقه بخانة Secret.', 'تم') | Out-Null }
$null = Add-Btn 'نسخ المفتاح  (SIGN_KEYSTORE_B64)' 322 { [System.Windows.Forms.Clipboard]::SetText($b64); [System.Windows.Forms.MessageBox]::Show('انسخ المفتاح. الصقه بخانة Secret.', 'تم') | Out-Null }
$null = Add-Btn 'إغلاق' 372 { $f.Close() }
[void]$f.ShowDialog()
try { [System.Windows.Forms.Clipboard]::Clear() } catch {}
