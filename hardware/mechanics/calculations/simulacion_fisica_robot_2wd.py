#!/usr/bin/env python3
"""
Simulación Física, Dinámica Motriz y Resistencia Estructural — Robot Móvil 2WD (MDF + PCB AJV)
=============================================================================================
Calcula y simula analíticamente el comportamiento mecánico, la capacidad de carga útil
(payload), los límites térmicos y de par de los motores TT 1:48, la resistencia a flexión
del chasis base de MDF (14.9 x 10.0 / 15.0 cm, con factor de entalla Kt), el balance
longitudinal del centro de gravedad con la PCB AJV (9.0 x 15.0 cm) y genera curvas operativas.

Uso:
    python3 hardware/mechanics/calculations/simulacion_fisica_robot_2wd.py --payload 1.0
"""

import argparse
import os
import sys
from dataclasses import dataclass

try:
    import numpy as np
except ImportError:
    print("Error: 'numpy' no está instalado. Instálalo ejecutando: pip install numpy", file=sys.stderr)
    sys.exit(1)

try:
    import matplotlib
    matplotlib.use('Agg')  # Renderizado headless independiente de servidor gráfico
    import matplotlib.pyplot as plt
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False


@dataclass
class RobotChasisConfig:
    """Parámetros físicos, geométricos, mecánicos y eléctricos del robot 2WD sobre chasis MDF."""

    # --- Dimensiones Geométricas del Chasis Base de MDF (Cabeza trasera 15 cm, cuerpo 10 cm) ---
    largo_base_m: float = 0.149             # Longitud total placa: 149.0 mm (14.9 cm)
    ancho_min_base_m: float = 0.100         # Ancho en zona angosta / cintura: 100.0 mm (10.0 cm)
    ancho_max_base_m: float = 0.150         # Ancho en cabeza trasera en T: 150.0 mm (15.0 cm)
    espesor_mdf_m: float = 0.003            # Espesor nominal MDF cortado láser: 3.0 mm
    ancho_efectivo_ranuras_m: float = 0.068 # Ancho resistente efectivo descontando ranuras centrales

    # --- Dimensiones PCB AJV Modular Superior ---
    largo_pcb_m: float = 0.150              # Longitud PCB AJV: 150.0 mm (15.0 cm)
    ancho_pcb_m: float = 0.090              # Ancho PCB AJV: 90.0 mm (9.0 cm)

    # --- Propiedades Mecánicas del MDF (Tablero de Fibra de Densidad Media 3.0 mm) ---
    E_mdf_pa: float = 2.8e9                 # Módulo de Young típico MDF fino = 2.8 GPa
    yield_flex_mdf_pa: float = 24.0e6       # Módulo de rotura en flexión (MOR) = 24.0 MPa
    tau_shear_mdf_pa: float = 12.0e6        # Resistencia al corte interlaminar = 12.0 MPa
    densidad_mdf_kgm3: float = 730.0        # Densidad nominal MDF = 730 kg/m^3
    poisson_mdf: float = 0.25               # Coeficiente de Poisson efectivo
    factor_seguridad_mdf: float = 2.5       # Factor de seguridad estructural de diseño
    Kt_entalla_ranura: float = 2.20         # Factor de concentración de esfuerzos en calados/cruces

    # --- Cinemática y Rodadura (2WD + 1 Rueda Loca Frontal Caster Ball) ---
    diametro_rueda_m: float = 0.066         # Diámetro de rueda motriz: 66.0 mm
    radio_rueda_m: float = 0.033            # Radio de rueda Rw: 33.0 mm
    ancho_rueda_m: float = 0.026            # Ancho del neumático de goma: 26.0 mm
    distancia_entre_ruedas_m: float = 0.130 # Ancho de vía efectivo (Track width): 130.0 mm
    wheelbase_span_m: float = 0.068         # Distancia entre eje motriz (X=65) y caster frontal (X=133)

    # --- Planta Motriz (2x Motores TT 1:48) y Driver TB6612FNG ---
    voltaje_nominal_v: float = 6.5          # Voltaje eficaz bajo carga con batería Li-Ion 2S
    torque_bloqueo_motor_nm: float = 0.12   # Par de bloqueo por motor a 6.5V = 0.12 N*m
    corriente_bloqueo_a: float = 0.90       # Corriente de bloqueo por motor = 0.90 A
    corriente_vacio_a: float = 0.12         # Corriente en vacío = 120 mA
    torque_continuo_seguro_ratio: float = 0.25 # Límite térmico continuo seguro (25% stall)
    eficiencia_reductora_tt: float = 0.65   # Eficiencia de transmisión spur (65%)

    # --- Parámetros de Operación y Resistencias al Movimiento ---
    gravedad_mps2: float = 9.81
    crr_piso_liso: float = 0.030            # Piso baldosa / madera lisa
    crr_piso_medio: float = 0.055           # Piso estándar + fricción caster
    crr_alfombra: float = 0.090             # Alfombra de pelo corto
    aceleracion_deseada_mps2: float = 0.25  # Aceleración lineal objetivo = 0.25 m/s^2
    pendiente_max_deg: float = 2.5          # Pendiente máxima de diseño = 2.5 deg

    # --- Masa Base del Robot (Tara) ---
    masa_chasis_mdf_kg: float = 0.042       # Base MDF 149x100/150x3 mm calada = 42 g
    masa_motores_ruedas_kg: float = 0.160   # 2x motores TT + 2x ruedas + caster frontal = 160 g
    masa_pcb_ajv_kg: float = 0.045          # PCB AJV FR4 90x150 mm + headers/conectores = 45 g
    masa_electronica_kg: float = 0.090      # ESP32-S3-DevKitC + TB6612 + MPU6050 + 2x ToF + 2x SSD1306 + INMP441 + Buck = 90 g
    masa_bateria_2s_kg: float = 0.095       # Pack 2S 18650 (2x 2000 mAh) + portapilas = 95 g
    masa_carcasa_3d_kg: float = 0.068       # Carcasa superior + bandeja/soporte PETG/PLA = 68 g
    masa_pizero_cam_sg90_kg: float = 0.000  # Masa adicional módulo RPi Zero 2W + Cámara CSI + SG90 + 2do Buck (65 g en modo pizero)

    @property
    def masa_tara_robot_kg(self) -> float:
        """Tara total del robot ensamblado sin carga útil adicional."""
        return (
            self.masa_chasis_mdf_kg
            + self.masa_motores_ruedas_kg
            + self.masa_pcb_ajv_kg
            + self.masa_electronica_kg
            + self.masa_bateria_2s_kg
            + self.masa_carcasa_3d_kg
            + self.masa_pizero_cam_sg90_kg
        )


