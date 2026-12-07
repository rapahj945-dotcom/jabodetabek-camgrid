@echo off
cd /d "%~dp0"
where py >nul 2>nul && (py -u Jabodetabek_CamGrid.py) || (python -u Jabodetabek_CamGrid.py)
pause
