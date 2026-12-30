@echo off
rem PROJECT BURST quick start: starts the game like the launcher's Start button, with the edition, language, save and
rem language pack chosen there last time. Start the game once from the launcher first. ExecutionPolicy Bypass applies
rem to this one script only. In the kit "Start Launcher.cmd" does it; in the repo the script is in src\.
if exist "%~dp0Start Launcher.cmd" ("%~dp0Start Launcher.cmd" -QuickStart %*)
start "" powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0src\StartLauncher.ps1" -QuickStart %*
