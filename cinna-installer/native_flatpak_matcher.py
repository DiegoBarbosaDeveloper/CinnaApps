#!/usr/bin/python3
"""Match native packages to their Flatpak counterparts (maintainer tool).

Adapted from upstream mintinstall's apt_flatpak_matcher.py: it uses the
embedded CinnaInstaller backend (usr/lib/cinnaapps/installer) instead of
the system mintcommon installer, and native (pk:) hashes instead of the
legacy aptcc "a" prefix. Confirmed matches are collected for
native_flatpak_match_data.info (whose JSON keys keep the legacy
apt_ignore_list/apt_flatpak_matches names for compatibility).

Run interactively from the cinna-installer/ directory on a machine where
the backend cache can be generated (PackageKit + Flatpak reachable).
Best results after the app has generated its cache once.
"""

import json
import os
import signal
import sys
from urllib.parse import urlparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LIB_DIR = os.path.join(SCRIPT_DIR, "usr", "lib", "cinnaapps")
sys.path.insert(0, LIB_DIR)

from gi.repository import GLib

from installer.installer import Installer
from installer.pkgInfo import is_flatpak_pkg_hash, is_native_pkg_hash

# The purpose of this script is to try and match up native packages to
# their flatpak versions, if they exist. It uses a single thread and may
# take several minutes to complete:
#   - Creates a master list of native packages, filtered by criteria and
#     ignoring matches already made (in native_flatpak_match_data.info).
#   - Creates a master list of flatpaks, similarly filtered.
#   - Works through every native package, looking for likely matches.
#   - When it finds a potential match, presents names/summaries/homepages
#     for confirmation. Enter accepts, n discards, q quits.
#   - Accepted matches go to 'good', discarded native names to 'bad'.
#     Add 'good' entries to native_flatpak_match_data.info, discards to
#     the ignore list for subsequent runs.

ml = GLib.MainLoop.new(None, True)


def quit_ml(sig=None, frame=None):
    ml.quit()


os.chdir(LIB_DIR)
with open("native_flatpak_match_data.info") as f:
    lists = json.load(f)

# Legacy JSON keys kept on purpose (see BACKLOG: apt: compat in bordes).
native_ignore_list = lists["apt_ignore_list"]
existing_matches = lists["apt_flatpak_matches"]


class Scraper:
    def __init__(self):
        self.installer = Installer()
        self.native = []
        self.flatpaks = []
        self.matches = []
        self.installer.init(self.init_done)

    def init_done(self):
        for pkg_hash in self.installer.cache.keys():
            pkginfo = self.installer.cache[pkg_hash]
            if is_native_pkg_hash(pkg_hash):
                if pkginfo.name.startswith("linux-"):
                    continue
                if pkginfo.name in native_ignore_list:
                    continue
                if pkginfo.name.rsplit(":")[0] in existing_matches:
                    continue
                if len(pkginfo.name) > 2:
                    self.native.append(pkginfo)
            elif is_flatpak_pkg_hash(pkg_hash):
                if pkginfo.name in existing_matches.values():
                    continue
                if pkginfo.name.endswith((".Locale", ".Debug", ".Sources", ".Codecs")):
                    continue
                if any(s in pkginfo.name for s in ("Gtk3theme", ".Addon.", "Platform")):
                    continue
                self.flatpaks.append(pkginfo)

        matches = []
        for native_pkginfo in self.native:
            for fp_pkginfo in self.flatpaks:
                aname = native_pkginfo.name.rsplit(":")[0]  # foobar:i386
                if aname in matches or fp_pkginfo.name in matches:
                    continue

                hp_url_a = self.installer.get_homepage_url(native_pkginfo)
                hp_url_f = self.installer.get_homepage_url(fp_pkginfo)

                hn_a = urlparse(hp_url_a).hostname or "<none>-native"
                hn_f = urlparse(hp_url_f).hostname or "<none>-fp"

                if hp_url_a == "github.com" and hp_url_f == "github.com":
                    continue

                if fp_pkginfo.get_summary() == "":
                    continue

                fname = fp_pkginfo.name.partition(".")[2]
                if aname == "seahorse":
                    print(aname, fname)
                if (aname.lower() in fname.lower() and len(aname) / len(fname) > 0.5) or \
                   (aname.lower() in fp_pkginfo.name.lower().split(".")) or \
                   (aname.startswith("flatpak-") and fp_pkginfo.name == "org.flatpak.%s" % aname[8:].capitalize()) or \
                   (aname.startswith("gnome-") and fp_pkginfo.name == "org.gnome.%s" % aname[6:].capitalize()) or \
                   (fname.lower() == "%s.%s" % (aname.lower(), aname.lower())) or \
                   (hp_url_a == hp_url_f):

                    print("\n\\\n%s\n%s\n\n%s\n%s\n\n%s\n%s\n/\n" %
                          (aname, fp_pkginfo.name,
                           native_pkginfo.get_summary(), fp_pkginfo.get_summary(),
                           hp_url_a, hp_url_f))
                    answer = input("enter to accept, or n to skip: ")
                    if answer == "n":
                        with open("bad", "a") as badfile:
                            badfile.write("%s\n" % (aname,))
                        continue
                    elif answer == "q":
                        exit(0)
                    matches.append(aname)
                    matches.append(fp_pkginfo.name)
                    with open("good", "a") as goodfile:
                        goodfile.write('"%s": "%s",\n' % (aname, fp_pkginfo.name))

        quit_ml()


if __name__ == "__main__":
    signal.signal(signal.SIGINT, quit_ml)
    Scraper()
    ml.run()
    exit(0)
