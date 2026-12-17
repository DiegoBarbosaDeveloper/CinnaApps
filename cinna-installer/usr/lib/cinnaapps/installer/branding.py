"""Single source of truth for CinnaApps product identity.

Why: the application name, ids and directories were spread across the
UI, the backend, launchers, packaging and docs. Keeping them in one
module makes a rebrand a one-file change and lets a future CinnaUpdater
share the same suite identity.
"""

# Suite the applications belong to (repository/product name).
SUITE_NAME = "CinnaApps"

# This application.
APP_NAME = "CinnaInstaller"

# Reverse-DNS application id (used by GtkApplication and GSettings).
APP_ID = "io.github.diegobarbosadeveloper.CinnaInstaller"

# Command installed in PATH.
EXECUTABLE = "cinna-installer"

# gettext domain for this app's translations.
GETTEXT_DOMAIN = "cinna-installer"

# GSettings schema id (same as the app id: one schema per app).
SCHEMA_ID = APP_ID

# GResource prefix that holds this app's UI files.
RESOURCE_PREFIX = "/io/github/diegobarbosadeveloper/CinnaInstaller"

# Directory names under XDG config/cache roots (suite-wide, so the
# installer and a future updater can share the package cache).
CONFIG_DIR_NAME = "cinnaapps"
CACHE_DIR_NAME = "cinnaapps"

# Root logger name (child loggers use "<LOG_NAME>.<module>").
LOG_NAME = "cinnaapps"
