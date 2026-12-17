# CinnaInstaller

Application from the **CinnaApps** suite: a fork/adaptation of `mintinstall` (Linux Mint Software Manager) designed to work across multiple distros with Cinnamon.

- **Native backend:** PackageKit (`PackageKitGlib`) instead of `python-apt`/`aptkit`.
- **Secondary backend:** Flatpak.
- **App ID:** `io.github.diegobarbosadeveloper.CinnaInstaller`.
- **Status:** functional MVP; rebranding and polish in progress.

> Immediate goal: make it work well on **Mint/Ubuntu and Fedora**, then expand to more distros.

## What it does now (MVP)

- UI imported from `linuxmint/mintinstall` plus the `installer` backend from `linuxmint/mintcommon` (embedded in `cinna-installer/usr/lib/cinnaapps/installer/`).
- Native backend built on PackageKit (`cinna-installer/usr/lib/cinnaapps/installer/_native.py`) to:
  - resolve packages,
  - list installed/available packages,
  - install and remove packages,
  - confirm extra dependencies before an install starts.
- AppStream enrichment for native packages from XML catalogs (Fedora/swcatalog) and DEP-11 metadata (Ubuntu/Mint), with PackageKit fields as fallback.
- Category mapping from PackageKit groups and AppStream categories, including a name-based fallback for font packages.
- Flatpak catalog and install/remove/search flow preserved.
- Preferences bound to the app's own GSettings schema, with the legacy Mint schema and a persistent JSON store as fallbacks.
- Own `cinna-*` symbolic icons for package state, ratings and system packages; no Mint/XApp-only icon names required at runtime.
- Reviews/ratings UI is hidden when no review data is available; Mint-specific reviews/housekeeping paths are gated to Debian-family systems.
- UI loads from local `.glade` files in development mode and from the compiled `.gresource` in installed builds.

## Structure

- `cinna-installer/usr/bin/cinna-installer` — development launcher.
- `cinna-installer/usr/lib/cinnaapps/cinna_installer.py` — main UI (GTK3).
- `cinna-installer/usr/lib/cinnaapps/installer/` — embedded backend (PackageKit + Flatpak) and brand identity (`branding.py`).
- `cinna-installer/usr/share/cinnaapps/` — UI resources.
- `cinna-installer/resources/` — Glade sources compiled into the installed `.gresource`.
- `cinna-installer/debian/` and `cinna-installer/cinna-installer.spec` — Debian and Fedora packaging.
- `cinna-updater/` — full upstream `mintupdate` tree, pending port/rebrand.
- `scripts/upstream-sync.sh` and `docs/` — upstream sync tooling and baselines.
- `AGENTS.md` — instructions for agents.
- `BACKLOG.md` — task tracking.

## Requirements

> Names verified on Fedora 45 and Linux Mint 27 (based on Ubuntu 26.04).
> They may vary depending on distro/version.

### Fedora
```bash
sudo dnf install python3-gobject gtk3 PackageKit-glib flatpak flatpak-libs \
                 python3-requests python3-pyyaml python3-html2text python3-cairo libxmlb
# optional:
sudo dnf install python3-setproctitle xapp appstream-data
```

### Mint / Ubuntu
```bash
sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-packagekitglib-1.0 \
                 gir1.2-flatpak-1.0 gir1.2-xmlb-2.0 flatpak \
                 python3-requests python3-yaml python3-html2text python3-cairo
# optional:
sudo apt install gir1.2-xapp-1.0 python3-setproctitle
```

### Optional dependencies and their effect

| Dependency | Without it |
|---|---|
| `Xmlb` (`libxmlb` / `gir1.2-xmlb-2.0`) | AppStream enrichment of native packages (name/description/icons) is skipped; the catalog uses PackageKit fields |
| `PyYAML` (`python3-pyyaml` / `python3-yaml`) | The DEP-11 AppStream source is skipped on Ubuntu/Mint |
| `html2text` (`python3-html2text`) | Backend import fails: required |
| `setproctitle` | The process keeps its default name |
| `XApp` (`xapp` / `gir1.2-xapp-1.0`) | XApp visibility helpers are disabled; plain GTK fallbacks are used for preferences/visibility |
| `appstream-data` (Fedora) | Without the system AppStream catalog, native packages are not enriched |

## Minimum checks

```bash
# Compile all Python modules
find cinna-installer/usr -name "*.py" | xargs python3 -m py_compile

# Launch the GUI (requires a graphical session)
python3 cinna-installer/usr/bin/cinna-installer
```

## Running in development

```bash
python3 cinna-installer/usr/bin/cinna-installer
```

or

```bash
python3 cinna-installer/usr/lib/cinnaapps/cinna_installer.py
```

## Packaging

- **Deb (Mint/Ubuntu/Debian):** adapted `debian/` under `cinna-installer/`. Build: `cd cinna-installer && dpkg-buildpackage --no-sign` (requires `debhelper dpkg-dev libglib2.0-dev-bin`).
- **RPM (Fedora):** `cinna-installer/cinna-installer.spec`. Build: create the `cinna-installer-<version>.tar.gz` tarball with `usr/`, `resources/` and `LICENSE`, then run `rpmbuild -ba` (requires `glib2-devel`).
- The version is synchronized manually between `debian/changelog` and the spec's `Version:` field. Both builds run in CI (`.github/workflows/build-deb.yml` and `build-rpm.yml` at the repo root) and were validated in clean Ubuntu 24.04 / Fedora 41 containers; the installed-mode GUI smoke test on VMs is still pending.

## Known limitations (MVP)

- Native catalog/metadata still being tuned (AppStream + PackageKit integration).
- Reviews and ratings UI exists but is hidden unless review data or a reviews source is available; no screenshots yet.
- Some Mint remnants are kept intentionally for compatibility: legacy `apt:`/`fp:` persisted prefixes, the `com.linuxmint.install` schema fallback, the `AptPkgInfo` alias, and Mint-specific reviews/housekeeping paths behind guards.
- Interactive PolicyKit authentication prompt and full GUI flows still need validation on Fedora/Mint VMs.

## Backlog

Task tracking lives in [`BACKLOG.md`](./BACKLOG.md).

## Upstream sync

CinnaInstaller tracks [`linuxmint/mintinstall`](https://github.com/linuxmint/mintinstall) and CinnaUpdater tracks [`linuxmint/mintupdate`](https://github.com/linuxmint/mintupdate), each as a full root-tree mirror of its upstream (not just `usr/`), via read-only remotes and **manual, selective** per-area sync (file-by-file diff + port, never a direct merge). Baselines live in `docs/upstream-baseline.txt` and `docs/updater-baseline.txt`; the full workflow —area mapping, port criteria and the sha256/sha1 limitation— is in [`docs/upstream-sync.md`](./docs/upstream-sync.md). To list upstream news:

```bash
./scripts/upstream-sync.sh            # both apps; or installer|updater, --stat
```

## License and attribution

This project is based on code from:
- [`linuxmint/mintinstall`](https://github.com/linuxmint/mintinstall)
- [`linuxmint/mintcommon`](https://github.com/linuxmint/mintcommon) (embedded/adapted installer module)

It preserves the upstream license (**GPL**; full text in [`LICENSE`](./LICENSE), GPL-3.0). When redistributing, keep attribution and GPL terms.
