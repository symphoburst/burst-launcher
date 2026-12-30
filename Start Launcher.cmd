@echo off
rem PROJECT BURST: starts the launcher window (needs Python 3.12 or later: launcher\src\StartLauncher.ps1 looks for it
rem and says what to do when there is none). ExecutionPolicy Bypass applies to this one script only.
rem Before that it finishes an update of the launcher, which cannot replace itself while it runs: launcher.new becomes
rem launcher, the one before stays as launcher.old. Something of it still open: nothing happens until the next start.
rem Does the launcher not open any more: delete the folder launcher, and the next start uses launcher.old again.
setlocal
set "K=%~dp0"
set "P=powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File"
if not exist "%K%launcher\" if exist "%K%launcher.old\" ren "%K%launcher.old" launcher
if not exist "%K%launcher\" if exist "%K%launcher.new\" ren "%K%launcher.new" launcher
if /i "%~1"=="-QuickStart" goto start
if exist "%K%launcher\first-start.json" if exist "%K%launcher.old\src\StartLauncher.ps1" goto before
if not exist "%K%launcher.new\" goto start
if exist "%K%launcher.old\" goto start
set N=0
:change
set /a N+=1
ren "%K%launcher" launcher.old 2>nul || goto again
ren "%K%launcher.new" launcher 2>nul && goto start
ren "%K%launcher.old" launcher
:again
if %N% geq 3 goto start
ping -n 2 127.0.0.1 >nul
goto change
:before
start "" %P% "%K%launcher.old\src\StartLauncher.ps1" -Before %* & exit /b
:start
start "" %P% "%K%launcher\src\StartLauncher.ps1" %* & exit /b