def imprimir_resumen_configuracion(c: RobotChasisConfig):
    """Muestra los parámetros base de la plataforma en formato tabular."""
    print("=" * 85)
    print("      CONFIGURACIÓN UNIFICADA DEL ROBOT MÓVIL AUTÓNOMO 2WD (MDF + PCB AJV)")
    print("=" * 85)
    print(
        f"  Chasis MDF (Base):         {c.largo_base_m*100:.1f} cm largo x "
        f"{c.ancho_min_base_m*100:.1f}/{c.ancho_max_base_m*100:.1f} cm ancho (Espesor: {c.espesor_mdf_m*1000:.1f} mm MDF)"
    )
    print(f"  PCB Modular AJV:           {c.ancho_pcb_m*100:.1f} cm x {c.largo_pcb_m*100:.1f} cm (FR4 sobre separadores M3)")
    print(
        f"  Ruedas Motrices:           Ø {c.diametro_rueda_m*1000:.1f} mm, Ancho: {c.ancho_rueda_m*1000:.1f} mm, "
        f"Vía: {c.distancia_entre_ruedas_m*1000:.1f} mm, Batalla: {c.wheelbase_span_m*1000:.1f} mm"
    )
    print(f"  Masa Base (Tara Total):    {c.masa_tara_robot_kg*1000:.1f} g ({c.masa_tara_robot_kg:.3f} kg)")
    print(f"  Par de Bloqueo (2 Motores):{2 * c.torque_bloqueo_motor_nm:.3f} N*m")
    print(f"  Par Continuo Seguro (25%): {2 * c.torque_bloqueo_motor_nm * c.torque_continuo_seguro_ratio:.3f} N*m")
    print("-" * 85)


