@echo off
rem ISTORIC: agentii PPO sunt retrasi (par. 7.3, Anexa B.5, par. 9.2); antrenarea nu se reia
rem Antrenarea agentului PPO; --scenarii F1.sumocfg F2.sumocfg ... e obligatoriu (fara el comanda se opreste);
rem adaugati --coridor pentru a controla si cele 4 intersectii vecine,
rem --medii N pentru N simulari in paralel (implicit 6), --pasi N pentru durata antrenarii
call "%~dp0_mediu.bat"
python -m romana.control.train %*
pause
