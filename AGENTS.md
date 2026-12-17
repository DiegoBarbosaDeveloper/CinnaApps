# AGENTS.md - CinnaInstaller

## Objetivo
CinnaInstaller (suite **CinnaApps**) es un fork/adaptación de `mintinstall` (Linux Mint Software Manager) para funcionar en múltiples distros con Cinnamon.

- Backend nativo: **PackageKit** (`PackageKitGlib`). **NO** usar `python-apt`, `aptdaemon` ni `aptkit`.
- Backend secundario: **Flatpak** (mantener).
- MVP actual: instalar/quitar/buscar paquetes nativos + Flatpak. **SIN** reviews/ratings/screenshots por ahora.

## Antes de tocar código
- Leer `README.md` y `BACKLOG.md`.
- Respetar el orden del backlog: primero estabilizar el MVP (nativos + Flatpak).
- Al completar una tarea, actualizar `BACKLOG.md` (`[x]` + nota corta/fecha si aplica).

## Estado actual (MVP funcional, en rebrand)
- UI importada de `mintinstall` en `cinna-installer/usr/lib/cinnaapps/`.
- Backend embebido desde `mintcommon` en `cinna-installer/usr/lib/cinnaapps/installer/`.
- `installer/_native.py` es el backend nativo PackageKit (real APT no se usa).
- Identidad de marca centralizada en `installer/branding.py` (nombre, app-id, schema, rutas XDG).
- Hay compatibilidad/dev parcial: guards para XApp, schema GSettings de Mint y carga local de `.glade`.
- Se conservan a propósito el prefijo persistido `apt:`/`fp:`, el alias `AptPkgInfo = NativePkgInfo` y algunos servicios/rutas de Mint; los iconos propios ya son `cinna-*`.
- Upstreams `linuxmint/mintinstall` y `linuxmint/mintupdate` conectados vía remotes `upstream`/`upstream-mintupdate` (solo lectura, sin push): cada app (`cinna-installer/`, `cinna-updater/`) es espejo del árbol completo de su upstream, con sync manual y **selectivo por área** vía `scripts/upstream-sync.sh`; baselines en `docs/upstream-baseline.txt` y `docs/updater-baseline.txt`, flujo completo en `docs/upstream-sync.md`. Nunca mergear directo: los forks son snapshots sin historia compartida y este repo es sha256 (upstreams sha1 ⇒ fetch directo imposible, se usan mirrors bare en caché).

## Estructura clave
- `cinna-installer/usr/bin/cinna-installer` -> launcher de desarrollo.
- `cinna-installer/usr/lib/cinnaapps/cinna_installer.py` -> UI principal (GTK3).
- `cinna-installer/usr/lib/cinnaapps/installer/` -> backend:
  - `_native.py` = backend nativo PackageKit (no APT real)
  - `_flatpak.py` = backend Flatpak
  - `installer.py` = orquestador de tareas
  - `cache.py` / `pkgInfo.py` = catálogo/modelo
  - `dialogs.py` = diálogos/progreso
  - `branding.py` = identidad de la suite/app (fuente única)
- `cinna-installer/usr/share/cinnaapps/` -> recursos (`.glade`, `.gresource.xml`).

## Cómo ejecutar (dev)
```bash
python3 cinna-installer/usr/bin/cinna-installer
```
Dependencias típicas (Fedora): `python3-gobject gtk3 PackageKit-glib flatpak`.

## Reglas para agentes
- Compatibilidad objetivo primero: **Mint/Ubuntu y Fedora**.
- No reintroducir dependencias Mint-only (`python-apt`, `aptdaemon`, `aptkit`, `mintcommon` del sistema).
- Mantener compatibilidad de hashes/prefijos (`apt:` / `fp:`) salvo refactor coordinado.
- Cambios mínimos y verificables. Tras tocar Python, compilar:
  ```bash
  python3 -m py_compile <archivos_tocados>
  ```
- Si falta una dependencia de entorno (XApp, schema GSettings, etc.), usar fallback seguro; no romper el arranque.
- Mantener las rutas de datos previas al rebrand como fallback de lectura (caché `multishop`, schema `com.multishop.MultiShop`) para no perder catálogo ni preferencias.
- No agregar reviews/ratings/screenshots hasta que el MVP esté sólido.

## Prioridades
1. Estabilizar arranque/flujo en Fedora y Mint/Ubuntu.
2. Pulir catálogo cross-distro (AppStream + estado PackageKit).
3. Mejorar transacciones PK (progreso, errores, confirmación, PolicyKit/UX).
4. Limpiar remanentes Mint y preparar empaquetado.

## Estándares de commits
- Usar prefijo según el cambio: `fix`, `add`, `feat`, `change`.
- Formato: `<prefijo>(<rama>): <short summary in English>`
  - Ejemplo: `feat(packagekit-backend): resolve native packages with PackageKit`
- La rama debe llevar el nombre de la feature (ej. `packagekit-backend`).
- Commits cortos pero suficientes: deben explicar qué cambió y por qué.
- El resumen del commit va en **inglés**.

## Estándares de código (Python)
- Código lo más desacoplado posible; arquitectura modular.
- Convenciones Python: `snake_case` para funciones/variables, `UPPER_CASE` para constantes.
- Cada función debe estar documentada indicando: **qué hace**, **por qué lo hace** y **para qué lo hace**.
  - Si no se puede justificar con claridad, revisar si la función es necesaria.

## Pull Requests
- Los PRs van a la rama `dev`.
- Los PRs los abre/revisa un humano de forma manual.
- **Prohibido** que un agente abra/cree un PR sin autorización humana explícita.
