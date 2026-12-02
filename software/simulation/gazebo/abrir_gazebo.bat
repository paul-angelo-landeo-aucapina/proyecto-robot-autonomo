@echo off
title Lanzador Gazebo - Robot Movil ESP32
echo =========================================================
echo    INICIANDO SIMULACION EN GAZEBO (WINDOWS 11 / WSL2)
echo =========================================================
echo.
echo Comprobando WSL2 y ejecutando Gazebo...
wsl bash -c "source /opt/ros/humble/setup.bash 2>/dev/null; cd '/mnt/d/PROYECTO DE ROBÓTICA/gazebo' && gazebo laberinto_obstaculos.world"
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [AVISO] Si Gazebo no abrio, revisa si Ubuntu y Gazebo estan instalados en WSL.
    echo Ejecuta el tutorial paso a paso indicado en la consola.
)
pause
