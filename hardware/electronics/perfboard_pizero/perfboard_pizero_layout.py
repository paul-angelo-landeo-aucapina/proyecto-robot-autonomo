#!/usr/bin/env python3
"""
Deterministic 2.54 mm single-sided phenolic bakelite perfboard layout generator
and electrical/mechanical validator for AJV-PiZero v3.1 (90 x 150 mm class).

Outputs:
  - perfboard_top_layout.svg / .png     (Component side + top insulated jumpers)
  - perfboard_bottom_busbars.svg / .png (Mirrored bottom copper view: AWG 18 Star Ground + ~7.4V busbars)
"""

from __future__ import annotations

from dataclasses import dataclass
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
PITCH = 2.54  # mm per perfboard hole

# Usable 2.54 mm perfboard matrix inside 90 x 150 mm (48 cols x 28 rows -> 119.38 x 68.58 mm)
NCOLS = 48
NROWS = 28

# SVG canvas parameters (in px, 1 hole = CELL px)
CELL = 26
MARGIN_L = 88
MARGIN_R = 265
MARGIN_T = 114
MARGIN_B = 96


@dataclass
class PinNode:
    ref: str
    pin: str
    label: str
    net: str
    col: int
    row: int


@dataclass
class ComponentBox:
    ref: str
    title: str
    col_min: float
    row_min: float
    col_max: float
    row_max: float
    color: str
    note: str = ""


@dataclass
class TraceSegment:
    net: str
    layer: str  # "BOTTOM_BUS", "BOTTOM_LEAD", "TOP_JUMPER"
    points: list[tuple[int, int]]
    color: str
    width_px: float
    label: str = ""


