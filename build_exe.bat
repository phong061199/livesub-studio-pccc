@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --onefile --windowed ^
  --name LiveSubStudio ^
  --icon app_icon.ico ^
  --add-data "app_icon.ico;." ^
  --add-data "logo_icon.png;." ^
  --add-data "client_config.json;." ^
  --add-data "glossaries;glossaries" ^
  desktop_app.py
