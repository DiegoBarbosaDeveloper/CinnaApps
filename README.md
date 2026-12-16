# MultiShop

Fork/adaptación de `mintinstall` (Linux Mint Software Manager) para funcionar en múltiples distros.

- **Backend nativo:** PackageKit (`PackageKitGlib`) en lugar de `python-apt`/`aptkit`.
- **Backend secundario:** Flatpak.
- **Estado:** MVP en progreso (Fase 0/1).

> Objetivo inmediato: que funcione bien en **Mint/Ubuntu y Fedora**. Luego ampliar a más distros.

## Qué hace ahora (MVP)

- Base importada desde `linuxmint/mintinstall` + backend `installer` de `linuxmint/mintcommon` (embebido en `usr/lib/multishop/installer/`).
- Backend nativo reescrito a PackageKit (`usr/lib/multishop/installer/_apt.py`) para:
  - resolver paquetes,
  - listar paquetes instalados/disponibles,
  - instalar / desinstalar.
- Dependencias Mint-específicas suavizadas para desarrollo (XApp/aptdaemon/aptkit/python-apt no requeridos para el flujo básico).
- Carga de UI desde archivos `.glade` locales (modo desarrollo).

## Estructura

- `usr/bin/multishop` — launcher de desarrollo.
- `usr/lib/multishop/mintinstall.py` — UI principal (GTK3).
- `usr/lib/multishop/installer/` — backend embebido (PackageKit + Flatpak).
- `usr/share/multishop/` — recursos de UI.
- `AGENTS.md` — instrucciones para agentes.
- `BACKLOG.md` — registro de pendientes.

## Requisitos

> Nombres verificados en Fedora 45 y en Linux Mint 27 (basado en Ubuntu 26.04).
> Pueden variar según la distro/versión.

### Fedora
```bash
sudo dnf install python3-gobject gtk3 PackageKit-glib flatpak flatpak-libs \
                 python3-requests python3-pyyaml python3-html2text python3-cairo libxmlb
# opcionales:
sudo dnf install python3-setproctitle xapp appstream-data
```

### Mint / Ubuntu
```bash
sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-packagekitglib-1.0 \
                 gir1.2-flatpak-1.0 gir1.2-xmlb-2.0 flatpak \
                 python3-requests python3-yaml python3-html2text python3-cairo
# opcionales:
sudo apt install gir1.2-xapp-1.0 python3-setproctitle
```

### Dependencias opcionales y su efecto

| Dependencia | Sin ella |
|---|---|
| `Xmlb` (`libxmlb` / `gir1.2-xmlb-2.0`) | Se omite el enriquecimiento AppStream de paquetes nativos (nombre/descripción/iconos); el catálogo usa los campos de PackageKit |
| `PyYAML` (`python3-pyyaml` / `python3-yaml`) | Se omite la fuente DEP-11 de AppStream en Ubuntu/Mint |
| `html2text` (`python3-html2text`) | Falla el import del backend: es obligatoria |
| `setproctitle` | El proceso conserva su nombre por defecto |
| `XApp` (`xapp` / `gir1.2-xapp-1.0`) | Se desactivan widgets de visibilidad y la página de preferencias |
| `appstream-data` (Fedora) | Sin catálogo AppStream agregado del sistema no se enriquecen los paquetes nativos |

## Comprobaciones mínimas

```bash
# Compilación de todos los módulos Python
find usr -name "*.py" | xargs python3 -m py_compile

# Arranque de la GUI (requiere sesión gráfica)
python3 usr/bin/multishop
```

## Ejecutar en desarrollo

```bash
python3 usr/bin/multishop
```

o

```bash
python3 usr/lib/multishop/mintinstall.py
```

## Limitaciones conocidas (MVP)

- Catálogo/metadata nativa aún en ajuste (integración AppStream + PackageKit por pulir).
- UX de transacciones PackageKit básica (progreso/errores/confirmación mejorable).
- Aún hay remanentes de Mint (schema GSettings, textos/rutas apt-specific, reviews/housekeeping) con fallbacks parciales.
- Sin reviews/ratings/screenshots por ahora (planificado para después del MVP).

## Backlog

El seguimiento de pendientes está en [`BACKLOG.md`](./BACKLOG.md).

## Licencia y atribución

Este proyecto se basa en código de:
- [`linuxmint/mintinstall`](https://github.com/linuxmint/mintinstall)
- [`linuxmint/mintcommon`](https://github.com/linuxmint/mintcommon) (módulo installer embebido/adaptado)

Conserva la licencia original del upstream (**GPL**; el texto completo está en [`LICENSE`](./LICENSE), GPL-3.0). Al redistribuir, mantener atribución y términos de la GPL.