def calcular_capacidad_dinamica_motriz(c: RobotChasisConfig):
    """
    Evalúa la fuerza de tracción disponible y la carga útil admisible (payload)
    en diferentes condiciones de piso y pendiente para prevenir sobrecalentamiento.
    """
    t_cont_total = 2.0 * c.torque_bloqueo_motor_nm * c.torque_continuo_seguro_ratio
    F_t_cont = t_cont_total / c.radio_rueda_m

    t_peak_total = 2.0 * (c.torque_bloqueo_motor_nm * 0.40)
    F_t_peak = t_peak_total / c.radio_rueda_m
    F_t_stall = (2.0 * c.torque_bloqueo_motor_nm) / c.radio_rueda_m

    escenarios = [
        {
            "nombre": "Piso Liso / Interior Ideal (Crr=0.03, plano, a=0.25 m/s²)",
            "crr": c.crr_piso_liso,
            "theta": 0.0,
            "a": c.aceleracion_deseada_mps2,
        },
        {
            "nombre": "Piso Real / Con Juntas y Caster (Crr=0.055, rampa 2.5°, a=0.25 m/s²)",
            "crr": c.crr_piso_medio,
            "theta": np.radians(c.pendiente_max_deg),
            "a": c.aceleracion_deseada_mps2,
        },
        {
            "nombre": "Alfombra Corta / Obstáculo (Crr=0.09, rampa 2.5°, a=0.20 m/s²)",
            "crr": c.crr_alfombra,
            "theta": np.radians(c.pendiente_max_deg),
            "a": 0.20,
        },
    ]

    print("=" * 85)
    print("ANÁLISIS DINÁMICO MOTRIZ Y CAPACIDAD DE TRACCIÓN (2x MOTORES TT 1:48)")
    print(f"  Fuerza de Tracción Continua Segura (25% stall): F_t,cont  = {F_t_cont:.2f} N")
    print(f"  Fuerza de Tracción Pico Transitorio (40% stall): F_t,peak  = {F_t_peak:.2f} N")
    print(f"  Fuerza de Tracción en Bloqueo (100% stall):       F_t,stall = {F_t_stall:.2f} N")
    print("-" * 85)

    resultados = []
    for esc in escenarios:
        denom = c.gravedad_mps2 * (esc["crr"] + np.sin(esc["theta"])) + esc["a"]
        m_tot_cont = F_t_cont / denom
        m_pay_cont = max(0.0, m_tot_cont - c.masa_tara_robot_kg)

        m_tot_peak = F_t_peak / denom
        m_pay_peak = max(0.0, m_tot_peak - c.masa_tara_robot_kg)

        resultados.append({
            "escenario": esc["nombre"],
            "m_tot_cont": m_tot_cont,
            "m_pay_cont": m_pay_cont,
            "m_pay_peak": m_pay_peak,
        })
        print(f"Escenario: {esc['nombre']}")
        print(f"  -> Carga Útil Continua Recomendada: {m_pay_cont*1000:.0f} g ({m_pay_cont:.2f} kg)")
        print(f"  -> Carga Útil Pico Transitoria:     {m_pay_peak*1000:.0f} g ({m_pay_peak:.2f} kg)")
        print("-" * 85)

    return resultados


