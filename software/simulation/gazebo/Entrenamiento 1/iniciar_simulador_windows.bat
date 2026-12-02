@echo off
title Simulador Robotica Movil Windows
echo ==========================================================
echo   INICIANDO SIMULADOR VISUAL DEL ROBOT MOVIL EN WINDOWS
echo ==========================================================
echo.
python "%~dp0simulador_visual_windows.py"
if %ERRORLEVEL% NEQ 0 (
    C:\Users\ANDREA\anaconda3\python.exe "%~dp0simulador_visual_windows.py"
)
pause
