import sys
if sys.version_info.major < 3:
    raise "python3 required"

import gi
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('Gtk', '3.0')
from gi.repository import GdkPixbuf, Gtk

from .misc import capitalize, xml_markup_convert_to_text, warn

# Internal pkg_hash prefixes. Native packages are generated with the
# canonical "pk:" prefix; "apt:" is the legacy Mint-era prefix and is
# only accepted when reading old caches/settings. Flatpak: "fp:".
NATIVE_HASH_PREFIX = "pk:"
LEGACY_NATIVE_HASH_PREFIX = "apt:"
FLATPAK_HASH_PREFIX = "fp:"


def is_native_pkg_hash(pkg_hash):
    """Return True for native pkg_hashes (canonical pk: or legacy apt:).

    Why: checks scattered as startswith("a")/startswith("apt") missed
    pk: hashes and vice versa; centralizing keeps callers consistent.
    """
    return bool(pkg_hash) and pkg_hash.startswith(
        (NATIVE_HASH_PREFIX, LEGACY_NATIVE_HASH_PREFIX))


def is_flatpak_pkg_hash(pkg_hash):
    """Return True for Flatpak pkg_hashes (fp:...)."""
    return bool(pkg_hash) and pkg_hash.startswith(FLATPAK_HASH_PREFIX)


def normalize_native_pkg_hash(pkg_hash):
    """Convert a legacy apt: native hash to canonical pk: form."""
    if pkg_hash and pkg_hash.startswith(LEGACY_NATIVE_HASH_PREFIX):
        return NATIVE_HASH_PREFIX + pkg_hash[len(LEGACY_NATIVE_HASH_PREFIX):]
    return pkg_hash

class PkgInfo:
    __slots__ = (
        "pkg_hash",
        "name",
        "display_name",
        "summary",
        "icon",
        "screenshots",
        "url",
        "refid",
        "categories",
        "installer",
        "verified",
        "description",
        "raw_description",
        "keywords",
        "search_tier",
        "appstream_categories",
    )
    def __init__(self, pkg_hash=None):
        """Initialize common package metadata with safe defaults.

        Why: UI code (e.g. ``load_top_rated``) reads ``verified`` and
        similar attributes unconditionally; unset ``__slots__`` raise
        ``AttributeError`` and abort GUI loading.
        """
        self.pkg_hash = pkg_hash
        self.name = None
        self.display_name = None
        self.summary = None
        self.icon = {}
        self.screenshots = []
        self.url = None
        self.refid = ""
        self.categories = []
        self.verified = False
        self.description = ""
        self.raw_description = ""
        self.keywords = ""
        self.search_tier = 0
        self.appstream_categories = []


