@echo off
setlocal
cd /d "%~dp0"

echo Starting PuzzleLink-R...
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" run.py
) else (
    python run.py
)

if errorlevel 1 (
    echo.
    echo PuzzleLink-R could not start.
    echo Install the dependencies and generate the model with python -m puzzlelink.train.
    echo Press any key to close this window.
    pause >nul
    exit /b 1
)
endlocal