def build_design():
    pins: list[PinNode] = []
    boxes: list[ComponentBox] = []
    traces: list[TraceSegment] = []

    def add_pin(ref: str, pin: str, label: str, net: str, col: int, row: int):
        pins.append(PinNode(ref, pin, label, net, col, row))

    # -----------------------------------------------------------------------
    # 1. DOIT ESP32 DevKit v1 (30-pin) at Cols 4..18, Rows 10 & 20
    # -----------------------------------------------------------------------
    u1_top_30_to_16 = [
        ("16", "D23", "MOT_AIN2"),
        ("17", "SCL0", "I2C0_SCL"),
        ("18", "TX0", "NC"),
        ("19", "RX0", "NC"),
        ("20", "SDA0", "I2C0_SDA"),
        ("21", "D19", "MOT_AIN1"),
        ("22", "D18", "MOT_PWMA"),
        ("23", "D5", "MOT_PWMB"),
        ("24", "TX2", "ESP_UART2_TX"),
        ("25", "RX2", "ESP_UART2_RX"),
        ("26", "D4", "I2C1_SDA"),
        ("27", "D2", "I2S_WS"),
        ("28", "D15", "I2S_SCK"),
        ("29", "GND", "DGND"),
        ("30", "3V3", "+3V3"),
    ]
    for i, (pnum, lbl, net) in enumerate(u1_top_30_to_16):
        add_pin("U1", pnum, lbl, net, 4 + i, 10)

    u1_bot_1_to_15 = [
        ("1", "EN", "NC"),
        ("2", "VP", "EXP_GPIO36_VP"),
        ("3", "VN", "I2S_SD"),
        ("4", "D34", "VBAT_ADC"),
        ("5", "D35", "IMU_INT"),
        ("6", "D32", "TOF_XSHUT_L"),
        ("7", "D33", "TOF_XSHUT_R"),
        ("8", "D25", "MOT_STBY"),
        ("9", "D26", "MOT_BIN1"),
        ("10", "D27", "MOT_BIN2"),
        ("11", "D14", "I2C1_SCL"),
        ("12", "D12", "NC_BOOT"),
        ("13", "D13", "EXP_GPIO13"),
        ("14", "GND", "DGND"),
        ("15", "VIN", "+5V"),
    ]
    for i, (pnum, lbl, net) in enumerate(u1_bot_1_to_15):
        add_pin("U1", pnum, lbl, net, 4 + i, 20)

    boxes.append(
        ComponentBox(
            "U1",
            "DOIT ESP32 30P\n(Antena a izq, USB der)",
            1.4,
            9.2,
            20.6,
            20.8,
            "#2563eb",
            "ANTENNA KEEPOUT (C0..C3, R9..R21)",
        )
    )

    # -----------------------------------------------------------------------
    # 2. Raspberry Pi Zero 2 W (Face-Up 2x20) at Cols 25..44, Rows 2 & 3
    # -----------------------------------------------------------------------
    rpi_nets_left_to_right_even = {
        2: "+5V",
        4: "+5V",
        6: "DGND",
        8: "PI_UART_TX",
        10: "PI_UART_RX",
        14: "DGND",
        20: "DGND",
        30: "DGND",
        34: "DGND",
    }
    rpi_nets_left_to_right_odd = {
        9: "DGND",
        11: "PI_GPIO17",
        13: "PI_GPIO27",
        15: "PI_GPIO22",
        25: "DGND",
        39: "DGND",
    }
    for k in range(20):
        col = 25 + k
        p_even = 2 * (k + 1)
        p_odd = 2 * k + 1
        net_e = rpi_nets_left_to_right_even.get(p_even, "NC")
        net_o = rpi_nets_left_to_right_odd.get(p_odd, "NC")
        lbl_e = net_e if net_e != "NC" else f"P{p_even}"
        lbl_o = net_o if net_o != "NC" else f"P{p_odd}"
        add_pin("U6", str(p_even), lbl_e, net_e, col, 2)
        add_pin("U6", str(p_odd), lbl_o, net_o, col, 3)

    boxes.append(
        ComponentBox(
            "U6",
            "Raspberry Pi Zero 2 W (Face-Up)\n(microSD izq | CSI-2 Flex -> der)",
            21.8,
            1.2,
            47.2,
            13.2,
            "#16a34a",
            "Bolted 4x M2.5 standoffs",
        )
    )

    # -----------------------------------------------------------------------
    # 3. High-Current Battery Entry (~7.4V), Switch, 2.5A Fuse & Star Ground
    # -----------------------------------------------------------------------
    # J1: KF301 5.08mm (2 holes spacing)
    add_pin("J1", "1", "BAT+", "VBAT_RAW", 4, 24)
    add_pin("J1", "2", "BAT-", "PGND", 6, 24)
    boxes.append(ComponentBox("J1", "J1 2S 7.4V\n(KF301)", 3.0, 23.2, 7.0, 25.4, "#dc2626"))

    # J2: Main Switch KF301 5.08mm
    add_pin("J2", "1", "SW_IN", "VBAT_RAW", 9, 24)
    add_pin("J2", "2", "SW_OUT", "VBAT_SW", 11, 24)
    boxes.append(ComponentBox("J2", "J2 SW >=5A\n(KF301)", 8.0, 23.2, 12.0, 25.4, "#ea580c"))

    # F1: 5x20mm Fuse holder (2.5A Fast)
    add_pin("F1", "1", "F_IN", "VBAT_SW", 13, 24)
    add_pin("F1", "2", "F_OUT", "VM", 20, 24)
    boxes.append(ComponentBox("F1", "F1 2.5A\nPortafusible", 12.6, 22.8, 20.4, 25.2, "#d97706"))

    # C1: 1000uF / 16V Low-ESR near TB6612 VM & Star Node
    add_pin("C1", "1", "C1+", "VM", 22, 24)
    add_pin("C1", "2", "C1-", "PGND", 22, 26)
    boxes.append(ComponentBox("C1", "C1 1000uF", 21.1, 23.2, 22.9, 26.8, "#b91c1c"))

    # Anti-Brownout Pi Isolation: D_ISO (1N5822) + C_HOLD (470uF/16V) + C2 (22uF)
    add_pin("D_ISO", "1", "A", "VM", 22, 22)
    add_pin("D_ISO", "2", "K", "VIN_BUCK", 22, 16)
    boxes.append(ComponentBox("D_ISO", "1N5822", 21.3, 15.5, 22.7, 22.5, "#f59e0b"))

    add_pin("C_HOLD", "1", "CH+", "VIN_BUCK", 23, 16)
    add_pin("C_HOLD", "2", "CH-", "SW_GND", 23, 19)
    boxes.append(ComponentBox("C_HOLD", "470uF", 22.2, 15.3, 23.8, 19.7, "#b91c1c"))

    # U3: MP1584EN Buck 5V (7x5 holes spacing: Col 24..31, Row 15..20)
    add_pin("U3", "1", "IN+", "VIN_BUCK", 24, 15)
    add_pin("U3", "2", "IN-", "SW_GND", 24, 20)
    add_pin("U3", "3", "OUT+", "+5V", 31, 15)
    add_pin("U3", "4", "OUT-", "SW_GND", 31, 20)
    boxes.append(ComponentBox("U3", "U3 Buck MP1584EN\n(Ajustar a 5.05V)", 23.4, 14.3, 31.6, 20.7, "#0284c7"))

    # C2 (22uF input bypass) + C3 (220uF/10V +5V output)
    add_pin("C2", "1", "C2+", "VIN_BUCK", 24, 14)
    add_pin("C2", "2", "C2-", "SW_GND", 25, 20)
    add_pin("C3", "1", "C3+", "+5V", 32, 15)
    add_pin("C3", "2", "C3-", "DGND", 32, 20)
    boxes.append(ComponentBox("C3", "220uF", 31.3, 14.3, 32.8, 20.7, "#0369a1"))

    # -----------------------------------------------------------------------
    # 4. TB6612FNG Dual Motor Driver (Cols 34..41, Rows 16 & 21) + J3/J4 Motors
    # -----------------------------------------------------------------------
    tb_bot = [
        ("1", "VM", "VM"),
        ("2", "VCC", "+3V3"),
        ("3", "GND", "PGND"),
        ("4", "AO1", "MOT_AO1"),
        ("5", "AO2", "MOT_AO2"),
        ("6", "BO2", "MOT_BO2"),
        ("7", "BO1", "MOT_BO1"),
        ("8", "GND", "PGND"),
    ]
    tb_top = [
        ("9", "PWMA", "MOT_PWMA"),
        ("10", "AIN2", "MOT_AIN2"),
        ("11", "AIN1", "MOT_AIN1"),
        ("12", "STBY", "MOT_STBY"),
        ("13", "BIN1", "MOT_BIN1"),
        ("14", "BIN2", "MOT_BIN2"),
        ("15", "PWMB", "MOT_PWMB"),
        ("16", "GND", "DGND"),
    ]
    for i, (pnum, lbl, net) in enumerate(tb_bot):
        add_pin("U2", pnum, lbl, net, 34 + i, 21)
    for i, (pnum, lbl, net) in enumerate(tb_top):
        add_pin("U2", pnum, lbl, net, 34 + i, 15)
    boxes.append(ComponentBox("U2", "U2 TB6612FNG", 33.4, 14.3, 41.6, 21.7, "#7c3aed"))

    # R10: 10k pull-down on MOT_STBY right beside U2:12 (37,15) & U2:16 (41,15)
    add_pin("R10", "1", "R10", "MOT_STBY", 33, 15)
    add_pin("R10", "2", "R10_G", "DGND", 33, 18)

    # C7: 100nF motor VM local ceramic beside U2:1 (34,21)
    add_pin("C7", "1", "C7+", "VM", 33, 21)
    add_pin("C7", "2", "C7-", "PGND", 33, 23)

    # J3 (MOTOR_L) & J4 (MOTOR_R) KF301 5.08mm directly beneath AO1/AO2/BO2/BO1
    add_pin("J3", "1", "ML1", "MOT_AO1", 36, 24)
    add_pin("J3", "2", "ML2", "MOT_AO2", 38, 24)
    boxes.append(ComponentBox("J3", "J3 MOT_L", 35.1, 23.2, 38.9, 25.4, "#9333ea"))

    add_pin("J4", "1", "MR1", "MOT_BO1", 40, 24)
    add_pin("J4", "2", "MR2", "MOT_BO2", 42, 24)
    boxes.append(ComponentBox("J4", "J4 MOT_R", 39.1, 23.2, 42.9, 25.4, "#9333ea"))

    # -----------------------------------------------------------------------
    # 5. Sensors, VBAT Divider, UART2 Protection, I2C Pull-ups, OLED & Mic
    # -----------------------------------------------------------------------
    # J6: Rear ToF VL53L0X (1x5 header, Rear Top Left, clear of ESP32 antenna)
    for i, (lbl, net) in enumerate(
        [("3V3", "+3V3"), ("GND", "DGND"), ("SCL", "I2C0_SCL"), ("SDA", "I2C0_SDA"), ("XSH", "TOF_XSHUT_R")]
    ):
        add_pin("J6", str(i + 1), lbl, net, 1, 2 + i)
    boxes.append(ComponentBox("J6", "J6 ToF_RER\n(0x29)", 0.3, 1.3, 2.2, 6.7, "#0d9488"))

    # VBAT_ADC Divider: R5 100k, R6 47k, C8 100nF (Cols 5..7, Rows 3..7)
    add_pin("R5", "1", "R5_V", "VM", 5, 3)
    add_pin("R5", "2", "R5_M", "VBAT_ADC", 5, 7)
    add_pin("R6", "1", "R6_M", "VBAT_ADC", 6, 7)
    add_pin("R6", "2", "R6_G", "DGND", 6, 3)
    add_pin("C8", "1", "C8+", "VBAT_ADC", 7, 7)
    add_pin("C8", "2", "C8-", "DGND", 7, 3)
    boxes.append(ComponentBox("DIV", "Divisor VBAT\n100k/47k/100n", 4.3, 2.3, 7.7, 7.7, "#ca8a04"))

    # R8 & R9: UART2 330R series protection (between U1 Col 12..13 and U6 Col 28..29)
    add_pin("R8", "1", "R8_PI", "PI_UART_TX", 14, 5)
    add_pin("R8", "2", "R8_ES", "ESP_UART2_RX", 11, 5)
    add_pin("R9", "1", "R9_ES", "ESP_UART2_TX", 11, 6)
    add_pin("R9", "2", "R9_PI", "PI_UART_RX", 14, 6)
    boxes.append(ComponentBox("UART", "R8/R9 330R\nUART2 Bridge", 10.3, 4.3, 14.7, 6.7, "#4f46e5"))

    # U4: MPU6050 GY-521 (Cols 16..20? No, Top Corridor Cols 16..20 has Rows 1..8 clear!)
    # Pin order 1..8 top-down: VCC, GND, SCL, SDA, XDA(NC), XCL(NC), AD0(GND), INT
    for i, (lbl, net) in enumerate(
        [
            ("VCC", "+3V3"),
            ("GND", "DGND"),
            ("SCL", "I2C0_SCL"),
            ("SDA", "I2C0_SDA"),
            ("XDA", "NC"),
            ("XCL", "NC"),
            ("AD0", "DGND"),
            ("INT", "IMU_INT"),
        ]
    ):
        add_pin("U4", str(i + 1), lbl, net, 18, 1 + i)
    boxes.append(ComponentBox("U4", "U4 GY-521\nMPU6050", 17.3, 0.4, 21.4, 8.6, "#0891b2"))

    # Decoupling Ceramic 100nF Caps + 3V3 LED
    add_pin("C4", "1", "C4+", "+5V", 19, 20)
    add_pin("C4", "2", "C4-", "DGND", 19, 22)
    add_pin("C6", "1", "C6+", "+3V3", 19, 10)
    add_pin("C6", "2", "C6-", "DGND", 19, 12)
    add_pin("C5", "1", "C5+", "+3V3", 16, 1)
    add_pin("C5", "2", "C5-", "DGND", 16, 3)

    # R1..R4: 4.7k I2C Pull-ups (Cols 43..45, Rows 15..18 — leaving Row 14 clear for DGND trunk)
    for idx, (rref, net, rr) in enumerate(
        [("R1", "I2C0_SDA", 15), ("R2", "I2C0_SCL", 16), ("R3", "I2C1_SDA", 17), ("R4", "I2C1_SCL", 18)]
    ):
        add_pin(rref, "1", f"{rref}_3V", "+3V3", 43, rr)
        add_pin(rref, "2", f"{rref}_S", net, 45, rr)

    # J7: Single SSD1306 OLED (0x3C on I2C1, Front Right Col 47, Rows 14..17)
    for i, (lbl, net) in enumerate([("GND", "DGND"), ("VCC", "+3V3"), ("SCL", "I2C1_SCL"), ("SDA", "I2C1_SDA")]):
        add_pin("J7", str(i + 1), lbl, net, 47, 14 + i)
    boxes.append(ComponentBox("J7", "J7 OLED\nI2C1", 46.2, 13.3, 47.9, 17.7, "#059669"))

    # J5: Front ToF VL53L0X (0x30 on I2C0, Front Nose Col 47, Rows 19..23)
    for i, (lbl, net) in enumerate(
        [("3V3", "+3V3"), ("GND", "DGND"), ("SCL", "I2C0_SCL"), ("SDA", "I2C0_SDA"), ("XSH", "TOF_XSHUT_L")]
    ):
        add_pin("J5", str(i + 1), lbl, net, 47, 19 + i)
    boxes.append(ComponentBox("J5", "J5 ToF_FRT\n(0x30)", 46.2, 18.3, 47.9, 23.7, "#0d9488"))

    # U5: INMP441 I2S Mic (Front-Bottom-Right Col 45, Rows 19..24 -> wait put at Col 44, Rows 20..25)
    # Wait: U2 ends at Col 41, J4 ends at Col 42, so Col 44 Rows 19..24 is clear! Wait: put C9 & D1/R7 there too.
    for i, (lbl, net) in enumerate(
        [("SCK", "I2S_SCK"), ("WS", "I2S_WS"), ("SD", "I2S_SD"), ("L/R", "DGND"), ("GND", "DGND"), ("VDD", "+3V3")]
    ):
        add_pin("U5", str(i + 1), lbl, net, 44, 19 + i)
    boxes.append(ComponentBox("U5", "U5 INMP441\nI2S Mic", 43.2, 18.4, 45.2, 24.6, "#be185d"))

    # C9 (100nF near INMP441) + R7 (1k) + D1 (3mm 3V3 LED)
    add_pin("C9", "1", "C9+", "+3V3", 45, 25)
    add_pin("C9", "2", "C9-", "DGND", 46, 25)
    add_pin("R7", "1", "R7_3V", "+3V3", 43, 26)
    add_pin("R7", "2", "R7_L", "LED_A", 45, 26)
    add_pin("D1", "2", "D1_A", "LED_A", 45, 27)
    add_pin("D1", "1", "D1_K", "DGND", 47, 27)

    # J9: 7-pin Expansion Header (Bottom-Left under J1? Wait Rows 26..27 Cols 8..14 is free above/below F1? No, F1 is Row 24)
    for i, (lbl, net) in enumerate(
        [
            ("3V3", "+3V3"),
            ("GND", "DGND"),
            ("G13", "EXP_GPIO13"),
            ("G36", "EXP_GPIO36_VP"),
            ("P17", "PI_GPIO17"),
            ("P27", "PI_GPIO27"),
            ("P22", "PI_GPIO22"),
        ]
    ):
        add_pin("J9", str(i + 1), lbl, net, 9 + i, 2)
    boxes.append(ComponentBox("J9", "J9 Expansion (1x7)", 8.3, 1.3, 15.7, 2.7, "#64748b"))

    # -----------------------------------------------------------------------
    # 6. BOTTOM COPPER BUSBARS (AWG 18 SOLID BARE WIRE) & LOCAL BENT LEADS
    #    ZERO cross-overs between bare copper rails on bottom side!
    # -----------------------------------------------------------------------
    # Trunk 1: PGND Star Bus (AWG 18) -> Row 27 from Col 6 (J1-) to Col 42 (U2:8 GND)
    traces.append(
        TraceSegment(
            "PGND",
            "BOTTOM_BUS",
            [(6, 24), (6, 27), (22, 27), (22, 26), (22, 27), (33, 27), (33, 23), (33, 27), (36, 27), (36, 21), (36, 27), (41, 27), (41, 21)],
            "#111827",
            5.0,
            "PGND (Rama 1 Motores AWG 18)",
        )
    )
    # Branch SW_GND (Trunk 2 AWG 18): insulated top bridge from GND_STAR (6,26) routing BELOW U1/ABOVE J2 & F1 -> (23,19)
    # Keeps fuse F1 cap 100% unobstructed for easy fuse replacement!
    traces.append(
        TraceSegment(
            "SW_GND",
            "TOP_JUMPER",
            [(6, 26), (3, 26), (3, 22), (21, 22), (23, 19)],
            "#334155",
            4.5,
            "SW_GND Puente Aislado AWG 18",
        )
    )
    traces.append(
        TraceSegment(
            "SW_GND",
            "BOTTOM_BUS",
            [(23, 19), (24, 20), (25, 20), (31, 20), (32, 20)],
            "#334155",
            4.5,
            "SW_GND (Rama 2 Buck AWG 18)",
        )
    )
    traces.append(
        TraceSegment(
            "PGND",
            "BOTTOM_LEAD",
            [(6, 24), (6, 26)],
            "#111827",
            4.5,
        )
    )

    # High-Current ~7.4V (VBAT_RAW / VBAT_SW / VM) Bottom Busbars (AWG 18 Red)
    traces.append(
        TraceSegment("VBAT_RAW", "BOTTOM_BUS", [(4, 24), (4, 23), (9, 23), (9, 24)], "#dc2626", 5.0, "~7.4V VBAT_RAW (AWG 18)")
    )
    traces.append(
        TraceSegment("VBAT_SW", "BOTTOM_BUS", [(11, 24), (11, 23), (13, 23), (13, 24)], "#ea580c", 5.0, "~7.4V VBAT_SW (AWG 18)")
    )
    # VM Bus: F1:2 (20,24) -> C1+ (22,24) -> D_ISO:A (22,22) -> Col 34 Row 22 -> U2:1 VM (34,21) & C7+ (33,21)
    # Note: stays strictly ABOVE Row 24 J3/J4 motors (Cols 36..42) and ABOVE PGND (Row 27)!
    traces.append(
        TraceSegment(
            "VM",
            "BOTTOM_BUS",
            [(20, 24), (22, 24), (22, 22), (34, 22), (34, 21), (33, 21)],
            "#b91c1c",
            5.0,
            "VM ~7.4V Motores (AWG 18)",
        )
    )
    # VIN_BUCK (isolated ~7.0V post-Schottky): D_ISO:K (22,16) -> C_HOLD+ (23,16) -> (23,15) -> U3:1 IN+ (24,15) -> C2+ (24,14)
    traces.append(
        TraceSegment(
            "VIN_BUCK",
            "BOTTOM_BUS",
            [(22, 16), (23, 16), (23, 15), (24, 15), (24, 14)],
            "#f59e0b",
            4.2,
            "VIN_BUCK Aislado (Post-1N5822)",
        )
    )

    # +5.05V Regulated Busbar (AWG 18 Orange): U3:3 OUT+ (31,15) -> C3+ (32,15) -> Up to U6 5V (25,2)&(26,2) & Left to U1 VIN (18,20)
    traces.append(
        TraceSegment(
            "+5V",
            "BOTTOM_BUS",
            [(31, 15), (32, 15), (32, 13), (26, 13), (26, 2), (25, 2)],
            "#f97316",
            4.5,
            "+5.05V Pi Zero 2 W Bus (AWG 18)",
        )
    )
    traces.append(
        TraceSegment(
            "+5V",
            "TOP_JUMPER",
            [(31, 15), (21, 15), (21, 20), (19, 20), (18, 20)],
            "#f97316",
            3.0,
            "+5V -> ESP32 & C4+",
        )
    )

    # Trunk 3: DGND Logic Bus (AWG 20 Blue) — originates EXCLUSIVELY at C3- (32,20), planar perimeter Row 14 -> Col 46 -> Row 0!
    # Never crosses +5V (Cols 25..32) and never loops back to PGND (U2 pins 3,8 at Row 27)!
    traces.append(
        TraceSegment(
            "DGND",
            "BOTTOM_BUS",
            [(32, 20), (33, 20), (33, 18), (33, 14), (46, 14), (46, 0), (0, 0), (0, 3), (1, 3)],
            "#2563eb",
            3.8,
            "DGND Troncal Lógica (nace en C3-)",
        )
    )
    # DGND vertical drops down from Row 0 (never crossing pins in Row 2/3)
    for gcol, grow in [(6, 3), (7, 3), (10, 2), (16, 3), (27, 2), (31, 2), (34, 2), (39, 2), (41, 2)]:
        traces.append(TraceSegment("DGND", "BOTTOM_BUS", [(gcol, 0), (gcol, grow)], "#2563eb", 3.0))
    # U6 Row 3 GND pins (9, 25, 39) & U4 GND pins (18,2 and 18,7) & U1 GND (17,10 and 17,20) & C4-(19,22) & C6-(19,12)
    traces.append(
        TraceSegment(
            "DGND",
            "TOP_JUMPER",
            [(17, 0), (17, 10), (19, 12)],
            "#3b82f6",
            2.4,
            "DGND Puentes Superiores",
        )
    )
    traces.append(
        TraceSegment(
            "DGND",
            "TOP_JUMPER",
            [(17, 10), (17, 20), (19, 22)],
            "#3b82f6",
            2.4,
        )
    )
    traces.append(
        TraceSegment(
            "DGND",
            "TOP_JUMPER",
            [(18, 0), (18, 2), (18, 7)],
            "#3b82f6",
            2.4,
        )
    )
    traces.append(
        TraceSegment(
            "DGND",
            "TOP_JUMPER",
            [(29, 0), (29, 3)],
            "#3b82f6",
            2.4,
        )
    )
    traces.append(
        TraceSegment(
            "DGND",
            "TOP_JUMPER",
            [(37, 0), (37, 3)],
            "#3b82f6",
            2.4,
        )
    )
    traces.append(
        TraceSegment(
            "DGND",
            "TOP_JUMPER",
            [(44, 0), (44, 3)],
            "#3b82f6",
            2.4,
        )
    )
    traces.append(
        TraceSegment(
            "DGND",
            "TOP_JUMPER",
            [(33, 18), (41, 15)],
            "#3b82f6",
            2.4,
        )
    )
    traces.append(
        TraceSegment(
            "DGND",
            "TOP_JUMPER",
            [(46, 14), (47, 14), (47, 20), (46, 20), (44, 22), (44, 23), (46, 25), (47, 27)],
            "#3b82f6",
            2.4,
        )
    )

    # Top-side Insulated Signal & +3V3 Jumpers (AWG 24-26)
    signal_routes = [
        ("+3V3", [(18, 10), (19, 10), (16, 1), (9, 2), (1, 2), (18, 1), (35, 21), (43, 15), (43, 16), (43, 17), (43, 18), (47, 15), (47, 19), (44, 24), (45, 25), (43, 26)], "#10b981", "+3.3V Lógica"),
        ("I2C0_SCL", [(5, 10), (5, 8), (18, 3), (1, 4), (45, 16), (47, 21)], "#06b6d4", "I2C0 (Sensores)"),
        ("I2C0_SDA", [(8, 10), (8, 8), (18, 4), (1, 5), (45, 15), (47, 22)], "#0891b2"),
        ("I2C1_SCL", [(14, 20), (14, 21), (45, 18), (47, 16)], "#14b8a6", "I2C1 (OLED 0x3C)"),
        ("I2C1_SDA", [(14, 10), (14, 9), (45, 17), (47, 17)], "#0d9488"),
        ("ESP_UART2_TX", [(12, 10), (11, 6)], "#6366f1", "UART2 (330R)"),
        ("PI_UART_RX", [(14, 6), (29, 2)], "#6366f1"),
        ("PI_UART_TX", [(28, 2), (14, 5)], "#818cf8"),
        ("ESP_UART2_RX", [(11, 5), (13, 10)], "#818cf8"),
        ("MOT_STBY", [(11, 20), (11, 13), (33, 15), (37, 15)], "#a855f7", "TB6612 Control"),
        ("MOT_PWMA", [(10, 10), (10, 13), (34, 15)], "#a855f7"),
        ("MOT_AIN2", [(4, 10), (4, 13), (35, 15)], "#a855f7"),
        ("MOT_AIN1", [(9, 10), (9, 13), (36, 15)], "#a855f7"),
        ("MOT_BIN1", [(12, 20), (12, 13), (38, 15)], "#a855f7"),
        ("MOT_BIN2", [(13, 20), (13, 13), (39, 15)], "#a855f7"),
        ("MOT_PWMB", [(11, 10), (11, 12), (40, 15)], "#a855f7"),
        ("MOT_AO1", [(37, 21), (36, 24)], "#7c3aed"),
        ("MOT_AO2", [(38, 21), (38, 24)], "#7c3aed"),
        ("MOT_BO2", [(39, 21), (42, 24)], "#7c3aed"),
        ("MOT_BO1", [(40, 21), (40, 24)], "#7c3aed"),
        ("VBAT_ADC", [(5, 7), (6, 7), (7, 7), (7, 20)], "#eab308", "VBAT ADC"),
        ("VM", [(20, 24), (20, 22), (5, 22), (5, 3)], "#dc2626"),
        ("IMU_INT", [(18, 8), (8, 20)], "#ec4899"),
        ("TOF_XSHUT_L", [(9, 20), (9, 22), (47, 23)], "#0d9488"),
        ("TOF_XSHUT_R", [(10, 20), (1, 6)], "#0d9488"),
        ("I2S_SCK", [(16, 10), (44, 19)], "#f43f5e", "INMP441 I2S"),
        ("I2S_WS", [(15, 10), (44, 20)], "#f43f5e"),
        ("I2S_SD", [(6, 20), (44, 21)], "#f43f5e"),
        ("EXP_GPIO13", [(16, 20), (11, 2)], "#64748b"),
        ("EXP_GPIO36_VP", [(5, 20), (12, 2)], "#64748b"),
        ("PI_GPIO17", [(30, 3), (13, 2)], "#64748b"),
        ("PI_GPIO27", [(31, 3), (14, 2)], "#64748b"),
        ("PI_GPIO22", [(32, 3), (15, 2)], "#64748b"),
        ("LED_A", [(45, 26), (45, 27)], "#10b981"),
    ]
    for item in signal_routes:
        net, pts, col = item[0], item[1], item[2]
        lbl = item[3] if len(item) > 3 else ""
        traces.append(TraceSegment(net, "TOP_JUMPER", pts, col, 2.0, lbl))

    return pins, boxes, traces


