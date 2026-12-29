@echo off
cd /d D:\PRAMAAN1\backend
call ..\venv\Scripts\activate.bat
if not exist logs mkdir logs

python fetch_mail.py >> logs\scheduler.log 2>&1

dir /b inbox_pdfs\*.pdf >nul 2>&1
if errorlevel 1 (
  echo %date% %time% No PDFs waiting >> logs\scheduler.log
  exit /b 0
)

echo %date% %time% Starting run >> logs\scheduler.log
robot --outputdir logs pramaan_folder.robot >> logs\scheduler.log 2>&1
echo %date% %time% Run finished >> logs\scheduler.log
