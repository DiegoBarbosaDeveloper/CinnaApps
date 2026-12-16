#!/usr/bin/python3

import os
import time

from gi.repository import Gio

DEBUG_MODE = os.getenv("DEBUG", "").lower() in ("1", "true", "yes", "on")

# Used as a decorator to time functions
def print_timing(func):
    """Time the wrapped call and print duration when DEBUG is enabled.

    Why: args/kwargs must pass through untouched; the previous wrapper
    dropped keyword arguments.
    """
    if not DEBUG_MODE:
        return func
    def wrapper(*arg, **kwargs):
        t1 = time.time()
        res = func(*arg, **kwargs)
        t2 = time.time()
        print('%s took %0.3f ms' % (func.__qualname__, (t2 - t1) * 1000.0))
        return res
    return wrapper

def debug(str):
    """Print a debug line when DEBUG is enabled."""
    if not DEBUG_MODE:
        return
    print("Mintinstall (DEBUG): %s" % str)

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
