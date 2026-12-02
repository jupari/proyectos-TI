# Fase 16 — Hoja de vida del producto

**Depende de:** fases 05 (proyectos), 08 (ejecución de horas), 09 (expediente y bitácora) y 14
(Jira) · **Esfuerzo:** 6-8 sesiones · **Estado:** plan aprobado, sin implementar

## Objetivo

Cada proyecto debe terminar en un **producto**, y cada producto tiene una **hoja de vida**: la ficha
viva que dice qué es, cuánto costó construirlo en horas, dónde está su documentación y su código, quién
lo usa y dónde está instalado, y cómo se entra a operarlo. Quien herede el producto (otro equipo, soporte,
un auditor) debe poder entenderlo y operarlo sin preguntarle a quien lo construyó.

Hoy la aplicación sabe **cómo se ejecutó un proyecto** (horas, costo, avance, expediente). Lo que falta es
lo que **queda después**: el producto que se entrega, que vive años, se mejora en varios proyectos y se
instala en varios lugares.

## Estándares que se adoptan

No se inventa un formato propio donde ya existe uno aceptado. Esto sale de mi conocimiento de esos
estándares; no consulté la web para este plan, así que conviene revisar los enlaces antes de la fase 3.

| Necesidad | Estándar adoptado | Cómo se usa aquí |
|---|---|---|
| Ficha del producto (dueño, ciclo de vida, enlaces, relaciones) | **Backstage Software Catalog** (`catalog-info.yaml`: `owner`, `lifecycle`, `system`, `links`) e **ITIL / CMDB** (elemento de configuración con dueño, ambiente y relaciones) | Los campos de la ficha y el vocabulario de ciclo de vida (`experimental`, `production`, `deprecated`). Opcional: exportar el `catalog-info.yaml` del producto |
| Arquitectura de software | **arc42** (12 secciones) y **modelo C4** (contexto, contenedores, componentes), sobre **ISO/IEC/IEEE 42010** | Plantilla descargable «Arquitectura» con las secciones de arc42 resumidas y los tres niveles de C4 |
| Decisiones de diseño | **ADR** (registro de decisiones de arquitectura, de Michael Nygard) | Tipo de documento propio y plantilla corta (contexto, decisión, consecuencias) |
| Operación y despliegue | **Runbook** y **Production Readiness Review** (SRE) | Plantillas «Manual de despliegue» y «Manual de operación y soporte» |
| Organizar la documentación | **Diátaxis** (tutorial, guía práctica, referencia, explicación) | Cada tipo de documento declara de cuál de las cuatro categorías es |
| Versiones | **Versionado semántico** y **Keep a Changelog** | Registro de versiones publicadas del producto |
| Dependencias | **SBOM** (CycloneDX / SPDX) | Tipo de documento opcional; no se genera aquí |
| Credenciales | **OWASP Secrets Management Cheat Sheet**, **ISO/IEC 27001:2022 A.5.17** y **NIST SP 800-53 IA-5** | Reglas de la fase 5 (ver abajo) |
| Datos personales de contactos | **Ley 1581 de 2012** (Colombia, habeas data) | Solo contactos de trabajo; propósito y acceso restringidos |

## Decisión central: las credenciales

Guardar contraseñas en claro en la base de datos de esta aplicación es el riesgo más grande de esta fase.
Si alguien accede a la base o a un respaldo, obtiene el acceso a los servidores de **todos los clientes**.
Además, la bitácora de la aplicación **guarda el antes y el después de cada campo** que se edita
(`apps/core/signals.py`): un campo de credencial caería en texto claro en la bitácora y en sus respaldos.

Por eso el plan tiene dos niveles. **Como hoy no usan un gestor de secretos, se hacen los dos**: el
nivel 1 para todo acceso, y el nivel 2 para guardar la clave cuando no hay dónde más:

1. **Por defecto (recomendado): referencia, no secreto.** Por cada acceso se guarda *qué es y dónde está*: el
   sistema (servidor, base de datos, panel), el usuario de servicio, **el gestor de secretos donde vive la
   clave** (Bitwarden, 1Password, Azure Key Vault, HashiCorp Vault…) con el enlace o la ruta, quién es el
   responsable, cuándo se rotó por última vez y cuándo vence. Nunca la clave. Con eso se responde
   «¿dónde está la clave de producción del cliente X y quién la maneja?», sin concentrar secretos.
2. **Guardarla cifrada en la aplicación**, porque no hay gestor de secretos. Condiciones, todas
   obligatorias:
   - Cifrado en reposo con una llave que vive **fuera de la base** (variable de entorno de Render) y se
     puede rotar.
   - Nunca viaja en listados, exportaciones, PDF, Excel ni en la bitácora (el campo se excluye de la auditoría).
   - Se muestra **enmascarada**; revelarla es una acción aparte, con permiso propio, que exige escribir el
     motivo, deja una entrada en la bitácora (quién, cuándo, para qué) y la oculta sola a los pocos segundos.
   - Solo `ADMIN` y quien tenga el permiso `productos.credenciales`.
   - Alerta de claves sin rotar o vencidas.

