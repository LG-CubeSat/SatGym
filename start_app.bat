@echo off
rem Double-click to open the CubeSat simulator in your browser. Close this window to stop it.
title CubeSat simulator
cd /d "%~dp0"
set "PY=%USERPROFILE%\miniconda3\envs\cubesat-adcs\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -m cubesat_adcs.cli app %*
if errorlevel 1 pause
