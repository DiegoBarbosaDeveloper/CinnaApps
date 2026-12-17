"""Native package backend (PackageKit).

Everything here is PackageKit-based and distro-neutral. Real APT only
appears in the Debian-specific data sources (DEP-11 metadata, apt list
paths) that enrich the catalog on Ubuntu/Mint.
"""

import glob
import gzip
import os
import time
import threading

import gi
gi.require_version('Gtk', '3.0')
try:
    gi.require_version('PackageKitGlib', '1.0')
    from gi.repository import PackageKitGlib as packagekit
    HAVE_PK = True
except Exception:
    packagekit = None
    HAVE_PK = False

try:
    gi.require_version('Xmlb', '2.0')
    from gi.repository import Xmlb
    HAVE_XMLB = True
except Exception:
    Xmlb = None
    HAVE_XMLB = False

from gi.repository import GLib, Gtk, Gio

from .pkgInfo import NativePkgInfo, NATIVE_HASH_PREFIX
from .dialogs import ChangesConfirmDialog
from .misc import warn, debug, xml_markup_convert_to_text

CRITICAL_PACKAGES = ["mint-common", "mint-translations", "mint-meta-core", "mintdesktop", "python3", "perl"]

_pk_client = None
_installed_names = set()
_installed_lock = threading.Lock()
_cache_ready = False
# PackageKit backs one transaction at a time; serialize our installs and
# removals so a second operation waits in a queue instead of racing (or
# being rejected) while the first one is still running.
_transaction_lock = threading.Lock()

# One shared PackageKit enumeration per process. get_packages() is the
# expensive call (it walks every package: 90k+ on Fedora) and was issued
# several times per startup; this caches it until a transaction changes
# the package set.
_enum_lock = threading.Lock()
_enum_packages = None


def _transaction_in_progress():
    """Tell whether one of our native transactions currently owns PackageKit.

    Why: the daemon runs one transaction at a time, so resolving a second
    package while an install runs blocks until that install ends. Knowing
    this lets preparation defer its resolve to execution (which already
    waits on the same lock), so a second app can be queued immediately.
    """
    if not _transaction_lock.acquire(blocking=False):
        return True
    _transaction_lock.release()
    return False


def capitalize(string):
    if not string:
        return ""
    if len(string) > 1:
        return (string[0].upper() + string[1:])
    return string


def _get_pk_client():
    global _pk_client
    if not HAVE_PK:
        return None
    if _pk_client is None:
        _pk_client = packagekit.Client()
    return _pk_client


class _PkgObj:
    """Minimal package-like object to satisfy installer.py expectations."""
    def __init__(self, name, installed=False, version="", architecture="", summary=""):
        self.name = name
        self.shortname = name
        self.installed = installed
        self.is_installed = installed
        self.is_auto_installed = False
        self.candidate = self
        self.version = version
        self._arch = architecture
        self.summary = summary

    def architecture(self):
        return self._arch

    def get_name(self):
        return self.name


class _AptCacheCompat:
    def __init__(self):
        self._pkgs = {}

    def add(self, name, installed=False, version="", arch="", summary=""):
        self._pkgs[name] = _PkgObj(name, installed=installed, version=version, architecture=arch, summary=summary)

    def get(self, name, default=None):
        return self._pkgs.get(name, default)

    def __getitem__(self, name):
        return self._pkgs[name]

    def __contains__(self, name):
        return name in self._pkgs

    def __iter__(self):
        return iter(self._pkgs.values())

    def keys(self):
        return self._pkgs.keys()

    def clear(self):
        pass


_native_cache = _AptCacheCompat()
_native_cache_lock = threading.Lock()


def get_native_cache(full=False):
    """Return the compat cache of installed native packages.

    Why: callers should not reach into the module-global cache object
    directly; the old get_apt_cache name remains as an alias.
    """
    global _cache_ready
    if full:
        _invalidate_package_enumeration()
    if full or not _cache_ready:
        _refresh_installed_cache()
    return _native_cache


# Compatibility alias (historical name).
get_apt_cache = get_native_cache


def _pk_package_is_installed(pk_pkg):
    """Return True when a PackageKit package is actually installed.

    Why: the INSTALLED filter is not reliable everywhere (verified on
    Fedora 45: get_packages(INSTALLED) returned the same 92,851
    packages as NONE). The per-package info enum is authoritative
    (2,629 INSTALLED there, matching rpm -qa).
    """
    try:
        return pk_pkg.get_info() == packagekit.InfoEnum.INSTALLED
    except Exception:
        return False


def _invalidate_package_enumeration():
    """Drop the shared package list after the package set changed.

    Why: installs/removals make the cached enumeration (and its
    installed flags) stale; the next consumer re-enumerates once.
    """
    global _enum_packages
    with _enum_lock:
        _enum_packages = None


