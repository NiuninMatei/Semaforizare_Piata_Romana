@echo off
rem Construieste automat scenariile SUMO ale unei zile de date reale (varf, pranz, linistit + sensibilitati).
rem Exemplu (masura noua): 3b_scenarii_zi.bat --zi 2026-11-14 --masura cor   scrie scenariile cor_zi_2026-11-14_*, nepublicate.
rem Intervalele cu prelucrarea incetinita se scot doar daca exista jurnalul de traiectorii al zilei (cel din 14.11 nu e publicat).
rem Fara --masura cor lucreaza pe masura veche (istoric) si poate rescrie scenariile publicate zi_AAAA-LL-ZZ_*; pentru 28 si 29.10 se opreste, afara de --doar-analiza.
call "%~dp0_mediu.bat"
python -m romana.bridge.scenarii_zi %*
pause
