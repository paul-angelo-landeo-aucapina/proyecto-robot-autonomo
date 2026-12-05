#!/usr/bin/env python3
"""Generate publication-quality figures for the IEEE paper in docs/ieee/figures/."""

from __future__ import annotations

import os
import shutil
import struct
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib_ieee")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np


REPO_ROOT = Path(__file__).resolve().parents[2]
FIG_DIR = Path(__file__).resolve().parent / "figures"
STL_DIR = REPO_ROOT / "hardware" / "mechanics" / "CADs" / "stl"

UPLOADED_ISOMETRIC = Path(
    "/home/paul/.gemini/antigravity-cli/brain/22d444fe-eb76-4148-8bb4-77e486a46b52"
    "/.user_uploaded/uploaded_media_0_1796433895188.jpg"
)
UPLOADED_TOP = Path(
    "/home/paul/.gemini/antigravity-cli/brain/22d444fe-eb76-4148-8bb4-77e486a46b52"
    "/.user_uploaded/uploaded_media_1_1796433895188.jpg"
)


def load_stl_triangles(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Load triangles (N, 3, 3) and normals (N, 3) from binary or ASCII STL."""
    data = path.read_bytes()
    if len(data) >= 84:
        tri_count = struct.unpack("<I", data[80:84])[0]
        if 84 + tri_count * 50 == len(data):
            dtype = np.dtype(
                [
                    ("normal", "<f4", (3,)),
                    ("v0", "<f4", (3,)),
                    ("v1", "<f4", (3,)),
                    ("v2", "<f4", (3,)),
                    ("attr", "<u2"),
                ]
            )
            arr = np.frombuffer(data, dtype=dtype, offset=84, count=tri_count)
            tris = np.stack([arr["v0"], arr["v1"], arr["v2"]], axis=1).astype(np.float64)
            normals = arr["normal"].astype(np.float64)
            return tris, normals

    # Fallback ASCII STL parser
    verts: list[list[float]] = []
    for line in data.decode("utf-8", errors="ignore").splitlines():
        parts = line.strip().split()
        if len(parts) == 4 and parts[0] == "vertex":
            verts.append([float(parts[1]), float(parts[2]), float(parts[3])])
    arr_v = np.array(verts, dtype=np.float64).reshape(-1, 3, 3)
    e1 = arr_v[:, 1] - arr_v[:, 0]
    e2 = arr_v[:, 2] - arr_v[:, 0]
    n = np.cross(e1, e2)
    norms = np.linalg.norm(n, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return arr_v, n / norms


def plot_stl_panel(
    ax: plt.Axes,
    stl_specs: list[tuple[Path, tuple[float, float, float]]],
    title: str,
    elev: float = 28.0,
    azim: float = -52.0,
    max_tris_per_mesh: int = 12000,
) -> None:
    """Render one or more STL meshes with simple directional shading."""
    light_dir = np.array([0.45, -0.55, 0.70])
    light_dir /= np.linalg.norm(light_dir)

    all_pts: list[np.ndarray] = []
    for path, base_rgb in stl_specs:
        tris, normals = load_stl_triangles(path)
        if len(tris) > max_tris_per_mesh:
            step = max(1, len(tris) // max_tris_per_mesh)
            tris = tris[::step]
            normals = normals[::step]

        norms = np.linalg.norm(normals, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        n_unit = normals / norms
        # Keep non-zero normals recomputed when file normals are zero
        bad = np.linalg.norm(normals, axis=1) < 1e-6
        if np.any(bad):
            e1 = tris[bad, 1] - tris[bad, 0]
            e2 = tris[bad, 2] - tris[bad, 0]
            nc = np.cross(e1, e2)
            nl = np.linalg.norm(nc, axis=1, keepdims=True)
            nl[nl == 0] = 1.0
            n_unit[bad] = nc / nl

        intensity = 0.38 + 0.62 * np.clip(np.abs(n_unit @ light_dir), 0.0, 1.0)
        face_colors = np.zeros((len(tris), 4), dtype=np.float64)
        for c_idx in range(3):
            face_colors[:, c_idx] = np.clip(base_rgb[c_idx] * intensity, 0.0, 1.0)
        face_colors[:, 3] = 1.0

        poly = Poly3DCollection(
            tris,
            facecolors=face_colors,
            edgecolors=(0.15, 0.15, 0.15, 0.06),
            linewidths=0.12,
        )
        ax.add_collection3d(poly)
        all_pts.append(tris.reshape(-1, 3))

    pts = np.vstack(all_pts)
    mins = pts.min(axis=0)
    maxs = pts.max(axis=0)
    centers = 0.5 * (mins + maxs)
    span = float(np.max(maxs - mins)) * 0.58

    ax.set_xlim(centers[0] - span, centers[0] + span)
    ax.set_ylim(centers[1] - span, centers[1] + span)
    ax.set_zlim(centers[2] - span * 0.78, centers[2] + span * 0.78)
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()
    ax.set_title(title, fontsize=8.3, fontweight="bold", pad=4, linespacing=1.15)


def generate_planned_cads_figure() -> None:
    """Create 2x2 shaded CAD overview figure from STL assets."""
    fig = plt.figure(figsize=(7.6, 5.8), dpi=300)
    fig.patch.set_facecolor("white")

    panels = [
        (
            1,
            [(STL_DIR / "chasis_base_mdf_149x150.stl", (0.76, 0.58, 0.39))],
            "(a) Chasis base MDF\n(149 x 100/150 x 3 mm)",
            34.0,
            -55.0,
        ),
        (
            2,
            [(STL_DIR / "carcasa_externa_pizero_2wd.stl", (0.28, 0.45, 0.65))],
            "(b) Carcasa protectora\nAJV-PiZero (PETG/PLA)",
            26.0,
            -48.0,
        ),
        (
            3,
            [
                (STL_DIR / "plato_porta_objetos_2wd.stl", (0.35, 0.58, 0.48)),
                (STL_DIR / "soporte_camara_fija.stl", (0.78, 0.44, 0.25)),
            ],
            "(c) Plato porta-objetos (105 x 85 mm)\ny mastil de camara",
            28.0,
            -50.0,
        ),
        (
            4,
            [(STL_DIR / "ensamblaje_completo_2wd.stl", (0.42, 0.52, 0.62))],
            "(d) Ensamble maestro completo\n(2WD + PCB + carcasa)",
            24.0,
            -50.0,
        ),
    ]

    for idx, specs, title, elev, azim in panels:
        ax = fig.add_subplot(2, 2, idx, projection="3d")
        ax.set_facecolor("white")
        plot_stl_panel(ax, specs, title, elev=elev, azim=azim)

    fig.subplots_adjust(left=0.02, right=0.98, top=0.91, bottom=0.02, wspace=0.10, hspace=0.22)
    out = FIG_DIR / "fig_cads_planeados.png"
    fig.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"[OK] {out}")


def _draw_box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    fc: str,
    ec: str = "#1f2937",
    fontsize: float = 8.0,
    bold: bool = False,
) -> None:
    box = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.015,rounding_size=0.02",
        facecolor=fc,
        edgecolor=ec,
        linewidth=1.1,
    )
    ax.add_patch(box)
    ax.text(
        x + w / 2.0,
        y + h / 2.0,
        text,
        ha="center",
        va="center",
        fontsize=fontsize,
        fontweight="bold" if bold else "normal",
        color="#111827",
        linespacing=1.22,
    )


def _draw_arrow(
    ax: plt.Axes,
    p1: tuple[float, float],
    p2: tuple[float, float],
    label: str = "",
    lx: float | None = None,
    ly: float | None = None,
    color: str = "#374151",
    style: str = "->",
    ls: str = "-",
) -> None:
    arr = FancyArrowPatch(
        p1,
        p2,
        arrowstyle=style,
        mutation_scale=11,
        linewidth=1.2,
        linestyle=ls,
        color=color,
    )
    ax.add_patch(arr)
    if label:
        tx = (p1[0] + p2[0]) / 2.0 if lx is None else lx
        ty = (p1[1] + p2[1]) / 2.0 if ly is None else ly
        ax.text(
            tx,
            ty,
            label,
            ha="center",
            va="center",
            fontsize=6.8,
            color=color,
            bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.88),
        )


def generate_architecture_diagram() -> None:
    """Create crisp vector PDF diagram of the implemented system architecture."""
    fig, ax = plt.subplots(figsize=(8.6, 4.9), dpi=300)
    ax.set_xlim(0, 10.6)
    ax.set_ylim(0, 6.2)
    ax.axis("off")

    # Group background boxes
    groups = [
        (0.15, 4.55, 10.3, 1.45, "CAPA DE OPERACION Y CONECTIVIDAD (VALIDADA)", "#eef6ff", "#2563eb"),
        (0.15, 2.38, 10.3, 1.78, "CAPA DE COMPUTO SUPERIOR, IA Y NAVEGACION", "#f0fdf4", "#16a34a"),
        (0.15, 0.14, 10.3, 1.86, "CAPA EMBEBIDA EN TIEMPO REAL Y POTENCIA (BAQUELITA / PCB)", "#fff7ed", "#d97706"),
    ]
    for gx, gy, gw, gh, gtitle, gfc, gec in groups:
        grp = FancyBboxPatch(
            (gx, gy),
            gw,
            gh,
            boxstyle="round,pad=0.02,rounding_size=0.06",
            facecolor=gfc,
            edgecolor=gec,
            linewidth=1.0,
            linestyle="--",
        )
        ax.add_patch(grp)
        ax.text(gx + 0.16, gy + gh - 0.08, gtitle, fontsize=6.8, fontweight="bold", color=gec, va="top")

    # Top layer
    _draw_box(
        ax, 0.45, 4.70, 4.45, 0.90,
        "App Android Nativa (Kotlin + Compose)\n01 MAPA (Croquis/A*) | 02 CONTROL | E-STOP",
        "#dbeafe", "#1d4ed8", fontsize=6.9, bold=True,
    )
    _draw_box(
        ax, 5.70, 4.70, 4.45, 0.90,
        "Panel Web HTTP Embebido\nSoftAP AJV_ROBOT_TINYML (192.168.4.1:80)",
        "#dbeafe", "#1d4ed8", fontsize=6.9, bold=True,
    )

    # Middle layer
    _draw_box(
        ax, 0.45, 2.52, 4.55, 1.22,
        "Raspberry Pi Zero 2 W (core_control)\nA* + IndoorLocalizer + RLNavigator (NumPy)\nVision NCNN (CSI-2) + WebSocket :8765",
        "#dcfce7", "#15803d", fontsize=6.8, bold=True,
    )
    _draw_box(
        ax, 5.60, 2.52, 4.55, 1.22,
        "ESP32-S3-DevKitC-1 (Coprocesador U_S3)\nInferencia TinyML INT8 (8->24->16->4, 20 Hz)\nPuente Wi-Fi HTTP <-> UART1 (J_BUS)",
        "#dcfce7", "#15803d", fontsize=6.8, bold=True,
    )

    # Bottom layer
    _draw_box(
        ax, 0.38, 0.30, 2.75, 1.28,
        "Pack 2S 18650 (7.4-8.4 V)\nSwitch SW1 -> VM (~7 V)\nBuck MP1584EN (Falla: 1.5 V)",
        "#fee2e2", "#b91c1c", fontsize=6.5, bold=True,
    )
    _draw_box(
        ax, 3.55, 0.30, 3.35, 1.28,
        "DOIT ESP32 DevKit v1 (U1)\nLazo 50 Hz + Heading Hold PI\n(Kp=2.852, Ki=0.384) + Override ToF",
        "#ffedd5", "#c2410c", fontsize=6.5, bold=True,
    )
    _draw_box(
        ax, 7.25, 1.00, 2.95, 0.58,
        "I2C0 (400 kHz): MPU6050 (0x68)\n2x VL53L0X (0x30 F / 0x29 T)",
        "#fef3c7", "#b45309", fontsize=6.4,
    )
    _draw_box(
        ax, 7.25, 0.30, 2.95, 0.58,
        "TB6612FNG (PWM 20 kHz)\n2x Motores TT 1:48 (2WD)",
        "#fef3c7", "#b45309", fontsize=6.4,
    )

    # Arrows
    _draw_arrow(ax, (3.65, 4.70), (3.65, 3.74), "WebSocket JSON (10 Hz)", lx=2.55, ly=4.36, color="#1d4ed8", style="<->")
    _draw_arrow(ax, (7.92, 4.70), (7.92, 3.74), "HTTP / JSON (/route, /status)", lx=8.95, ly=4.36, color="#1d4ed8", style="<->")
    _draw_arrow(ax, (4.70, 2.52), (4.70, 1.58), "UART /dev/serial0", lx=3.82, ly=2.20, color="#15803d", style="<->", ls="--")
    _draw_arrow(ax, (6.70, 2.52), (5.75, 1.58), "UART2 115200 (TEL / $TINYML)", lx=7.65, ly=2.20, color="#15803d", style="<->")
    _draw_arrow(ax, (3.13, 0.94), (3.55, 0.94), "+5V", lx=3.34, ly=1.16, color="#b91c1c", ls=":")
    _draw_arrow(ax, (6.90, 1.29), (7.25, 1.29), "", color="#b45309", style="<->")
    _draw_arrow(ax, (6.90, 0.59), (7.25, 0.59), "", color="#b45309")

    out_pdf = FIG_DIR / "fig_arquitectura_sistema.pdf"
    fig.savefig(out_pdf, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"[OK] {out_pdf}")


def generate_library_lab_flow_diagram() -> None:
    """Create crisp vector PDF operational workflow for library/laboratory transport."""
    fig, ax = plt.subplots(figsize=(8.6, 3.1), dpi=300)
    ax.set_xlim(0, 10.6)
    ax.set_ylim(0, 3.4)
    ax.axis("off")

    steps = [
        (0.20, 1.72, 1.80, 1.22, "1. Solicitud en App\n(01 MAPA)\nDestino: Estacion\n(SET_GOAL)", "#dbeafe", "#1d4ed8"),
        (2.30, 1.72, 1.80, 1.22, "2. Chequeo Previo\nCarga en bandeja\ny bateria 2S/3S\ndisponible", "#e0e7ff", "#4338ca"),
        (4.40, 1.72, 1.80, 1.22, "3. Ruta Global A*\nCroquis JSON fijo\n+ obstaculos\naprendidos", "#dcfce7", "#15803d"),
        (6.50, 1.72, 1.80, 1.22, "4. Navegacion Segura\nEncoders + IMU +\nToF/LiDAR + Vision\n(evasion dinamica)", "#fef3c7", "#b45309"),
        (8.60, 1.72, 1.80, 1.22, "5. Entrega y Retorno\nAviso de arribo,\nconfirmacion retiro\ny vuelta a base", "#fce7f3", "#be185d"),
    ]
    for sx, sy, sw, sh, stxt, sfc, sec in steps:
        _draw_box(ax, sx, sy, sw, sh, stxt, sfc, sec, fontsize=6.5, bold=True)

    for i in range(4):
        x1 = steps[i][0] + steps[i][2]
        x2 = steps[i + 1][0]
        y = 2.33
        _draw_arrow(ax, (x1, y), (x2, y), color="#374151")

    # Safety & Replanning loop below
    _draw_box(
        ax, 1.75, 0.22, 7.10, 0.90,
        "Lazo Continuo de Seguridad y Replanificacion\nPersona o silla detectada -> Frenado o desvio local -> Actualiza mapa -> Recalcula A*\n(Parada inmediata mediante E-STOP fisico en carcasa o boton E-STOP en App)",
        "#fee2e2", "#b91c1c", fontsize=6.5, bold=False,
    )
    _draw_arrow(ax, (7.40, 1.72), (6.50, 1.12), "Obstaculo / Persona", lx=7.85, ly=1.42, color="#b91c1c")
    _draw_arrow(ax, (4.30, 1.12), (5.05, 1.72), "Nueva ruta", lx=4.00, ly=1.42, color="#15803d")

    out_pdf = FIG_DIR / "fig_flujo_biblioteca_lab.pdf"
    fig.savefig(out_pdf, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"[OK] {out_pdf}")


def _crop_white_margin(path: Path, pad: int = 16) -> None:
    """Trim transparent or white borders from rendered PCB PNGs."""
    from PIL import Image

    with Image.open(path) as img:
        rgba = img.convert("RGBA")
        arr = np.asarray(rgba)
        non_bg = (arr[:, :, 3] > 15) & np.any(arr[:, :, :3] < 245, axis=2)
        if not np.any(non_bg):
            return
        ys, xs = np.where(non_bg)
        y0 = max(0, int(ys.min()) - pad)
        y1 = min(arr.shape[0], int(ys.max()) + pad + 1)
        x0 = max(0, int(xs.min()) - pad)
        x1 = min(arr.shape[1], int(xs.max()) + pad + 1)
        bg = Image.new("RGB", (x1 - x0, y1 - y0), (255, 255, 255))
        cropped = rgba.crop((x0, y0, x1, y1))
        bg.paste(cropped, mask=cropped.split()[3])
        bg.save(path)


def copy_static_assets() -> None:
    """Copy real photos, simulation curves, and planned PCB renders into figures/."""
    copies = [
        (UPLOADED_ISOMETRIC, FIG_DIR / "robot_real_isometrico.jpg"),
        (UPLOADED_TOP, FIG_DIR / "robot_real_superior.jpg"),
        (
            REPO_ROOT / "hardware" / "mechanics" / "calculations" / "curvas_rendimiento_robot_2wd.png",
            FIG_DIR / "curvas_rendimiento_robot_2wd.png",
        ),
        (
            REPO_ROOT / "hardware" / "electronics" / "kicad_esp32_pizero_diy2l" / "fab" / "board_top.png",
            FIG_DIR / "pcb_diy2l_top.png",
        ),
        (
            REPO_ROOT / "hardware" / "electronics" / "kicad_esp32_pizero_diy2l" / "fab" / "board_bottom.png",
            FIG_DIR / "pcb_diy2l_bottom.png",
        ),
        (
            REPO_ROOT / "hardware" / "electronics" / "kicad_esp32_pizero_baquelita" / "ajv_esp32_pizero_baquelita_top.png",
            FIG_DIR / "pcb_baquelita_top.png",
        ),
        (
            REPO_ROOT / "hardware" / "electronics" / "kicad_esp32_pizero_baquelita" / "docs" / "baquelita_wiring_top.png",
            FIG_DIR / "pcb_baquelita_wiring_top.png",
        ),
    ]
    for src, dst in copies:
        if not src.exists():
            raise FileNotFoundError(f"Missing required asset: {src}")
        shutil.copy2(src, dst)
        if dst.name == "pcb_baquelita_top.png":
            _crop_white_margin(dst, pad=20)
        print(f"[OK] Copied {dst.name}")


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    copy_static_assets()
    generate_planned_cads_figure()
    generate_architecture_diagram()
    generate_library_lab_flow_diagram()


if __name__ == "__main__":
    main()