def _get_pk_packages():
    """Return the full PackageKit package list, enumerating only once.

    Why: get_packages() walks every package (90k+ on Fedora) and was
    issued up to three times per startup (installed cache at init,
    catalog generation, ...). Both consumers now share one enumeration
    per process, invalidated after transactions.
    Returns tuples: (name, pkg_id, version, arch, summary, group, installed).
    """
    global _enum_packages
    client = _get_pk_client()
    if client is None:
        return []
    with _enum_lock:
        if _enum_packages is None:
            packages = []
            try:
                result = client.get_packages(packagekit.FilterEnum.NONE, None,
                                            lambda p, t, d: None, None)
                for pkg in result.get_package_sack().get_array():
                    try:
                        group = pkg.get_group()
                    except Exception:
                        group = None
                    packages.append((pkg.get_name(), pkg.get_id(),
                                     pkg.get_version() or "",
                                     pkg.get_arch() or "",
                                     pkg.get_summary() or "",
                                     group,
                                     _pk_package_is_installed(pkg)))
            except Exception as e:
                # Don't cache a failed enumeration: a transient daemon
                # failure must not poison the list until a transaction.
                warn("PackageKit: failed to enumerate packages:", e)
                return []
            _enum_packages = packages
        return _enum_packages


def _refresh_installed_cache():
    global _installed_names, _cache_ready, _native_cache
    if _get_pk_client() is None:
        with _installed_lock:
            _installed_names = set()
        _cache_ready = True
        return

    installed = set()
    for name, _pkg_id, ver, arch, summary, _group, is_installed in _get_pk_packages():
        if not is_installed:
            continue
        installed.add(name)
        _native_cache.add(name, installed=True, version=ver, arch=arch, summary=summary)

    with _installed_lock:
        _installed_names = installed
    _cache_ready = True


def add_prefix(name):
    """Build the canonical native pkg_hash (pk:<name>).

    Why: "pk:" is distro-neutral (native packages come from
    PackageKit, not apt); legacy "apt:" is only read for compatibility.
    """
    return "%s%s" % (NATIVE_HASH_PREFIX, name)


def make_pkg_hash(native_pkg):
    """Build the canonical pk: hash for a native package object/name."""
    if isinstance(native_pkg, _PkgObj):
        return add_prefix(native_pkg.name)
    name = getattr(native_pkg, "name", None) or getattr(native_pkg, "shortname", None)
    if name:
        return add_prefix(name)
    raise TypeError("make_pkg_hash: unsupported type %s" % type(native_pkg))


def _locale_candidates():
    """Return locale variants to try, best first, ending with C."""
    candidates = []
    for name in GLib.get_language_names():
        if "." in name or name == "C":
            continue
        for variant in (name, name.replace("_", "-"),
                        name.replace("_", "-").lower(),
                        name.replace("-", "_")):
            if variant not in candidates:
                candidates.append(variant)
    candidates.append("C")
    return candidates


def _pick_localized(mapping):
    """Pick the best translation from an AppStream localized dict."""
    if not isinstance(mapping, dict):
        return str(mapping) if mapping else None
    for cand in _locale_candidates():
        if cand in mapping:
            return mapping[cand]
    for cand in _locale_candidates():
        primary = cand.replace("-", "_").split("_")[0]
        if primary in mapping:
            return mapping[primary]
    return mapping.get("C")


def _xml_text(node, xpath):
    """Return text of the first node matching xpath, or None."""
    if node is None:
        return None
    try:
        found = node.query_first(xpath)
        return found.get_text() if found is not None else None
    except Exception:
        return None


def _resolve_cached_icon(filename, height):
    """Find a cached AppStream icon file under known icon roots."""
    roots = ("/usr/share/swcatalog/icons", "/usr/share/appstream/icons",
             "/var/cache/appstream/icons",
             os.path.expanduser("~/.cache/appstream/icons"))
    patterns = []
    if height:
        patterns += [os.path.join(root, "*", "%dx%d" % (height, height), filename)
                     for root in roots]
    patterns += [os.path.join(root, "*", "*", filename) for root in roots]
    patterns += [os.path.join(root, "*", filename) for root in roots]
    for pattern in patterns:
        hits = sorted(glob.glob(pattern))
        if hits:
            return hits[0]
    return None


