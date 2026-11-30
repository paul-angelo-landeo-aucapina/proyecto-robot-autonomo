# Subconjunto Mecánico, Estructural y Carrocería — Robot Autónomo 2WD (MDF + PCB AJV)

Este directorio contiene la ingeniería mecánica completa, diseño paramétrico 3D (**FreeCAD** y **OpenSCAD**), mallas para impresión 3D (**STL**), sólidos **STEP** y simulación física analítica del **Robot Autónomo 2WD**, actualizado al chasis físico de **MDF (`14.9 × 10.0 / 15.0 cm`)** con tarjeta portadora elevada **AJV (`9.0 × 15.0 cm`)**, **2x sensores ToF VL53L0X**, **2x pantallas OLED SSD1306 I2C** y micrófono **INMP441**.

---

## 1. Especificaciones de Ingeniería del Robot 2WD (MDF + PCB AJV)

- **Plataforma Mecánica:** Chasis base en **MDF cortado láser ($3.0\text{ mm}$)**, dimensiones **$149.0\text{ mm}$ de largo**, **$100.0\text{ mm}$** de ancho en la cintura angosta frontal-media y **$150.0\text{ mm}$** de ancho en la cabeza trasera en T (`X = 0..30 mm`).
- **Configuración Cinemática:** Tracción diferencial (2WD) con 2 ruedas motrices medio-traseras ($\varnothing 66.0\text{ mm}$, ancho $26.0\text{ mm}$, eje en `X = 65.0 mm`) y 1 rueda loca frontal (*caster ball*, en `X = 133.0 mm`).
- **Wheelbase y Vía:** Batalla longitudinal $L_{wb} = 68.0\text{ mm}$, ancho de vía efectivo $W_{track} = 130.0\text{ mm}$.
- **Despeje Libre al Suelo (Ground Clearance):** **$16.0\text{ mm}$** bajo la placa base MDF (`Z = 16.0..19.0 mm`).
- **Montaje PCB AJV (`90.0 × 150.0 mm`):** Instalada elevada sobre 4 separadores hexagonales M3 de $28.0\text{ mm}$ (`Z = 47.0 mm`) en las coordenadas $(18.0, \pm 37.0)\text{ mm}$ y $(124.0, \pm 37.0)\text{ mm}$. Su ancho de $90.0\text{ mm}$ calza íntegramente dentro de la cintura de $100.0\text{ mm}$ dejando despeje lateral respecto a las ruedas y altura libre sobre el pack `2S 18650` y los motores TT.
- **Tara del Robot:** **$0.50\text{ kg}$** ($500\text{ g}$ incluyendo base MDF, motores TT, ruedas, caster, batería `2S 18650`, PCB AJV, `ESP32-S3-DevKitC`, módulos y carcasa/plato).
- **Capacidad de Carga Útil (Payload en el Plato):**
  - **Carga Nominal Continua Recomendada:** **$\sim 1.0\text{ kg}$** en piso estándar con pendiente de $2.5^\circ$ (y hasta $2.84\text{ kg}$ en piso liso horizontal; reparto de peso $\sim 65.7\%$ motriz / $34.3\%$ caster con $1.0\text{ kg}$).
  - **Carga Límite Transitoria Dinámica:** **$1.5 - 1.89\text{ kg}$** (picos breves de corriente antes de sobrecalentamiento de bobinas TT).
  - **Límite de Flexión y Rotura Estructural MDF:** Carga admisible $P_{adm} = 2.67\text{ kg}$ ($FS = 2.5$, $K_t = 2.2$), flecha $L/200$ a $2.27\text{ kg}$ y rotura estructural estimada en **$6.67\text{ kg}$** (superior al límite térmico motriz gracias a la batalla corta de $68\text{ mm}$).
- **Carcasa Externa Protectora:** Envolvente en PETG/PLA (`152 × 104 × 74 mm`) con pasaruedas ($R = 37.5\text{ mm}$), cunas abocinadas para `2x VL53L0X` a $\pm 20^\circ\text{ yaw} / +3^\circ\text{ pitch}$, **2 ventanas frontales inclinadas para displays OLED `SSD1306`**, puerto acústico superior para el micrófono **`INMP441`** y ventana trasera libre para la antena y puerto USB-C del `ESP32-S3-DevKitC`.
- **Plato Porta-Objetos Superior:** Bandeja compacta de $105.0 \times 85.0\text{ mm}$ con reborde anticaída de $8.0\text{ mm}$, nervaduras antideslizantes y 4 anclajes M3 ($70 \times 56\text{ mm}$) centrada en `X = 85.0 mm`.

