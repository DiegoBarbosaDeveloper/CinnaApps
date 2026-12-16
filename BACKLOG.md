# Backlog - MultiShop

Registro vivo de lo pendiente. Regla: marcar `[x]` al completar y agregar nota corta/fecha si aplica.

## Ahora (MVP: nativos + Flatpak)
- [x] Validar arranque real con GUI en Fedora y corregir fallos de runtime. (nota 2026-12-15: GUI real llega a landing + detalle nativo/Flatpak; corregidos `AptPkgInfo.verified` sin inicializar que causaba loop de regeneración de caché, reintento infinito en `on_installer_ready`, `get_keywords`/`search_tier` incompatibles con la búsqueda, y ruta Mint del icono fallback)
- [x] Validar arranque real en Mint/Ubuntu y corregir diferencias. (nota 2026-12-15: VM Linux Mint 27 Cinnamon beta —arranque en frío sin caché llega a landing con schema GSettings real de Mint, 51.693 ítems de catálogo aptcc, 940 instalados, sin tracebacks; tarda ~52s vs ~15-25s en Fedora por la enumeración aptcc. Resolución PK de paquete inexistente OK vía aptcc; transacción en vivo en Mint pendiente de setup de auth —polkitd 127 ya no acepta reglas JS—)
- [x] Catálogo nativo cross-distro: construir/ajustar listado desde AppStream + estado PackageKit (revisar `installer/_apt.py` `process_full_apt_cache` y `installer/cache.py`). (nota 2026-12-15: estado PK por `get_info()`; nuevo loader AppStream en `installer/_apt.py` —catálogos XML (Fedora swcatalog, `<pkgname>`/`<bundle>`) y DEP-11 YAML de apt (Ubuntu/Mint)— que enriquece nombre localizado, resumen, descripción, keywords, categorías AppStream, homepage/desarrollador e icono (tema + caché) en la generación del catálogo, persistido en caché v7. Validado en host/Fedora VM (2.442 paquetes, iconos reales, 2.155 descripciones) y Mint VM (Celluloid completo vía DEP-11, 1.950 descripciones). Sin datos AppStream degrada a campos PackageKit (`MULTISHOP_NO_APPSTREAM=1` lo fuerza para pruebas). Pendiente menor: mapear categorías AppStream a secciones UI —hoy categoriza por listas matchingPackages—)
- [x] Normalizar prefijo interno nativo (`apt:` legado vs `pk:`) y actualizar checks en UI/backend de forma consistente. (nota 2026-12-15: `pk:` canónico en generación (`_apt.add_prefix`), helpers centrales `is_native_pkg_hash`/`is_flatpak_pkg_hash`/`normalize_native_pkg_hash` en `pkgInfo.py` usados en UI/backend, caché v6 regenerada solo con `pk:`; `apt:` se acepta solo en bordes —`find_pkginfo`, settings vía `modernize_installed_list`, caché vieja—; validado en Fedora: landing, detalle y búsqueda OK)
- [x] Transacciones PackageKit: mejorar progreso, errores, cancelación y confirmación (UX/PolicyKit). (nota 2026-12-15: firmas `install_packages`/`remove_packages` corregidas —el orden anterior lanzaba `TypeError`—, `task.cancellable` cableado a todas las llamadas sync, progreso `estimating` con porcentaje -1, sin fallback `arr[0]`, `on_installer_finished` muestra `task.error_message`, y mensaje preciso cuando PK no responde en vez de «not found»; validado en vivo en VM Fedora 44 vía backend: instalar `sl` OK, quitar OK, cancelar → «The operation was cancelled» sin instalar, inexistente → error legible. auth interactiva: éxito bajo regla NOPASSWD solo-test y denegación validada en backend+GUI sin agente (ver casos faltantes))
- [x] Manejar casos faltantes: sin `packagekitd`, sin AppStream, sin permisos, paquete no encontrado. (nota 2026-12-16: en VM Fedora 44 —sin `packagekitd` (servicio enmascarado): degrada sin colgarse, error preciso «Could not look up package…», y la caché buena guardada ya no se pisa con una regeneración degradada (guard en `cache._new_cache_common`); paquete inexistente → error legible; sin AppStream: loader opcional con fallback a campos PackageKit, forzable con `MULTISHOP_NO_APPSTREAM=1`; auth denegada/cancelada: sin agente PolicyKit y sin regla NOPASSWD, instalar `sl` termina con «Failed to obtain authentication», diálogo de error en la GUI, app estable y nada instalado —validado por backend y por GUI; el prompt interactivo en sí (aceptar/cancelar en gnome-shell) no se ejercitó, su cancelación llega al mismo error)
- [x] Verificar búsqueda/detalle: nombre, resumen, versión, estado instalado/disponible (Fedora y Mint/Ubuntu). (nota 2026-12-15: OK end-to-end en Fedora 44/45 y en Mint 27 beta —detalle nativo `bash` con versión e instalado=True en ambos, Flatpak `org.mozilla.firefox`, búsqueda `firefox` con resultados nativo+Flatpak: 5 en Fedora, 111 en Mint)
- [x] Verificar flujo Flatpak (instalar/quitar) no se rompió con el refactor. (nota 2026-12-15: validado en vivo en VM Fedora 44 vía backend —instalar `org.gnome.baobab` OK y quitar OK, verificado con `flatpak list`— y luego por GUI completa: el click en Instalar crasheaba con `TypeError` en `ChangesConfirmDialog` (argumento `parent` duplicado en `_flatpak.py:_confirm_transaction`), corregido y revalidado con diálogo de confirmación real (app+dependencias) → instalar OK → quitar OK. Se usó regla PolicyKit NOPASSWD solo-test en la VM, ya retirada. Pendiente: GUI con auth real sin regla de test; warning no fatal `g_value_get_flags` en `_flatpak.py:592`)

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
