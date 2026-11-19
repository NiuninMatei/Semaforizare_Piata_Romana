@echo off
rem Ruleaza toate testele automate din tests\ (unittest), din cmd ori din PowerShell: scripts\teste.bat
rem Argumentele merg mai departe la unittest. Exemplu: scripts\teste.bat -p "test_decizie*.py"
rem Intoarce codul testelor: 0 = toate au trecut; altfel a cazut cel putin unul, n-a putut porni ori n-a gasit niciun test.
setlocal
call "%~dp0_mediu.bat"
python -m unittest discover tests %*
exit /b %errorlevel%
