"""
XML a PDF - Convertidor Masivo
Convierte todos los archivos XML de un directorio (y subdirectorios) a PDF.
Dependencias: pip install reportlab lxml

Tipografía: Aptos (fuente del sistema) con respaldo a Calibri y luego Helvetica.
"""

import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, ttk, messagebox
from pathlib import Path
from xml.etree import ElementTree as ET

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.enums import TA_LEFT
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


# ──────────────────────────────────────────────
#  REGISTRO DE FUENTE APTOS
# ──────────────────────────────────────────────
# Rutas estándar de Aptos en Windows 11/10.
# Si no se encuentra, se intenta Calibri y finalmente se usa Helvetica.

def _find_font_file(*candidates: str) -> str | None:
    """Devuelve la primera ruta de fuente existente de la lista."""
    search_dirs = []
    if sys.platform == "win32":
        win_fonts = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts")
        search_dirs.append(win_fonts)
    elif sys.platform == "darwin":
        search_dirs += [
            "/Library/Fonts",
            os.path.expanduser("~/Library/Fonts"),
            "/System/Library/Fonts",
        ]
    else:  # Linux
        search_dirs += [
            "/usr/share/fonts",
            "/usr/local/share/fonts",
            os.path.expanduser("~/.fonts"),
        ]

    for candidate in candidates:
        # Ruta absoluta directa
        if os.path.isabs(candidate) and os.path.isfile(candidate):
            return candidate
        # Búsqueda en directorios de fuentes (incluyendo subdirectorios)
        for d in search_dirs:
            for root_dir, _, files in os.walk(d):
                if candidate in files:
                    return os.path.join(root_dir, candidate)
    return None


def _register_aptos() -> tuple[str, str]:
    """
    Intenta registrar Aptos (Regular + Bold).
    Devuelve (nombre_regular, nombre_bold) para usar en ParagraphStyle.
    """
    # Archivos de Aptos en Windows 11 (pueden variar según actualización)
    aptos_regular_files = ["aptos.ttf", "Aptos.ttf", "aptos-regular.ttf"]
    aptos_bold_files    = ["aptosb.ttf", "Aptosb.ttf", "aptos-bold.ttf", "AptosB.ttf"]
    # Calibri como segunda opción
    calibri_regular_files = ["calibri.ttf", "Calibri.ttf"]
    calibri_bold_files    = ["calibrib.ttf", "CalibriBold.ttf", "Calibrib.ttf"]

    def try_register(name: str, regular_files: list, bold_files: list):
        reg_path  = _find_font_file(*regular_files)
        bold_path = _find_font_file(*bold_files)
        if reg_path:
            try:
                pdfmetrics.registerFont(TTFont(name, reg_path))
                bold_name = name + "-Bold"
                if bold_path:
                    pdfmetrics.registerFont(TTFont(bold_name, bold_path))
                else:
                    bold_name = name  # Sin negrita disponible
                pdfmetrics.registerFontFamily(name, normal=name, bold=bold_name)
                return name, bold_name
            except Exception:
                pass
        return None, None

    reg, bold = try_register("Aptos", aptos_regular_files, aptos_bold_files)
    if reg:
        return reg, bold

    reg, bold = try_register("Calibri", calibri_regular_files, calibri_bold_files)
    if reg:
        return reg, bold

    # Respaldo final: Helvetica (siempre disponible en ReportLab)
    return "Helvetica", "Helvetica-Bold"


FONT_REGULAR, FONT_BOLD = _register_aptos()
FONT_SIZE = 12          # Tamaño base solicitado
INDENT_STEP = 0.5 * cm  # Sangría por nivel de profundidad XML

# Ancho de texto disponible en A4 con márgenes de 2.5 cm a cada lado.
# Se usa para calcular dónde insertar saltos de línea en strings largos.
A4_TEXT_WIDTH_CM = 21.0 - 2.5 - 2.5          # = 16 cm
# Caracteres aproximados que caben en esa anchura a 12 pt Aptos/Helvetica.
# Se usa un factor conservador (0.55 pt/char es una estimación amplia).
_CHARS_PER_LINE = int((A4_TEXT_WIDTH_CM * 10 * 72 / 25.4) / (FONT_SIZE * 0.55))