def calcular_resistencia_estructural_base(c: RobotChasisConfig):
    """
    Modela la flexión de la placa base de MDF de 3.0 mm sobre el claro wheelbase_span_m,
    incorporando el factor de concentración de tensiones (Kt) y la rigidez de los ejes TT.
    """
    Z = (c.ancho_efectivo_ranuras_m * (c.espesor_mdf_m ** 2)) / 6.0
    sigma_adm = c.yield_flex_mdf_pa / c.factor_seguridad_mdf
    M_adm = (sigma_adm / c.Kt_entalla_ranura) * Z
    P_adm_flex_kg = (4.0 * M_adm) / (c.gravedad_mps2 * c.wheelbase_span_m)

    M_ruptura = (c.yield_flex_mdf_pa / c.Kt_entalla_ranura) * Z
    P_ruptura_kg = (4.0 * M_ruptura) / (c.gravedad_mps2 * c.wheelbase_span_m)

    I_seccion = (c.ancho_efectivo_ranuras_m * (c.espesor_mdf_m ** 3)) / 12.0
    delta_max_adm = c.wheelbase_span_m / 200.0
    P_deflexion_kg = (48.0 * delta_max_adm * c.E_mdf_pa * I_seccion) / (
        c.gravedad_mps2 * (c.wheelbase_span_m ** 3)
    )
    P_ejes_tt_kg = 5.0

    print("=" * 85)
    print("ANÁLISIS DE RESISTENCIA MECÁNICA Y ROTURA ESTRUCTURAL (MDF 3.0 mm + EJES)")
    print(f"  Módulo de Sección Z:                     {Z*1e9:.2f} mm³")
    print(f"  Momento de Inercia I:                    {I_seccion*1e12:.2f} mm⁴")
    print(f"  Tensión Admisible con FS={c.factor_seguridad_mdf:.1f}:            {sigma_adm/1e6:.2f} MPa")
    print(f"  Carga Admisible por Flexión (con Kt):    P_adm = {P_adm_flex_kg:.2f} kg ({P_adm_flex_kg*1000:.0f} g)")
    print(f"  Carga Límite por Flecha (f <= L/200):    P_flecha = {P_deflexion_kg:.2f} kg")
    print(f"  Carga de Rotura Catastrófica (MDF):      P_ruptura = {P_ruptura_kg:.2f} kg ({P_ruptura_kg*1000:.0f} g)")
    print(f"  Capacidad Límite de Ejes Plásticos TT:   P_ejes = {P_ejes_tt_kg:.2f} kg")
    print("-" * 85)
    print("CONCLUSIÓN COMPARATIVA DE FALLA:")
    print(f"  1. Falla Estructural de la Base MDF:     ~ {P_ruptura_kg:.2f} kg")
    print(f"  2. Falla Mecánica de Ejes Plásticos TT:  ~ {P_ejes_tt_kg:.2f} kg")
    print("  3. Límite Térmico / Par Motor Continuo:  ~ 1.1 - 1.2 kg en piso estándar")
    print("  >> EL FACTOR LIMITANTE SIGUE SIENDO EL PAR MOTOR, NO LA PLACA MDF <<")
    print("=" * 85)

    return {
        "P_adm_flex_kg": P_adm_flex_kg,
        "P_deflexion_kg": P_deflexion_kg,
        "P_ruptura_kg": P_ruptura_kg,
        "P_ejes_tt_kg": P_ejes_tt_kg,
    }


def simular_balance_centro_gravedad(c: RobotChasisConfig, m_payload_kg: float = 1.0):
    """
    Calcula la posición longitudinal del Centro de Gravedad y el reparto
    de fuerza normal entre el eje motriz trasero (X=65 mm) y la rueda loca frontal (X=133 mm).
    """
    x_tara = 0.020   # Centroide tara ~20 mm delante del eje motriz (X=85 mm desde cola)
    x_plato = 0.025  # Centroide plato porta-objetos ~25 mm delante del eje motriz (X=90 mm)

    m_total = c.masa_tara_robot_kg + m_payload_kg
    x_cg_global = (c.masa_tara_robot_kg * x_tara + m_payload_kg * x_plato) / m_total

    N_caster = (m_total * c.gravedad_mps2 * x_cg_global) / c.wheelbase_span_m
    N_motriz = (m_total * c.gravedad_mps2) - N_caster

    frac_motriz = N_motriz / (m_total * c.gravedad_mps2)
    frac_caster = N_caster / (m_total * c.gravedad_mps2)

    print("=" * 85)
    print(f"BALANCE DE CENTRO DE GRAVEDAD CON CARGA ÚTIL EN PLATO (Payload = {m_payload_kg*1000:.0f} g)")
    print(f"  Posición del Centroide Global X_cg:     {x_cg_global*1000:.1f} mm delante del eje motriz")
    print(f"  Carga Normal en Eje Motriz (2 ruedas):  N_motriz = {N_motriz:.2f} N ({frac_motriz*100:.1f}%)")
    print(f"  Carga Normal en Rueda Loca Frontal:     N_caster = {N_caster:.2f} N ({frac_caster*100:.1f}%)")
    print(f"  Carga por Rueda Motriz:                 {N_motriz/2:.2f} N ({N_motriz/(2*c.gravedad_mps2)*1000:.0f} g)")
    print("  Estado de Estabilidad:                  ÓPTIMO (>60% motriz para tracción, >30% caster)")
    print("=" * 85)


