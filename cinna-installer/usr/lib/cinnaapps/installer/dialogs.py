import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk

import gettext
import locale

from . import branding

APP = branding.GETTEXT_DOMAIN
LOCALE_DIR = "/usr/share/locale"
try:
    t = gettext.translation(APP, LOCALE_DIR, fallback=True)
    _ = t.gettext
except Exception:
    _ = lambda s: s


def show_error(message, parent=None):
    dialog = Gtk.MessageDialog(
        transient_for=parent,
        flags=0,
        message_type=Gtk.MessageType.ERROR,
        buttons=Gtk.ButtonsType.OK,
        text=_("Error")
    )
    dialog.format_secondary_text(str(message))
    try:
        dialog.run()
    finally:
        dialog.destroy()


def show_flatpak_error(message, parent=None):
    show_error(message, parent)


class ChangesConfirmDialog(Gtk.Dialog):
    """Simple confirmation dialog for package changes (no aptkit dependency)."""

    def __init__(self, task, parent=None):
        Gtk.Dialog.__init__(self, title=_("Confirm changes"), transient_for=parent, flags=0)
        self.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
                         Gtk.STOCK_OK, Gtk.ResponseType.OK)
        self.set_default_size(480, 320)
        self.task = task

        box = self.get_content_area()
        box.set_spacing(6)
        box.set_border_width(10)

        title = Gtk.Label()
        title.set_markup("<b><big>%s</big></b>" % _("Please review the changes below."))
        title.set_halign(Gtk.Align.START)
        box.pack_start(title, False, False, 0)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_min_content_height(200)

        self.store = Gtk.ListStore(str)
        tree = Gtk.TreeView(model=self.store)
        renderer = Gtk.CellRendererText()
        col = Gtk.TreeViewColumn(_("Changes"), renderer, text=0)
        tree.append_column(col)
        scrolled.add(tree)
        box.pack_start(scrolled, True, True, 0)

        self._populate()
        box.show_all()

    def _populate(self):
        task = self.task
        def add(header, items):
            items = list(items) if items else []
            if not items:
                return
            self.store.append(["%s:" % header])
            for item in items:
                name = getattr(item, "get_name", None)
                if callable(name):
                    name = item.get_name()
                else:
                    name = str(item)
                self.store.append(["  • %s" % name])

        add(_("Install"), getattr(task, "to_install", []))
        add(_("Remove"), getattr(task, "to_remove", []))
        add(_("Upgrade"), getattr(task, "to_update", []))
        add(_("Reinstall"), getattr(task, "to_reinstall", []))
        add(_("Downgrade"), getattr(task, "to_downgrade", []))

        if getattr(task, "download_size", 0):
            self.store.append([_("Download size: %s") % GLib.format_size(task.download_size)])

    def run(self):
        # For flatpak tasks the original sometimes called confirm() differently;
        # keep a simple run().
        return super().run()

class FlatpakProgressWindow:
    """Minimal stub; real progress is handled by the main UI task callbacks."""
    def __init__(self, task):
        self.task = task
    def show(self):
        pass
    def hide(self):
        pass
    def destroy(self):
        pass
