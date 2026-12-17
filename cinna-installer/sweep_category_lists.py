#!/usr/bin/python3
"""Prune category lists of native packages that no longer exist.

Adapted from upstream mintinstall's sweep_category_lists.py, which used
python3-apt. This version asks the embedded CinnaInstaller backend
(PackageKit based) for the native catalog instead, so it also works on
Fedora. Lines starting with "flatpak:" and blank lines are always kept;
missing native names are reported and dropped.

Usage (from the cinna-installer/ directory):
    python3 sweep_category_lists.py           # rewrite the lists in place
    python3 sweep_category_lists.py --dry-run # only report what would go
"""

import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LIB_DIR = os.path.join(SCRIPT_DIR, "usr", "lib", "cinnaapps")
CATEGORIES_DIR = os.path.join(SCRIPT_DIR, "usr", "share", "cinnaapps", "categories")
sys.path.insert(0, LIB_DIR)

from gi.repository import GLib

from installer.installer import Installer
from installer.pkgInfo import is_native_pkg_hash

DRY_RUN = "--dry-run" in sys.argv[1:]


def sweep(installer):
    native_names = set()
    for pkg_hash in installer.cache.keys():
        pkginfo = installer.cache[pkg_hash]
        if is_native_pkg_hash(pkg_hash):
            native_names.add(pkginfo.name.rsplit(":", 1)[0])

    for filename in sorted(os.listdir(CATEGORIES_DIR)):
        path = os.path.join(CATEGORIES_DIR, filename)
        kept = []
        with open(path) as f:
            for line in f:
                stripped = line.strip()
                if stripped.startswith("flatpak:") or stripped == "":
                    kept.append(line)
                    continue
                name = stripped.rsplit(":", 1)[0]
                if name in native_names:
                    kept.append(line)
                else:
                    print(f"missing {line}", end="")
        if not DRY_RUN:
            with open(path, "w") as f:
                f.write("".join(kept))


def main():
    installer = Installer()

    def _ready():
        sweep(installer)
        ml.quit()

    installer.init(_ready)
    ml.run()


if __name__ == "__main__":
    ml = GLib.MainLoop.new(None, True)
    main()