# ──────────────────────────────────────────────
#  UTILIDADES DE TEXTO
# ──────────────────────────────────────────────

def _escape_rl(text: str) -> str:
    """
    Escapa los caracteres reservados de XML/HTML para que ReportLab
    no los interprete como markup, manteniendo el texto literal del XML.
    """
    return (
        text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
    )


def _insert_breaks(text: str, max_run: int) -> str:
    """
    Recorre `text` e inserta '<br/>' cada vez que una cadena continua
    sin espacios supera `max_run` caracteres, de modo que ReportLab
    pueda partir la línea sin perder ningún carácter.

    Los saltos se añaden SOLO dentro de rachas sin espacios (como los
    certificados y sellos base64 de los CFDIs); el texto normal que ya
    tiene espacios se reparte automáticamente por ReportLab.
    """
    if len(text) <= max_run:
        return text

    out = []
    run = 0          # caracteres consecutivos sin espacio
    for ch in text:
        if ch == " ":
            run = 0
        else:
            run += 1
            if run >= max_run:
                out.append("<br/>")
                run = 0
        out.append(ch)
    return "".join(out)


# ──────────────────────────────────────────────
#  RECONSTRUCCIÓN DEL NAMESPACE → PREFIJO
# ──────────────────────────────────────────────

def _build_ns_map(root) -> dict[str, str]:
    """
    Recorre todo el árbol XML (con lxml o stdlib ET) y construye un
    diccionario {uri: prefijo} para poder reconstruir nombres como
    'cfdi:Comprobante' o 'tfd:TimbreFiscalDigital'.

    Con lxml cada elemento expone element.nsmap directamente.
    Con stdlib ET usamos el registro global de namespaces.
    """
    try:
        from lxml import etree as lxml_etree
        # lxml: el nsmap del root contiene casi todos los ns del documento
        ns_map = {}
        for el in root.iter():
            for prefix, uri in el.nsmap.items():
                if prefix and uri not in ns_map:
                    ns_map[uri] = prefix
        return ns_map
    except ImportError:
        pass

    # stdlib ET: intenta leer el registro interno (Python 3.8+)
    try:
        return {v: k for k, v in ET._namespaces.items()}  # type: ignore[attr-defined]
    except AttributeError:
        return {}


def _prefixed_name(clark_name: str, ns_map: dict[str, str]) -> str:
    """
    Convierte '{http://www.sat.gob.mx/cfd/4}Comprobante'
    en 'cfdi:Comprobante' usando ns_map.
    Si el prefijo no se encuentra, devuelve solo el nombre local.
    """
    if clark_name.startswith("{"):
        uri, local = clark_name[1:].split("}", 1)
        prefix = ns_map.get(uri, "")
        return f"{prefix}:{local}" if prefix else local
    return clark_name


# ──────────────────────────────────────────────
#  CONSTRUCCIÓN DE LÍNEAS XML → TEXTO
# ──────────────────────────────────────────────

