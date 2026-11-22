@echo off
rem ISTORIC: colectarea s-a incheiat pe 15.11.2026 si nu se reporneste.
rem Redesenarea zonelor de intrare/iesire daca s-a miscat camera
call "%~dp0_mediu.bat"
rem Zonele noi se scriu in outputs\camera_noua.json; config\camera.json nu se atinge.
python -m romana.vision.calibrate_zones --out outputs\camera_noua.json %*
pause
