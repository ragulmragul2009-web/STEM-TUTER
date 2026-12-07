@echo off
cd /d "%~dp0"
echo Starting STEM - AI Medical Tutor (BDS / BPT / MBBS)...
python app.py
if errorlevel 1 (
  echo.
  echo STEM exited with an error. Check Python packages with: pip install -r requirements.txt
  pause
)