## Modelo de datos

Entidades nuevas. Todas heredan de `ModeloBase` (borrado lógico y auditoría), salvo lo que se indica.

### `Producto` — la hoja de vida
| Campo | Notas |
|---|---|
| `codigo` | `PRD-0001`, generado |
| `nombre`, `descripcion`, `proposito` | Qué es y qué problema resuelve |
| `tipo` | Aplicación web, API / servicio, móvil, integración, datos / BI, infraestructura, otro |
| `ciclo_vida` | `EN_DESARROLLO` · `PRODUCCION` · `SOPORTE` · `DEPRECADO` · `RETIRADO` (vocabulario de Backstage) |
| `criticidad` | Alta / media / baja |
| `area`, `propietario`, `lider_tecnico` | Dueño de negocio y responsable técnico |
| `version_actual`, `fecha_produccion` | |
| `stack` | Lenguajes, frameworks, base de datos (texto o etiquetas) |
| `sla` | Texto: horario de soporte y tiempos de respuesta |

### Relaciones
- **`Proyecto.producto`** (FK, nulo): lo normal es **un producto por proyecto** y así se crea (desde el
  proyecto, un clic). Se deja como llave foránea y no uno a uno para que, si un día una mejora o una
  migración se ejecuta como proyecto aparte, se pueda sumar al mismo producto sin cambiar el modelo.
- **`Cliente`** (catálogo, se parte de cero: no hay lista previa que importar): nombre, NIT, sector,
  contacto de trabajo.
- **`ProductoCliente`**: qué cliente usa el producto, desde cuándo, versión entregada, referencia del
  contrato o licencia, estado (activo, suspendido, finalizado).
- **`Repositorio`**: producto, proveedor, URL, rol (backend, frontend, infraestructura como código,
  documentación), rama de producción, URL del CI/CD.
- **`Instalacion`** (dónde corre): producto, cliente (nulo si es infraestructura propia), ambiente
  (desarrollo, QA, producción, recuperación), **alojamiento** (infraestructura propia, **infraestructura del
  cliente** o nube), proveedor y región, URL, host, versión desplegada, fecha del último despliegue,
  método de despliegue, responsable y cómo se llega (VPN, salto, procedimiento).
- **`Acceso`** (credenciales): instalación, tipo (servidor, base de datos, panel, API, cuenta de servicio),
  usuario, `gestor_secretos` y `referencia`, responsable, `ultima_rotacion`, `vence_en`. El campo
  `secreto_cifrado` guarda la clave cifrada (nivel 2).
- **`DocumentoProducto`**: producto, `tipo` (ver abajo), título, versión, **archivo o enlace** externo
  (Confluence, SharePoint, wiki del repositorio), vigente o no, quién lo revisó y cuándo.
  Reutiliza el almacenamiento, la validación y el versionado del expediente (fase 09).
- **`VersionProducto`** (releases): versión, fecha, notas, proyecto que la produjo.
- **`ContactoProducto`**: quién atiende el producto y cómo escalar (rol, nombre, canal).

### Tipos de documento (lista de verificación de la hoja de vida)

| Tipo | Obligatorio para `PRODUCCION` | Plantilla |
|---|---|---|
| Manual técnico | Sí | Sí |
| Arquitectura de software (arc42 + C4) | Sí | Sí |
| Arquitectura de infraestructura | Sí | Sí |
| Manual de despliegue | Sí | Sí |
| Manual de operación y soporte (runbook) | Sí | Sí |
| Manual de usuario | Recomendado | Sí |
| Registro de decisiones (ADR) | Recomendado | Sí |
| API (OpenAPI) / modelo de datos | Recomendado | No (se enlaza) |
| Plan de pruebas y resultados | Recomendado | No |
| Seguridad / SBOM | Opcional | No |
| Acta de entrega | Recomendado | Sí |

Con esto la hoja de vida muestra un indicador de **completitud** («7 de 9 obligatorios»).

## La historia de horas

No se duplica ningún dato: es una vista calculada sobre las horas **aprobadas** (`RegistroEjecucion`) de
todos los proyectos del producto.

- Línea de tiempo mensual de horas (y costo, solo para quien tenga permiso de verlo), apilada por proyecto
  o por fase.
- Totales: horas planeadas y ejecutadas por proyecto, y su suma como «costo de construcción» del producto.
- Desglose por perfil y por persona.
- Después de la puesta en producción, las horas de **mantenimiento y soporte** se muestran aparte de las
  de construcción.
- Exportable a Excel con el patrón de «Mi trabajo» y la proyección.

## Reglas del ciclo de vida

