@echo off
rem Geamanul digital in SUMO-GUI: cererea din profilul de referinta, semaforul pe planul observat (72/48/3)
call "%~dp0_mediu.bat"
python -m romana.bridge.live_twin --gui %*
pause
