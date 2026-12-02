# Integración del proyecto anterior

Se incorporó el contenido de `D:\PROYECTO DE ROBÓTICA` dentro de las áreas existentes del repositorio, manteniendo intactas sus carpetas principales (`app`, `dataset_indoor`, `docs`, `hardware` y `software`).

## Ubicación del contenido

- `docs/proyecto_anterior/`: documentación y README del proyecto de origen.
- `software/firmware/arduino/`: sketches Arduino y configuración PlatformIO.
- `software/firmware/esp_idf/`: proyecto ESP-IDF.
- `software/firmware/micro_ros/`: firmware micro-ROS.
- `software/firmware/micropython/`: controladores y programa MicroPython.
- `software/simulation/gazebo/`: simulación, mundos, modelos y guías Gazebo.
- `software/ai_training/vision_tof/`: código y configuración de visión/ToF.
- `software/ai_training/yolo/version_antigua/` y `version_nueva/`: variantes YOLO del origen.
- `software/deployment/linux/`: instalación, ejecución y servicio Linux.

Los 80 archivos integrados eran nuevos en sus destinos; no se reemplazaron archivos existentes. Se excluyeron el entorno local `.venv` y archivos de caché Python (`__pycache__`, `*.pyc`), que se pueden regenerar. Los README principales del repositorio destino permanecen sin cambios.
