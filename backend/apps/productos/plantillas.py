# ruff: noqa: E501 (texto de las plantillas: se lee en prosa, no se parte por ancho)
"""Plantillas descargables de la documentación del producto (docs/plan/fase-16).

Siguen estándares conocidos en vez de un formato propio: **arc42** y el **modelo C4** para la
arquitectura de software, **runbook** para despliegue y operación, **ADR** (Michael Nygard) para las
decisiones y **Diátaxis** para separar guía práctica, referencia y explicación. Son Markdown con los datos
del producto ya rellenos; el resto lo completa quien las use.

Ninguna plantilla pide ni debe contener claves: solo dónde vive cada una (ver el plan, «Decisión
central: las credenciales»)."""

from apps.core.choices import TipoDocumentoProducto as Tipo

AVISO_SECRETOS = (
    "> **No escriba aquí claves, contraseñas, tokens ni cadenas de conexión con credenciales.** "
    "Indique solo *dónde* están (el nombre del elemento en el gestor de contraseñas del equipo) "
    "y quién las maneja.\n"
)

_ENCABEZADO = """# [[titulo]]

| | |
|---|---|
| **Producto** | [[codigo]] — [[nombre]] |
| **Versión del documento** | 1.0 |
| **Versión del producto** | [[version]] |
| **Propietario** | [[propietario]] |
| **Líder técnico** | [[lider]] |
| **Fecha** | [[fecha]] |
| **Estado** | Borrador |

"""

_MANUAL_TECNICO = """## 1. Qué es el producto
[[proposito]]

## 2. Tecnologías
[[stack]]

## 3. Estructura del código
- Repositorios y qué contiene cada uno.
- Carpetas principales y su responsabilidad.

## 4. Puesta en marcha para desarrollo
1. Requisitos previos (versiones de lenguaje, base de datos, herramientas).
2. Cómo clonar, instalar dependencias y configurar las variables de entorno (**nombres** de las
   variables, nunca sus valores).
3. Cómo arrancar el producto y cómo correr las pruebas.

## 5. Configuración
Tabla de variables de entorno: nombre, para qué sirve, ejemplo no sensible, obligatoria sí/no.

## 6. Modelo de datos
Entidades principales y sus relaciones (diagrama o enlace a él).

## 7. Interfaces e integraciones
APIs que expone y servicios externos que consume.

## 8. Convenciones
Estilo de código, ramas, mensajes de commit, revisión de cambios.

## 9. Problemas conocidos y deuda técnica

## 10. Glosario
"""

_ARQUITECTURA_SOFTWARE = """Estructura de **arc42** (resumida) con los niveles del **modelo C4**.

## 1. Introducción y objetivos
- Qué problema resuelve y para quién: [[proposito]]
- Requisitos de calidad más importantes (rendimiento, disponibilidad, seguridad…), en orden de prioridad.
- Interesados: quién espera qué de la solución.

## 2. Restricciones
Técnicas (plataforma, lenguajes obligatorios), organizativas y normativas.

## 3. Contexto y alcance — C4 nivel 1 (contexto)
Diagrama del producto con las personas y los sistemas externos con los que habla.

## 4. Estrategia de solución
Las decisiones de fondo en pocas líneas (detalle en los ADR).

## 5. Vista de bloques — C4 niveles 2 y 3 (contenedores y componentes)
- Contenedores: aplicación web, API, base de datos, colas… y cómo se comunican.
- Componentes de cada contenedor y su responsabilidad.

## 6. Vista de ejecución
Los 2 o 3 flujos más importantes, paso a paso (por ejemplo, inicio de sesión, el proceso central del negocio).

## 7. Vista de despliegue
Dónde corre cada contenedor (ver «Arquitectura de infraestructura»).

## 8. Conceptos transversales
Seguridad, manejo de errores, registro de eventos, internacionalización, persistencia.

## 9. Decisiones de arquitectura
Lista de ADR con su estado.

## 10. Requisitos de calidad
Escenarios concretos y medibles (por ejemplo, «el 95 % de las consultas responde en menos de 2 s»).

## 11. Riesgos y deuda técnica

## 12. Glosario
"""