- Un proyecto **no puede pasar a `CERRADO`** sin un producto asociado y sin los documentos obligatorios, o
  sin que alguien con permiso lo justifique. Se avisa primero y se bloquea después, para no trabar los
  cierres en curso.
- Un producto en `PRODUCCION` o `SOPORTE` debe tener al menos una instalación, un propietario y un contacto
  de soporte.
- Los indicadores `en_produccion` y `en_soporte` de los proyectos se alimentan del ciclo de vida del producto.

## Permisos

Se suman a `permisos_ui` y a los roles existentes:

| Permiso | Quién |
|---|---|
| `productos.ver` | Todos los roles que ven proyectos |
| `productos.crear` / `productos.editar` | `ADMIN`, `PMO`, `LIDER` del producto |
| `productos.borrar` | `ADMIN` |
| `productos.costos` | `ADMIN` y `PMO` (el coordinador de proyectos): ver el costo, no solo las horas |
| `productos.credenciales` | `ADMIN` y quien este designe, por producto |

## Fases de entrega

1. **Catálogo de productos.** Modelos `Producto`, `Cliente`, `ProductoCliente`, `Proyecto.producto`,
   migraciones, permisos, API, y lista y ficha básica en la interfaz. *Prueba:* crear un producto, asociar
   un proyecto y un cliente.
2. **Historia de horas.** Servicio de agregación, gráfica mensual, tablas por proyecto, perfil y persona,
   y Excel. *Prueba:* las horas del producto coinciden con la suma de los registros aprobados de sus proyectos.
3. **Documentación.** `DocumentoProducto` con archivo o enlace, versionado, lista de verificación y
   plantillas descargables (arc42 y C4, despliegue, operación, ADR, acta de entrega) *Prueba:* el indicador
   de completitud cambia al cargar un documento.
4. **Repositorios, versiones e instalaciones.** `Repositorio`, `VersionProducto`, `Instalacion` (incluida la
   infraestructura del cliente) y `ContactoProducto`, con la pestaña de «Dónde está instalado».
5. **Accesos y credenciales.** Nivel 1 (referencias, responsable, rotación y vencimiento) con alertas de
   claves vencidas. Nivel 2 (cifrado en la aplicación): llave en el entorno, campo excluido de la
   bitácora, revelado con motivo y auditoría, y pruebas de que el secreto no sale en ninguna respuesta de la
   API, exportación ni registro de auditoría.
6. **Cierre de proyecto y migración de lo existente.** Regla del cierre (primero aviso, luego bloqueo) y un
   comando que propone un producto por cada proyecto en producción o soporte, para que se revise y se
   complete a mano. Tarjeta del Tablero «productos con documentación incompleta».
7. **Hoja de vida exportable.** PDF de la hoja de vida (con el generador de reportes que ya usa el
   expediente) y, opcionalmente, el `catalog-info.yaml` del producto. El PDF y el Excel nunca llevan secretos.

Cada fase termina con pruebas, el CI en verde y su actualización de `docs/modelo-datos.md` y
`docs/api-contrato.md`, como en las fases anteriores.

## Riesgos

- **Credenciales (alto).** Al guardarlas cifradas aquí, esta aplicación pasa a ser un objetivo de ataque:
  se mitiga con las reglas del nivel 2 y se recomienda adoptar un gestor de secretos más adelante. Hay que rotar de
  inmediato cualquier credencial que ya se haya pegado en un chat o en un documento.
- **Documentos que envejecen.** Se guarda quién revisó cada uno y cuándo, y se avisa de los que no se
  revisan en un año.
- **Datos personales.** Solo contactos de trabajo; acceso por permiso; sin datos que no hagan falta.
- **Carga inicial.** Llenar los productos existentes es trabajo manual: la fase 6 lo facilita, pero no lo
  puede inventar.
- **Almacenamiento.** Los archivos del expediente van al disco del servicio; para muchos manuales puede
  hacer falta un almacenamiento externo. Los enlaces a Confluence o SharePoint aligeran esto.

## Decisiones tomadas

| # | Pregunta | Decisión |
|---|---|---|
| 1 | Credenciales | No hay gestor de secretos: se guardan **referencias y también la clave cifrada** en la aplicación (niveles 1 y 2) |
| 2 | Producto frente a proyecto | **Un producto por proyecto** como flujo normal; el modelo admite sumar más proyectos al mismo producto |
| 3 | Cierre de proyecto | **Avisar primero y bloquear después** |
| 4 | Documentos | **Ambas cosas**: archivo subido o enlace al sitio donde ya viven |
| 5 | Clientes | **Se parte de cero**: no hay lista previa |
| 6 | Costos | Los ven **`ADMIN` y `PMO`** (coordinador de proyectos) |

Las respuestas 1 y 2 eran un «no» a una pregunta con dos opciones; se interpretaron así, y lo que
quede ambiguo se puede cambiar antes de la fase 1 (el punto 2 sin costo; el 1 define si se hace la fase 5
completa).
