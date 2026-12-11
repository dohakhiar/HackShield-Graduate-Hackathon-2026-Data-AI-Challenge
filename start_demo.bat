@echo off
rem VeriClaim - lance l'interface web (cree l'environnement Python au premier lancement)
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Installation de l'environnement Python, une seule fois...
  python -m venv .venv || goto :error
  .venv\Scripts\python -m pip install --quiet -r requirements.txt || goto :error
)
.venv\Scripts\python -m streamlit run app\streamlit_app.py
goto :eof
:error
echo Echec de l'installation : verifiez que Python 3.10 ou plus recent est installe.
pause
