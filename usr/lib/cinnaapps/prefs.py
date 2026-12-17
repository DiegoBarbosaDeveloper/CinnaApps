#!/usr/bin/python3

import gettext
from gi.repository import Gtk

from installer.settings import active_schema_id, get_settings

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
    """Preferences page.

    Uses XApp's GSettings widgets only when a GSettings schema is the
    active backend; otherwise (JSON fallback, e.g. Fedora Cinnamon where
    XApp exists but no schema is installed) it builds plain GTK rows
    bound to the same settings object. Constructing GSettingsWidgets
    without the schema aborts the process with GLib-GIO-ERROR, which
    cannot be caught.
    """

    def __init__(self, warning_box=None):
        Gtk.Box.__init__(self, orientation=Gtk.Orientation.VERTICAL)
        self.settings = get_settings()

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(box)

        schema_id = active_schema_id()
        if HAVE_XAPP_SETTINGS and schema_id is not None:
            self._build_xapp_page(box, schema_id)
        else:
            self._build_plain_page(box)

        if warning_box is not None:
            box.pack_start(warning_box, False, False, 0)

    def _build_xapp_page(self, box, schema_id):
        """Add the XApp settings page bound to *schema_id*."""
        page = SettingsPage()
        box.pack_start(page, True, True, 0)

        section = page.add_section(_("General search options"))
        widget = GSettingsSwitch(_("Search in packages summary (slower search)"), schema_id, SEARCH_IN_SUMMARY)
        section.add_row(widget)
        widget = GSettingsSwitch(_("Search in packages description (even slower search)"), schema_id, SEARCH_IN_DESCRIPTION)
        section.add_row(widget)

    def _build_plain_page(self, box):
        """Add plain GTK switch rows bound to the active settings object."""
        title = Gtk.Label(xalign=0.0)
        title.set_markup("<b>%s</b>" % _("General search options"))
        title.set_margin_top(12)
        title.set_margin_start(12)
        box.pack_start(title, False, False, 0)

        box.pack_start(self._make_switch_row(
            _("Search in packages summary (slower search)"), SEARCH_IN_SUMMARY), False, False, 0)
        box.pack_start(self._make_switch_row(
            _("Search in packages description (even slower search)"), SEARCH_IN_DESCRIPTION), False, False, 0)

        box.show_all()

    def _make_switch_row(self, label_text, key):
        """Return a row with a label and a Gtk.Switch for *key*.

        The switch reflects the stored value (or schema default) and
        writes changes back through the settings object.
        """
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.set_margin_start(12)
        row.set_margin_end(12)
        row.set_margin_top(6)
        row.set_margin_bottom(6)

        label = Gtk.Label(label=label_text, xalign=0.0)
        switch = Gtk.Switch(active=self.settings.get_boolean(key), valign=Gtk.Align.CENTER)

        def on_state_set(widget, state, _key=key):
            self.settings.set_boolean(_key, state)
            return False  # let the switch update itself

        switch.connect("state-set", on_state_set)

        row.pack_start(label, True, True, 0)
        row.pack_end(switch, False, False, 0)
        return row
