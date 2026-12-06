# Integración de Proton VPN con MatchFinder

Estado: estudio de viabilidad (diciembre de 2026). Este documento no activa ni modifica la VPN del dispositivo.

## Conclusión

La integración completa no es uniforme entre Windows, Android/LineageOS y Linux. MatchFinder no debe fingir que controla una conexión cuando solo ha abierto la aplicación.

| Plataforma | Detectar / abrir Proton | Conectar y desconectar | Elegir país desde MatchFinder |
|---|---|---|---|
| Windows | Posible detectar/abrir la aplicación con mecanismos del sistema; no hay una CLI oficial documentada | No hay una interfaz oficial de control documentada para la app Windows | No de forma fiable mediante una API pública |
| Android / LineageOS | Posible abrir la app Proton VPN si está instalada | La conexión pertenece a Proton VPN mediante Android VpnService; Android exige autorización del usuario | No hay API pública/deep link documentado para seleccionar país desde un addon Kodi |
| Linux con CLI oficial | Sí, si la CLI está instalada y autenticada | Sí, mediante la CLI oficial | Sí, por código o nombre de país |

## Windows

La aplicación oficial permite conectar al país más rápido, elegir países/ciudades/servidores, utilizar perfiles y desconectar desde su ventana o bandeja del sistema. La documentación consultada no ofrece una CLI ni una API local pública para que otra aplicación ordene esas acciones.

Propuesta: MatchFinder puede detectar si la aplicación parece instalada y ofrecer **Abrir Proton VPN**. El estado debe mostrarse como «No comprobado» salvo que exista una fuente fiable. No automatizar clics, no modificar archivos internos de Proton y no afirmar que se ha conectado.

## Android / LineageOS

Proton VPN usa el servicio VPN de Android. La primera conexión requiere que el usuario acepte el diálogo del sistema. La app Proton permite crear perfiles con país, ciudad, servidor y tipo de conexión, y configurar cuál será la conexión predeterminada.

Propuesta: MatchFinder puede ofrecer **Abrir Proton VPN** y explicar que el usuario debe seleccionar un perfil guardado o un país en Proton. No puede apropiarse del túnel de Proton ni iniciar una conexión de forma silenciosa desde Python/Kodi. No se ha encontrado una API pública oficial para ordenar a Proton que conecte a un país concreto.

La opción práctica es crear en Proton perfiles como «España», «Países Bajos», «Estados Unidos», etc. MatchFinder puede servir de lanzador, pero la selección y confirmación siguen en Proton. Los widgets/atajos de Proton son otra vía del propio sistema Android.

## Linux

Proton publica una CLI oficial. La documentación actual indica, entre otros, estos comandos:

- `protonvpn connect`: conectar al servidor más rápido permitido por el plan.
- `protonvpn connect --country ES`: conectar al país indicado.
- `protonvpn disconnect`: desconectar.
- La CLI dispone de comandos de estado y configuración; MatchFinder debe consultar `protonvpn --help` y la versión instalada antes de invocarlos.

La CLI permite una integración real, pero solo en distribuciones donde esté instalada y funcione. Proton documenta soporte principalmente para Debian/Ubuntu y Fedora; no debe darse por hecho que funcione en LibreELEC, Android/LineageOS o cualquier imagen de Raspberry Pi.

## Diseño recomendado

Implementar un adaptador por plataforma, independiente del escáner y de la reproducción:

1. **Detectar capacidad**: `unsupported`, `app_available`, `cli_available`, `connected`, `disconnected`, `unknown`.
2. **Windows**: abrir Proton y dejar que el usuario gestione conexión y país.
3. **Android**: abrir Proton; los perfiles se configuran una sola vez en la app Proton.
4. **Linux**: solo si la CLI oficial está instalada, consultar estado y ofrecer conectar/desconectar/país. Mostrar confirmación antes de desconectar o cambiar de país.
5. Nunca guardar credenciales Proton en ajustes de MatchFinder. Nunca modificar la configuración privada de Proton ni desactivar Kill Switch.
6. La VPN afecta al dispositivo completo, no solo al tráfico de MatchFinder. Avisar antes de cambiar de país porque puede afectar a otros servicios y a la conectividad local.

## Fuentes oficiales

- Linux CLI: https://protonvpn.com/support/use-linux-cli
- Linux y plataformas soportadas: https://protonvpn.com/support/linux-vpn-setup
- App Windows: https://protonvpn.com/support/protonvpn-windows-vpn-application
- App Android: https://protonvpn.com/support/best-android-vpn-app
- Permisos VPN Android: https://protonvpn.com/support/android-vpn-permissions-problem
- Perfiles de conexión: https://protonvpn.com/support/connection-profiles
