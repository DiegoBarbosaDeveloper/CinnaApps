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

from gi.repository import GLib, Gtk

from .pkgInfo import AptPkgInfo, NATIVE_HASH_PREFIX
from .dialogs import ChangesConfirmDialog
from .misc import warn, debug

CRITICAL_PACKAGES = ["mint-common", "mint-translations", "mint-meta-core", "mintdesktop", "python3", "perl"]

_pk_client = None
_installed_names = set()
_installed_lock = threading.Lock()
_cache_ready = False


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


_apt_cache = _AptCacheCompat()
_apt_cache_lock = threading.Lock()


def get_apt_cache(full=False):
    global _cache_ready
    if full or not _cache_ready:
        _refresh_installed_cache()
    return _apt_cache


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


def _refresh_installed_cache():
    global _installed_names, _cache_ready, _apt_cache
    client = _get_pk_client()
    if client is None:
        with _installed_lock:
            _installed_names = set()
        _cache_ready = True
        return

    installed = set()
    try:
        result = client.get_packages(packagekit.FilterEnum.INSTALLED, None, lambda p, t, d: None, None)
        sack = result.get_package_sack()
        for pkg in sack.get_array():
            if not _pk_package_is_installed(pkg):
                continue
            name = pkg.get_name()
            installed.add(name)
            arch = pkg.get_arch() or ""
            ver = pkg.get_version() or ""
            summary = pkg.get_summary() or ""
            _apt_cache.add(name, installed=True, version=ver, arch=arch, summary=summary)
    except Exception as e:
        warn("PackageKit: failed to list installed packages:", e)

    with _installed_lock:
        _installed_names = installed
    _cache_ready = True


def add_prefix(name):
    """Build the canonical native pkg_hash (pk:<name>).

    Why: "pk:" is distro-neutral (native packages come from
    PackageKit, not apt); legacy "apt:" is only read for compatibility.
    """
    return "%s%s" % (NATIVE_HASH_PREFIX, name)


def make_pkg_hash(apt_pkg):
    if isinstance(apt_pkg, _PkgObj):
        return add_prefix(apt_pkg.name)
    name = getattr(apt_pkg, "name", None) or getattr(apt_pkg, "shortname", None)
    if name:
        return add_prefix(name)
    raise TypeError("make_pkg_hash: unsupported type %s" % type(apt_pkg))


def process_full_apt_cache(cache):
    """
    Build the app catalog from PackageKit and mark installed state.
    Returns (cache, sections).
    """
    sections = {}
    client = _get_pk_client()

    _refresh_installed_cache()
    with _installed_lock:
        installed = set(_installed_names)

    try:
        if client is not None:
            result = client.get_packages(packagekit.FilterEnum.NONE, None, lambda p, t, d: None, None)
            sack = result.get_package_sack()
            for pkg in sack.get_array():
                name = pkg.get_name()
                if name.startswith("lib") and not name.startswith(("libreoffice", "librecad")):
                    continue
                if name.endswith(("-devel", "-debugsource", "-debuginfo", "-doc", "-docs", "-common", "-data", "-libs")):
                    continue
                pkginfo = AptPkgInfo(pkg_hash=add_prefix(name), name=name)
                pkginfo.display_name = capitalize(name)
                pkginfo.summary = pkg.get_summary() or ""
                pkginfo.version = pkg.get_version() or ""
                pkginfo.arch = pkg.get_arch() or ""
                pkginfo.installed = name in installed
                cache[pkginfo.pkg_hash] = pkginfo
                sections[pkginfo.pkg_hash] = {"packages": 1.0}
    except Exception as e:
        warn("PackageKit: failed to enumerate packages:", e)
        for name in installed:
            pkginfo = AptPkgInfo(pkg_hash=add_prefix(name), name=name)
            pkginfo.display_name = capitalize(name)
            pkginfo.installed = True
            cache[pkginfo.pkg_hash] = pkginfo
            sections[pkginfo.pkg_hash] = {"packages": 1.0}

    return cache, sections


def search_for_pkginfo_apt_pkg(pkginfo):
    return _PkgObj(pkginfo.name, installed=pkginfo_is_installed(pkginfo))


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
        name = self.task.pkginfo.name
        if client is None:
            self.task.error_message = "PackageKit is not available on this system."
            self.task.info_ready_status = self.task.STATUS_BROKEN
            self.task.call_info_ready_callback()
            return

        try:
            if self.task.type in ("remove", "uninstall"):
                pkg_id, pkg = self._resolve_package_id(client, name, for_install=False)
                if not pkg_id:
                    if self._resolve_error is not None:
                        self.task.error_message = (
                            "Could not check whether '%s' is installed: %s"
                            % (name, self._friendly_error(self._resolve_error)))
                    else:
                        self.task.error_message = "Package '%s' is not installed" % name
                    self.task.info_ready_status = self.task.STATUS_BROKEN
                    self.task.call_info_ready_callback()
                    return
                self._package_id = pkg_id
                self.to_remove = [name]
                self.task.to_remove = [name]
            else:
                pkg_id, pkg = self._resolve_package_id(client, name, for_install=True)
                if not pkg_id:
                    # Fallback search: exact name match only. search_names()
                    # returns substring matches, so arr[0] is usually an
                    # unrelated package and must never be used.
                    try:
                        res = client.search_names(packagekit.FilterEnum.NONE, [name], self.task.cancellable, self._progress_cb, None)
                        arr = res.get_package_sack().get_array()
                        for p in arr:
                            if p.get_name() == name:
                                pkg_id, pkg = p.get_id(), p
                                break
                    except Exception as e:
                        if self._resolve_error is None:
                            self._resolve_error = e
                if not pkg_id:
                    if self._resolve_error is not None:
                        # Daemon down/unreachable must not read as "not found".
                        self.task.error_message = (
                            "Could not look up package '%s': %s"
                            % (name, self._friendly_error(self._resolve_error)))
                    else:
                        self.task.error_message = "Package '%s' not found" % name
                    self.task.info_ready_status = self.task.STATUS_BROKEN
                    self.task.call_info_ready_callback()
                    return
                self._package_id = pkg_id
                self.to_install = [name]
                self.task.to_install = [name]

            # rough download size
            if pkg is not None:
                try:
                    self.download_size = pkg.get_size() or 0
                    self.task.download_size = self.download_size
                except Exception:
                    pass

            self._prepared = True
            self.task.info_ready_status = self.task.STATUS_OK
            self.task.call_info_ready_callback()
        except Exception as e:
            warn("PackageKit prepare error:", e)
            self.task.error_message = str(e)
            self.task.info_ready_status = self.task.STATUS_BROKEN
            self.task.call_info_ready_callback()

    def _confirm(self):
        # no extra confirm step; execute() will run. Return True to proceed.
        return True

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
        if not self._package_id:
            self._fail("No package resolved for transaction.")
            return

        try:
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
        _refresh_installed_cache()
        GLib.idle_add(self.task.finished_cleanup_cb, self.task)
