@echo off
cd /d "%~dp0"

rem Start the server in a separate window. Closing that window stops the server.
start "battery-news server" python -X utf8 site\serve.py

rem Wait briefly for the server to come up, then open the browser.
timeout /t 2 /nobreak >nul
start "" http://127.0.0.1:8000/site/
