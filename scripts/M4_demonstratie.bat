@echo off
rem Borna M4 (22.11.2026): demonstratia ecranului simplu. Porneste DOAR dispeceratul si geamanul (fara --gui), in file numite ale
rem Windows Terminal, apoi, cand raspunde dispeceratul, o fereastra noua de Chrome: fila 1 = prezentarea M4, incadrata in pagina;
rem fila 2 = dispeceratul. Adresa e 127.0.0.1, ca serverul.
rem Fara camera: colectarea s-a incheiat pe 15.11.2026 si nu se reporneste (lacatul outputs\live\fara_repornire). Geamanul ruleaza
rem pe profilul de referinta, o ipoteza, nu o masuratoare (dispeceratul o scrie in subsol: "Trafic: profil de referinta (ipoteza).").
rem La pornire se sterge outputs\live\interventie.json: nicio interventie "Ce urmeaza" ramasa de la o proba nu ajunge in demonstratie.
rem Daca geamanul nu ruleaza, se sterge si outputs\live\command.json: demonstratia porneste mereu pe "Planul observat", nu in modul
rem ramas de la o proba (geamanul citeste comanda si daca e dinaintea pornirii lui). Tot atunci, outputs\live\comenzi.jsonl se adauga
rem la sfarsitul lui outputs\live\comenzi_vechi.jsonl (arhiva, nimic nu se pierde) si se sterge: "Ultimele comenzi" din "Detalii"
rem arata doar comenzile demonstratiei. outputs\live\state.json (ultima masuratoare a camerei) ramane, cum spune "Ajutor".
rem Se porneste doar ce lipseste: dispeceratul, daca nu raspunde; geamanul, daca lacatul lui (outputs\live\geaman.lock) e liber.
rem Proba fara Chrome:  scripts\M4_demonstratie.bat proba   (iese cu codul 1 daca dispeceratul nu raspunde in 90 s).
rem Oprirea: in fila "Geaman", apoi in fila "Dispecerat", Ctrl+C (fara text selectat); apoi se inchide fereastra.
setlocal
for %%I in ("%~dp0..") do set "RAD=%%~fI"
set "ADRESA=http://127.0.0.1:8050/"
set "PDF=%RAD%\docs\prezentari\Prezentare_M4.pdf"
if not exist "%PDF%" set "PDF=%RAD%\outputs\prezentare\surse_m4\Prezentare_M4.pdf"
if not exist "%PDF%" echo Atentie: lipseste Prezentare_M4.pdf (nici in docs\prezentari, nici in outputs\prezentare\surse_m4): prima fila din Chrome va fi goala.
set "PDF=%PDF:\=/%"
if exist "%RAD%\outputs\live\interventie.json" del /q "%RAD%\outputs\live\interventie.json"
set "PYTHONPATH=%RAD%\src"
if not exist "%RAD%\.venv\Scripts\python.exe" echo Lipseste .venv in %RAD%: rulati scripts\0_instalare.bat.
if not exist "%RAD%\.venv\Scripts\python.exe" exit /b 2
"%RAD%\.venv\Scripts\python.exe" -c "import sys; from romana.bridge.live_twin import ia_lacatul; sys.exit(0 if ia_lacatul() else 3)"
set "LACAT=%ERRORLEVEL%"
if not "%LACAT%"=="3" if exist "%RAD%\outputs\live\command.json" del /q "%RAD%\outputs\live\command.json"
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
start "" chrome --new-window "file:///%PDF%#view=Fit" "%ADRESA%"
