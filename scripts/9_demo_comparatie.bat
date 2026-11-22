@echo off
rem Demonstratie (cateva minute): aceeasi ora de trafic real cu planul de referinta, planul observat si Presiune maxima
rem Fara parametri: varful din 26.10, 5 seed-uri. Ex.: 9_demo_comparatie.bat --scenariu sumo\scenarios\cor_zi_2026-11-01_varf.sumocfg
rem Agentul IA e retras (par. 9.11): intra in comparatie doar cu --cu-agent, ca istoric
call "%~dp0_mediu.bat"
python -m romana.control.demo %*
pause
