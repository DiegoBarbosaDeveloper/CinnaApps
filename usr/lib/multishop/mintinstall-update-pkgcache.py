#!/usr/bin/python3
"""Regenerate the package cache (system-wide when run as root).

Why: mintupdate on Mint (and packaging hooks) call this to refresh
the shared pkginfo cache. It uses MultiShop's embedded installer
backend — never the system mintcommon package, which does not exist
outside Mint.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from installer import installer as installer_module
from installer import cache as cache_module


def main():
    """Regenerate the pkginfo cache synchronously; return an exit code."""
    installer_obj = installer_module.Installer()
    pkgcache = cache_module.PkgCache(None, None, installer_obj.have_flatpak)
    pkgcache.force_new_cache()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print("mintinstall-update-pkgcache: %s" % e)
        sys.exit(1)
