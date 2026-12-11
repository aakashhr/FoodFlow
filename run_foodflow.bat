@echo off
REM FoodFlow - one-click start on Windows (double-click this file)
cd /d "%~dp0"
echo Setting up FoodFlow...
if not exist .venv (
    py -3 -m venv .venv 2>nul || python -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install --quiet --disable-pip-version-check -r requirements.txt
echo.
echo Opening http://127.0.0.1:5050 ...
start "" http://127.0.0.1:5050
python app.py
pause
