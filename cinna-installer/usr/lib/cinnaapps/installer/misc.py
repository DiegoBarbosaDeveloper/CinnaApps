#!/usr/bin/python3

import logging
import os
import time
import inspect
import threading
import sys
import html2text
import html2text.config

from . import branding

def _env_flag(name):
    """Return True when env var *name* is set to a truthy value.

    Why: os.getenv returns strings, so DEBUG=0 previously enabled
    debug output; only explicit truthy spellings count now.
    """
    return os.getenv(name, "").lower() in ("1", "true", "yes", "on")

DEBUG_MODE = _env_flag("DEBUG")
DEBUG_QUERIES = _env_flag("DEBUG_QUERIES")

def setup_logging():
    """Configure the shared suite logger (idempotent).

    Why: one handler/level for the whole app instead of ad-hoc
    prints with mint-common/MintInstall prefixes scattered around.
    Level comes from DEBUG; child loggers (<branding.LOG_NAME>.<module>)
    propagate here.
    """
    if getattr(setup_logging, "_done", False):
        return
    logger = logging.getLogger(branding.LOG_NAME)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    logger.handlers = [handler]
    logger.setLevel(logging.DEBUG if DEBUG_MODE else logging.INFO)
    logger.propagate = False
    setup_logging._done = True

setup_logging()
logger = logging.getLogger(branding.LOG_NAME + ".installer.misc")

class dash_match_dummy():
    def sub(self, a, b):
        return b

# html2text wants to escape content (not markdown) dashes.
html2text.config.RE_MD_DASH_MATCHER = dash_match_dummy()
html_converter = html2text.HTML2Text()
# Asterisks are lame - appstream's converter used bullets.
html_converter.ul_item_mark = "•"
html_converter.wrap_list_items = True
html_converter.ignore_emphasis = True
html_converter.pad_tables = True

# Used as a decorator to time functions
def print_timing(func):
    """Log execution time of the wrapped callable when DEBUG is on."""
    if not DEBUG_MODE:
        return func
    else:
        def wrapper(*arg, **kwargs):
            t1 = time.time()
            res = func(*arg, **kwargs)
            t2 = time.time()
            logger.debug('%s took %0.3f ms' % (func.__qualname__, (t2 - t1) * 1000.0))
            return res
        return wrapper

def check_ml():
    """Log the calling function and thread when DEBUG is on."""
    if not DEBUG_MODE:
        return

    if threading.current_thread().name is not None:
        tid = threading.current_thread().name
    else:
        tid = str(threading.get_ident())
    fid = inspect.stack()[1][3]
    on_ml = threading.current_thread() == threading.main_thread()
    logger.debug("%s in thread: %s" % (fid, tid))

def capitalize(string):
    if not string:
        return ""
    if len(string) > 1:
        return (string[0].upper() + string[1:])
    return string

def _join_args(args):
    """Join debug/warn arguments the way the old print helpers did."""
    return " ".join(str(arg) for arg in args if arg is not None)

def debug(*args):
    """Log a debug message when DEBUG is enabled."""
    if not DEBUG_MODE:
        return
    logger.debug(_join_args(args))

def debug_query(*args):
    """Log a debug-query message when DEBUG_QUERIES is enabled."""
    if not DEBUG_QUERIES:
        return
    logger.debug(_join_args(args))

def warn(*args):
    """Log a warning message (always shown at INFO level and above)."""
    logger.warning(_join_args(args))

def xml_markup_convert_to_text(markup):
    if markup is None:
        return ""
    try:
        return html_converter.handle(markup)
    except Exception as e:
        warn("Could not convert description to text: %s" % str(e))
        return markup
