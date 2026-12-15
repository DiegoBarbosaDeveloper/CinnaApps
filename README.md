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

### Fedora
```bash
sudo dnf install python3-gobject gtk3 PackageKit-glib flatpak
```

### Mint / Ubuntu
```bash
sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-packagekitglib-1.0 flatpak
```

> Los nombres de paquetes pueden variar según la distro/versión.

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

Conserva la licencia original del upstream (**GPL**, ver cabeceras/licencia de los archivos fuente originales). Al redistribuir, mantener atribución y términos de la GPL.
