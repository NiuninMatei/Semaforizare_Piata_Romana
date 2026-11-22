@echo off
rem Dati scenariile cu --scenarii, fisierele .sumocfg enumerate unul cate unul. Fara --scenarii se iau toate din sumo\scenarios (afara de zilele sigilate),
rem iar comanda se opreste inainte de orice simulare (FileNotFoundError), la primele, capacitate_*, care n-au od_estimat.json.
rem La capat rescrie outputs\eval\rezultate.csv si fisierele publicate docs\rezultate\rezultate.md, rezultate_brute.csv si comparatie_strategii.png;
rem readucere: git checkout -- docs/rezultate/rezultate.md docs/rezultate/rezultate_brute.csv docs/rezultate/comparatie_strategii.png
call "%~dp0_mediu.bat"
python -m romana.control.evaluate --seeds 5 --procese 6 %*
pause
