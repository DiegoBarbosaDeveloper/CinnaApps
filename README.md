# CinnaInstaller

Aplicación de la suite **CinnaApps**: fork/adaptación de `mintinstall` (Linux Mint Software Manager) para funcionar en múltiples distros con Cinnamon.

- **Backend nativo:** PackageKit (`PackageKitGlib`) en lugar de `python-apt`/`aptkit`.
- **Backend secundario:** Flatpak.
- **App-id:** `io.github.diegobarbosadeveloper.CinnaInstaller`.
- **Estado:** MVP funcional; en fase de rebrand y pulido.

> Objetivo inmediato: que funcione bien en **Mint/Ubuntu y Fedora**. Luego ampliar a más distros.

## Qué hace ahora (MVP)

- Base importada desde `linuxmint/mintinstall` + backend `installer` de `linuxmint/mintcommon` (embebido en `cinna-installer/usr/lib/cinnaapps/installer/`).
- Backend nativo reescrito a PackageKit (`cinna-installer/usr/lib/cinnaapps/installer/_native.py`) para:
  - resolver paquetes,
  - listar paquetes instalados/disponibles,
  - instalar / desinstalar.
- Dependencias Mint-específicas suavizadas para desarrollo (XApp/aptdaemon/aptkit/python-apt no requeridos para el flujo básico).
- Carga de UI desde archivos `.glade` locales (modo desarrollo).

## Estructura

- `cinna-installer/usr/bin/cinna-installer` — launcher de desarrollo.
- `cinna-installer/usr/lib/cinnaapps/cinna_installer.py` — UI principal (GTK3).
- `cinna-installer/usr/lib/cinnaapps/installer/` — backend embebido (PackageKit + Flatpak) e identidad de marca (`branding.py`).
- `cinna-installer/usr/share/cinnaapps/` — recursos de UI.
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
find cinna-installer/usr -name "*.py" | xargs python3 -m py_compile

# Arranque de la GUI (requiere sesión gráfica)
python3 cinna-installer/usr/bin/cinna-installer
```

## Ejecutar en desarrollo

```bash
python3 cinna-installer/usr/bin/cinna-installer
```

o

```bash
python3 cinna-installer/usr/lib/cinnaapps/cinna_installer.py
```

## Empaquetado

- **Deb (Mint/Ubuntu/Debian):** `debian/` adaptado en `cinna-installer/`. Build: `cd cinna-installer && dpkg-buildpackage --no-sign` (requiere `debhelper dpkg-dev libglib2.0-dev-bin`).
- **RPM (Fedora):** `cinna-installer/cinna-installer.spec`. Build: crear el tarball `cinna-installer-<versión>.tar.gz` con `usr/`, `resources/` y `LICENSE`, y `rpmbuild -ba` (requiere `glib2-devel`).
- La versión se sincroniza a mano entre `debian/changelog` y el `Version:` del spec. Ambos builds corren en CI (`.github/workflows/build-deb.yml` y `build-rpm.yml` en la raíz del repo) y se validaron en contenedores limpios Ubuntu 24.04 / Fedora 41; el smoke test de la GUI en modo instalado sobre VM queda pendiente.

## Limitaciones conocidas (MVP)

- Catálogo/metadata nativa aún en ajuste (integración AppStream + PackageKit por pulir).
- UX de transacciones PackageKit básica (progreso/errores/confirmación mejorable).
- Aún hay remanentes de Mint (nombres de iconos, schema GSettings legado, textos/rutas apt-specific, reviews/housekeeping) con fallbacks parciales.
- Sin reviews/ratings/screenshots por ahora (planificado para después del MVP).

## Backlog

El seguimiento de pendientes está en [`BACKLOG.md`](./BACKLOG.md).

## Sincronización con upstream

CinnaInstaller sigue a [`linuxmint/mintinstall`](https://github.com/linuxmint/mintinstall) y CinnaUpdater a [`linuxmint/mintupdate`](https://github.com/linuxmint/mintupdate), cada uno como espejo del árbol raíz completo de su upstream (no solo `usr/`), vía remotes de solo lectura y sync **manual y selectivo** por área (diff por archivo + port, nunca merge directo). Las baselines viven en `docs/upstream-baseline.txt` y `docs/updater-baseline.txt`; el flujo completo —mapeo por área, criterios de port y limitación sha256/sha1— está en [`docs/upstream-sync.md`](./docs/upstream-sync.md). Para ver novedades:

```bash
./scripts/upstream-sync.sh            # ambas apps; o installer|updater, --stat
```

## Licencia y atribución

Este proyecto se basa en código de:
- [`linuxmint/mintinstall`](https://github.com/linuxmint/mintinstall)
- [`linuxmint/mintcommon`](https://github.com/linuxmint/mintcommon) (módulo installer embebido/adaptado)

Conserva la licencia original del upstream (**GPL**; el texto completo está en [`LICENSE`](./LICENSE), GPL-3.0). Al redistribuir, mantener atribución y términos de la GPL.
