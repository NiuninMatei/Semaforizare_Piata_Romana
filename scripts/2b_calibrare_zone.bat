@echo off
rem ISTORIC: colectarea s-a incheiat pe 15.11.2026 si nu se reporneste.
rem Redesenarea zonelor de intrare/iesire daca s-a miscat camera
call "%~dp0_mediu.bat"
python -m romana.vision.calibrate_zones
pause
