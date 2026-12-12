[System.IO.File]::WriteAllText("$PWD\app.py", (Get-Clipboard -Raw), (New-Object System.Text.UTF8Encoding($false)))
git status -s