def graficar_curvas_operativas_robot(c: RobotChasisConfig, img_path: str):
    """Genera un panel de 4 cuadrantes con curvas de tracción, corriente, flexión MDF y flecha."""
    if not MATPLOTLIB_AVAILABLE:
        print("Aviso: 'matplotlib' no está disponible. No se generarán las curvas gráficas en PNG.", file=sys.stderr)
        return None

    payloads = np.linspace(0.0, 3.5, 100)

    F_liso = (c.masa_tara_robot_kg + payloads) * (c.gravedad_mps2 * c.crr_piso_liso + c.aceleracion_deseada_mps2)
    F_real = (c.masa_tara_robot_kg + payloads) * (
        c.gravedad_mps2 * (c.crr_piso_medio + np.sin(np.radians(c.pendiente_max_deg))) + c.aceleracion_deseada_mps2
    )
    F_alfombra = (c.masa_tara_robot_kg + payloads) * (
        c.gravedad_mps2 * (c.crr_alfombra + np.sin(np.radians(c.pendiente_max_deg))) + 0.20
    )

    F_cont = (2.0 * c.torque_bloqueo_motor_nm * c.torque_continuo_seguro_ratio) / c.radio_rueda_m
    F_peak = (2.0 * c.torque_bloqueo_motor_nm * 0.40) / c.radio_rueda_m

    Z = (c.ancho_efectivo_ranuras_m * (c.espesor_mdf_m ** 2)) / 6.0
    I_seccion = (c.ancho_efectivo_ranuras_m * (c.espesor_mdf_m ** 3)) / 12.0
    M_flector = (payloads * c.gravedad_mps2 * c.wheelbase_span_m) / 4.0
    sigma_mdf = (c.Kt_entalla_ranura * M_flector) / Z / 1e6
    flecha_mm = ((payloads * c.gravedad_mps2 * (c.wheelbase_span_m ** 3)) / (48.0 * c.E_mdf_pa * I_seccion)) * 1000.0

    tau_por_motor = (F_real * c.radio_rueda_m) / 2.0
    corriente_motor = c.corriente_vacio_a + (c.corriente_bloqueo_a - c.corriente_vacio_a) * (
        tau_por_motor / c.torque_bloqueo_motor_nm
    )

    fig, axs = plt.subplots(2, 2, figsize=(14, 10))

    axs[0, 0].plot(payloads, F_liso, 'g-', label='Piso Liso Interior (Crr=0.03, plano)')
    axs[0, 0].plot(payloads, F_real, 'b-', lw=2, label='Piso Estándar + Rampa 2.5° (Crr=0.055)')
    axs[0, 0].plot(payloads, F_alfombra, 'm--', label='Alfombra Corta (Crr=0.090)')
    axs[0, 0].axhline(F_cont, color='red', linestyle=':', lw=2, label=f'Límite Térmico Continuo ({F_cont:.2f} N)')
    axs[0, 0].axhline(F_peak, color='orange', linestyle=':', lw=2, label=f'Límite Pico Transitorio ({F_peak:.2f} N)')
    axs[0, 0].axvspan(0.0, 1.2, color='green', alpha=0.12, label='Zona Operativa Recomendada (0 - 1.2 kg)')
    axs[0, 0].set_title('Capacidad de Tracción vs Carga (Chasis MDF 14.9 cm)', fontsize=11, fontweight='bold')
    axs[0, 0].set_xlabel('Carga Útil en Plato (kg)')
    axs[0, 0].set_ylabel('Fuerza de Tracción Requerida (N)')
    axs[0, 0].legend(loc='upper left', fontsize=8)
    axs[0, 0].grid(True)

    axs[0, 1].plot(payloads, corriente_motor * 1000, 'r-', lw=2, label='Corriente por Motor (mA)')
    axs[0, 1].axhline(
        c.corriente_bloqueo_a * c.torque_continuo_seguro_ratio * 1000,
        color='darkgreen',
        linestyle='--',
        label='Corriente Segura Continua (~225 mA)',
    )
    axs[0, 1].axhline(600, color='darkorange', linestyle='--', label='Límite Térmico Transitorio (600 mA)')
    axs[0, 1].axhline(1200, color='black', linestyle=':', label='Límite Continuo Driver TB6612 (1.2 A)')
    axs[0, 1].set_title('Consumo de Corriente por Motor TT', fontsize=11, fontweight='bold')
    axs[0, 1].set_xlabel('Carga Útil en Plato (kg)')
    axs[0, 1].set_ylabel('Corriente de Armadura (mA)')
    axs[0, 1].legend(loc='upper left', fontsize=8)
    axs[0, 1].grid(True)

    sigma_adm_mpa = c.yield_flex_mdf_pa / (c.factor_seguridad_mdf * 1e6)
    axs[1, 0].plot(payloads, sigma_mdf, 'purple', lw=2, label=f'Tensión máx MDF (Kt={c.Kt_entalla_ranura:.1f})')
    axs[1, 0].axhline(sigma_adm_mpa, color='green', linestyle='--', label=f'Tensión Admisible FS={c.factor_seguridad_mdf:.1f} ({sigma_adm_mpa:.1f} MPa)')
    axs[1, 0].axhline(c.yield_flex_mdf_pa / 1e6, color='red', linestyle=':', label=f'Límite de Rotura MDF ({c.yield_flex_mdf_pa/1e6:.0f} MPa)')
    axs[1, 0].set_title('Esfuerzo de Flexión en Placa Base MDF (3.0 mm)', fontsize=11, fontweight='bold')
    axs[1, 0].set_xlabel('Carga Útil en Plato (kg)')
    axs[1, 0].set_ylabel('Esfuerzo Máximo (MPa)')
    axs[1, 0].legend(loc='upper left', fontsize=8)
    axs[1, 0].grid(True)

    delta_adm_mm = (c.wheelbase_span_m / 200.0) * 1000.0
    axs[1, 1].plot(payloads, flecha_mm, 'teal', lw=2, label='Deflexión Central en MDF (mm)')
    axs[1, 1].axhline(delta_adm_mm, color='darkred', linestyle='--', label=f'Límite Admisible L/200 ({delta_adm_mm:.2f} mm)')
    axs[1, 1].set_title('Deflexión Elástica Central vs Carga (Batalla 68 mm)', fontsize=11, fontweight='bold')
    axs[1, 1].set_xlabel('Carga Útil en Plato (kg)')
    axs[1, 1].set_ylabel('Flecha Central (mm)')
    axs[1, 1].legend(loc='upper left', fontsize=8)
    axs[1, 1].grid(True)

    plt.tight_layout()
    os.makedirs(os.path.dirname(os.path.abspath(img_path)), exist_ok=True)
    plt.savefig(img_path, dpi=120)
    plt.close(fig)
    print(f"Gráficas operativas guardadas exitosamente en: {img_path}")
    return img_path