_ARQUITECTURA_INFRAESTRUCTURA = (
    """"""
    + AVISO_SECRETOS
    + """
## 1. Resumen
Dónde corre el producto y quién administra cada parte.

## 2. Diagrama de infraestructura
Servidores, red, balanceadores, base de datos, almacenamiento y servicios de nube, con sus conexiones.

## 3. Ambientes
| Ambiente | Dónde está | Quién lo administra | URL | Versión desplegada |
|---|---|---|---|---|
| Desarrollo | | | | |
| Pruebas | | | | |
| Producción | | | | |
| Recuperación | | | | |

## 4. Infraestructura del cliente
Si el producto corre en infraestructura de un cliente: quién la administra, cómo se accede (VPN, servidor
de salto, ventanas de mantenimiento) y qué responsabilidades tiene cada parte.

## 5. Red y seguridad
Puertos abiertos, dominios y certificados (y su vencimiento), reglas de firewall, segmentación.

## 6. Datos
Bases de datos (motor y versión), almacenamiento de archivos, respaldos (frecuencia, retención, dónde),
prueba de restauración y fecha de la última.

## 7. Capacidad y costos
Tamaño actual, límites conocidos y costo mensual aproximado.

## 8. Continuidad
Objetivo de tiempo de recuperación (RTO) y de punto de recuperación (RPO), y cómo se recupera el servicio.

## 9. Accesos
Para cada acceso: sistema, usuario de servicio, **dónde vive la clave** y responsable.
"""
)

_MANUAL_DESPLIEGUE = (
    """"""
    + AVISO_SECRETOS
    + """
Guía de **runbook**: alguien que no construyó el producto debe poder desplegarlo siguiéndola.

## 1. Antes de empezar
- Quién autoriza un despliegue y en qué horario.
- Requisitos y accesos necesarios (solo nombres, no valores).
- Cómo avisar a los usuarios.

## 2. Artefactos
De dónde sale lo que se despliega (repositorio, rama, etiqueta de versión, imagen de contenedor).

## 3. Procedimiento de despliegue
1. Respaldo previo (qué se respalda y cómo comprobarlo).
2. Pasos numerados, con el comando o la acción exacta.
3. Migraciones de base de datos: cómo se aplican y cuánto tardan.
4. Cambios de configuración.

## 4. Verificación
Lista de comprobaciones que confirman que quedó bien (URL de salud, un flujo de prueba, revisión de registros).

## 5. Reversa
Cuándo se decide volver atrás y los pasos exactos, incluida la base de datos.

## 6. Despliegue en infraestructura del cliente
Particularidades: ventanas, aprobaciones del cliente, acceso, evidencias que se le entregan.

## 7. Historial de despliegues
| Fecha | Versión | Ambiente | Responsable | Resultado |
|---|---|---|---|---|
"""
)

_MANUAL_OPERACION = (
    """"""
    + AVISO_SECRETOS
    + """
Guía de **runbook** de operación y soporte.

## 1. Soporte
- Horario y nivel de servicio: [[sla]]
- Contactos y escalamiento: primer nivel, segundo nivel, responsable del producto.

## 2. Monitoreo
Qué se vigila, con qué herramienta, y qué alertas existen (y a quién llegan).

## 3. Tareas periódicas
Respaldos, renovación de certificados, rotación de claves, limpieza de datos: qué, cada cuánto, quién.

## 4. Incidentes frecuentes
Para cada uno: síntoma, causa probable, cómo se diagnostica y cómo se resuelve.

## 5. Clasificación de incidentes
Severidad 1 a 4, tiempos de respuesta y de resolución.

## 6. Recuperación ante desastres
Cómo se restaura el servicio y los datos; cuándo se hizo la última prueba.

## 7. Cambios y mantenimiento
Cómo se solicita un cambio, cómo se aprueba y cómo se comunica.

## 8. Accesos
Quién tiene acceso a qué y dónde vive cada clave (solo la ubicación).
"""
)

_MANUAL_USUARIO = """## 1. Para quién es
Perfiles de usuario y qué hace cada uno.

## 2. Primeros pasos
Cómo ingresar, recuperar la clave y navegar la aplicación.

## 3. Guías por tarea
Para cada tarea frecuente: objetivo, pasos numerados con capturas y resultado esperado.

## 4. Referencia de pantallas y campos

## 5. Preguntas frecuentes y mensajes de error

## 6. Dónde pedir ayuda
[[sla]]
"""