def _build_lines(
    element,
    ns_map: dict[str, str],
    depth: int = 0,
    chars_per_line: int = _CHARS_PER_LINE,
) -> list[tuple[int, str]]:
    """
    Recorre el árbol XML y devuelve una lista de (profundidad, texto_rl).

    • Preserva los prefijos de namespace (cfdi:, tfd:, xsi:, etc.).
    • Cada etiqueta de apertura, con TODOS sus atributos, forma un único
      párrafo (igual que en el docx de referencia).
    • Los valores sin espacios (base64) se parten con <br/> para que
      ReportLab los distribuya en varias líneas sin truncar nada.
    • Los elementos de cierre sólo se emiten cuando el elemento tiene
      hijos o texto (los elementos vacíos/self-closing no lo necesitan).
    """
    lines: list[tuple[int, str]] = []

    tag = _prefixed_name(element.tag, ns_map)
    attribs = dict(element.attrib)           # copia para no mutar
    self_closing = len(element) == 0 and not (element.text or "").strip()

    # ── Construir la línea de apertura completa ──────────────────────────
    # Formato: <prefix:Tag attr1="v1" attr2="v2" ...>  (o />  si self-closing)
    parts = [f"&lt;{tag}"]
    for k, v in attribs.items():
        pk = _prefixed_name(k, ns_map)
        pv = _escape_rl(v)
        # Longitud máxima de racha sin espacios = chars_per_line menos la
        # sangría estimada y el nombre del atributo, con un mínimo de 40.
        max_run = max(40, chars_per_line - depth * 4 - len(pk) - 3)
        pv = _insert_breaks(pv, max_run)
        parts.append(f" {pk}=&quot;{pv}&quot;")

    closer = "/&gt;" if self_closing else "&gt;"
    parts.append(closer)

    lines.append((depth, "".join(parts)))

    # ── Texto directo del elemento ───────────────────────────────────────
    text = (element.text or "").strip()
    if text:
        max_run = max(40, chars_per_line - (depth + 1) * 4)
        lines.append((depth + 1, _insert_breaks(_escape_rl(text), max_run)))

    # ── Hijos ────────────────────────────────────────────────────────────
    for child in element:
        lines.extend(_build_lines(child, ns_map, depth + 1, chars_per_line))
        tail = (child.tail or "").strip()
        if tail:
            max_run = max(40, chars_per_line - (depth + 1) * 4)
            lines.append((depth + 1, _insert_breaks(_escape_rl(tail), max_run)))

    # ── Cierre (solo para elementos no self-closing) ─────────────────────
    if not self_closing:
        lines.append((depth, f"&lt;/{tag}&gt;"))

    return lines


# ──────────────────────────────────────────────
#  CONVERSIÓN XML → PDF
# ──────────────────────────────────────────────

def convert_xml_to_pdf(xml_path: Path, pdf_path: Path) -> None:
    """Convierte un archivo XML a PDF con texto plano en fuente Aptos 12."""

    # Intentar con lxml primero (preserva nsmap con prefijos),
    # con respaldo a stdlib ElementTree.
    try:
        from lxml import etree as lxml_etree
        tree = lxml_etree.parse(str(xml_path))
        root = tree.getroot()
    except ImportError:
        tree = ET.parse(xml_path)
        root = tree.getroot()

    ns_map = _build_ns_map(root)

    # Márgenes A4: 2.5 cm a cada lado
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=2.5 * cm,
        rightMargin=2.5 * cm,
        topMargin=2.5 * cm,
        bottomMargin=2.5 * cm,
        title=xml_path.stem,
    )

    # Estilo base: texto plano, Aptos 12, negro.
    plain_style = ParagraphStyle(
        name="plain",
        fontName=FONT_REGULAR,
        fontSize=FONT_SIZE,
        leading=FONT_SIZE * 1.15,
        textColor=colors.black,
        spaceAfter=0,
        spaceBefore=0,
        wordWrap="LTR",
        alignment=TA_LEFT,
    )

    story: list = []
    lines = _build_lines(root, ns_map, depth=0)

    for depth, text in lines:
        indent = depth * INDENT_STEP
        style = ParagraphStyle(
            name=f"p_{depth}_{id(text) & 0xFFFF}",
            parent=plain_style,
            leftIndent=indent,
            firstLineIndent=0,
        )
        story.append(Paragraph(text, style))

    doc.build(story)


# ──────────────────────────────────────────────
#  BÚSQUEDA DE ARCHIVOS XML
# ──────────────────────────────────────────────

def find_xml_files(directory: str) -> list[Path]:
    """Encuentra recursivamente todos los archivos .xml en el directorio."""
    root_path = Path(directory)
    return sorted(root_path.rglob("*.xml"))


