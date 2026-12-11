@echo off
REM Installs the SQLite Viewer extension for VS Code and DB Browser for SQLite,
REM then opens this project in VS Code. Double-click to run.
cd /d "%~dp0"
set "CODECMD=%LOCALAPPDATA%\Programs\Microsoft VS Code\bin\code.cmd"
if not exist "%CODECMD%" set "CODECMD=%ProgramFiles%\Microsoft VS Code\bin\code.cmd"
echo [1/3] Installing SQLite Viewer extension for VS Code...
call "%CODECMD%" --install-extension qwtel.sqlite-viewer --force
echo.
echo [2/3] Installing DB Browser for SQLite (winget)...
winget list -e --id DBBrowserForSQLite.DBBrowserForSQLite >nul 2>nul && echo Already installed. || winget install -e --id DBBrowserForSQLite.DBBrowserForSQLite --accept-source-agreements --accept-package-agreements
echo.
echo [3/3] Opening the project in VS Code...
call "%CODECMD%" "%~dp0."
echo.
echo Done. This window closes in 5 seconds.
timeout /t 5 >nul