def validate_design(pins: list[PinNode], boxes: list[ComponentBox], traces: list[TraceSegment]):
    # 1. Exact grid bounds and 1-pin-per-hole assertion
    occ: dict[tuple[int, int], list[PinNode]] = {}
    for p in pins:
        assert 0 <= p.col < NCOLS, f"Pin {p.ref}:{p.pin} out of cols: {p.col}"
        assert 0 <= p.row < NROWS, f"Pin {p.ref}:{p.pin} out of rows: {p.row}"
        occ.setdefault((p.col, p.row), []).append(p)
    dups = {k: v for k, v in occ.items() if len(v) > 1}
    assert not dups, f"Hole pin collision detected: {dups}"

    # 2. Verify active module courtyards do not collide with each other
    major_modules = [b for b in boxes if b.ref in ("U1", "U6", "U2", "U3", "U4", "U5", "J1", "J2", "F1", "J3", "J4", "J5", "J6", "J7", "J9")]
    for i in range(len(major_modules)):
        for j in range(i + 1, len(major_modules)):
            a, b = major_modules[i], major_modules[j]
            overlap_x = min(a.col_max, b.col_max) > max(a.col_min, b.col_min)
            overlap_y = min(a.row_max, b.row_max) > max(a.row_min, b.row_min)
            assert not (overlap_x and overlap_y), f"Module overlap: {a.ref} and {b.ref}"

    # 3. Verify bottom copper busbars do NOT cross each other on different nets
    bot_segs = []
    for t in traces:
        if t.layer.startswith("BOTTOM"):
            for a, b in zip(t.points, t.points[1:]):
                bot_segs.append((t.net, a, b))

    def seg_cross(p1, p2, p3, p4):
        x1, y1 = p1
        x2, y2 = p2
        x3, y3 = p3
        x4, y4 = p4
        if max(x1, x2) < min(x3, x4) or max(x3, x4) < min(x1, x2):
            return False
        if max(y1, y2) < min(y3, y4) or max(y3, y4) < min(y1, y2):
            return False
        # Strict collinear overlap or orthogonal intersection
        o1 = (x2 - x1) * (y3 - y1) - (y2 - y1) * (x3 - x1)
        o2 = (x2 - x1) * (y4 - y1) - (y2 - y1) * (x4 - x1)
        o3 = (x4 - x3) * (y1 - y3) - (y4 - y3) * (x1 - x3)
        o4 = (x4 - x3) * (y2 - y3) - (y4 - y3) * (x2 - x3)
        return (o1 * o2 <= 0) and (o3 * o4 <= 0)

    for i in range(len(bot_segs)):
        n1, a1, b1 = bot_segs[i]
        for j in range(i + 1, len(bot_segs)):
            n2, a2, b2 = bot_segs[j]
            if n1 == n2 or {n1, n2} == {"PGND", "SW_GND"} and (a1 == (6, 26) or b1 == (6, 26) or a2 == (6, 26) or b2 == (6, 26)):
                continue
            if seg_cross(a1, b1, a2, b2):
                # Allow single Star tie at (6,27)-(6,26) and C3- SW_GND->DGND at (32,20)
                common = {a1, b1} & {a2, b2}
                if common == {(32, 20)} and {n1, n2} == {"SW_GND", "DGND"}:
                    continue
                if common == {(6, 24)} or common == {(6, 26)}:
                    continue
                raise AssertionError(f"Bottom copper crossing between {n1} {a1}->{b1} and {n2} {a2}->{b2}")

    # 4. Verify Star-Ground isolation invariant: PGND and DGND have zero direct segments
    for t in traces:
        if t.net == "DGND":
            for pt in t.points:
                assert pt not in ((6, 24), (22, 26), (36, 21), (41, 21)), f"DGND touches PGND pin at {pt}"
        if t.net == "PGND":
            for pt in t.points:
                assert pt not in ((17, 10), (17, 20), (27, 2), (32, 20)), f"PGND touches DGND at {pt}"

    # 5. Verify every active (non-NC) pin appears in at least one trace endpoint
    net_endpoints: dict[str, set[tuple[int, int]]] = {}
    for t in traces:
        net_endpoints.setdefault(t.net, set()).update(t.points)

    missing = []
    for p in pins:
        if p.net.startswith("NC"):
            continue
        if (p.col, p.row) not in net_endpoints.get(p.net, set()):
            missing.append(f"{p.ref}:{p.pin}({p.net})@({p.col},{p.row})")
    assert not missing, f"Unconnected active pins: {missing}"


