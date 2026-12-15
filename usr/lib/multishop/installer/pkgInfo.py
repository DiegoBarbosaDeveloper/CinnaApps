import sys
if sys.version_info.major < 3:
    raise "python3 required"

import gi
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import GdkPixbuf

from .misc import capitalize, xml_markup_convert_to_text, warn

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
    )
    def __init__(self, pkg_hash=None):
        self.pkg_hash = pkg_hash
        self.name = None
        self.display_name = None
        self.summary = None
        self.icon = None
        self.screenshots = []
        self.url = None
        self.refid = ""

        self.categories = []


class AptPkgInfo(PkgInfo):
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
        "homepage_url",
        "help_url",
        "developer_name",
        "remote",
    )

    def __init__(self, pkg_hash=None, apt_pkg=None, name=None):
        super(AptPkgInfo, self).__init__(pkg_hash)

        self.remote = None
        self.arch = ""
        self.section = ""
        self.version = ""
        self.installed = False
        self.keywords = []
        self.description = ""
        self.homepage_url = ""
        self.help_url = ""
        self.developer_name = ""

        if name:
            self.name = name
        if apt_pkg is not None:
            try:
                self.name = apt_pkg.name
                self.version = getattr(apt_pkg.candidate, "version", "") or ""
                self.arch = apt_pkg.candidate.architecture() if callable(getattr(apt_pkg.candidate, "architecture", None)) else getattr(apt_pkg.candidate, "architecture", "")
                self.section = getattr(apt_pkg, "section", "") or ""
                self.summary = capitalize(getattr(apt_pkg.candidate, "summary", "") or "")
                self.display_name = capitalize(self.name)
                self.installed = apt_pkg.is_installed
            except Exception:
                if not self.name:
                    self.name = str(apt_pkg)
        if self.name and not self.display_name:
            self.display_name = capitalize(self.name)

    @classmethod
    def from_json(cls, json_data:dict):
        inst = cls(json_data.get("pkg_hash"))
        inst.name = json_data.get("name")
        inst.display_name = json_data.get("display_name") or (capitalize(inst.name) if inst.name else None)
        inst.summary = json_data.get("summary")
        inst.version = json_data.get("version") or ""
        inst.arch = json_data.get("arch") or ""
        inst.section = json_data.get("section") or ""
        inst.icon = json_data.get("icon")
        inst.installed = json_data.get("installed", False)
        inst.homepage_url = json_data.get("homepage_url") or ""
        return inst

    def to_json(self):
        trimmed_dict = dict()
        for k in ("pkg_hash", "name", "display_name", "summary", "version", "arch", "section", "icon", "homepage_url"):
            trimmed_dict[k] = getattr(self, k, None)
        return trimmed_dict

    @property
    def kind(self):
        return 0

    def get_display_name(self, apt_pkg=None):
        return self.display_name or capitalize(self.name or "")

    def get_summary(self, apt_pkg=None):
        return self.summary or ""

    def get_description(self, apt_pkg=None, for_search=False):
        return self.description or self.summary or ""

    def get_icon(self, apt_pkg=None, size=64):
        return self.icon

    def get_screenshots(self, apt_pkg=None):
        return self.screenshots or []

    def get_version(self, apt_pkg=None):
        return self.version or ""

    def get_installed_version(self, apt_pkg=None):
        return self.version or ""

    def get_repo(self):
        return ""

    def get_homepage_url(self, apt_pkg=None):
        return self.homepage_url or ""

    def get_help_url(self, apt_pkg=None):
        return self.help_url or ""

    def get_keywords(self, apt_pkg=None):
        return self.keywords or []

    def get_developer(self, apt_pkg=None):
        return self.developer_name or ""


# Alias for clarity in new code
NativePkgInfo = AptPkgInfo


class FlatpakPkgInfo(PkgInfo):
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
        "remote",
        "arch",
        "branch",
        "commit",
        "remote_url",
        "installed"
    )

    def __init__(self, pkg_hash=None, remote=None, ref=None, remote_url=None, installed=False):
        super(FlatpakPkgInfo, self).__init__(pkg_hash)

        self.remote = remote
        self.remote_url = remote_url
        self.installed = installed
        self.arch = ""
        self.branch = ""
        self.commit = ""

        if ref:
            self.name = ref.get_name()
            self.arch = ref.get_arch()
            self.branch = ref.get_branch()
            try:
                self.remote = ref.get_origin()
            except Exception:
                pass

        if not self.name and pkg_hash and ":" in pkg_hash:
            # try parse fp:remote:name:arch:branch
            parts = pkg_hash.split(":")
            if len(parts) >= 5:
                self.remote = parts[1]
                self.name = parts[2]
                self.arch = parts[3]
                self.branch = parts[4]
            elif len(parts) >= 3:
                self.name = parts[2]

    @classmethod
    def from_json(cls, json_data:dict):
        inst = cls(json_data.get("pkg_hash"))
        for k in ("name","display_name","summary","icon","url","refid","remote","arch","branch","commit","remote_url","installed"):
            if k in json_data:
                setattr(inst, k, json_data.get(k))
        inst.categories = json_data.get("categories", []) or []
        inst.screenshots = json_data.get("screenshots", []) or []
        return inst

    def to_json(self):
        d = {}
        for k in ("pkg_hash","name","display_name","summary","icon","screenshots","url","refid","categories","remote","arch","branch","commit","remote_url"):
            d[k] = getattr(self, k, None)
        return d

    @property
    def kind(self):
        return 1

    def get_display_name(self, as_pkg=None):
        return self.display_name or capitalize(self.name or "")

    def get_summary(self, as_pkg=None):
        return self.summary or ""

    def get_description(self, as_pkg=None, for_search=False):
        if as_pkg:
            try:
                desc = as_pkg.get_description()
                if desc:
                    return xml_markup_convert_to_text(desc)
            except Exception:
                pass
        return ""

    def get_icon(self, as_pkg=None, size=64):
        return self.icon

    def get_screenshots(self, as_pkg=None):
        if as_pkg:
            try:
                return as_pkg.get_screenshots() or []
            except Exception:
                pass
        return self.screenshots or []

    def get_version(self, as_pkg=None):
        if as_pkg:
            try:
                v = as_pkg.get_version()
                if v:
                    return v
            except Exception:
                pass
        return self.branch or ""

    def get_installed_version(self, as_pkg=None):
        return self.get_version(as_pkg)

    def get_developer(self, as_pkg=None):
        return ""

    def get_homepage_url(self, as_pkg=None):
        return self.url or ""

    def get_help_url(self, as_pkg=None):
        return ""

    def get_keywords(self, as_pkg=None):
        return []
