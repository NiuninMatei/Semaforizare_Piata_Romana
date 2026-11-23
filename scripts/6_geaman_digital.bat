@echo off
rem Geamanul digital in SUMO-GUI: cererea estimata din numaratorile camerei pentru 8.11.2026, sfert cu sfert (config\redare_zi.json),
rem semaforul pe planul observat (72/48/3). Argumentele trec mai departe: --trafic profil (profilul de referinta, o ipoteza),
rem --fara-salt (fara saltul la un sfert din "Detalii"), --ora-zilei HH:MM.
call "%~dp0_mediu.bat"
python -m romana.bridge.live_twin --gui %*
pause
