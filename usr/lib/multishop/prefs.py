#!/usr/bin/python3

import gettext
from gi.repository import Gtk

# GSettings schema used by the XApp widgets below. Prefer MultiShop's
# own schema when it is the active backend; fall back to Mint's legacy
# schema (the widgets only exist where XApp is present, i.e. Mint,
# where the legacy schema is installed).
try:
    from installer.settings import active_schema_id
    SCHEMA_ID = active_schema_id() or "com.linuxmint.install"
except Exception:
    SCHEMA_ID = "com.linuxmint.install"

SEARCH_IN_SUMMARY = "search-in-summary"
SEARCH_IN_DESCRIPTION = "search-in-description"
INSTALLED_APPS = "installed-apps"
SEARCH_IN_CATEGORY = "search-in-category"
PACKAGE_TYPE_PREFERENCE = "search-package-type-preference"
ALLOW_UNVERIFIED_FLATPAKS = "allow-unverified-flatpaks"

# Flatpak search option items
PACKAGE_TYPE_PREFERENCE_ALL = "all"
# Value stays "apt" for compatibility with preferences saved by
# older versions; only the constant name is distro-neutral now.
PACKAGE_TYPE_PREFERENCE_NATIVE = "apt"
PACKAGE_TYPE_PREFERENCE_APT = PACKAGE_TYPE_PREFERENCE_NATIVE
PACKAGE_TYPE_PREFERENCE_FLATPAK = "flatpak"

_ = gettext.gettext

try:
    from xapp.SettingsWidgets import SettingsPage
    from xapp.GSettingsWidgets import GSettingsSwitch, GSettingsComboBox
    HAVE_XAPP_SETTINGS = True
except Exception:
    HAVE_XAPP_SETTINGS = False


class PrefsWidget(Gtk.Box):
    def __init__(self, warning_box=None):
        Gtk.Box.__init__(self, orientation=Gtk.Orientation.VERTICAL)

        if not HAVE_XAPP_SETTINGS:
            label = Gtk.Label(label=_("Preferences are not available on this system (missing xapp widgets)."))
            label.set_margin_top(20)
            label.set_margin_bottom(20)
            self.add(label)
            self.show_all()
            return

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(box)

        page = SettingsPage()
        box.pack_start(page, True, True, 0)

        section = page.add_section(_("General search options"))
        widget = GSettingsSwitch(_("Search in packages summary (slower search)"), SCHEMA_ID, SEARCH_IN_SUMMARY)
        section.add_row(widget)
        widget = GSettingsSwitch(_("Search in packages description (even slower search)"), SCHEMA_ID, SEARCH_IN_DESCRIPTION)
        section.add_row(widget)

        if warning_box is not None:
            box.pack_start(warning_box, False, False, 0)
