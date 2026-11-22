@echo off
rem Renumara traficul din jurnalul de traiectorii (local: data\trajectories_brute; altfel data\trajectories, publicat: doar vehiculele, pseudonimizat), implicit cu zonele masurii vechi (config\camera.json), in data\counts.
rem Masura noua: --camera camera_v2.json --pe-persoane --out data\counts_cor. Fara jurnalul local, comanda se opreste daca --out e data\counts ori data\counts_cor (pietonii s-ar pierde): dati alt dosar.
rem Exemple: 2c_renumarare.bat --zi 2026-10-21      2c_renumarare.bat --zi 2026-10-21 --directii
call "%~dp0_mediu.bat"
python -m romana.vision.recount %*
pause