class NativePkgInfo(PkgInfo):
    __slots__ = (
        "pkg_hash",
        "name",
        "display_name",
        "summary",
        "icon",
        "screenshots",
        "url",
        "refid",
        "categories",
        "installer",
        "arch",
        "section",
        "version",
        "installed",
        "keywords",
        "description",
        "raw_description",
        "homepage_url",
        "help_url",
        "developer_name",
        "remote",
        "verified",
        "search_tier",
        "appstream_categories",
    )

    def __init__(self, pkg_hash=None, native_pkg=None, name=None):
        super(NativePkgInfo, self).__init__(pkg_hash)

        self.remote = None
        self.arch = ""
        self.section = ""
        self.version = ""
        self.installed = False
        self.keywords = ""
        self.description = ""
        self.homepage_url = ""
        self.help_url = ""
        self.developer_name = ""

        if name:
            self.name = name
        if native_pkg is not None:
            try:
                self.name = native_pkg.name
                self.version = getattr(native_pkg.candidate, "version", "") or ""
                self.arch = native_pkg.candidate.architecture() if callable(getattr(native_pkg.candidate, "architecture", None)) else getattr(native_pkg.candidate, "architecture", "")
                self.section = getattr(native_pkg, "section", "") or ""
                self.summary = capitalize(getattr(native_pkg.candidate, "summary", "") or "")
                self.display_name = capitalize(self.name)
                self.installed = native_pkg.is_installed
            except Exception:
                if not self.name:
                    self.name = str(native_pkg)
        if self.name and not self.display_name:
            self.display_name = capitalize(self.name)

    @classmethod
    def from_json(cls, json_data:dict):
        """Rebuild a native package from cached JSON, defaulting missing fields.

        Why: caches written before ``verified`` was serialized must still
        load; missing keys fall back to safe defaults instead of raising.
        """
        inst = cls(json_data.get("pkg_hash"))
        inst.name = json_data.get("name")
        inst.display_name = json_data.get("display_name") or (capitalize(inst.name) if inst.name else None)
        inst.summary = json_data.get("summary")
        inst.version = json_data.get("version") or ""
        inst.arch = json_data.get("arch") or ""
        inst.section = json_data.get("section") or ""
        inst.icon = json_data.get("icon") or {}
        inst.installed = json_data.get("installed", False)
        inst.homepage_url = json_data.get("homepage_url") or ""
        inst.verified = bool(json_data.get("verified", False))
        inst.refid = json_data.get("refid") or ""
        inst.description = json_data.get("description") or ""
        inst.keywords = json_data.get("keywords") or ""
        inst.help_url = json_data.get("help_url") or ""
        inst.developer_name = json_data.get("developer_name") or ""
        inst.appstream_categories = json_data.get("appstream_categories") or []
        return inst

    def to_json(self):
        """Serialize native package fields needed to rebuild the cache.

        Why: ``installed`` must round-trip too; it was read by
        ``from_json`` but never written, so every cached native package
        reloaded as not installed.
        """
        trimmed_dict = dict()
        for k in ("pkg_hash", "name", "display_name", "summary", "version", "arch", "section", "icon", "homepage_url", "verified", "installed", "description", "keywords", "appstream_categories", "help_url", "developer_name"):
            trimmed_dict[k] = getattr(self, k, None)
        return trimmed_dict

    @property
    def kind(self):
        return 0

    def get_display_name(self, native_pkg=None):
        return self.display_name or capitalize(self.name or "")

    def get_summary(self, native_pkg=None):
        return self.summary or ""

    def get_description(self, native_pkg=None, for_search=False):
        return self.description or self.summary or ""

    def get_icon(self, size=64, native_pkg=None):
        """Return an icon string for this package, or None.

        Why: signature now matches FlatpakPkgInfo (size first) because
        callers pass size positionally; the old (apt_pkg, size) order
        silently swallowed it. Resolution mirrors Flatpak: live icon
        theme lookup by AppStream id / package name first (native apps
        ship themed icons), then cached AppStream icon, else None so
        callers fall back to the generic package icon.
        """
        theme = Gtk.IconTheme.get_default()
        candidates = []
        if isinstance(self.icon, dict):
            if self.icon.get("id"):
                candidates.append(self.icon["id"])
        candidates.append(self.name)
        for candidate in candidates:
            if candidate and theme.has_icon(candidate):
                return candidate
        if isinstance(self.icon, dict):
            for key in (str(size), "128", "48"):
                if self.icon.get(key):
                    return self.icon[key]
            return None
        return self.icon or None

    def get_screenshots(self, native_pkg=None):
        return self.screenshots or []

    def get_version(self, native_pkg=None):
        return self.version or ""

    def get_installed_version(self, native_pkg=None):
        return self.version or ""

    def get_repo(self):
        return ""

    def get_homepage_url(self, native_pkg=None):
        return self.homepage_url or ""

    def get_help_url(self, native_pkg=None):
        return self.help_url or ""

    def get_keywords(self, native_pkg=None):
        """Return keywords as a string, matching FlatpakPkgInfo/search callers.

        Why: search does ``terms in pkginfo.get_keywords().upper()`` for
        every package type; a list here raised ``AttributeError`` and
        aborted the search.
        """
        if isinstance(self.keywords, (list, tuple)):
            return ",".join(self.keywords)
        return self.keywords or ""

    def get_developer(self, native_pkg=None):
        return self.developer_name or ""


# Compatibility alias for the historical name.
AptPkgInfo = NativePkgInfo