def _load_appstream_xml_catalogs(enrichment):
    """Fill enrichment from aggregated XML catalogs (e.g. Fedora swcatalog).

    Why: Fedora ships /usr/share/swcatalog/xml/*.xml.gz with <pkgname>
    per component and cached icons; generic AppStream data dirs use
    the same XML format. Missing/broken files are skipped.
    """
    if not HAVE_XMLB:
        return
    try:
        from .appstream_pool import locale_to_bcp47
    except Exception:
        return
    patterns = ("/usr/share/swcatalog/xml/*.xml.gz",
                "/usr/share/swcatalog/xml/*.xml",
                "/usr/share/appstream/data/**/*.xml.gz",
                "/usr/share/appstream/data/**/*.xml",
                "/var/lib/appstream/data/*.xml.gz",
                "/var/cache/appstream/**/*.xml.gz")
    files = []
    for pattern in patterns:
        files.extend(sorted(glob.glob(pattern, recursive=True)))
    for path in files:
        try:
            source = Xmlb.BuilderSource()
            source.load_file(Gio.File.new_for_path(path),
                             Xmlb.BuilderSourceFlags.NONE, None)
            builder = Xmlb.Builder()
            for cand in _locale_candidates():
                try:
                    builder.add_locale(locale_to_bcp47(cand))
                except Exception:
                    pass
            builder.import_source(source)
            silo = builder.compile(
                Xmlb.BuilderCompileFlags.SINGLE_LANG |
                Xmlb.BuilderCompileFlags.SINGLE_ROOT, None)
            for node in silo.query("components/component", 0):
                pkgname = (_xml_text(node, "pkgname")
                           or _xml_text(node, "bundle[@type='rpm']")
                           or _xml_text(node, "bundle[@type='deb']")
                           or _xml_text(node, "bundle"))
                if not pkgname or pkgname in enrichment:
                    continue
                entry = {}
                name = _xml_text(node, "name")
                if name:
                    entry["display_name"] = name
                summary = _xml_text(node, "summary")
                if summary:
                    entry["summary"] = summary
                try:
                    desc_node = node.query_first("description")
                    if desc_node is not None:
                        raw = desc_node.export(
                            Xmlb.NodeExportFlags.FORMAT_MULTILINE |
                            Xmlb.NodeExportFlags.FORMAT_INDENT |
                            Xmlb.NodeExportFlags.ONLY_CHILDREN)
                        entry["description"] = xml_markup_convert_to_text(raw)
                except Exception:
                    pass
                comp_id = _xml_text(node, "id")
                icons = {}
                try:
                    icon_nodes = node.query("icon", 0) or []
                except Exception:
                    icon_nodes = []
                for icon_node in icon_nodes:
                    kind = icon_node.get_attr("type")
                    text = icon_node.get_text()
                    if not text:
                        continue
                    if kind == "stock":
                        entry["icon_id"] = text
                    elif kind in ("cached", "local"):
                        height = icon_node.get_attr("height")
                        try:
                            height = int(height) if height else None
                        except ValueError:
                            height = None
                        resolved = _resolve_cached_icon(text, height)
                        if resolved:
                            icons[str(height or 128)] = resolved
                if comp_id and "icon_id" not in entry:
                    entry["icon_id"] = comp_id.removesuffix(".desktop")
                if icons:
                    entry["icons"] = icons
                try:
                    cats = [c.get_text() for c in node.query("categories/category", 0) or []]
                except Exception:
                    cats = []
                if cats:
                    entry["categories"] = cats
                try:
                    kws = [k.get_text() for k in node.query("keywords/keyword", 0) or []]
                except Exception:
                    kws = []
                if kws:
                    entry["keywords"] = ",".join(kws)
                homepage = _xml_text(node, "url[@type='homepage']")
                if homepage:
                    entry["homepage_url"] = homepage
                developer = (_xml_text(node, "developer/name")
                             or _xml_text(node, "developer_name")
                             or _xml_text(node, "project_group"))
                if developer:
                    entry["developer_name"] = developer
                if entry:
                    enrichment[pkgname] = entry
        except Exception as e:
            warn("AppStream: could not load catalog %s: %s" % (path, e))


