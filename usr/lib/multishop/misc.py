#!/usr/bin/python3
"""Shared UI helpers. Logging/timing live in installer.misc (single
implementation); this module only re-exports them for the UI layer
and adds the network-monitor check.
"""

from gi.repository import Gio

from installer.misc import DEBUG_MODE, print_timing, debug  # noqa: F401  (re-exported)

__all__ = ["DEBUG_MODE", "print_timing", "debug", "networking_available"]


def networking_available():
    """Return True when the network monitor reports full connectivity.

    Why: without a session bus there is no monitor; assume usable so
    callers show the real error instead of a misleading network one.
    """
    try:
        nm = Gio.NetworkMonitor.get_default()
        if nm is None:
            return True
        return nm.get_connectivity() == Gio.NetworkConnectivity.FULL
    except Exception:
        return True
