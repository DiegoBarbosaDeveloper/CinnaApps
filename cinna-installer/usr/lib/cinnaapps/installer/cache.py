import time
import os
from pathlib import Path
import json
import threading

from gi.repository import GLib, GObject

from . import _native
from . import _flatpak
from . import branding
from ._flatpak import FlatpakRemoteInfo
from .pkgInfo import (FlatpakPkgInfo, NativePkgInfo, is_native_pkg_hash,
                      is_flatpak_pkg_hash)
from .misc import print_timing, debug, warn
from typing import Optional

SYS_CACHE_PATH = "/var/cache/%s/pkginfo.json" % branding.CACHE_DIR_NAME
USER_CACHE_PATH = os.path.join(GLib.get_user_cache_dir(), branding.CACHE_DIR_NAME, "pkginfo.json")

# Pre-rebrand cache locations. They are read when the new path has no
# cache yet, so the first start after the rebrand doesn't spend minutes
# regenerating the catalog; saves always go to the new path.
PREVIOUS_SYS_CACHE_PATH = "/var/cache/multishop/pkginfo.json"
PREVIOUS_USER_CACHE_PATH = os.path.join(GLib.get_user_cache_dir(), "multishop", "pkginfo.json")

MAX_AGE = 7 * (60 * 60 * 24) # days

# v4: persist pkginfo.installed (was dropped on save); regenerate once.
# v5: regenerate after the PackageKit installed-info fix in _native.py
# (v4 caches marked every native package as installed on Fedora).
# v6: canonical native hash prefix pk: (was legacy apt:); regenerate once.
# v7: persist AppStream-enriched native fields; regenerate once.
# v8: sections are section-name -> hashes (was pkg_hash -> dict), and
# native packages are marked verified; regenerate once.
# v9: font packages classified under Fonts (AppStream + name fallback);
# regenerate once.
CACHE_SCHEMA_VERSION = 9

class CacheLoadingError(Exception):
    """Thrown when there was an issue loading the pickled package set"""

class JsonObject(object):
    def __init__(self, pkginfo_cache, section_lists, flatpak_remote_infos):
        super(JsonObject, self).__init__()

        self.schema_version = CACHE_SCHEMA_VERSION
        self.pkginfo_cache = pkginfo_cache
        self.section_lists = section_lists
        self.flatpak_remote_infos = flatpak_remote_infos

    @classmethod
    def from_json(cls, json_data: dict):
        schema_version = json_data.get("schema_version", 0)
        if schema_version != CACHE_SCHEMA_VERSION:
            warn("PkgCache schema version doesn't match, regenerating cache")
            return None

        pkgcache_dict = {}
        for key in json_data["pkginfo_cache"].keys():
            pkginfo_data = json_data["pkginfo_cache"][key]

            if is_native_pkg_hash(pkginfo_data.get("pkg_hash") or ""):
                pkgcache_dict[key] = NativePkgInfo.from_json(pkginfo_data)
            else:
                pkgcache_dict[key] = FlatpakPkgInfo.from_json(pkginfo_data)

        remotes_dict = {}
        for key in json_data["flatpak_remote_infos"].keys():
            remote_data = json_data["flatpak_remote_infos"][key]
            remotes_dict[key] = FlatpakRemoteInfo.from_json(remote_data)

        return cls(pkgcache_dict,
                   json_data["section_lists"],
                   remotes_dict)

    def to_json(self):
        return self.__dict__