def _load_appstream_dep11(enrichment):
    """Fill enrichment from DEP-11 YAML apt lists (Debian/Ubuntu/Mint).

    Why: Ubuntu-family distros publish AppStream metadata as DEP-11
    YAML in /var/lib/apt/lists/*_Components-*.yml.gz instead of an
    aggregated XML catalog. PyYAML is a hard dependency of the loader
    path only; without it this source is skipped silently.
    """
    try:
        import yaml
    except Exception:
        return
    files = sorted(glob.glob("/var/lib/apt/lists/*_Components-*.yml.gz")
                   + glob.glob("/var/lib/apt/lists/*_Components-*.yml"))
    for path in files:
        try:
            opener = gzip.open if path.endswith(".gz") else open
            with opener(path, "rt", encoding="utf-8", errors="ignore") as stream:
                for doc in yaml.safe_load_all(stream):
                    if not isinstance(doc, dict):
                        continue
                    pkgname = doc.get("Package")
                    if not pkgname or pkgname in enrichment:
                        continue
                    ctype = doc.get("Type")
                    if ctype and ctype not in ("desktop-application", "desktop"):
                        continue
                    entry = {}
                    name = _pick_localized(doc.get("Name"))
                    if name:
                        entry["display_name"] = name
                    summary = _pick_localized(doc.get("Summary"))
                    if summary:
                        entry["summary"] = summary
                    desc = _pick_localized(doc.get("Description"))
                    if desc:
                        entry["description"] = xml_markup_convert_to_text(desc)
                    comp_id = doc.get("ID")
                    if comp_id:
                        entry["icon_id"] = str(comp_id).removesuffix(".desktop")
                    icon_field = doc.get("Icon")
                    icons = {}
                    if isinstance(icon_field, dict):
                        if icon_field.get("stock"):
                            entry["icon_id"] = str(icon_field["stock"])
                        for cached in icon_field.get("cached") or []:
                            if isinstance(cached, dict) and cached.get("name"):
                                resolved = _resolve_cached_icon(cached["name"], cached.get("height"))
                                if resolved:
                                    icons[str(cached.get("height") or 128)] = resolved
                    elif isinstance(icon_field, str) and icon_field:
                        entry["icon_id"] = icon_field
                    if icons:
                        entry["icons"] = icons
                    cats = doc.get("Categories")
                    if isinstance(cats, list) and cats:
                        entry["categories"] = [str(c) for c in cats]
                    kws = _pick_localized(doc.get("Keywords"))
                    if isinstance(kws, list) and kws:
                        entry["keywords"] = ",".join(str(k) for k in kws)
                    urls = doc.get("Url")
                    if isinstance(urls, dict) and urls.get("homepage"):
                        entry["homepage_url"] = str(urls["homepage"])
                    dev = doc.get("Developer")
                    dev_name = None
                    if isinstance(dev, dict):
                        dev_name = _pick_localized(dev.get("name")) if isinstance(dev.get("name"), dict) else dev.get("name")
                    elif isinstance(dev, str):
                        dev_name = dev
                    if dev_name:
                        entry["developer_name"] = str(dev_name)
                    elif doc.get("DeveloperName"):
                        entry["developer_name"] = str(doc["DeveloperName"])
                    if entry:
                        enrichment[pkgname] = entry
        except Exception as e:
            warn("AppStream: could not load DEP-11 metadata %s: %s" % (path, e))


def _load_appstream_enrichment():
    """Load native-package AppStream metadata keyed by package name.

    Why: PackageKit only gives name/summary/version; AppStream adds
    proper display names, descriptions, icons, keywords and urls.
    Every source is optional: with no catalogs (or
    CINNAAPPS_NO_APPSTREAM=1) this returns {} and the catalog falls
    back to PackageKit fields unchanged.
    """
    if os.environ.get("CINNAAPPS_NO_APPSTREAM") or os.environ.get("MULTISHOP_NO_APPSTREAM"):
        return {}
    enrichment = {}
    try:
        _load_appstream_xml_catalogs(enrichment)
    except Exception as e:
        warn("AppStream: XML catalogs unavailable:", e)
    try:
        _load_appstream_dep11(enrichment)
    except Exception as e:
        warn("AppStream: DEP-11 metadata unavailable:", e)
    debug("AppStream: enriched %d native packages" % len(enrichment))
    return enrichment


# PackageKit group -> CinnaInstaller section names (Debian-style keys used
# by Application.sections). Several sections can share one category.
PK_GROUP_SECTIONS = {
    "ACCESSORIES": ("accessories", "utils"),
    "ADMIN_TOOLS": ("system", "admin"),
    "CODE": ("devel",),
    "PROGRAMMING": ("devel",),
    "EDUCATION": ("education",),
    "ELECTRONICS": ("electronics",),
    "FONTS": ("fonts",),
    "GAMES": ("games",),
    "GRAPHICS": ("graphics",),
    "INTERNET": ("net", "web"),
    "NETWORK": ("net",),
    "MULTIMEDIA": ("sound", "video"),
    "OFFICE": ("office", "editors"),
    "SCIENCE": ("science", "math"),
    "SYSTEM": ("system", "admin"),
}

# AppStream category (already loaded by the enrichment) -> sections.
APPSTREAM_SECTIONS = {
    "Office": ("office",),
    "TextEditor": ("editors",),
    "Network": ("net",),
    "WebBrowser": ("web",),
    "Email": ("mail",),
    "Audio": ("sound",),
    "Video": ("video",),
    "Player": ("video",),
    "Graphics": ("graphics",),
    "Game": ("games",),
    "Development": ("devel",),
    "Python": ("python",),
    "Java": ("java",),
    "PHP": ("php",),
    "Science": ("science",),
    "Math": ("math",),
    "Education": ("education",),
    "System": ("system",),
    "Settings": ("admin",),
    "Utility": ("accessories", "utils"),
    "Electronics": ("electronics",),
    "Fonts": ("fonts",),
}


def _is_font_package(name):
    """Return whether a package name looks like a font package.

    Why: many Fedora font packages have no AppStream data classifying
    them under Fonts, so section mapping alone misses them. What:
    checks the usual distro naming patterns. For what: the Fonts
    category is populated on every distro, not only from the legacy
    Debian package list.
    """
    if not name:
        return False
    name = name.lower()
    return (name.endswith(("-fonts", "-font"))
            or name.startswith(("fonts-", "font-", "ttf-", "otf-")))


