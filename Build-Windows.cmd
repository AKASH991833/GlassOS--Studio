@echo off
setlocal
cd /d "%~dp0"
py -3 -m venv .venv || exit /b 1
.venv\Scripts\python.exe -m pip install -r requirements-build.txt || exit /b 1
.venv\Scripts\python.exe -m unittest discover -s tests -v || exit /b 1
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name GlassOS-Studio app.py || exit /b 1
echo Build complete: dist\GlassOS-Studio.exe
