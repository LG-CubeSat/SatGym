@echo off
rem Double-click to open SatGym in your browser. Close this window to stop it.
title SatGym
cd /d "%~dp0"
set "PY=%USERPROFILE%\miniconda3\envs\satgym\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\miniconda3\envs\cubesat-adcs\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -m satgym.cli app %*
if errorlevel 1 pause