def _sections_for_package(group, appstream_categories, package_name=None):
    """Return the CinnaInstaller section names that a package belongs to.

    Why: categories are driven by Debian-style section keys, but the
    native backend is PackageKit; map its group enum (and AppStream
    categories when available) onto those keys so category pages no
    longer depend on hardcoded package lists.
    """
    names = set()
    try:
        group_name = group.value_nick.upper().replace("-", "_") if hasattr(group, "value_nick") else str(group)
        names.update(PK_GROUP_SECTIONS.get(group_name, ()))
    except Exception:
        pass
    for category in appstream_categories or []:
        names.update(APPSTREAM_SECTIONS.get(str(category), ()))
    if _is_font_package(package_name):
        names.add("fonts")
    return names


def _apply_appstream_enrichment(pkginfo, enrichment):
    """Copy AppStream fields onto a native pkginfo, when available."""
    entry = enrichment.get(pkginfo.name) if pkginfo.name else None
    if not entry:
        return
    if entry.get("display_name"):
        pkginfo.display_name = entry["display_name"]
    if entry.get("summary"):
        pkginfo.summary = entry["summary"]
    if entry.get("description"):
        pkginfo.description = entry["description"]
    if entry.get("keywords"):
        pkginfo.keywords = entry["keywords"]
    if entry.get("categories"):
        pkginfo.appstream_categories = list(entry["categories"])
    if entry.get("homepage_url"):
        pkginfo.homepage_url = entry["homepage_url"]
    if entry.get("developer_name"):
        pkginfo.developer_name = entry["developer_name"]
    icons = {}
    if entry.get("icon_id"):
        icons["id"] = entry["icon_id"]
    icons.update(entry.get("icons") or {})
    if icons:
        pkginfo.icon = icons


def process_full_native_cache(cache):
    """
    Build the app catalog from PackageKit and mark installed state.
    Returns (cache, sections).
    """
    sections = {}
    enrichment = _load_appstream_enrichment()

    _refresh_installed_cache()
    with _installed_lock:
        installed = set(_installed_names)

    packages = _get_pk_packages()
    if not packages and installed:
        # Degraded fallback (as before): if enumeration failed but we
        # know what is installed, list at least those packages.
        packages = [(name, None, "", "", "", None, True)
                    for name in sorted(installed)]

    for name, _pkg_id, version, arch, summary, group, _is_installed in packages:
        if name.startswith("lib") and not name.startswith(("libreoffice", "librecad")):
            continue
        if name.endswith(("-devel", "-debugsource", "-debuginfo", "-doc", "-docs", "-common", "-data", "-libs")):
            continue
        pkginfo = NativePkgInfo(pkg_hash=add_prefix(name), name=name)
        pkginfo.display_name = capitalize(name)
        pkginfo.summary = summary
        pkginfo.version = version
        pkginfo.arch = arch
        pkginfo.installed = name in installed
        # Native packages come from signed distro repositories,
        # so they are trusted (the UI uses this to show reviews
        # instead of the 'unsafe' badge meant for Flatpaks).
        pkginfo.verified = True
        _apply_appstream_enrichment(pkginfo, enrichment)
        cache[pkginfo.pkg_hash] = pkginfo
        for section in _sections_for_package(group, pkginfo.appstream_categories, name):
            sections.setdefault(section, []).append(pkginfo.pkg_hash)

    return cache, sections


# Compatibility alias (historical name).
process_full_apt_cache = process_full_native_cache


def search_for_pkginfo_native_pkg(pkginfo):
    """Return a minimal native package object for a pkginfo."""
    return _PkgObj(pkginfo.name, installed=pkginfo_is_installed(pkginfo))


# Compatibility alias (historical name).
search_for_pkginfo_apt_pkg = search_for_pkginfo_native_pkg


def pkginfo_is_installed(pkginfo):
    name = pkginfo.name
    with _installed_lock:
        if _cache_ready:
            return name in _installed_names
    client = _get_pk_client()
    if client is None:
        return False
    try:
        res = client.resolve(packagekit.FilterEnum.INSTALLED, [name], None, lambda p, t, d: None, None)
        sack = res.get_package_sack()
        # resolve() may return available packages too; the info enum decides.
        return any(pkg.get_name() == name and _pk_package_is_installed(pkg)
                   for pkg in sack.get_array())
    except Exception:
        return False


def sync_cache_installed_states():
    """Re-read installed state after a transaction changed packages."""
    _invalidate_package_enumeration()
    _refresh_installed_cache()


def select_packages(task):
    task.transaction = MetaTransaction(task)
    debug("Installer: Calculating changes required for package: %s" % task.pkginfo.name)


