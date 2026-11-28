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
py manage.py migrate

echo.
echo ==========================================================
echo   ODSON ICE est lance.
echo   Boutique : http://127.0.0.1:8000
echo   Gestion  : http://127.0.0.1:8000/gestion/
echo   (Ctrl+C ou fermez cette fenetre pour arreter)
echo ==========================================================
echo.
py manage.py runserver
pause