def render_svg(
    out_svg: pathlib.Path,
    pins: list[PinNode],
    boxes: list[ComponentBox],
    traces: list[TraceSegment],
    mirror_bottom: bool,
):
    w = MARGIN_L + NCOLS * CELL + MARGIN_R
    h = MARGIN_T + NROWS * CELL + MARGIN_B

    def sx(col: float) -> float:
        c = (NCOLS - 1 - col) if mirror_bottom else col
        return MARGIN_L + c * CELL + CELL / 2.0

    def sy(row: float) -> float:
        return MARGIN_T + row * CELL + CELL / 2.0

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="DejaVu Sans, Arial, sans-serif">',
        f'<rect width="{w}" height="{h}" fill="#f8fafc"/>',
    ]

    title = (
        "AJV-PiZero v3.1 — VISTA INFERIOR ESPEJADA (Lado Cobre Baquelita Simple Cara)"
        if mirror_bottom
        else "AJV-PiZero v3.1 — VISTA SUPERIOR COMPONENTES (Baquelita 9x15 cm, grilla 2.54 mm)"
    )
    subtitle = (
        "Buses AWG 18 en cobre desnudo estañado (Estrella PGND / SW_GND / DGND + ~7.4V + 5.05V) — SIN cruces de cobre"
        if mirror_bottom
        else "Zócalos THT, borneras KF301 y puentes aislados AWG 24-26 por arriba (ESP32 USB derecha | RPi CSI-2 derecha)"
    )
    lines.append(f'<text x="{MARGIN_L}" y="34" font-size="20" font-weight="bold" fill="#0f172a">{title}</text>')
    lines.append(f'<text x="{MARGIN_L}" y="56" font-size="13" fill="#475569">{subtitle}</text>')

    # Bakelite board slab (phenolic tan for top, darker copper-dot board for bottom)
    bx0, by0 = MARGIN_L - 28, MARGIN_T - 26
    bw, bh = NCOLS * CELL + 56, NROWS * CELL + 52
    board_fill = "#78350f" if mirror_bottom else "#d6a46c"
    lines.append(
        f'<rect x="{bx0}" y="{by0}" width="{bw}" height="{bh}" rx="10" fill="{board_fill}" stroke="#451a03" stroke-width="3"/>'
    )

    # 4x M3 Chassis Mounting Reference corners
    for mx, my in [(bx0 + 16, by0 + 14), (bx0 + bw - 16, by0 + 14), (bx0 + 16, by0 + bh - 14), (bx0 + bw - 16, by0 + bh - 14)]:
        lines.append(f'<circle cx="{mx}" cy="{my}" r="8" fill="#f8fafc" stroke="#1e293b" stroke-width="2"/>')
        lines.append(f'<text x="{mx}" y="{my - 11}" font-size="9" text-anchor="middle" fill="#1e293b" font-weight="bold">M3</text>')

    # Column and row headers (always dark slate on light outer background)
    for c in range(0, NCOLS, 2):
        cx = sx(c)
        lines.append(f'<text x="{cx}" y="{by0 - 8}" font-size="10" font-weight="bold" text-anchor="middle" fill="#1e293b">C{c:02d}</text>')
    for r in range(0, NROWS, 2):
        ry = sy(r)
        lines.append(f'<text x="{bx0 - 10}" y="{ry + 4}" font-size="10" font-weight="bold" text-anchor="end" fill="#1e293b">R{r:02d}</text>')

    # 4x M2.5 Raspberry Pi Zero 2 W mounting holes (stabilize bakelite pads)
    for rpi_mc, rpi_mr in [(23, 2), (46, 2), (23, 11), (46, 11)]:
        lines.append(f'<circle cx="{sx(rpi_mc)}" cy="{sy(rpi_mr)}" r="6" fill="#f8fafc" stroke="#15803d" stroke-width="2"/>')
        lines.append(f'<text x="{sx(rpi_mc)}" y="{sy(rpi_mr) + 14}" font-size="7.5" text-anchor="middle" fill="#15803d" font-weight="bold">M2.5</text>')

    # Perfboard hole pads
    for c in range(NCOLS):
        for r in range(NROWS):
            cx, cy = sx(c), sy(r)
            if mirror_bottom:
                lines.append(f'<circle cx="{cx}" cy="{cy}" r="6.8" fill="#d97706" opacity="0.88"/>')
                lines.append(f'<circle cx="{cx}" cy="{cy}" r="2.7" fill="#1e1b18"/>')
            else:
                lines.append(f'<circle cx="{cx}" cy="{cy}" r="3.2" fill="#451a03" opacity="0.45"/>')

    # Component courtyards
    for b in boxes:
        x1 = sx(b.col_min if not mirror_bottom else b.col_max)
        x2 = sx(b.col_max if not mirror_bottom else b.col_min)
        rx0, rw = min(x1, x2), abs(x2 - x1)
        ry0, rh = sy(b.row_min), (b.row_max - b.row_min) * CELL
        op = "0.10" if mirror_bottom else "0.18"
        lines.append(
            f'<rect x="{rx0}" y="{ry0}" width="{rw}" height="{rh}" rx="5" fill="{b.color}" fill-opacity="{op}" stroke="{b.color}" stroke-width="2" stroke-dasharray="{ "5,4" if mirror_bottom else "none" }"/>'
        )
        lines.append(
            f'<text x="{rx0 + rw / 2}" y="{ry0 + 15}" font-size="10" font-weight="bold" text-anchor="middle" fill="{ "#fef3c7" if mirror_bottom else b.color }">{b.ref}</text>'
        )

    # Traces filtered by view
    target_layers = ("BOTTOM_BUS", "BOTTOM_LEAD") if mirror_bottom else ("TOP_JUMPER",)
    for t in traces:
        if t.layer not in target_layers:
            continue
        pts_str = " ".join(f"{sx(c):.1f},{sy(r):.1f}" for c, r in t.points)
        dash = ' stroke-dasharray="6,4"' if t.layer == "BOTTOM_LEAD" else ""
        lines.append(
            f'<polyline points="{pts_str}" fill="none" stroke="{t.color}" stroke-width="{t.width_px}" stroke-linecap="round" stroke-linejoin="round"{dash}/>'
        )
        if mirror_bottom and len(t.points) >= 2 and t.label:
            # Choose longest straight segment midpoint for crisp non-overlapping label placement
            best_seg = max(
                zip(t.points, t.points[1:]),
                key=lambda ab: abs(ab[1][0] - ab[0][0]) + abs(ab[1][1] - ab[0][1]),
            )
            mx = (sx(best_seg[0][0]) + sx(best_seg[1][0])) / 2.0
            my = (sy(best_seg[0][1]) + sy(best_seg[1][1])) / 2.0
            bw_lbl = max(46, len(t.net) * 7 + 16)
            lines.append(
                f'<rect x="{mx - bw_lbl / 2}" y="{my - 8}" width="{bw_lbl}" height="15" rx="3" fill="#0f172a" fill-opacity="0.90" stroke="{t.color}" stroke-width="1"/>'
            )
            lines.append(
                f'<text x="{mx}" y="{my + 3}" font-size="9" font-weight="bold" text-anchor="middle" fill="#ffffff">{t.net}</text>'
            )

    # Draw Star Ground Tie markers on bottom view
    if mirror_bottom:
        gx, gy = sx(6), sy(26)
        lines.append(f'<circle cx="{gx}" cy="{gy}" r="11" fill="none" stroke="#facc15" stroke-width="3"/>')
        lines.append(
            f'<text x="{gx}" y="{gy + 24}" font-size="10" font-weight="bold" text-anchor="middle" fill="#facc15">GND_STAR (J1-)</text>'
        )
        dx, dy = sx(32), sy(20)
        lines.append(f'<circle cx="{dx}" cy="{dy}" r="10" fill="none" stroke="#60a5fa" stroke-width="3"/>')
        lines.append(
            f'<text x="{dx}" y="{dy + 22}" font-size="9.5" font-weight="bold" text-anchor="middle" fill="#93c5fd">ORIGEN DGND (C3-)</text>'
        )

    # Active Pins
    for p in pins:
        cx, cy = sx(p.col), sy(p.row)
        pcol = "#64748b" if p.net.startswith("NC") else (
            "#ef4444" if p.net in ("VBAT_RAW", "VBAT_SW", "VM") else
            "#f59e0b" if p.net == "VIN_BUCK" else
            "#f97316" if p.net == "+5V" else
            "#10b981" if p.net == "+3V3" else
            "#111827" if p.net == "PGND" else
            "#3b82f6" if p.net in ("DGND", "SW_GND") else
            "#0f172a"
        )
        lines.append(f'<circle cx="{cx}" cy="{cy}" r="5.5" fill="{pcol}" stroke="#ffffff" stroke-width="1.2"/>')

    # Legend panel on right
    lx = MARGIN_L + NCOLS * CELL + 42
    ly = MARGIN_T
    lines.append(f'<rect x="{lx}" y="{ly}" width="205" height="530" rx="8" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.5"/>')
    lines.append(f'<text x="{lx + 12}" y="{ly + 24}" font-size="13" font-weight="bold" fill="#0f172a">LEYENDA DE CABLES</text>')
    legend_items = (
        [
            ("#dc2626", "VBAT_RAW / SW (~7.4V, AWG18)"),
            ("#b91c1c", "VM Motores (~7.4V, AWG18)"),
            ("#f59e0b", "VIN_BUCK Post-1N5822"),
            ("#f97316", "+5.05V RPi/ESP (AWG18)"),
            ("#111827", "PGND Rama 1 Motores (AWG18)"),
            ("#334155", "SW_GND Rama 2 Buck (AWG18)"),
            ("#2563eb", "DGND Rama 3 Lógica (desde C3-)"),
        ]
        if mirror_bottom
        else [
            ("#f97316", "+5.05V hacia U1:VIN"),
            ("#3b82f6", "DGND hacia periféricos"),
            ("#10b981", "+3.3V lógica y sensores"),
            ("#06b6d4", "I2C0 (MPU6050 + 2x ToF)"),
            ("#14b8a6", "I2C1 (1x OLED SSD1306)"),
            ("#6366f1", "UART2 (330R ESP ↔ Pi)"),
            ("#a855f7", "TB6612FNG PWM/Dir/STBY"),
            ("#f43f5e", "INMP441 I2S (SCK/WS/SD)"),
            ("#eab308", "VBAT_ADC (Divisor GPIO34)"),
        ]
    )
    for idx, (col, label) in enumerate(legend_items):
        yy = ly + 50 + idx * 28
        lines.append(f'<line x1="{lx + 12}" y1="{yy}" x2="{lx + 38}" y2="{yy}" stroke="{col}" stroke-width="4" stroke-linecap="round"/>')
        lines.append(f'<text x="{lx + 46}" y="{yy + 4}" font-size="10.5" fill="#1e293b">{label}</text>')

    notes = [
        "REGLAS BAQUELITA:",
        "1. Soldar por ABAJO (≤320C, max 2.5s).",
        "2. Estañar AWG 18 antes de apoyar.",
        "3. Fijar RPi Zero 2W con 4x M2.5.",
        "4. Medir 5.05V en U3 ANTES de",
        "   insertar ESP32 o Raspberry Pi.",
        "5. PGND y DGND NO se puentean",
        "   fuera de GND_STAR / C3-.",
    ]
    for idx, nt in enumerate(notes):
        yy = ly + 335 + idx * 21
        weight = "bold" if idx == 0 else "normal"
        lines.append(f'<text x="{lx + 12}" y="{yy}" font-size="10.5" font-weight="{weight}" fill="#334155">{nt}</text>')

    lines.append("</svg>")
    out_svg.write_text("\n".join(lines), encoding="utf-8")


def main():
    pins, boxes, traces = build_design()
    validate_design(pins, boxes, traces)

    top_svg = ROOT / "perfboard_top_layout.svg"
    top_png = ROOT / "perfboard_top_layout.png"
    bot_svg = ROOT / "perfboard_bottom_busbars.svg"
    bot_png = ROOT / "perfboard_bottom_busbars.png"

    render_svg(top_svg, pins, boxes, traces, mirror_bottom=False)
    render_svg(bot_svg, pins, boxes, traces, mirror_bottom=True)

    subprocess.run(["rsvg-convert", "-f", "png", "-d", "180", str(top_svg), "-o", str(top_png)], check=True)
    subprocess.run(["rsvg-convert", "-f", "png", "-d", "180", str(bot_svg), "-o", str(bot_png)], check=True)

    print(f"OK: Validated {len(pins)} pins across {len(boxes)} footprints and {len(traces)} wire/bus segments.")
    print(f"Generated:\n  {top_png}\n  {bot_png}")


if __name__ == "__main__":
    main()
