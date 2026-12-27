@echo off
chcp 65001 >nul
title Installation de Jarvis
echo.
echo   Installation de Jarvis
echo.
echo   Aucun reglage de Windows n'est modifie. Pas besoin d'etre administrateur.
echo   Tout est ecrit en clair dans ce fichier : vous pouvez le donner a Claude pour qu'il vous l'explique.
echo.
set "JARVIS_TMP=%TEMP%\jarvis-installation"
set "JARVIS_FICHIER=%~f0"
echo   Preparation : Python, 15 Mo...
powershell -NoProfile -Command "$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol = 'Tls12'; try { $t = $env:JARVIS_TMP; if (Test-Path -LiteralPath $t) { Remove-Item -LiteralPath $t -Recurse -Force }; [void](New-Item -ItemType Directory -Path $t); $x = [IO.File]::ReadAllText($env:JARVIS_FICHIER, [Text.Encoding]::UTF8) -split '(?m)^#=== '; foreach ($m in ($x | Select-Object -Skip 1)) { $n, $c = $m -split '\r?\n', 2; [IO.File]::WriteAllText([IO.Path]::Combine($t, $n.Trim()), $c) }; $z = [IO.Path]::Combine($t, 'python.zip'); Invoke-WebRequest -UseBasicParsing -Uri '@PYTHON_ADRESSE@' -OutFile $z; if ((Get-FileHash -LiteralPath $z -Algorithm SHA256).Hash -ne '@PYTHON_SHA256@') { throw 'le fichier Python recu n est pas le bon' }; Expand-Archive -LiteralPath $z -DestinationPath ([IO.Path]::Combine($t, 'python')) } catch { Write-Host ('  Erreur : ' + $_.Exception.Message); exit 1 }"
if errorlevel 1 goto rate
"%JARVIS_TMP%\python\tools\python.exe" -X utf8 "%JARVIS_TMP%\installeur.py" %*
set "CODE=%ERRORLEVEL%"
rd /s /q "%JARVIS_TMP%" 2>nul
echo.
if not defined JARVIS_SANS_PAUSE pause
exit /b %CODE%

:rate
echo.
echo   L'installation n'a pas pu commencer. Verifiez votre connexion Internet, puis relancez ce fichier.
if not defined JARVIS_SANS_PAUSE pause
exit /b 1

