@echo off
rem Creeaza mediul virtual Python si instaleaza dependintele (o singura data)
rem Python-ul il alege lansatorul py: intai 3.12 (versiunea testata), apoi 3.13, apoi 3.11. La orice eroare, scriptul se
rem opreste cu codul 1, fara mesajul "Instalare terminata.".
cd /d "%~dp0.."
set "PYV="
py -3.12 -c "import sys" >nul 2>&1 && set "PYV=3.12"
if not defined PYV (py -3.13 -c "import sys" >nul 2>&1 && set "PYV=3.13")
if not defined PYV (py -3.11 -c "import sys" >nul 2>&1 && set "PYV=3.11")
if not defined PYV (
  echo Nu am gasit Python 3.12, 3.13 sau 3.11 prin lansatorul py.
  echo Instalati Python 3.12 de la https://www.python.org/downloads/ cu lansatorul py, apoi rulati din nou scripts\0_instalare.bat.
  goto eroare
)
echo Creez .venv cu Python %PYV%.
py -%PYV% -m venv .venv
if errorlevel 1 goto eroare
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
if errorlevel 1 goto eroare
pip install -r requirements.txt
if errorlevel 1 goto eroare
echo.
echo Instalare terminata. Daca aveti placa video NVIDIA, instalati PyTorch cu CUDA de pe https://pytorch.org pentru o viziune mai rapida.
pause
set "PYV="
exit /b 0
:eroare
echo.
echo Instalarea NU s-a terminat: vedeti mesajele de mai sus.
pause
set "PYV="
exit /b 1