_ADR = """# ADR-001: [Decisión en una frase]

Registro de decisión de arquitectura (formato de Michael Nygard). Un ADR por decisión; no se edita
una decisión vieja: se escribe otra que la reemplace.

| | |
|---|---|
| **Producto** | [[codigo]] — [[nombre]] |
| **Estado** | Propuesta · Aceptada · Reemplazada por ADR-NNN · Rechazada |
| **Fecha** | [[fecha]] |
| **Decide** | |

## Contexto
La situación y las fuerzas en juego: qué obliga a decidir y qué restricciones hay.

## Decisión
Lo que se decide, en voz activa: «Usaremos…».

## Alternativas consideradas
Qué otras opciones se evaluaron y por qué se descartaron.

## Consecuencias
Lo que se vuelve más fácil y lo que se vuelve más difícil; riesgos y deuda que se acepta.
"""

_ACTA_ENTREGA = """## 1. Datos de la entrega
| | |
|---|---|
| **Cliente / área receptora** | |
| **Representante que recibe** | |
| **Representante que entrega** | |
| **Fecha de entrega** | [[fecha]] |
| **Versión entregada** | [[version]] |
| **Proyecto** | |

## 2. Alcance entregado
Lista de lo entregado (funcionalidades, módulos, integraciones).

## 3. Pendientes y excepciones
Lo acordado que queda fuera o para después, con fecha y responsable.

## 4. Documentación entregada
Marque lo que se entrega: manual técnico, arquitectura de software, arquitectura de infraestructura, manual
de despliegue, manual de operación y soporte, manual de usuario.

## 5. Accesos y propiedad
Qué accesos se entregan y a quién (solo la ubicación de las claves, no su valor), repositorios y propiedad
del código.

## 6. Garantía y soporte
Periodo de garantía, niveles de servicio y contactos de soporte.

## 7. Pruebas y aceptación
Resultado de las pruebas de aceptación y observaciones.

## 8. Firmas
| Nombre | Cargo | Firma | Fecha |
|---|---|---|---|
"""

# tipo -> (título del documento, cuerpo, nombre del archivo)
PLANTILLAS = {
    Tipo.MANUAL_TECNICO: ("Manual técnico", _MANUAL_TECNICO, "manual-tecnico"),
    Tipo.ARQUITECTURA_SOFTWARE: (
        "Arquitectura de software",
        _ARQUITECTURA_SOFTWARE,
        "arquitectura-de-software",
    ),
    Tipo.ARQUITECTURA_INFRAESTRUCTURA: (
        "Arquitectura de infraestructura",
        _ARQUITECTURA_INFRAESTRUCTURA,
        "arquitectura-de-infraestructura",
    ),
    Tipo.MANUAL_DESPLIEGUE: ("Manual de despliegue", _MANUAL_DESPLIEGUE, "manual-de-despliegue"),
    Tipo.MANUAL_OPERACION: (
        "Manual de operación y soporte",
        _MANUAL_OPERACION,
        "manual-de-operacion-y-soporte",
    ),
    Tipo.MANUAL_USUARIO: ("Manual de usuario", _MANUAL_USUARIO, "manual-de-usuario"),
    Tipo.ADR: ("Decisión de arquitectura", _ADR, "adr-001"),
    Tipo.ACTA_ENTREGA: ("Acta de entrega", _ACTA_ENTREGA, "acta-de-entrega"),
}


def tiene_plantilla(tipo):
    return tipo in PLANTILLAS


def _nombre_de(usuario):
    return usuario.nombre_completo if usuario else "—"


def generar_plantilla(tipo, producto, hoy):
    """`(nombre_de_archivo, texto_markdown)` con los datos del producto ya puestos."""
    titulo, cuerpo, archivo = PLANTILLAS[tipo]
    texto = cuerpo if tipo == Tipo.ADR else _ENCABEZADO + cuerpo
    valores = {
        "[[titulo]]": titulo,
        "[[codigo]]": producto.codigo,
        "[[nombre]]": producto.nombre,
        "[[version]]": producto.version_actual or "—",
        "[[propietario]]": _nombre_de(producto.propietario),
        "[[lider]]": _nombre_de(producto.lider_tecnico),
        "[[fecha]]": hoy.isoformat(),
        "[[proposito]]": producto.proposito or "_Describa qué problema resuelve y para quién._",
        "[[stack]]": producto.stack or "_Lenguajes, frameworks y base de datos._",
        "[[sla]]": producto.sla or "_Horario de soporte y tiempos de respuesta._",
    }
    for marca, valor in valores.items():
        texto = texto.replace(marca, valor)
    return f"{archivo}-{producto.codigo}.md", texto
