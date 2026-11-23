@echo off
rem Borna M4 (22.11.2026), lansatorul demonstratiei si la M5 (6.12.2026): demonstratia ecranului simplu. Porneste DOAR
rem dispeceratul si geamanul (fara --gui), in file numite ale Windows Terminal, apoi, cand raspunde dispeceratul, o fereastra
rem noua de Chrome, marita: fila 1 = prezentarea M5 (docs\prezentari\Prezentare_M5.pdf) ori, daca ea lipseste, prezentarea M4
rem (docs\prezentari\Prezentare_M4.pdf), incadrata in pagina; fila 2 = dispeceratul. Adresa e 127.0.0.1, ca serverul.
rem Fara camera: colectarea s-a incheiat pe 15.11.2026 si nu se reporneste (lacatul outputs\live\fara_repornire). Geamanul foloseste
rem cererea estimata din numaratorile camerei pentru 8.11.2026 (config\redare_zi.json), sfert cu sfert, pe fereastra 07:00-09:30,
rem reluata; dispeceratul o scrie in subsol ("Trafic: dupa numaratorile camerei, ..."). Iesirea de urgenta: geamanul pornit de mana
rem cu --trafic profil (profilul de referinta, o ipoteza, nu o numaratoare a camerei).
rem La pornire se sterge outputs\live\interventie.json: nicio interventie "Ce urmeaza" ramasa de la o proba nu ajunge in demonstratie.
rem Tot la pornire se sterge outputs\live\salt.json: niciun salt la un sfert ramas de la o proba nu ajunge in demonstratie.
rem Daca geamanul nu ruleaza, se sterg si outputs\live\command.json si outputs\live\sim_state.json: demonstratia porneste mereu pe
rem "Planul observat", nu in modul ramas de la o proba (geamanul citeste comanda si daca e dinaintea pornirii lui), iar dispeceratul
rem nu mai citeste starea ramasa de la geamanul de data trecuta. Tot atunci, outputs\live\comenzi.jsonl se adauga la sfarsitul lui
rem outputs\live\comenzi_vechi.jsonl (arhiva, nimic nu se pierde) si se sterge: "Ultimele comenzi" din "Detalii" arata doar
rem comenzile demonstratiei. outputs\live\state.json (ultima masuratoare a camerei) ramane; pagina dispeceratului nu il foloseste.
rem Se porneste doar ce lipseste: dispeceratul, daca nu raspunde; geamanul, daca lacatul lui (outputs\live\geaman.lock) e liber.
rem Proba fara Chrome:  scripts\M4_demonstratie.bat proba   (iese cu codul 1 daca dispeceratul nu raspunde in 90 s).
rem Fara Windows Terminal (wt) ori fara curl: un mesaj si codul 4, inainte sa se stearga ori sa porneasca ceva.
rem Oprirea: in fila "Geaman", apoi in fila "Dispecerat", Ctrl+C (fara text selectat); apoi se inchide fereastra.
setlocal
for %%I in ("%~dp0..") do set "RAD=%%~fI"
set "ADRESA=http://127.0.0.1:8050/"
where wt >nul 2>&1 || (echo Lipseste Windows Terminal, comanda wt: in filele lui pornesc dispeceratul si geamanul. & exit /b 4)
where curl >nul 2>&1 || (echo Lipseste curl: cu el vede lansatorul daca dispeceratul raspunde. & exit /b 4)
set "PDF=%RAD%\docs\prezentari\Prezentare_M5.pdf"
if not exist "%PDF%" set "PDF=%RAD%\docs\prezentari\Prezentare_M4.pdf"
if not exist "%PDF%" echo Atentie: lipsesc docs\prezentari\Prezentare_M5.pdf si Prezentare_M4.pdf: prima fila din Chrome va fi goala.
if exist "%PDF%" echo Prezentarea din fila 1: %PDF%
set "PDF=%PDF:\=/%"
if exist "%RAD%\outputs\live\interventie.json" del /q "%RAD%\outputs\live\interventie.json"
if exist "%RAD%\outputs\live\salt.json" del /q "%RAD%\outputs\live\salt.json"
set "PYTHONPATH=%RAD%\src"
if not exist "%RAD%\.venv\Scripts\python.exe" echo Lipseste .venv in %RAD%: rulati scripts\0_instalare.bat.
if not exist "%RAD%\.venv\Scripts\python.exe" exit /b 2
"%RAD%\.venv\Scripts\python.exe" -c "import sys; from romana.bridge.live_twin import ia_lacatul; sys.exit(0 if ia_lacatul() else 3)"
set "LACAT=%ERRORLEVEL%"
if not "%LACAT%"=="3" if exist "%RAD%\outputs\live\command.json" del /q "%RAD%\outputs\live\command.json"
if not "%LACAT%"=="3" if exist "%RAD%\outputs\live\sim_state.json" del /q "%RAD%\outputs\live\sim_state.json"
if not "%LACAT%"=="3" if exist "%RAD%\outputs\live\comenzi.jsonl" (type "%RAD%\outputs\live\comenzi.jsonl" >> "%RAD%\outputs\live\comenzi_vechi.jsonl" && del /q "%RAD%\outputs\live\comenzi.jsonl")
curl -s -o nul -m 3 %ADRESA%
if errorlevel 1 goto porneste
if "%LACAT%"=="3" goto raspunde
echo Dispeceratul ruleaza deja, geamanul nu: pornesc doar geamanul.
wt -w new nt --title "Geaman" --suppressApplicationTitle -d "%RAD%" cmd /k "scripts\_mediu.bat && python -m romana.bridge.live_twin"
goto raspunde
:porneste
if "%LACAT%"=="3" goto doar_dispecerat
wt -w new nt --title "Dispecerat" --suppressApplicationTitle -d "%RAD%" cmd /k "scripts\_mediu.bat && python -m romana.dashboard.server" ; nt --title "Geaman" --suppressApplicationTitle -d "%RAD%" cmd /k "scripts\_mediu.bat && python -m romana.bridge.live_twin"
goto asteapta
:doar_dispecerat
echo Un geaman ruleaza deja: pornesc doar dispeceratul.
wt -w new nt --title "Dispecerat" --suppressApplicationTitle -d "%RAD%" cmd /k "scripts\_mediu.bat && python -m romana.dashboard.server"
:asteapta
for /l %%N in (1,1,45) do (
  curl -s -o nul -m 3 %ADRESA% && goto raspunde
  ping -n 3 127.0.0.1 >nul
)
echo Dispeceratul NU raspunde dupa 90 s: vedeti fila "Dispecerat". Pagina incearca singura din nou, la fiecare secunda.
if /i "%~1"=="proba" exit /b 1
goto deschide
:raspunde
echo Dispeceratul raspunde: %ADRESA%
:deschide
if /i "%~1"=="proba" goto :eof
start "" chrome --new-window --start-maximized "file:///%PDF%#view=Fit" "%ADRESA%"
