import sys
if sys.version_info.major < 3:
    raise "python3 required"

from gi.repository import GLib

import logging
import time
import os
import threading
import multiprocessing
from pathlib import Path

import misc  # noqa: F401  (importing it runs installer.misc.setup_logging)
from installer import branding

logger = logging.getLogger(branding.LOG_NAME + ".housekeeping")

SCREENSHOT_DIR = os.path.join(GLib.get_user_cache_dir(), branding.CACHE_DIR_NAME, "screenshots")

MAX_AGE = 14 * (60 * 60 * 24) # days

proc = None

def run():
    logger.info("Deleting old screenshots")

    thread = threading.Thread(target=_clean_screenshots_thread)
    thread.start()

def _clean_screenshots_thread():
    """Run screenshot cleanup in a child process, ignoring spawn failures.

    Why: multiprocessing start methods can be unavailable in restricted
    environments (containers/headless); cleanup is best-effort and must
    never break startup.
    """
    global proc

    try:
        proc = multiprocessing.Process(target=_clean_screenshots_process)
        proc.start()
        proc.join()
    except Exception as e:
        logger.warning("Screenshot cleanup unavailable: %s", e)
    finally:
        proc = None

def _clean_screenshots_process():
    ss_location = Path(SCREENSHOT_DIR)

    screenshots = ss_location.glob("*.*")

    for p in screenshots:
        try:
            mtime = os.path.getmtime(str(p))

            if (time.time() - MAX_AGE) > mtime:
                p.unlink()
        except OSError:
            pass

def kill():
    global proc

    try:
        proc.terminate()
        proc = None
    except AttributeError as e:
        pass
