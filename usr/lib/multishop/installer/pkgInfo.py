import sys
if sys.version_info.major < 3:
    raise "python3 required"

import gi
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('Gtk', '3.0')
from gi.repository import GdkPixbuf, Gtk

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
        self.icon = {}
        self.screenshots = []
        self.url = None
        self.refid = ""
        self.categories = []
        self.description = ""
        self.raw_description = ""
        self.keywords = "" 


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
        "raw_description",
        "homepage_url",
        "help_url",
        "developer_name",
        "remote",
        "verified",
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
    def __init__(self, pkg_hash=None, remote=None, ref=None, remote_url=None, installed=False):
        super(FlatpakPkgInfo, self).__init__(pkg_hash)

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
        inst = cls()
        inst.pkg_hash = json_data["pkg_hash"]
        inst.name = json_data["name"]
        inst.refid = json_data["refid"]
        inst.remote = json_data["remote"]
        inst.kind = json_data["kind"]
        inst.arch = json_data["arch"]
        inst.branch = json_data["branch"]
        inst.commit = json_data["commit"]
        inst.remote_url = json_data["remote_url"]
        inst.verified = json_data["verified"]
        inst.display_name = json_data["display_name"]
        inst.summary = json_data["summary"]
        inst.icon = json_data["icon"]
        inst.keywords = json_data["keywords"]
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
                    "keywords"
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
        return self.display_name

    def get_summary(self):
        return self.summary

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
        return self.keywords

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

