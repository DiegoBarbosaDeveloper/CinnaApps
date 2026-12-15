# Backlog - MultiShop

Registro vivo de lo pendiente. Regla: marcar `[x]` al completar y agregar nota corta/fecha si aplica.

## Ahora (MVP: nativos + Flatpak)
- [x] Validar arranque real con GUI en Fedora y corregir fallos de runtime. (nota 2026-12-15: GUI real llega a landing + detalle nativo/Flatpak; corregidos `AptPkgInfo.verified` sin inicializar que causaba loop de regeneración de caché, reintento infinito en `on_installer_ready`, `get_keywords`/`search_tier` incompatibles con la búsqueda, y ruta Mint del icono fallback)
- [ ] Validar arranque real en Mint/Ubuntu y corregir diferencias.
- [ ] Catálogo nativo cross-distro: construir/ajustar listado desde AppStream + estado PackageKit (revisar `installer/_apt.py` `process_full_apt_cache` y `installer/cache.py`). (nota 2026-12-15: estado instalado PK corregido en Fedora —el filtro `INSTALLED` no filtraba y se marcó todo instalado; ahora manda `get_info()`— persistido en caché v5 y usado como fallback cross-distro de instalados; enriquecimiento AppStream de nombres/iconos nativos pendiente)
- [x] Normalizar prefijo interno nativo (`apt:` legado vs `pk:`) y actualizar checks en UI/backend de forma consistente. (nota 2026-12-15: `pk:` canónico en generación (`_apt.add_prefix`), helpers centrales `is_native_pkg_hash`/`is_flatpak_pkg_hash`/`normalize_native_pkg_hash` en `pkgInfo.py` usados en UI/backend, caché v6 regenerada solo con `pk:`; `apt:` se acepta solo en bordes —`find_pkginfo`, settings vía `modernize_installed_list`, caché vieja—; validado en Fedora: landing, detalle y búsqueda OK)
- [ ] Transacciones PackageKit: mejorar progreso, errores, cancelación y confirmación (UX/PolicyKit). (nota 2026-12-15: corregidas firmas `install_packages`/`remove_packages` en `installer/_apt.py` —el orden de argumentos anterior lanzaba `TypeError` antes de iniciar la transacción—, `task.cancellable` cableado a todas las llamadas sync para cancelación real, progreso con `estimating` cuando PK reporta -1, eliminado fallback `arr[0]` que podía resolver el paquete equivocado, y `on_installer_finished` ahora muestra `task.error_message`; `py_compile` OK y `_prepare` verificado con harness en Fedora 44 (`sl` install OK, inexistente → `STATUS_BROKEN` legible); pendiente validación en vivo instalar/quitar/cancelar/auth en Fedora 45 tras upgrade)
- [ ] Manejar casos faltantes: sin `packagekitd`, sin AppStream, sin permisos, paquete no encontrado. (nota 2026-12-15: paquete no encontrado verificado en `_prepare`; sin permisos/cancelación de auth y sin `packagekitd` pendientes de prueba en vivo con Fedora 45)
- [ ] Verificar búsqueda/detalle: nombre, resumen, versión, estado instalado/disponible (Fedora y Mint/Ubuntu). (nota 2026-12-15: en Fedora OK end-to-end —detalle nativo `bash` y Flatpak `org.mozilla.firefox`, búsqueda `firefox` con resultados nativo+Flatpak—; falta Mint/Ubuntu)
- [ ] Verificar flujo Flatpak (instalar/quitar) no se rompió con el refactor.

## Limpieza / deuda técnica
- [ ] Quitar/abstraer remanentes Mint en UI: textos "apt-get", limpieza `/var/lib/apt/lists/`, supuestos Debian.
- [ ] Reemplazar/aislar schema GSettings `com.linuxmint.install` (schema propio o fallback estable).
- [ ] Revisar `reviews.py`, `housekeeping.py`, `screenshot_window.py`, `misc.py` y `mintinstall-update-pkgcache.py` para modo no-Mint.
- [ ] Reducir acoplamiento a nombres "apt" en código (mantener compat donde haga falta).
- [ ] Branding configurable (nombre/app-id/icono), manteniendo "MultiShop" por ahora.
- [ ] Unificar logs/depuración y manejo de errores.

## Calidad / empaquetado
- [ ] Definir chequeo mínimo: `python3 -m py_compile` para módulos tocados.
- [ ] Probar matriz mínima: Mint/Ubuntu + Fedora.
- [ ] Documentar dependencias reales por distro (Fedora, Mint/Ubuntu).
- [ ] Aclarar licencia/atribución: fork de `linuxmint/mintinstall` + código embebido de `linuxmint/mintcommon` (GPL).
- [ ] Empaquetado (rpm/deb) cuando el MVP sea estable.

## Después del MVP (no ahora)
- [ ] Screenshots.
- [ ] Reviews/ratings (servicio Mint u alternativa).
- [ ] Portar/modernizar UI (GTK4/libadwaita) si se decide.
- [ ] Soporte ampliado (openSUSE, Arch, etc.) con matriz de pruebas.