class FlatpakPkgInfo(PkgInfo):
    def __init__(self, pkg_hash=None, remote=None, ref=None, remote_url=None, installed=False):
        """Initialize Flatpak metadata, with safe defaults for empty instances.

        Why: ``from_json`` builds instances without a ref, and callers may
        read ``remote``/``verified``/``version`` etc. before any ref data
        is attached; unset attributes would raise ``AttributeError``.
        """
        super(FlatpakPkgInfo, self).__init__(pkg_hash)

        self.remote = remote
        self.remote_url = remote_url
        self.verified = False
        self.kind = None
        self.arch = ""
        self.branch = ""
        self.commit = ""
        self.version = ""
        self.developer = ""
        self.homepage_url = ""
        self.help_url = ""
        self.installed = installed

        if not pkg_hash:
            return

        self.name = ref.get_name() # org.foo.Bar
        self.remote = remote # "flathub"
        self.remote_url = remote_url

        self.installed = installed

        self.refid = ref.format_ref() # app/org.foo.Bar/x86_64/stable
        self.kind = ref.get_kind() # Will be app for now
        self.arch = ref.get_arch()
        self.branch = ref.get_branch()
        self.commit = ref.get_commit()
        self.verified = False

    @classmethod
    def from_json(cls, json_data:dict):
        """Rebuild a Flatpak package from cached JSON, defaulting missing fields.

        Why: older caches may lack newer keys; ``.get`` defaults keep
        loading working instead of failing the whole cache load.
        """
        inst = cls()
        inst.pkg_hash = json_data.get("pkg_hash")
        inst.name = json_data.get("name")
        inst.refid = json_data.get("refid") or ""
        inst.remote = json_data.get("remote")
        inst.kind = json_data.get("kind")
        inst.arch = json_data.get("arch") or ""
        inst.branch = json_data.get("branch") or ""
        inst.commit = json_data.get("commit") or ""
        inst.remote_url = json_data.get("remote_url")
        inst.verified = bool(json_data.get("verified", False))
        inst.display_name = json_data.get("display_name")
        inst.summary = json_data.get("summary")
        inst.icon = json_data.get("icon") or {}
        inst.keywords = json_data.get("keywords") or ""
        inst.installed = bool(json_data.get("installed", False))
        return inst

    def to_json(self):
        trimmed_dict = {
            key: getattr(self, key, None)
                for key in (
                    "pkg_hash",
                    "name",
                    "refid",
                    "remote",
                    "kind",
                    "arch",
                    "branch",
                    "commit",
                    "remote_url",
                    "verified",
                    "display_name",
                    "summary",
                    "icon",
                    "keywords",
                    "installed"
                )
            }

        return trimmed_dict

    def add_cached_appstream_data(self, as_pkg):
        if as_pkg:
            self.display_name = as_pkg.get_display_name()

            summary = as_pkg.get_summary()
            if summary is None:
                summary = ""

            self.summary = summary
            self.icon["48"] = as_pkg.get_icon(48)
            self.verified = as_pkg.get_verified()

            try:
                self.keywords = ",".join(as_pkg.get_keywords())
            except TypeError:
                self.keywords = ""
        else:
            self.display_name = self.name
            self.summary = ""
            self.icon = {}
            self.verified = False
            self.keywords = ""

    def get_display_name(self):
        """Return a display name string (never None), for search/UI callers."""
        return self.display_name or self.name or ""

    def get_summary(self):
        """Return a summary string (never None), for search/UI callers."""
        return self.summary or ""

    def get_description(self, as_pkg=None, for_search=False):
        if for_search and self.raw_description:
            return self.raw_description
        elif not for_search:
            if self.description:
                return self.description
            elif self.raw_description:
                self.description = xml_markup_convert_to_text(self.raw_description)
                return self.description

        if as_pkg and ((description := as_pkg.get_description()) is not None):
            self.raw_description = description
            if not for_search:
                self.description = xml_markup_convert_to_text(self.raw_description)
        else:
            self.description = ""
            self.raw_description = ""

        return self.raw_description if for_search else self.description

    def get_keywords(self):
        """Return keywords as a string (never None), for search callers."""
        if isinstance(self.keywords, (list, tuple)):
            return ",".join(self.keywords)
        return self.keywords or ""

    def get_icon(self, size=64, as_pkg=None):
        # Checked live rather than cached, as self.icon is persisted and the theme can change.
        if Gtk.IconTheme.get_default().has_icon(self.name):
            return self.name

        try:
            return self.icon[str(size)]
        except KeyError:
            pass

        if as_pkg:
            icon = as_pkg.get_icon(size)
            if icon:
                self.icon[str(size)] = icon
                return icon

        return None

    def get_screenshots(self, as_pkg=None):
        if len(self.screenshots) > 0:
            return self.screenshots

        if as_pkg:
            self.screenshots = as_pkg.get_screenshots()

        return self.screenshots

    def get_version(self, as_pkg=None):
        if self.version:
            return self.version

        if as_pkg:
            version = as_pkg.get_version()
            if version:
                self.version = version

        if self.version is None:
            return ""

        return self.version

    def get_developer(self, as_pkg=None):
        if self.developer:
            return self.developer

        if as_pkg:
            self.developer = as_pkg.get_developer()

        if self.developer is None:
            return ""

        return self.developer

    def get_homepage_url(self, as_pkg=None):
        if self.homepage_url:
            return self.homepage_url

        if as_pkg:
            url = as_pkg.get_homepage_url()

            if url is not None:
                self.homepage_url = url

        if self.homepage_url is None:
            return ""

        return self.homepage_url

    def get_help_url(self, as_pkg=None):
        if self.help_url:
            return self.help_url

        if as_pkg:
            url = as_pkg.get_help_url()

            if url is not None:
                self.help_url = url

        if self.help_url is None:
            return ""

        return self.help_url

