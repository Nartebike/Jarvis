@echo off
chcp 65001 >nul
title Jarvis
cd /d "%~dp0"
rem Installation regroupee : memoire et IA locale rangees a cote de l'appli.
if exist "%~dp0..\donnees\" set "JARVIS_HOME=%~dp0..\donnees"
if exist "%~dp0..\Ollama\ollama.exe" call :ollama
set "PY="
if exist "%~dp0..\python\python.exe" set PY="%~dp0..\python\python.exe"
if not defined PY py -3 -c "import sys;sys.exit(sys.version_info<(3,12))" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys;sys.exit(sys.version_info<(3,12))" >nul 2>&1 && set "PY=python"
if not defined PY (
  echo Il manque Python 3.12 ou plus recent.
  echo Installez-le depuis https://www.python.org/downloads/ puis relancez ce fichier.
  pause
  exit /b 1
)
%PY% jarvis.py %*
if errorlevel 1 pause
exit /b

:ollama
set "OLLAMA_MODELS=%~dp0..\modeles"
curl -s -m 2 http://127.0.0.1:11434/api/version >nul 2>&1 && exit /b
start "Ollama" /min "%~dp0..\Ollama\ollama.exe" serve
exit /b