---

## 2. Estructura de Modelos CAD y Cálculos

```text
hardware/mechanics/
├── CADs/
│   ├── step/              # Sólidos B-Rep estándar ISO 10303 (FreeCAD)
│   │   ├── chasis_base_mdf_149x150.step
│   │   ├── carcasa_externa_2wd.step
│   │   ├── carcasa_externa_pizero_2wd.step
│   │   ├── plato_porta_objetos_2wd.step
│   │   └── soporte_camara_fija.step
│   ├── fcstd/             # Documentos paramétricos nativos de FreeCAD
│   │   ├── chasis_base_mdf_149x150.FCStd
│   │   ├── carcasa_externa_2wd.FCStd
│   │   ├── carcasa_externa_pizero_2wd.FCStd
│   │   ├── plato_porta_objetos_2wd.FCStd
│   │   └── soporte_camara_fija.FCStd
│   ├── scad/              # Modelos procedimentales OpenSCAD (.scad)
│   │   ├── chasis_base_mdf_2wd.scad
│   │   ├── carcasa_externa_2wd.scad
│   │   ├── plato_porta_objetos_2wd.scad
│   │   ├── soporte_camara_fija.scad
│   │   ├── soporte_camara_fija_mdf_corte.scad
│   │   └── ensamblaje_robot_2wd_completo.scad
│   ├── dxf/               # Planos 2D listos para corte láser en MDF 3.0 mm
│   │   ├── soporte_camara_fija_mdf.dxf
│   │   └── soporte_camara_fija_mdf.svg
│   ├── stl/               # Mallas para fabricación aditiva / láser (.stl)
│   │   ├── chasis_base_mdf_149x150.stl
│   │   ├── carcasa_externa_2wd.stl
│   │   ├── carcasa_externa_pizero_2wd.stl
│   │   ├── plato_porta_objetos_2wd.stl
│   │   ├── soporte_camara_fija.stl
│   │   ├── soporte_camara_fija_mdf_3d.stl
│   │   └── ensamblaje_completo_2wd.stl
│   └── generate_freecad_2wd.py # Script de generación y validación FreeCAD
├── calculations/
│   ├── simulacion_fisica_robot_2wd.py   # Script autónomo de cálculo analítico y curvas
│   └── curvas_rendimiento_robot_2wd.png # Curvas de tracción, corriente y flexión MDF
└── README.md
```

---

## 3. Guía de Uso de Herramientas CAD

### A. Inspección y Renderizado en OpenSCAD
Para abrir el ensamble completo en [OpenSCAD](https://openscad.org/):
1. Abrir `hardware/mechanics/CADs/scad/ensamblaje_robot_2wd_completo.scad`.
2. Seleccionar `modo_vista`: `completo`, `sin_plato`, `carcasa_transparente` o `solo_mecanica`.

### B. Apertura y Regeneración en FreeCAD
Para regenerar o validar los sólidos B-Rep (`isValid() == True` y 1 sólido manifold por pieza) desde consola:
```bash
flatpak run --command=FreeCADCmd org.freecad.FreeCAD hardware/mechanics/CADs/generate_freecad_2wd.py
```

### C. Parámetros de Impresión 3D (Laminado FDM)
- **Carcasa Externa (`carcasa_externa_2wd.stl`):** PETG o PLA+, capa $0.20\text{ mm}$, 3 perímetros ($1.2\text{ mm}$), relleno $20\%$ Giroide.
- **Plato Porta-Objetos (`plato_porta_objetos_2wd.stl`):** PETG o ABS, 4 perímetros, relleno $25\%$, orientación plana sobre la base del plato.

### D. Simulación Física y Dinámica en Python Local
```bash
python3 hardware/mechanics/calculations/simulacion_fisica_robot_2wd.py --payload 1.0
```
Opciones: `--payload <kg>`, `--no-plot`, `--output-img <ruta>`.
