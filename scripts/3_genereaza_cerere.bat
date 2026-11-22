@echo off
rem Exemplu: 3_genereaza_cerere.bat --nume dimineata --de-la "2026-10-21 07:30" --pana-la "2026-10-21 08:30"
rem Fara argumente reface scenariul publicat referinta_varf, din profilul de referinta; readucere: git checkout -- sumo/demand/referinta_varf sumo/scenarios/referinta_varf.sumocfg sumo/demand/vtypes.add.xml
rem La fiecare scenariu construit se rescrie si sumo\demand\vtypes.add.xml (publicat), din tipurile de vehicule scrise in build_demand.py.
call "%~dp0_mediu.bat"
if "%~1"=="" (python -m romana.bridge.build_demand --profil referinta --nume referinta_varf) else (python -m romana.bridge.build_demand %*)
pause
