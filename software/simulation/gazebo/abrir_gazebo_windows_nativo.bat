@echo off
title Gazebo Nativo Windows (Sin Linux ni Ubuntu)
echo ========================================================
echo       ABRIENDO GAZEBO NATIVO EN WINDOWS (CONDA)
echo ========================================================
echo.
call C:\Users\ANDREA\anaconda3\Scripts\activate.bat gazebo_env
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] El entorno 'gazebo_env' no esta creado aun.
    echo Ejecuta primero en Anaconda Prompt o CMD:
    echo   conda create -n gazebo_env -c conda-forge gz-sim -y
    pause
    exit /b
)
echo Iniciando Gazebo Sim en Windows...
gz sim
pause