# ──────────────────────────────────────────────
#  INTERFAZ GRÁFICA
# ──────────────────────────────────────────────

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("XML → PDF  |  Convertidor Masivo")
        self.geometry("780x560")
        self.resizable(True, True)
        self.configure(bg="#f0f2f5")
        self._build_ui()

    # ── Construcción de la UI ──────────────────

    def _build_ui(self):
        # Encabezado
        header = tk.Frame(self, bg="#1a1a2e", pady=14)
        header.pack(fill="x")
        tk.Label(
            header, text="XML  →  PDF", bg="#1a1a2e", fg="white",
            font=("Helvetica", 18, "bold")
        ).pack()
        tk.Label(
            header, text="Convierte todos los archivos XML de una carpeta a PDF",
            bg="#1a1a2e", fg="#aaaacc", font=("Helvetica", 10)
        ).pack()

        # Cuerpo
        body = tk.Frame(self, bg="#f0f2f5", padx=20, pady=16)
        body.pack(fill="both", expand=True)

        # ── Selección de directorio de origen ──
        src_frame = tk.LabelFrame(
            body, text=" 📁  Directorio de origen ", bg="#f0f2f5",
            font=("Helvetica", 10, "bold"), fg="#333333", padx=10, pady=8
        )
        src_frame.pack(fill="x", pady=(0, 10))

        self.src_var = tk.StringVar()
        tk.Entry(
            src_frame, textvariable=self.src_var, font=("Helvetica", 10),
            bg="white", relief="flat", highlightbackground="#cccccc",
            highlightthickness=1
        ).pack(side="left", fill="x", expand=True, ipady=4)
        tk.Button(
            src_frame, text="Examinar…", command=self._browse_src,
            bg="#4a4e69", fg="white", relief="flat", padx=10,
            font=("Helvetica", 10), cursor="hand2"
        ).pack(side="left", padx=(8, 0))

        # ── Selección de directorio de destino ──
        dst_frame = tk.LabelFrame(
            body, text=" 💾  Directorio de destino (opcional — por defecto: mismo que origen) ",
            bg="#f0f2f5", font=("Helvetica", 10, "bold"), fg="#333333", padx=10, pady=8
        )
        dst_frame.pack(fill="x", pady=(0, 10))

        self.dst_var = tk.StringVar()
        tk.Entry(
            dst_frame, textvariable=self.dst_var, font=("Helvetica", 10),
            bg="white", relief="flat", highlightbackground="#cccccc",
            highlightthickness=1
        ).pack(side="left", fill="x", expand=True, ipady=4)
        tk.Button(
            dst_frame, text="Examinar…", command=self._browse_dst,
            bg="#4a4e69", fg="white", relief="flat", padx=10,
            font=("Helvetica", 10), cursor="hand2"
        ).pack(side="left", padx=(8, 0))

        # ── Opciones ──
        opt_frame = tk.Frame(body, bg="#f0f2f5")
        opt_frame.pack(fill="x", pady=(0, 10))

        self.keep_structure = tk.BooleanVar(value=True)
        tk.Checkbutton(
            opt_frame, text="Conservar estructura de subcarpetas en el destino",
            variable=self.keep_structure, bg="#f0f2f5", font=("Helvetica", 10),
            activebackground="#f0f2f5"
        ).pack(side="left")

        # ── Botón de inicio ──
        self.btn_start = tk.Button(
            body, text="▶  Iniciar conversión", command=self._start,
            bg="#22577a", fg="white", font=("Helvetica", 12, "bold"),
            relief="flat", pady=10, cursor="hand2"
        )
        self.btn_start.pack(fill="x", pady=(0, 12))

        # ── Barra de progreso ──
        prog_frame = tk.Frame(body, bg="#f0f2f5")
        prog_frame.pack(fill="x", pady=(0, 6))

        self.progress = ttk.Progressbar(prog_frame, mode="determinate", length=400)
        self.progress.pack(side="left", fill="x", expand=True)

        self.lbl_count = tk.Label(
            prog_frame, text="0 / 0", bg="#f0f2f5", font=("Helvetica", 10), width=10
        )
        self.lbl_count.pack(side="left", padx=(10, 0))

        # ── Registro de actividad ──
        log_frame = tk.LabelFrame(
            body, text=" 📋  Registro ", bg="#f0f2f5",
            font=("Helvetica", 10, "bold"), fg="#333333"
        )
        log_frame.pack(fill="both", expand=True)

        self.log = tk.Text(
            log_frame, height=10, font=("Courier", 9), bg="#1e1e2e",
            fg="#cdd6f4", insertbackground="white", relief="flat",
            state="disabled", wrap="word"
        )
        scrollbar = ttk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.log.pack(fill="both", expand=True, padx=2, pady=2)

        # Etiqueta de estado
        self.lbl_status = tk.Label(
            self, text="Listo.", bg="#f0f2f5", fg="#555555",
            font=("Helvetica", 9), anchor="w", padx=20, pady=4
        )
        self.lbl_status.pack(fill="x")

    # ── Helpers de UI ─────────────────────────

    def _browse_src(self):
        d = filedialog.askdirectory(title="Selecciona el directorio de origen")
        if d:
            self.src_var.set(d)

    def _browse_dst(self):
        d = filedialog.askdirectory(title="Selecciona el directorio de destino")
        if d:
            self.dst_var.set(d)

    def _log(self, msg: str, tag: str = "info"):
        colors_map = {"info": "#cdd6f4", "ok": "#a6e3a1", "error": "#f38ba8", "warn": "#fab387"}
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n")
        # Colorear la última línea
        line_start = f"{int(self.log.index('end-1c').split('.')[0]) - 1}.0"
        line_end = f"{int(self.log.index('end-1c').split('.')[0]) - 1}.end"
        self.log.tag_add(tag, line_start, line_end)
        self.log.tag_config(tag, foreground=colors_map.get(tag, "#cdd6f4"))
        self.log.configure(state="disabled")
        self.log.see("end")

    def _set_status(self, msg: str):
        self.lbl_status.configure(text=msg)

    # ── Conversión ────────────────────────────

    def _start(self):
        src = self.src_var.get().strip()
        if not src or not os.path.isdir(src):
            messagebox.showerror("Error", "Selecciona un directorio de origen válido.")
            return

        self.btn_start.configure(state="disabled", text="Procesando…")
        threading.Thread(target=self._run_conversion, args=(src,), daemon=True).start()

    def _run_conversion(self, src: str):
        dst_root = self.dst_var.get().strip() or src
        keep_structure = self.keep_structure.get()

        self._log("━" * 60)
        self._log(f"  Origen : {src}")
        self._log(f"  Destino: {dst_root}")
        self._log("━" * 60)

        xml_files = find_xml_files(src)
        total = len(xml_files)

        if total == 0:
            self._log("  ⚠  No se encontraron archivos XML.", "warn")
            self._set_status("Sin archivos XML encontrados.")
            self.btn_start.configure(state="normal", text="▶  Iniciar conversión")
            return

        self._log(f"  Archivos encontrados: {total}", "info")
        self.progress["maximum"] = total
        self.progress["value"] = 0

        ok_count = error_count = 0

        for i, xml_path in enumerate(xml_files, 1):
            # Determinar ruta del PDF de salida
            if keep_structure:
                relative = xml_path.relative_to(src)
                pdf_path = Path(dst_root) / relative.with_suffix(".pdf")
                pdf_path.parent.mkdir(parents=True, exist_ok=True)
            else:
                pdf_path = Path(dst_root) / xml_path.with_suffix(".pdf").name

            self._log(f"  [{i:>3}/{total}]  {xml_path.name}", "info")

            try:
                convert_xml_to_pdf(xml_path, pdf_path)
                self._log(f"          ✔  →  {pdf_path}", "ok")
                ok_count += 1
            except Exception as e:
                self._log(f"          ✖  Error: {e}", "error")
                error_count += 1

            # Actualizar progreso desde el hilo principal
            self.after(0, self._update_progress, i, total)

        # Resumen
        self._log("━" * 60)
        self._log(f"  Conversión completada: {ok_count} correctos, {error_count} errores.", "ok" if error_count == 0 else "warn")
        self._log("━" * 60)
        self._set_status(f"Listo — {ok_count}/{total} archivos convertidos.")
        self.btn_start.configure(state="normal", text="▶  Iniciar conversión")

    def _update_progress(self, value: int, total: int):
        self.progress["value"] = value
        self.lbl_count.configure(text=f"{value} / {total}")


# ──────────────────────────────────────────────
#  PUNTO DE ENTRADA
# ──────────────────────────────────────────────

if __name__ == "__main__":
    app = App()
    app.mainloop()
