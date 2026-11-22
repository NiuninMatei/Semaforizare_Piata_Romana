@echo off
rem Deschide in SUMO-GUI un scenariu calibrat, cu planul observat (72/48/3) la semaforul Pietei Romane
rem Fara parametri: varful din 26.10, pe geamanul corectat. Agentii IA (--strategie rl_ppo) sunt retrasi, doar istoric.
rem Ex.: 8_simulare_gui.bat sumo\scenarios\cor_zi_2026-10-26_varf.sumocfg --strategie max_pressure
call "%~dp0_mediu.bat"
set "SCEN=%~1"
if "%SCEN%"=="" set "SCEN=sumo\scenarios\cor_zi_2026-10-26_varf.sumocfg"
python -m romana.control.run_gui --scenariu "%SCEN%" %2 %3 %4
pause
