@echo off
title Lanzador de Simulacion Completa ROS 2 + Gazebo
echo ====================================================================
echo    LANZANDO ROBOT MOVIL DIFERENCIAL ESP32 EN GAZEBO CON ROS 2
echo ====================================================================
echo.
wsl bash -c "source /opt/ros/humble/setup.bash && cd '/mnt/d/PROYECTO DE ROBÓTICA/gazebo' && ros2 launch launch_simulacion.launch.py"
pause
