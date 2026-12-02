"""
Entrenamiento de YOLOv8n/v11n optimizado para Raspberry Pi 4/5
Detecta zapatos, personas en el suelo (caídas/sentadas) y patas de sillas/carpetas.
"""
from ultralytics import YOLO

def main():
    # Cargar modelo ligero (nano) preentrenado
    model = YOLO("yolo11n.pt")  # También compatible con "yolov8n.pt"

    # Entrenar con aumentos de datos adecuados para perspectiva baja de robot
    results = model.train(
        data="data.yaml",
        epochs=100,
        imgsz=320,              # Resolución óptima para alta tasa de FPS en Raspberry Pi
        batch=16,
        patience=20,
        device=0,               # Usar 'cpu' si no hay GPU dedicada
        project="runs_robot_sumo",
        name="detector_salon",
        # Data augmentation adaptado a cámara a ras de suelo
        hsv_h=0.015,
        hsv_s=0.5,
        hsv_v=0.4,
        degrees=10.0,
        translate=0.1,
        scale=0.5,
        fliplr=0.5,
        mosaic=1.0
    )

    # Validar métricas (mAP50, Precision, Recall)
    metrics = model.val()
    print(f"mAP50-95: {metrics.box.map:.4f}")

    # Exportar a formato NCNN (el más rápido en CPU ARM de Raspberry Pi)
    model.export(format="ncnn", imgsz=320)
    print("Modelo exportado exitosamente a formato NCNN para Raspberry Pi.")

if __name__ == "__main__":
    main()