class MetaTransaction:
    def __init__(self, task):
        self.task = task
        self.error = None
        self.error_message = None
        self.download_size = 0
        self.to_install = []
        self.to_remove = []
        self.to_update = []
        self.to_reinstall = []
        self.to_downgrade = []
        self.to_purge = []
        self.to_skip_upgrade = []
        self._package_id = None
        self._prepared = False
        self._last_progress = None
        self._resolve_error = None

        # wire task hooks expected by installer
        task.confirm = self._confirm
        task.cancel = self._cancel
        task.execute = self._execute

        thread = threading.Thread(target=self._prepare)
        thread.start()

    def _progress_cb(self, progress, progress_type, data=None):
        """Forward a PackageKit progress event to the UI callback.

        Why: PackageKit reports percentage = -1 while the percentage is
        unknown (most event types); forwarding that as 0% with
        estimating=False froze the bar at 0. Unknown percentage is now
        forwarded as estimating=True so the UI pulses instead, and
        consecutive duplicates are dropped to avoid flooding idle_add.
        """
        try:
            perc = progress.get_percentage()
        except Exception:
            perc = -1
        if perc is None:
            perc = -1
        estimating = perc < 0
        if perc > 100:
            perc = 100
        if not estimating:
            self.task.progress = perc
        state = (perc, estimating)
        if state == self._last_progress:
            return
        self._last_progress = state

        def emit():
            try:
                if self.task.client_progress_cb:
                    self.task.client_progress_cb(
                        self.task.pkginfo, 0 if estimating else perc, estimating)
            except Exception:
                pass
            return False

        try:
            GLib.idle_add(emit)
        except Exception:
            pass

    def _resolve_package_id(self, client, name, for_install=True):
        """Resolve *name* to a PackageKit package id via resolve().

        Why: only an exact name match is acceptable. Returning the first
        result on mismatch could install/remove an unrelated package
        (e.g. search results for "sl" start with unrelated packages).
        The task cancellable is passed through so cancelling the task
        also aborts an in-flight resolve.
        """
        filt = packagekit.FilterEnum.NONE
        if not for_install:
            filt = packagekit.FilterEnum.INSTALLED
        try:
            res = client.resolve(filt, [name], self.task.cancellable, self._progress_cb, None)
            sack = res.get_package_sack()
            arr = sack.get_array()
            if not for_install:
                # Removal must target an installed package; resolve() can
                # return available ones despite the INSTALLED filter.
                arr = [pkg for pkg in arr if _pk_package_is_installed(pkg)]
            for pkg in arr:
                if pkg.get_name() == name:
                    return pkg.get_id(), pkg
        except Exception as e:
            warn("PackageKit resolve failed for %s: %s" % (name, e))
            self._resolve_error = e
        return None, None

    def _prepare(self):
        """Resolve package and mark task as ready for execution."""
        client = _get_pk_client()
        if client is None:
            self.task.error_message = "PackageKit is not available on this system."
            self.task.info_ready_status = self.task.STATUS_BROKEN
            self.task.call_info_ready_callback()
            return

        if _transaction_in_progress():
            self._defer()
            return

        try:
            if self._resolve_task(client):
                self._prepared = True
                self.task.info_ready_status = self.task.STATUS_OK
            else:
                self.task.info_ready_status = self.task.STATUS_BROKEN
            self.task.call_info_ready_callback()
        except Exception as e:
            warn("PackageKit prepare error:", e)
            self.task.error_message = str(e)
            self.task.info_ready_status = self.task.STATUS_BROKEN
            self.task.call_info_ready_callback()

    def _defer(self):
        """Queue the task without touching PackageKit.

        Why: another native transaction owns the daemon, so resolving now
        would block until it ends. The package id and sizes are resolved
        in _run_transaction under the same lock, so the user can queue
        this app immediately instead of a stuck details page.
        """
        self.task.size_pending = True
        self.task.info_ready_status = self.task.STATUS_OK
        self.task.call_info_ready_callback()

    def _resolve_task(self, client):
        """Resolve the package id, change lists and sizes for this task.

        Why: shared by preparation (daemon free) and execution (when
        preparation deferred because another transaction was running).
        Returns True on success; on failure task.error_message explains
        why and the caller decides how to report it.
        """
        name = self.task.pkginfo.name
        for_install = self.task.type not in ("remove", "uninstall")

        pkg_id, _pkg = self._resolve_package_id(client, name, for_install=for_install)
        if not pkg_id and for_install:
            # Fallback search: exact name match only. search_names()
            # returns substring matches, so arr[0] is usually an
            # unrelated package and must never be used.
            try:
                res = client.search_names(packagekit.FilterEnum.NONE, [name], self.task.cancellable, self._progress_cb, None)
                for p in res.get_package_sack().get_array():
                    if p.get_name() == name:
                        pkg_id = p.get_id()
                        break
            except Exception as e:
                if self._resolve_error is None:
                    self._resolve_error = e
        if not pkg_id:
            self._set_resolve_error(for_install)
            return False

        self._package_id = pkg_id
        if for_install:
            # Include dependencies in the change list so the user gets
            # the same "extra packages" confirmation mintinstall shows.
            dependencies = self._collect_install_dependencies(client, pkg_id)
            self.to_install = [name] + dependencies
            self.task.to_install = list(self.to_install)
        else:
            self.to_remove = [name]
            self.task.to_remove = [name]

        # Sizes for the details page. PkDetails is backend-agnostic
        # (aptcc/dnf both implement it); the package size is only a
        # fallback because it can be 0 (seen on Fedora aptcc).
        download_size = 0
        installed_size = 0
        try:
            details_res = client.get_details([pkg_id], self.task.cancellable, self._progress_cb, None)
            details_arr = details_res.get_details_array()
            if details_arr:
                details = details_arr[0]
                download_size = details.get_download_size() or details.get_size() or 0
                installed_size = details.get_size() or 0
        except Exception as e:
            warn("PackageKit: could not get details for %s: %s" % (name, e))
        self.download_size = download_size
        if for_install:
            self.task.download_size = download_size
            self.task.install_size = installed_size
        else:
            self.task.freed_size = installed_size
        self.task.size_pending = False
        return True

    def _set_resolve_error(self, for_install):
        """Explain why no package was resolved (daemon error vs not found).

        Why: a daemon down/unreachable must not read as "not found", and
        removal failures should say whether the package is missing or
        simply could not be checked.
        """
        name = self.task.pkginfo.name
        if for_install:
            if self._resolve_error is not None:
                self.task.error_message = (
                    "Could not look up package '%s': %s"
                    % (name, self._friendly_error(self._resolve_error)))
            else:
                self.task.error_message = "Package '%s' not found" % name
        else:
            if self._resolve_error is not None:
                self.task.error_message = (
                    "Could not check whether '%s' is installed: %s"
                    % (name, self._friendly_error(self._resolve_error)))
            else:
                self.task.error_message = "Package '%s' is not installed" % name

    def _collect_install_dependencies(self, client, pkg_id):
        """Return the names of not-installed packages pulled in by *pkg_id*.

        Why: PackageKit resolves dependencies during the transaction, so
        without asking beforehand the user would download and install
        extra packages with no notice. What: walks the forward dependency
        graph one level at a time with depends_on() and keeps packages
        whose name is not already installed (the daemon's recursive mode
        returned unrelated reverse dependencies on Fedora). For what:
        the confirmation dialog can list exactly the additional packages
        before anything is downloaded.
        """
        with _installed_lock:
            installed = set(_installed_names)

        queue = [pkg_id]
        seen_ids = {pkg_id}
        names = []
        seen_names = set()
        iterations = 0
        # Bounded breadth-first walk: huge metapackages can pull hundreds
        # of dependencies and we only need the comparable list, not an
        # unbounded daemon query.
        while queue and iterations < 400 and len(names) < 200:
            iterations += 1
            current = queue.pop(0)
            try:
                res = client.depends_on(
                    packagekit.FilterEnum.NONE, [current], False,
                    self.task.cancellable, self._progress_cb, None)
                packages = res.get_package_sack().get_array()
            except Exception as e:
                warn("PackageKit: could not resolve dependencies for %s: %s" % (current, e))
                continue
            for pkg in packages:
                try:
                    dep_id = pkg.get_id()
                    dep_name = pkg.get_name()
                except Exception:
                    continue
                if not dep_id or dep_id in seen_ids:
                    continue
                seen_ids.add(dep_id)
                if not dep_name or dep_name in installed or _pk_package_is_installed(pkg):
                    continue
                if dep_name not in seen_names:
                    seen_names.add(dep_name)
                    names.append(dep_name)
                queue.append(dep_id)
        return names

    def _confirm(self):
        """Ask the user before an install that pulls extra packages.

        Why: native installs silently pulled dependencies, unlike the
        Flatpak flow and upstream mintinstall. What: shows the shared
        changes dialog when the change list has more than the selected
        package. For what: the user decides whether to download the
        additional packages before the transaction starts.
        """
        is_install = self.task.type not in ("remove", "uninstall")
        additional = is_install and len(self.task.to_install) > 1
        if not additional:
            return True

        dia = ChangesConfirmDialog(self.task,
                                   parent=getattr(self.task, "parent_window", None))
        try:
            res = dia.run()
        finally:
            dia.hide()
            dia.destroy()
        return res == Gtk.ResponseType.OK

    def _confirm_on_main_loop(self):
        """Run _confirm() on the UI thread from a worker thread.

        Why: deferred tasks resolve their dependencies in
        _run_transaction (a worker thread), but GTK dialogs must live on
        the main loop. What: schedules the dialog with GLib.idle_add and
        blocks the worker until it is answered. For what: queued installs
        still get the dependency confirmation without touching GTK from
        the wrong thread.
        """
        if threading.current_thread() is threading.main_thread():
            return self._confirm()

        try:
            if self.task.cancellable is not None and self.task.cancellable.is_cancelled():
                return False
        except Exception:
            pass

        result = {"confirmed": False}
        done = threading.Event()

        def show_dialog():
            try:
                result["confirmed"] = self._confirm()
            finally:
                done.set()
            return False

        GLib.idle_add(show_dialog)
        done.wait()
        return result["confirmed"]

    def _cancel(self):
        """Request cancellation of the in-flight PackageKit operation.

        Why: the task cancellable is now passed to every sync PackageKit
        call (resolve/search/install/remove), so cancelling it aborts
        the daemon transaction. Previously None was passed and cancel
        was a no-op.
        """
        try:
            self.task.cancellable.cancel()
        except Exception:
            pass
        return True

    def _execute(self):
        thread = threading.Thread(target=self._run_transaction)
        thread.start()

    def _fail(self, message):
        """Report a failed transaction: record message and run cleanup.

        Why: single exit path for errors so every failure (daemon error,
        exception, cancelled auth) ends the task exactly once and the
        UI can display task.error_message instead of hanging a spinner.
        """
        self.task.error_message = message
        warn("PackageKit transaction failed:", message)
        GLib.idle_add(self.task.error_cleanup_cb, self.task)

    def _friendly_error(self, exc):
        """Turn a transaction exception into a user-readable message.

        Used so a cancelled PolicyKit authentication or a cancelled
        transaction reads as such instead of a raw GDBus string.
        """
        try:
            if self.task.cancellable.is_cancelled():
                return "The operation was cancelled."
        except Exception:
            pass
        msg = getattr(exc, "message", None) or str(exc)
        msg = (msg or "").strip()
        return msg or "PackageKit transaction failed."

    def _run_transaction(self):
        """Run the install/remove transaction synchronously in a thread.

        Why: signatures must match PackageKitGlib exactly —
        install_packages(flags, ids, cancellable, progress_cb, user_data)
        and remove_packages(flags, ids, allow_deps, autoremove,
        cancellable, progress_cb, user_data). The previous argument
        order raised TypeError before any transaction started.
        allow_deps/autoremove are False so removal never cascades to
        dependents or orphaned packages implicitly.
        """
        client = _get_pk_client()
        if client is None:
            self._fail("PackageKit is not available on this system.")
            return

        try:
            # Queue behind any other native transaction (see
            # _transaction_lock); the UI already lists this task as
            # active while it waits.
            with _transaction_lock:
                if not self._package_id:
                    # Preparation deferred while another transaction was
                    # running: resolve now that the daemon is free.
                    if not self._resolve_task(client):
                        self._fail(self.task.error_message
                                   or "No package resolved for transaction.")
                        return
                    # The task was confirmed before its dependencies were
                    # known; ask now that the full change list exists.
                    if not self._confirm_on_main_loop():
                        self._fail("The operation was cancelled.")
                        return
                if self.task.type in ("remove", "uninstall"):
                    results = client.remove_packages(
                        packagekit.TransactionFlagEnum.NONE,
                        [self._package_id], False, False,
                        self.task.cancellable, self._progress_cb, None)
                else:
                    results = client.install_packages(
                        packagekit.TransactionFlagEnum.NONE,
                        [self._package_id],
                        self.task.cancellable, self._progress_cb, None)
            self._handle_results(results)
        except GLib.Error as e:
            self._fail(self._friendly_error(e))
        except Exception as e:
            self._fail(self._friendly_error(e))

    def _handle_results(self, results):
        """Classify transaction results as success or failure.

        Why: failures can arrive either as a PkError on the Results
        object or as a non-SUCCESS exit code (e.g. CANCELLED) with no
        error attached; both must end the task via the error path.
        """
        try:
            err = results.get_error_code()
        except Exception:
            err = None
        if err is not None:
            try:
                msg = err.get_details()
            except Exception:
                msg = None
            self._fail((msg or "").strip() or "PackageKit transaction failed.")
            return
        try:
            exit_code = results.get_exit_code()
        except Exception:
            exit_code = packagekit.ExitEnum.SUCCESS
        if exit_code != packagekit.ExitEnum.SUCCESS:
            try:
                if self.task.cancellable.is_cancelled():
                    self._fail("The operation was cancelled.")
                    return
            except Exception:
                pass
            self._fail("PackageKit transaction failed (exit code: %s)" % exit_code)
            return
        self.task.progress = 100
        def emit_done():
            try:
                if self.task.client_progress_cb:
                    self.task.client_progress_cb(self.task.pkginfo, 100, False)
            except Exception:
                pass
            return False
        GLib.idle_add(emit_done)
        _invalidate_package_enumeration()
        _refresh_installed_cache()
        GLib.idle_add(self.task.finished_cleanup_cb, self.task)