class PkgCache(object):
    STATUS_EMPTY = 0
    STATUS_OK = 1

    @print_timing
    def __init__(self, pkg_type, cache_path=None, have_flatpak=True):
        super(PkgCache, self).__init__()

        self.status = self.STATUS_EMPTY
        self.cache_content = pkg_type

        if cache_path is not None:
            self.custom_cache_path = Path(cache_path)
        else:
            self.custom_cache_path = None

        self.have_flatpak = have_flatpak and pkg_type in ("f", None)

        self._items = {}
        self._item_lock = threading.Lock()

        try:
            cache, sections, flatpak_remote_infos = self._load_cache()
        except CacheLoadingError:
            cache = {}
            sections = {}
            flatpak_remote_infos = {}

        if len(cache) > 0:
            self.status = self.STATUS_OK
        else:
            self.status = self.STATUS_EMPTY

        self._items = cache
        self.sections = sections
        self.flatpak_remote_infos = flatpak_remote_infos

    def keys(self):
        with self._item_lock:
            return self._items.keys()

    def values(self):
        with self._item_lock:
            return self._items.values()

    def __getitem__(self, key):
        with self._item_lock:
            return self._items[key]

    def __setitem__(self, key, value):
        with self._item_lock:
            self._items[key] = value

    def __delitem__(self, key):
        with self._item_lock:
            del self._items[key]

    def __contains__(self, pkg_hash):
        with self._item_lock:
            return pkg_hash in self._items

    def __len__(self):
        with self._item_lock:
            return len(self._items)

    def __iter__(self):
        with self._item_lock:
            for pkg_hash in self._items:
                yield self[pkg_hash]
            return

    def _generate_cache(self):
        cache = {}
        sections = {}
        flatpak_remote_infos = {}

        # If there's no cache, always generate both package types.
        if self.have_flatpak and (self.cache_content in ("f", None) or self.status == self.STATUS_EMPTY):
            cache, flatpak_remote_infos = _flatpak.process_full_flatpak_installation(cache)

        if self.cache_content in ("a", None) or self.status == self.STATUS_EMPTY:
            cache, sections = _native.process_full_native_cache(cache)

        return cache, sections, flatpak_remote_infos

    def _get_best_load_path(self):
        # If a custom path is set, always regenerate the cache.
        if self.custom_cache_path is not None:
            return None

        # Read the pre-rebrand cache until a new one has been saved.
        sys_cache = self._existing(SYS_CACHE_PATH, PREVIOUS_SYS_CACHE_PATH)
        user_cache = self._existing(USER_CACHE_PATH, PREVIOUS_USER_CACHE_PATH)

        try:
            sys_mtime = os.path.getmtime(sys_cache)

            if ((time.time() - MAX_AGE) > sys_mtime) or not os.access(sys_cache, os.R_OK):
                debug("Installer: System pkgcache too old or not accessible, skipping")
                sys_mtime = 0
        except OSError:
            sys_mtime = 0

        try:
            user_mtime = os.path.getmtime(user_cache)

            if (time.time() - MAX_AGE) > user_mtime:
                debug("Installer: User pkgcache too old, skipping")
                user_mtime = 0
        except OSError:
            user_mtime = 0

        # If neither exist, return None, and a new cache will be generated
        if sys_mtime == 0 and user_mtime == 0:
            return None

        most_recent = None

        # Select the most recent
        if sys_mtime > user_mtime:
            most_recent = sys_cache
            debug("Installer: System pkgcache is most recent, using it.")
        else:
            most_recent = user_cache
            debug("Installer: User pkgcache is most recent, using it.")

        return Path(most_recent)

    @staticmethod
    def _existing(path, previous):
        """Return *previous* when *path* is absent but *previous* exists.

        Why: the rebrand moved the cache directory; reading the old file
        avoids a full catalog regeneration on the first run.
        """
        if not os.path.exists(path) and os.path.exists(previous):
            return previous
        return path

    @print_timing
    def _load_cache(self):
        """
        The cache pickle file can be in either a system or user location,
        depending on how the cache was generated.  If it exists in both places, take the
        most recent one.  If it's more than MAX_AGE, generate a new one anyhow.
        """

        cache = None
        sections = None
        flatpak_remote_infos = None

        path = self._get_best_load_path()

        if path is None:
            raise CacheLoadingError
        try:
            with path.open(mode='r', encoding="utf8") as f:
                json_obj = JsonObject.from_json(json.load(f))
                cache = json_obj.pkginfo_cache
                sections = json_obj.section_lists
                flatpak_remote_infos = json_obj.flatpak_remote_infos
        except Exception as e:
            warn("Installer: Error loading pkginfo cache:", str(e))
            cache = None

        if cache is None:
            raise CacheLoadingError

        return cache, sections, flatpak_remote_infos

    def _get_best_save_path(self) -> Optional[Path]:
        if self.custom_cache_path is not None:
            return self.custom_cache_path

        # Prefer the system location, as all users can access it
        try:
            path = Path(SYS_CACHE_PATH)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch(exist_ok=True)
            return path
        except PermissionError:
            try:
                path = Path(USER_CACHE_PATH)
                path.parent.mkdir(parents=True, exist_ok=True)
                return path
            except Exception:
                return None

    def _save_cache(self, to_be_json):
        path = self._get_best_save_path()

        FlatpakPkgInfo.__module__ = "installer.pkgInfo"
        NativePkgInfo.__module__ = "installer.pkgInfo"
        FlatpakRemoteInfo.__module__ = "installer._flatpak"

        try:
            with path.open(mode='w', encoding="utf8") as f:
                json.dump(to_be_json, f, default=lambda o: o.to_json(), indent=4)
        except Exception as e:
            warn("Installer: Could not save cache:", str(e))

    def _new_cache_common(self):
        debug("Installer: Generating new pkgcache")
        cache, sections, flatpak_remote_infos = self._generate_cache()

        # If we're refreshing only a specific package type, don't destroy existing
        # items of the other type (otherwise if the cache is refreshed by mintupdate's
        # flatpak updater will end up starting without any native package info
        # and look broken).
        with self._item_lock:
            if self.cache_content == "f":
                for key in [key for key in self._items.keys() if is_native_pkg_hash(key)]:
                    cache[key] = self._items[key]
                sections = self.sections
            elif self.cache_content in ("a", "p"):
                for key in [key for key in self._items.keys() if is_flatpak_pkg_hash(key)]:
                    cache[key] = self._items[key]

        if len(cache) > 0:
            # Don't overwrite a good saved cache with a degraded one: if
            # regeneration lost every native package (e.g. packagekitd
            # down during a refresh) while we previously had some, keep
            # the file on disk so the next start still has a catalog.
            # The in-memory items still switch to the degraded result.
            with self._item_lock:
                had_native = any(is_native_pkg_hash(k) for k in self._items)
            has_native = any(is_native_pkg_hash(k) for k in cache)
            if self.cache_content in ("a", "p", None) and had_native and not has_native:
                warn("Installer: regeneration produced no native packages; keeping previous cache file")
            else:
                self._save_cache(JsonObject(cache, sections, flatpak_remote_infos))

        with self._item_lock:
            self._items = cache
            self.sections = sections
            self.flatpak_remote_infos = flatpak_remote_infos

        if len(cache) == 0:
            self.status = self.STATUS_EMPTY
        else:
            self.status = self.STATUS_OK

    def _generate_cache_thread(self, callback=None):
        self._new_cache_common()

        if callback is not None:
            GObject.idle_add(callback)

    def get_subset_of_type(self, pkg_type):
        """Return items for a package type code ("a" native, "f" Flatpak).

        Why: type codes are not hash prefixes — native hashes are
        pk:/apt: and Flatpak hashes are fp: — so match via the pkgInfo
        helpers instead of startswith(pkg_type).
        """
        with self._item_lock:
            if pkg_type == "a":
                return {k: v for k, v in self._items.items() if is_native_pkg_hash(k)}
            if pkg_type == "f":
                return {k: v for k, v in self._items.items() if is_flatpak_pkg_hash(k)}
            return {k: v for k, v in self._items.items() if k.startswith(pkg_type)}

    def force_new_cache_async(self, idle_callback=None):
        thread = threading.Thread(target=self._generate_cache_thread,
                                  kwargs={"callback" : idle_callback})
        thread.start()

    def force_new_cache(self):
        self._new_cache_common()

    def find_pkginfo(self, string, pkg_type=None, remote=None):
        """Find a pkginfo by hash or name, accepting legacy apt: hashes.

        Why: canonical native hashes are pk:<name>, but apt:<name> may
        still arrive from old settings/caches; try both spellings.
        """
        if pkg_type == "a" and not is_native_pkg_hash(string):
            string = "pk:" + string
        try:
            return self[string]
        except KeyError:
            if string.startswith("pk:"):
                try:
                    return self["apt:" + string[3:]]
                except KeyError:
                    pass
            elif string.startswith("apt:"):
                try:
                    return self["pk:" + string[4:]]
                except KeyError:
                    pass
            if is_native_pkg_hash(string):
                return None
            if self.have_flatpak:
                pkginfo = _flatpak.find_pkginfo(self, string, remote)
                if pkginfo is not None:
                    return pkginfo

        return None

    def _get_manually_installed_debian_packages(self):
        """
        Generate list of manually installed Debian package.
        Requires a package list provided by the installer.
            Currently knows only Ubiquity's /var/log/installer/initial-status.gz
        """
        installer_log = "/var/log/installer/initial-status.gz"
        if not os.path.isfile(installer_log):
            return None
        import gzip
        try:
            installer_log = gzip.open(installer_log, "r").read().decode('utf-8').splitlines()
        except Exception as e:
            # There are a number of different exceptions here, but there's only one response
            warn("Could not get initial installed packages list (check /var/log/installer/initial-status.gz): %s" % str(e))
            return None
        initial_status = [x[9:] for x in installer_log if x.startswith("Package: ")]
        if not initial_status:
            return None
        from . import _native
        pkgcache = [x.split(":", 1)[-1] for x in self.get_subset_of_type("a")]
        current_status = [_native.make_pkg_hash(pkg) for pkg in _native.get_native_cache() if
            (pkg.installed and
            not pkg.is_auto_installed and
            pkg.shortname not in initial_status and
            pkg.shortname in pkgcache)]
        return current_status

    def get_manually_installed_packages(self):
        """Get candidate installed packages (native and Flatpak).

        Why: the Debian path needs Ubiquity's initial-status log, which
        does not exist on non-Debian distros; there it returned None and
        the UI's installed-apps list stayed empty. Fall back to the
        installed flags captured from PackageKit/Flatpak when the cache
        was generated (schema v4+). Callers re-check live installed
        state, so stale flags are filtered out.
        """
        installed_packages = None
        installed_packages_native = self._get_manually_installed_debian_packages()
        if installed_packages_native:
            installed_packages = installed_packages_native
            installed_packages += [x for x in self.get_subset_of_type("f")]
            return installed_packages

        with self._item_lock:
            items = list(self._items.values())
        return [pkginfo.pkg_hash for pkginfo in items
                if getattr(pkginfo, "installed", False)]

