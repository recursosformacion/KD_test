# Catálogo local de canales

## Objetivo

El catálogo es local a la instalación de Kodi y queda bajo control del usuario. Esta primera iteración proporciona la capa SQLite; la interfaz Kodi y la integración con la lectura de Telegram se incorporarán después de validar esta base.

## Estados

- **active**: canal añadido expresamente por el usuario y disponible para el rastreo configurado.
- **pending**: candidato pendiente de evaluación; no se activa automáticamente.
- **suspect**: lleva al menos 14 días sin registrar enlaces válidos.
- **archived**: lleva al menos 30 días sin registrar enlaces válidos. Se conserva en SQLite; no se borra automáticamente.

Un enlace válido registrado reinicia el periodo de inactividad. Un canal sospechoso vuelve a activo al registrar un enlace válido. Un canal archivado puede recuperarse añadiéndolo de nuevo manualmente.

## Persistencia

La base de datos channels.sqlite se guarda en el perfil privado del addon, no dentro de su directorio de instalación. Contiene el catálogo y el historial de evaluaciones. No almacena mensajes de Telegram ni credenciales.

## Evaluación

Cada evaluación guarda fecha, total de enlaces, enlaces válidos y tasa de validez. Los candidatos permanecen pendientes aunque superen el 50%; su activación se reserva para una acción explícita posterior desde Kodi.

## Retención

Los umbrales de 14 y 30 días producen cambios de estado reversibles. El sistema no elimina registros por antigüedad. La eliminación solo se realiza mediante una acción explícita del usuario.

## Pruebas

Ejecutar desde la raíz del repositorio:

    python -m unittest discover -s tests -v
