# Sincronización con upstream — `mintinstall` + `mintupdate`

CinnaApps adapta dos proyectos de Linux Mint: **CinnaInstaller** (de
`linuxmint/mintinstall`) y **CinnaUpdater** (de `linuxmint/mintupdate`).
Cada app es espejo del árbol raíz **completo** de su upstream —no solo
`usr/`— con una política de adaptación por área. Esta guía define cómo
traer fixes puntuales sin perder el rebrand ni el backend PackageKit.

## Regla central

**Nunca mergear upstream directo.** Ambos forks se importaron como
snapshot (sin historia compartida ni merge-base con Mint) y las rutas
fueron renombradas. El sync es **diff por archivo + port manual**, bajo
demanda, área por área.

## Limitación técnica: sha256 vs sha1

Este repositorio usa `extensions.objectformat = sha256`; los de Mint son
sha1. GitHub no permite fetchear un repo sha1 dentro de uno sha256. Los
remotes `upstream` y `upstream-mintupdate` quedan registrados solo como
referencia (**no** uses `git fetch` de ellos sobre este repo; push
deshabilitado en ambos). El sync trabaja contra mirrors bare sha1 en
caché que mantiene `scripts/upstream-sync.sh`:

```text
${CINNA_UPSTREAM_CACHE_DIR:-${XDG_CACHE_HOME:-~/.cache}/cinnaapps}/{mintinstall,mintupdate}.git
```

## Setup (una sola vez por clon)

```bash
git remote add upstream https://github.com/linuxmint/mintinstall.git
git remote set-url --push upstream DISABLED
git remote add upstream-mintupdate https://github.com/linuxmint/mintupdate.git
git remote set-url --push upstream-mintupdate DISABLED
./scripts/upstream-sync.sh        # clona los mirrors en el primer uso
```

## Baselines

| App | Archivo | Commit inicial |
|---|---|---|
| CinnaInstaller | `docs/upstream-baseline.txt` | `579dd179…` (2026-12-14, «8.4.6»), último commit upstream previo al import |
| CinnaUpdater | `docs/updater-baseline.txt` | `226eabbdf…` (2026-12-15, «7.1.14»), HEAD del clon importado |

Al fijarlas no había commits upstream posteriores (ambas = HEAD de
`master`): los forks parten sincronizados. Cada baseline **solo avanza**
cuando todos sus commits intermedios fueron portados o descartados con
motivo. Nunca en automático.

## Revisar novedades

```bash
./scripts/upstream-sync.sh                # ambas apps
./scripts/upstream-sync.sh installer      # una app (--stat agrega diffstat)
./scripts/upstream-sync.sh updater --skip-fetch
```

El script nunca aplica cambios. Para el diff exacto de un commit:

```bash
git --git-dir="${XDG_CACHE_HOME:-$HOME/.cache}/cinnaapps/mintinstall.git" \
    show <hash> -- <path-upstream>
```

## Estructura espejo y política por área

### CinnaInstaller ← `linuxmint/mintinstall`

| Área upstream | Acá | Política |
|---|---|---|
| `usr/lib/linuxmint/mintinstall/*.py` | `cinna-installer/usr/lib/cinnaapps/` | Port adaptado (rebrand + PackageKit) |
| `usr/share/linuxmint/mintinstall/{categories,featured}` | `cinna-installer/usr/share/cinnaapps/` | Port adaptado |
| `usr/share/{applications,glib-2.0/schemas,icons}` | idem bajo `cinna-installer/usr/share/` | Port adaptado (iconos `cinna-*`; los `mint-*` de tema no se empaquetan) |
| `debian/` | `cinna-installer/debian/` | **Adaptado**: paquete `cinna-installer`, rutas `cinnaapps`, deps cross-distro sin `mint-common`/`python3-apt` |
| `resources/*.glade` + `.gresource.xml` | `cinna-installer/resources/cinna-installer.*` | Fuente de empaquetado; espejo de `usr/share/cinnaapps/*.glade` (copias runtime dev). `debian/rules` compila el `.gresource` |
| `makepot` + `mintinstall.pot` | `cinna-installer/makepot` + `cinna-installer.pot` | Adaptado al dominio `cinna-installer`. Sin `po/`: igual que upstream, las traducciones se importan de Launchpad |
| `apt_flatpak_matcher.py` | `cinna-installer/native_flatpak_matcher.py` | Herramienta maintainer; genera `native_flatpak_match_data.info` |
| `sweep_category_lists.py` | `cinna-installer/sweep_category_lists.py` | Herramienta maintainer (poda de categorías) |
| `generate_desktop_files` | `cinna-installer/generate_desktop_files` | Adaptado portable (sin `mintcommon.additionalfiles`; sin variante KDE) |
| `export_flatpak` | `cinna-installer/export_flatpak` | Adaptado (ruta `cinna_installer.py list-flatpak`) |
| `test` + `testing.info` | `cinna-installer/test` + `testing.info` | Checklist manual adaptado, no suite ejecutable |
| `.github/workflows/` | `.github/workflows/build-deb.yml` + `build-rpm.yml` (raíz del monorepo) | CI propio de build deb/rpm (sin reusable workflows de terceros); GitHub solo descubre workflows en la raíz |
| `README.md` upstream | — | Reemplazado por el README del monorepo |

### CinnaUpdater ← `linuxmint/mintupdate`

Importado como **snapshot pristino** del árbol completo (`usr/`, `debian/`,
`po/` con 99 `.po`, `doc/`, `etc/`, `lib/`, `Makefile`, `makepot`,
`mintupdate.pot`, `test*`, `.github/`) sin `.git` anidado. Todavía **no**
fue portado ni rebrandeado: nombres `mintupdate`/`linuxmint` intactos.
Cuando empiece su port, se aplica la misma tabla de políticas por área
que CinnaInstaller (código adaptado, `debian/` adaptado, `po/` sync de
strings, etc.), y el dominio pasará a ser el de CinnaUpdater.

## Criterios de port

- **Aplica**: fix/mejora de UI, Flatpak, categorías/featured, datos,
  packaging o tooling, portable sin dependencias Mint-only.
- **Aplica adaptado**: toca backend APT, rutas `linuxmint` o nombres
  `mint*` — se porta respetando `installer/branding.py`, el backend
  PackageKit (`installer/_native.py`, prefijo canónico `pk:`) y la
  compatibilidad `apt:` solo en bordes.
- **No aplica**: requiere `python-apt`/`aptdaemon`/`aptkit`/`mintcommon`
  del sistema en runtime. Se descarta y se anota el motivo. Las
  herramientas maintainer que dependen del backend embebido se adaptan
  a él; si no es viable, quedan marcadas Mint-only con guard explícito.

## Flujo de port

1. Rama de trabajo: `sync/<upstream>-<tema>` desde `dev`.
2. `./scripts/upstream-sync.sh <app> --stat`, lectura commit por commit.
3. Port manual archivo por archivo según la tabla del área afectada.
4. Verificar: `python3 -m py_compile` de los `.py` tocados; XML de
   glade/gresource bien formado (`xmllint`); build deb solo donde haya
   tooling (VM Mint/Ubuntu); si toca runtime, arranque real de la GUI.
5. Commit con el formato del proyecto (resumen en inglés), ej.:
   `fix(sync-mintinstall): port upstream 579dd17 flatpak confirm dialog crash`
6. Actualizar la baseline de la app (`BASELINE_COMMIT` +
   `LAST_SYNCED_COMMIT`) y `BACKLOG.md`.