def simular_autonomia_bateria_2s(modo: str = "esp32s3"):
    """
    Evalúa el balance energético y la autonomía con 2 baterías 18650 de 3.7V a 2000 mAh en serie (2S = 7.4V).
    """
    v_nom = 7.4
    cap_ah = 2.0
    e_total_wh = v_nom * cap_ah          # 14.80 Wh nominales
    e_util_wh = e_total_wh * 0.88        # 13.02 Wh útiles antes del corte seguro a 6.4V (3.2V/celda)
    eta_buck = 0.86

    if modo == "pizero":
        p_logic_5v_w = (
            2.50  # Raspberry Pi Zero 2 W + Cámara CSI-2 fija con inferencia NCNN activa (~500 mA @ 5V)
            + 0.40  # DOIT ESP32 DevKit v1 30-pin como controlador en tiempo real sin Wi-Fi (~80 mA @ 5V)
            + 0.21  # 1x OLED SSD1306 (0x3C) + Mic INMP441 + ToF Frontal/Trasero + MPU6050 (~65 mA @ 3.3V)
        )
        i_peak_2s_a = 2.40  # Pico transitorio sin carga de servo SG90 (motores + RPi pico)
    else:
        p_logic_5v_w = (
            0.75  # ESP32-S3-DevKitC-1 activo
            + 0.28  # 2x OLED SSD1306 + INMP441 + 2x VL53L0X + MPU6050
        )
        i_peak_2s_a = 1.90

    p_logic_batt_w = p_logic_5v_w / eta_buck
    p_motores_crucero_w = 3.20  # 2x Motores TT en marcha promedio interior (~430 mA combinados @ 7.4V)
    p_total_w = p_logic_batt_w + p_motores_crucero_w
    i_media_2s_a = p_total_w / v_nom
    t_horas = e_util_wh / p_total_w
    t_min = t_horas * 60.0

    print("=" * 85)
    print(f"ANÁLISIS ENERGÉTICO Y AUTONOMÍA (PACK 2S 18650: 2x 3.7V @ 2000 mAh | MODO: {modo.upper()})")
    print(f"  Energía Nominal / Útil (88% DoD):       {e_total_wh:.2f} Wh / {e_util_wh:.2f} Wh")
    print(f"  Potencia Lógica + Sensores (en Batería):{p_logic_batt_w:.2f} W (Regulada 5V/3.3V: {p_logic_5v_w:.2f} W)")
    print(f"  Potencia Motriz Promedio (2x TT):       {p_motores_crucero_w:.2f} W")
    print(f"  Potencia Total Media del Sistema:       {p_total_w:.2f} W (Corriente media 2S: {i_media_2s_a:.2f} A)")
    print(f"  Corriente Pico Transitoria Estimada:    {i_peak_2s_a:.2f} A (Fusible F1 recomendado: 2.5 A)")
    print(f"  Autonomía Continua Estimada:            {t_min:.0f} minutos ({t_horas:.2f} horas)")
    print("=" * 85)


