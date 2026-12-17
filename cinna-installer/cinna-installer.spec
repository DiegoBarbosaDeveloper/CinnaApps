# CinnaInstaller (CinnaApps) - Fedora/RHEL package.
# Counterpart of debian/ (Debian/Ubuntu packaging). Keep Version in sync
# with the top entry of debian/changelog.
Name:           cinna-installer
Version:        1.0.0
Release:        1%{?dist}
Summary:        Software manager for Cinnamon systems (CinnaApps)
License:        GPL-3.0-or-later
URL:            https://github.com/DiegoBarbosaDeveloper/CinnaApps
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

# glib-compile-resources compiles resources/*.gresource.xml in %build.
BuildRequires:  glib2-devel

Requires:       python3-gobject
Requires:       gtk3
Requires:       PackageKit-glib
Requires:       flatpak
Requires:       python3-requests
Requires:       python3-pyyaml
Requires:       python3-html2text
Requires:       python3-cairo
Requires:       libxmlb
Recommends:     python3-setproctitle
Recommends:     xapp
Recommends:     appstream-data

%description
CinnaInstaller is a software manager for Cinnamon systems across
distributions, adapted from Linux Mint's mintinstall. Native packages
are handled through PackageKit and Flatpak support is included.

%prep
%setup -q

%build
(cd resources && glib-compile-resources \
    --target=../cinna-installer.gresource cinna-installer.gresource.xml)

%install
mkdir -p %{buildroot}%{_prefix}
cp -a usr/* %{buildroot}%{_prefix}/
install -D -m 0644 cinna-installer.gresource \
    %{buildroot}%{_datadir}/cinnaapps/cinna-installer.gresource
# Inject version number in the code (same placeholder as the deb build).
sed -i 's/__DEB_VERSION__/%{version}/g' \
    %{buildroot}%{_prefix}/lib/cinnaapps/cinna_installer.py
python3 -m compileall -q %{buildroot}%{_prefix}/lib/cinnaapps

%post
glib-compile-schemas %{_datadir}/glib-2.0/schemas 2>/dev/null || :
gtk-update-icon-cache -q %{_datadir}/icons/hicolor 2>/dev/null || :
update-desktop-database -q %{_datadir}/applications 2>/dev/null || :

%postun
glib-compile-schemas %{_datadir}/glib-2.0/schemas 2>/dev/null || :
gtk-update-icon-cache -q %{_datadir}/icons/hicolor 2>/dev/null || :
update-desktop-database -q %{_datadir}/applications 2>/dev/null || :

%files
%license LICENSE
%{_bindir}/cinna-installer
%{_bindir}/cinna-fp-handler
%{_bindir}/cinna-update-pkgcache
%{_prefix}/lib/cinnaapps/
%{_datadir}/cinnaapps/
%{_datadir}/applications/io.github.diegobarbosadeveloper.CinnaInstaller.desktop
%{_datadir}/applications/io.github.diegobarbosadeveloper.CinnaInstaller.FlatpakHandler.desktop
%{_datadir}/glib-2.0/schemas/io.github.diegobarbosadeveloper.CinnaInstaller.gschema.xml
%{_datadir}/glib-2.0/schemas/com.linuxmint.install.gschema.xml
%{_datadir}/icons/hicolor/scalable/apps/cinna-installer.svg
%{_datadir}/icons/hicolor/scalable/categories/cinna-*.svg
%{_datadir}/icons/hicolor/scalable/status/cinna-*.svg

%changelog
* Thu Dec 17 2026 Diego Barbosa <diegobarbosa090305@gmail.com> - 1.0.0-1
- Initial CinnaApps packaging, adapted from linuxmint/mintinstall.
  Native packages via PackageKit instead of mint-common/aptkit.
