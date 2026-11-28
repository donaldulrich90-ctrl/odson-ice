@echo off
REM ODSON ICE - demarrage en un double-clic (Windows)
cd /d "%~dp0"

if not exist ".venv" (
    echo Creation de l'environnement Python...
    py -m venv .venv
)

call ".venv\Scripts\activate.bat"

echo Installation / mise a jour des dependances...
py -m pip install --upgrade pip >nul 2>&1
py -m pip install -r requirements.txt

echo Application des migrations de la base...
set DJANGO_DEBUG=True
py manage.py migrate

echo.
echo ==========================================================
echo   ODSON ICE est lance.
echo   Sur ce PC      : http://127.0.0.1:8000
echo   Depuis un tel. : http://ADRESSE-IP-DU-PC:8000  (meme WiFi)
echo   Votre adresse IP (IPv4) ci-dessous :
ipconfig | findstr /i "IPv4"
echo   (Ctrl+C ou fermez cette fenetre pour arreter)
echo ==========================================================
echo.
py manage.py runserver 0.0.0.0:8000
pause
