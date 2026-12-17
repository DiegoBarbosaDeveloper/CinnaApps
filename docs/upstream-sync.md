# Sincronización con upstream — `linuxmint/mintinstall`

CinnaInstaller es un fork/adaptación de Mint Software Manager
(`linuxmint/mintinstall`). Esta guía define cómo traer fixes y mejoras
puntuales desde upstream **sin** perder el rebrand CinnaApps ni el backend
PackageKit.

## Regla central

**Nunca mergear `upstream` directo.** El fork se importó como snapshot
(import del 2026-12-15, sin historia compartida con Mint) y las rutas fueron
renombradas (`usr/lib/linuxmint/mintinstall/` → `cinna-installer/usr/lib/cinnaapps/`).
Un merge/cherry-pick directo no tiene base común: el sync es **diff por
archivo + port manual**, bajo demanda.

## Limitación técnica: sha256 vs sha1

Este repositorio usa `extensions.objectformat = sha256` (ver `.git/config`);
el repo de Mint es sha1. GitHub no permite fetchear un repo sha1 dentro de
uno sha256 (`fatal: algoritmos no compatibles: cliente sha256; servidor sha1`).

Por eso el remote `upstream` queda registrado solo como referencia
(`git ls-remote upstream` funciona; **no** uses `git fetch upstream` sobre
este repo). La sincronización trabaja contra un **mirror bare sha1** local
que mantiene `scripts/upstream-sync.sh`:

```text
${CINNA_UPSTREAM_CACHE:-${XDG_CACHE_HOME:-~/.cache}/cinnaapps/mintinstall.git}
```

## Setup (una sola vez por clon)

```bash
git remote add upstream https://github.com/linuxmint/mintinstall.git
git remote set-url --push upstream DISABLED   # nunca pushear a Mint por accidente
./scripts/upstream-sync.sh                    # clona el mirror en el primer uso
```

## Baseline

`docs/upstream-baseline.txt` guarda el último commit de `upstream/master`
ya portado o descartado con motivo. Baseline inicial:
`579dd179d02590a71dd8a8803d76f229f5e83281` (2026-12-14, «8.4.6») — el último
commit upstream anterior al import del fork, verificado contra la fecha del
commit bootstrap (`0f35ac8`, 2026-12-15 15:45:58 -0500). Al momento de fijar
la baseline no había otros commits upstream posteriores (es el HEAD actual
de `master`), o sea: el fork parte sincronizado.

La baseline **solo avanza** cuando cada commit intermedio fue portado o
descartado explícitamente. Nunca se avanza en automático.

## Revisar novedades (manual, bajo demanda)

```bash
./scripts/upstream-sync.sh            # fetch del mirror + lista de commits nuevos
./scripts/upstream-sync.sh --stat     # ídem, con diffstat por commit
./scripts/upstream-sync.sh --skip-fetch
```

El script nunca aplica cambios: solo lista `baseline..upstream/master`.
Para ver el diff exacto de un commit en el mirror:

```bash
git --git-dir="${XDG_CACHE_HOME:-$HOME/.cache}/cinnaapps/mintinstall.git" \
    show <hash> -- usr/lib/linuxmint/mintinstall/<archivo>
```

## Mapeo de rutas upstream → CinnaInstaller

| Upstream (`linuxmint/mintinstall`) | Acá |
|---|---|
| `usr/lib/linuxmint/mintinstall/mintinstall.py` | `cinna-installer/usr/lib/cinnaapps/cinna_installer.py` |
| `usr/lib/linuxmint/mintinstall/{prefs,reviews,screenshot_window,housekeeping,imaging,misc}.py` | `cinna-installer/usr/lib/cinnaapps/` (mismo nombre) |
| `usr/lib/linuxmint/mintinstall/apt_flatpak_match_data.info` | `cinna-installer/usr/lib/cinnaapps/native_flatpak_match_data.info` |
| `usr/lib/linuxmint/mintinstall/mintinstall-update-pkgcache.py` | `cinna-installer/usr/lib/cinnaapps/cinna_update_pkgcache.py` |
| `usr/share/linuxmint/mintinstall/{categories,featured}/…` | `cinna-installer/usr/share/cinnaapps/…` |
| `usr/share/linuxmint/mintinstall/*.glade` | `cinna-installer/usr/share/cinnaapps/*.glade` |
| `debian/`, `test/`, iconos `mint-*`, `generate_desktop_files`, `export_flatpak` | **no se sincroniza** |

Nota: el backend `installer/` no vive en `mintinstall` (viene embebido desde
`linuxmint/mintcommon`). Sincronizarlo sería un segundo upstream — fuera de
alcance hasta definirlo.

## Criterios de port

- **Aplica**: fix/mejora de UI, Flatpak, categorías/featured, o datos,
  portable sin dependencias Mint-only.
- **Aplica adaptado**: cambios que tocan backend APT, rutas `linuxmint` o
  nombres `mint*` — se portan respetando `installer/branding.py`, el backend
  PackageKit (`installer/_native.py`, prefijo canónico `pk:`) y la
  compatibilidad `apt:` solo en bordes.
- **No aplica**: requiere `python-apt`/`aptdaemon`/`aptkit`/`mintcommon` del
  sistema, o packaging Debian de Mint. Se descarta y se anota el motivo.

## Flujo de port

1. Rama de trabajo: `sync/mintinstall-<tema>` desde `dev`.
2. `./scripts/upstream-sync.sh --stat` y lectura commit por commit.
3. Port manual archivo por archivo según la tabla de mapeo.
4. Verificar: `python3 -m py_compile` de los `.py` tocados y, si toca UI,
   arranque real de la GUI.
5. Commit con el formato del proyecto (resumen en inglés), ej.:
   `fix(sync-mintinstall): port upstream 579dd17 flatpak confirm dialog crash`
6. Actualizar `docs/upstream-baseline.txt` (`BASELINE_COMMIT` +
   `LAST_SYNCED_COMMIT`) y `BACKLOG.md` (`[x]` + nota corta/fecha).
