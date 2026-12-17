"""Application settings backend selection.

Why: the app historically used Mint's GSettings schema
(com.linuxmint.install) with a throwaway dummy fallback that lost
every preference outside Mint and ignored schema defaults. This
module picks, in order:

1. CinnaInstaller's own schema (branding.SCHEMA_ID) when installed
   by packaging,
2. the pre-rebrand MultiShop schema (com.multishop.MultiShop),
3. Mint's legacy schema (keeps existing Mint users' preferences),
4. a persistent JSON store under XDG_CONFIG_HOME — stable defaults
   and persistence on any distro, no schema required.

The JSON store mirrors the Gio.Settings surface the app uses
(get/set boolean/string/strv/int, connect) and the Mint schema's
keys and defaults, so behavior is consistent across distros.
"""

import json
import os
import shutil

from gi.repository import Gio, GLib

from . import branding

OWN_SCHEMA_ID = branding.SCHEMA_ID
PREVIOUS_OWN_SCHEMA_ID = "com.multishop.MultiShop"
LEGACY_SCHEMA_ID = "com.linuxmint.install"

# Keys and defaults identical to com.linuxmint.install (see
# usr/share/glib-2.0/schemas/<branding.SCHEMA_ID>.gschema.xml).
DEFAULTS = {
    "search-in-summary": True,
    "search-in-description": False,
    "installed-apps": [],
    "search-in-category": True,
    "flatpak-remotes": [],
    "search-package-type-preference": "all",
    "allow-unverified-flatpaks": False,
}


class JsonSettings:
    """Gio.Settings-like persistent key/value store backed by a JSON file."""

    def __init__(self, path=None):
        """Load settings from *path* (default: XDG config dir)."""
        if path is None:
            config_dir = GLib.get_user_config_dir()
            path = os.path.join(config_dir, branding.CONFIG_DIR_NAME, "settings.json")
            _migrate_previous_json(path)
        self._path = path
        self._values = {}
        self._callbacks = []
        self._mtime = None
        self._reload()

    def _reload(self):
        """(Re)load values from disk when the file changed."""
        try:
            mtime = os.path.getmtime(self._path)
        except OSError:
            return
        if mtime == self._mtime:
            return
        self._mtime = mtime
        try:
            with open(self._path, encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                self._values = data
        except Exception:
            pass

    def _save(self):
        """Persist current values atomically-ish (tmp file + rename)."""
        directory = os.path.dirname(self._path)
        os.makedirs(directory, exist_ok=True)
        tmp_path = self._path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(self._values, fh, indent=2, sort_keys=True)
        os.replace(tmp_path, self._path)
        try:
            self._mtime = os.path.getmtime(self._path)
        except OSError:
            self._mtime = None

    def _get(self, key):
        self._reload()
        if key in self._values:
            return self._values[key]
        default = DEFAULTS.get(key)
        return list(default) if isinstance(default, list) else default

    def _set(self, key, value):
        self._values[key] = value
        self._save()
        for signal, callback in list(self._callbacks):
            if signal in ("changed", "changed::%s" % key):
                try:
                    callback(self, key)
                except Exception:
                    pass

    def get_boolean(self, key):
        """Return a boolean setting (stored value or schema default)."""
        value = self._get(key)
        return value if isinstance(value, bool) else bool(DEFAULTS.get(key, False))

    def get_string(self, key):
        """Return a string setting (stored value or schema default)."""
        value = self._get(key)
        return value if isinstance(value, str) else str(DEFAULTS.get(key, ""))

    def get_strv(self, key):
        """Return a string-list setting (stored value or schema default)."""
        value = self._get(key)
        if isinstance(value, list):
            return [str(item) for item in value]
        default = DEFAULTS.get(key, [])
        return list(default) if isinstance(default, list) else []

    def get_int(self, key):
        """Return an integer setting (stored value or schema default)."""
        value = self._get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) else int(DEFAULTS.get(key, 0))

    def set_boolean(self, key, value):
        """Store a boolean setting and notify listeners."""
        self._set(key, bool(value))

    def set_string(self, key, value):
        """Store a string setting and notify listeners."""
        self._set(key, str(value))

    def set_strv(self, key, value):
        """Store a string-list setting and notify listeners."""
        self._set(key, [str(item) for item in value])

    def set_int(self, key, value):
        """Store an integer setting and notify listeners."""
        self._set(key, int(value))

    def connect(self, signal, callback, *args):
        """Register a changed-signal callback (Gio.Settings-like)."""
        def _wrapped(settings, key, _cb=callback, _args=args):
            _cb(settings, key, *_args)
        self._callbacks.append((signal, _wrapped))
        return len(self._callbacks)


def _migrate_previous_json(path):
    """Copy the pre-rebrand JSON settings to *path* when missing.

    Why: users coming from MultiShop keep their preferences
    (installed-apps list, search flags) instead of silently resetting
    to defaults on first start after the rebrand.
    """
    previous = os.path.join(GLib.get_user_config_dir(), "multishop", "settings.json")
    if os.path.exists(path) or not os.path.exists(previous):
        return
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        shutil.copy2(previous, path)
    except OSError:
        pass


_settings = None
_active_schema_id = None


def get_settings():
    """Return the process-wide settings object (schema or JSON fallback)."""
    global _settings, _active_schema_id
    if _settings is not None:
        return _settings
    for schema_id in (OWN_SCHEMA_ID, PREVIOUS_OWN_SCHEMA_ID, LEGACY_SCHEMA_ID):
        try:
            source = Gio.SettingsSchemaSource.get_default()
            if source is not None and source.lookup(schema_id, True) is not None:
                _settings = Gio.Settings(schema_id=schema_id)
                _active_schema_id = schema_id
                return _settings
        except Exception:
            continue
    _settings = JsonSettings()
    _active_schema_id = None
    return _settings


def active_schema_id():
    """Return the GSettings schema in use, or None for the JSON store."""
    get_settings()
    return _active_schema_id
