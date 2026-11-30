@echo off
echo Starting Civil Drawing 2D Platform Review Server...
python -m uvicorn civil_cad.api.app:app --host 0.0.0.0 --port 8000 --reload
pause
