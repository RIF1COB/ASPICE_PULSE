@echo off
title ASPICE_PULSE Server
echo Starting ASPICE_PULSE on http://aspicepulse ...
cd /d "C:\aspicepulse\app"
python serve.py --port 80
pause