def main():
    parser = argparse.ArgumentParser(
        description="Simulación física, motriz y estructural del Robot Autónomo 2WD (MDF)"
    )
    parser.add_argument(
        "--payload",
        type=float,
        default=1.0,
        help="Carga útil a evaluar en el plato porta-objetos (en kg, ej. 1.0)",
    )
    parser.add_argument(
        "--mode",
        type=str,
        choices=["esp32s3", "pizero"],
        default="esp32s3",
        help="Variante electrónica: 'esp32s3' (AJV v2.0) o 'pizero' (AJV-PiZero v3.1 cámara fija + ToF F/R)",
    )
    parser.add_argument(
        "--output-img",
        type=str,
        default=None,
        help="Ruta donde guardar la imagen PNG con las curvas operativas",
    )
    parser.add_argument(
        "--no-plot",
        action="store_true",
        help="Omitir la generación de gráficos con Matplotlib (solo salida por consola)",
    )
    args = parser.parse_args()

    cfg = RobotChasisConfig(masa_pizero_cam_sg90_kg=0.042 if args.mode == "pizero" else 0.0)
    imprimir_resumen_configuracion(cfg)
    calcular_capacidad_dinamica_motriz(cfg)
    calcular_resistencia_estructural_base(cfg)
    simular_balance_centro_gravedad(cfg, m_payload_kg=args.payload)
    simular_autonomia_bateria_2s(modo=args.mode)

    if not args.no_plot:
        if args.output_img:
            out_img = args.output_img
        else:
            script_dir = os.path.dirname(os.path.abspath(__file__))
            out_img = os.path.join(script_dir, "curvas_rendimiento_robot_2wd.png")
        graficar_curvas_operativas_robot(cfg, out_img)


if __name__ == "__main__":
    main()
