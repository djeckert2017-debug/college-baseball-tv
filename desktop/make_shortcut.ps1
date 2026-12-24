# Puts a "College Baseball 24-7" shortcut on the desktop.
$py = (Get-Command pythonw.exe).Source
$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'College Baseball 24-7.lnk'))
$s.TargetPath = $py
$s.Arguments = '"' + (Join-Path $PSScriptRoot 'college_baseball.pyw') + '"'
$s.WorkingDirectory = $PSScriptRoot
$s.IconLocation = Join-Path $PSScriptRoot 'icon.ico'
$s.Save()
"Shortcut made: $($s.FullName)"
