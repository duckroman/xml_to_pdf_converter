# XML → PDF Convertidor Masivo

Aplicación de escritorio con interfaz gráfica que convierte de forma automática todos los archivos XML de una carpeta (y sus subdirectorios) a PDF, respetando los nombres originales y la estructura de directorios. Diseñada especialmente para el procesamiento masivo de **CFDIs** (Comprobantes Fiscales Digitales por Internet) del SAT de México.

---

## Características

- **Conversión masiva y recursiva** — detecta todos los `.xml` en la carpeta seleccionada y sus subcarpetas.
- **Preserva la estructura de directorios** — opción para replicar la jerarquía de carpetas en el destino.
- **Texto íntegro garantizado** — renderiza correctamente cadenas largas sin espacios (certificados y sellos en Base64 de los CFDIs) sin truncar ningún carácter.
- **Prefijos de namespace conservados** — `cfdi:Comprobante`, `tfd:TimbreFiscalDigital`, etc., tal como aparecen en el XML original.
- **Tipografía Aptos 12 pt** — usa la fuente Aptos del sistema (Microsoft 365); si no está disponible, recurre a Calibri y después a Helvetica.
- **Formato A4** con márgenes de 2.5 cm y texto plano sin tablas ni estilos decorativos.
- **Interfaz gráfica** — selección de carpetas con diálogo nativo, barra de progreso y registro de actividad en tiempo real.
- **Procesamiento en hilo secundario** — la UI no se congela durante conversiones largas.

---

## Capturas

```
┌─────────────────────────────────────────────────────┐
│              XML  →  PDF                            │
│   Convierte todos los archivos XML a PDF            │
├─────────────────────────────────────────────────────┤
│ 📁 Directorio de origen   [ruta...]  [Examinar…]    │
│ 💾 Directorio de destino  [ruta...]  [Examinar…]    │
│ ☑ Conservar estructura de subcarpetas               │
│           [ ▶ Iniciar conversión ]                  │
├──────────────────────────────────── 12 / 45 ────────┤
│ 📋 Registro                                         │
│  [ 12/ 45]  factura_001.xml                         │
│          ✔  → C:\salida\factura_001.pdf             │
│  [ 13/ 45]  factura_002.xml                         │
│          ✔  → C:\salida\factura_002.pdf             │
└─────────────────────────────────────────────────────┘
```

---

## Requisitos

| Componente | Versión mínima |
|---|---|
| Python | 3.10 |
| reportlab | 4.x |
| lxml | 4.x |
| tkinter | incluido en Python estándar |

> **Nota:** En algunas distribuciones Linux, `tkinter` se instala por separado:
> ```bash
> sudo apt install python3-tk
> ```

---

## Instalación

```bash
# 1. Clona el repositorio
git clone https://github.com/tu-usuario/xml-to-pdf-converter.git
cd xml-to-pdf-converter

# 2. (Opcional) Crea un entorno virtual
python -m venv .venv
source .venv/bin/activate        # Linux / macOS
.venv\Scripts\activate           # Windows

# 3. Instala las dependencias
pip install reportlab lxml
```

---

## Uso

```bash
python xml_to_pdf_converter.py
```

1. Haz clic en **Examinar…** junto a *Directorio de origen* y selecciona la carpeta que contiene los archivos XML.
2. *(Opcional)* Selecciona un *Directorio de destino* distinto. Si se deja vacío, los PDF se guardan en la misma ubicación que cada XML.
3. Activa o desactiva la opción **Conservar estructura de subcarpetas** según necesites.
4. Haz clic en **▶ Iniciar conversión** y sigue el progreso en el registro.

---

## Formato del PDF generado

El contenido del XML se vuelca como texto plano estructurado:

```
<cfdi:Comprobante xmlns:cfdi="http://www.sat.gob.mx/cfd/4"
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
 Version="4.0" Serie="A" Folio="1234" ...
 Certificado="MIIF7zCCA9egAwIBAgIUMDAw..." 
 Sello="lHfkHYyuFnvy...">
  <cfdi:Emisor Rfc="VPR680820KU9" Nombre="VIAJES PREMIER" .../>
  <cfdi:Receptor Rfc="INE140404NI0" Nombre="INSTITUTO NACIONAL ELECTORAL" .../>
  <cfdi:Conceptos>
    <cfdi:Concepto Descripcion="MEX/TRC/MEX" Importe="8162.35" ...>
      ...
    </cfdi:Concepto>
  </cfdi:Conceptos>
  <cfdi:Complemento>
    <tfd:TimbreFiscalDigital UUID="05BB5B9D-..." SelloSAT="TiwvwD+..." .../>
  </cfdi:Complemento>
</cfdi:Comprobante>
```

- Hoja **A4**, márgenes de **2.5 cm**, fuente **Aptos 12 pt**.
- Sangría de **0.5 cm** por nivel de profundidad.
- Los valores largos (Base64) se distribuyen en varias líneas sin perder ningún carácter.

---

## Estructura del proyecto

```
xml-to-pdf-converter/
└── xml_to_pdf_converter.py   # Script principal (UI + lógica de conversión)
```

---

## Compatibilidad

| Sistema operativo | Estado |
|---|---|
| Windows 10 / 11 | ✅ Probado |
| macOS 12+ | ✅ Compatible |
| Linux (Ubuntu 22.04+) | ✅ Compatible |

En **Windows**, la fuente Aptos se detecta automáticamente si Microsoft 365 está instalado (`C:\Windows\Fonts\aptos.ttf`).

---

## Licencia

MIT License — consulta el archivo `LICENSE` para más detalles.
