@echo off
title Entrenamiento del Robot Autonomo en CMD
echo =======================================================================
echo     INICIANDO ENTRENAMIENTO POR APRENDIZAJE POR REFUERZO EN CMD
echo =======================================================================
echo.
python "%~dp0entrenar_robot_cmd.py" 300
if %ERRORLEVEL% NEQ 0 (
    C:\Users\ANDREA\anaconda3\python.exe "%~dp0entrenar_robot_cmd.py" 300
)
echo.
echo Presiona cualquier tecla para salir...
pause >nul
