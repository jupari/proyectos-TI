from django.db import models


class EstadoProyecto(models.TextChoices):
    BORRADOR = "BORRADOR", "Borrador"
    PLANEACION = "PLANEACION", "Planeación"
    EJECUCION = "EJECUCION", "Ejecución"
    SUSPENDIDO = "SUSPENDIDO", "Suspendido"
    CERRADO = "CERRADO", "Cerrado"
    CANCELADO = "CANCELADO", "Cancelado"
    PRODUCCION_SOPORTE = "PRODUCCION_SOPORTE", "Producción y soporte"


class Prioridad(models.TextChoices):
    BAJA = "BAJA", "Baja"
    MEDIA = "MEDIA", "Media"
    ALTA = "ALTA", "Alta"
    CRITICA = "CRITICA", "Crítica"


class EstadoTarea(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Pendiente"
    EN_PROGRESO = "EN_PROGRESO", "En progreso"
    BLOQUEADA = "BLOQUEADA", "Bloqueada"
    EN_REVISION = "EN_REVISION", "En revisión"
    COMPLETADA = "COMPLETADA", "Completada"
    CANCELADA = "CANCELADA", "Cancelada"


class TipoTarea(models.TextChoices):
    ACTIVIDAD = "ACTIVIDAD", "Actividad"
    TAREA = "TAREA", "Tarea"
    INCIDENCIA = "INCIDENCIA", "Incidencia"
    CAMBIO = "CAMBIO", "Cambio"
    REUNION = "REUNION", "Reunión"
    HISTORIA = "HISTORIA", "Historia de usuario"


class EstadoSprint(models.TextChoices):
    """Mismos tres estados que Jira (`future`, `active`, `closed`)."""

    FUTURO = "FUTURO", "Futuro"
    ACTIVO = "ACTIVO", "Activo"
    CERRADO = "CERRADO", "Cerrado"


class Periodicidad(models.TextChoices):
    DIARIA = "DIARIA", "Diaria"
    SEMANAL = "SEMANAL", "Semanal"
    MENSUAL = "MENSUAL", "Mensual"


class EstadoAprobacion(models.TextChoices):
    BORRADOR = "BORRADOR", "Borrador"
    ENVIADO = "ENVIADO", "Enviado"
    APROBADO = "APROBADO", "Aprobado"
    RECHAZADO = "RECHAZADO", "Rechazado"


class OrigenRegistro(models.TextChoices):
    MANUAL = "MANUAL", "Manual"
    JIRA = "JIRA", "Jira/Tempo"
    TABLERO = "TABLERO", "Tablero"


class OrigenTrabajo(models.TextChoices):
    """Cómo se capturó un `RegistroTrabajo` (fase 17)."""

    TABLERO = "TABLERO", "Tablero"
    CRONOMETRO = "CRONOMETRO", "Cronómetro"


class TipoTablero(models.TextChoices):
    SCRUM = "SCRUM", "Scrum"
    KANBAN = "KANBAN", "Kanban"


class OrigenSprint(models.TextChoices):
    """`JIRA`: lo trae la importación y es de solo lectura. `APLICACION`: creado aquí."""

    APLICACION = "APLICACION", "Aplicación"
    JIRA = "JIRA", "Jira"


class Semaforo(models.TextChoices):
    VERDE = "VERDE", "Verde"
    AMARILLO = "AMARILLO", "Amarillo"
    ROJO = "ROJO", "Rojo"


class CategoriaRubro(models.TextChoices):
    PERSONAL = "PERSONAL", "Personal"
    LICENCIAS = "LICENCIAS", "Licencias"
    INFRAESTRUCTURA = "INFRAESTRUCTURA", "Infraestructura"
    SERVICIOS = "SERVICIOS", "Servicios"
    CAPACITACION = "CAPACITACION", "Capacitación"
    OTROS = "OTROS", "Otros"


class TipoRecurso(models.TextChoices):
    INTERNO = "INTERNO", "Interno"
    CONTRATISTA = "CONTRATISTA", "Contratista"
    PROVEEDOR = "PROVEEDOR", "Proveedor"


class CategoriaDocumento(models.TextChoices):
    ACTA = "ACTA", "Acta"
    INFORME = "INFORME", "Informe"
    CONTRATO = "CONTRATO", "Contrato"
    DISENO = "DISENO", "Diseño"
    EVIDENCIA = "EVIDENCIA", "Evidencia"
    SOPORTE = "SOPORTE", "Soporte"
    OTRO = "OTRO", "Otro"


class TipoEvento(models.TextChoices):
    CREACION = "CREACION", "Creación"
    ACTUALIZACION = "ACTUALIZACION", "Actualización"
    CAMBIO_ESTADO = "CAMBIO_ESTADO", "Cambio de estado"
    APROBACION = "APROBACION", "Aprobación"
    RECHAZO = "RECHAZO", "Rechazo"
    PUBLICACION = "PUBLICACION", "Publicación"
    CARGA_DOCUMENTO = "CARGA_DOCUMENTO", "Carga de documento"
    NUEVA_VERSION = "NUEVA_VERSION", "Nueva versión"
    LOGIN = "LOGIN", "Inicio de sesión"
    ASIGNACION = "ASIGNACION", "Asignación"
    IMPORTACION = "IMPORTACION", "Importación"


class EstadoCompromiso(models.TextChoices):
    ABIERTO = "ABIERTO", "Abierto"
    CUMPLIDO = "CUMPLIDO", "Cumplido"
    VENCIDO = "VENCIDO", "Vencido"
    CANCELADO = "CANCELADO", "Cancelado"


class EstadoHito(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Pendiente"
    CUMPLIDO = "CUMPLIDO", "Cumplido"
    INCUMPLIDO = "INCUMPLIDO", "Incumplido"
    REPROGRAMADO = "REPROGRAMADO", "Reprogramado"


class EstadoEntregable(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Pendiente"
    ENTREGADO = "ENTREGADO", "Entregado"
    APROBADO = "APROBADO", "Aprobado"


class EstadoFase(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Pendiente"
    EN_PROGRESO = "EN_PROGRESO", "En progreso"
    COMPLETADA = "COMPLETADA", "Completada"


class TipoDependencia(models.TextChoices):
    FI = "FI", "Fin–inicio"
    II = "II", "Inicio–inicio"
    FF = "FF", "Fin–fin"
    IF = "IF", "Inicio–fin"


class ProveedorAuth(models.TextChoices):
    LOCAL = "LOCAL", "Local"
    GOOGLE = "GOOGLE", "Google"


class EstadoSeguimiento(models.TextChoices):
    """No está en la lista explícita de fase-01 §1.1; se añade porque
    Seguimiento.estado (modelo-datos.md §7) necesita sus propias opciones y
    ninguna enumeración existente las cubre."""

    BORRADOR = "BORRADOR", "Borrador"
    PUBLICADO = "PUBLICADO", "Publicado"


class TipoProducto(models.TextChoices):
    APLICACION_WEB = "APLICACION_WEB", "Aplicación web"
    API = "API", "API o servicio"
    MOVIL = "MOVIL", "Aplicación móvil"
    INTEGRACION = "INTEGRACION", "Integración"
    DATOS = "DATOS", "Datos o analítica"
    INFRAESTRUCTURA = "INFRAESTRUCTURA", "Infraestructura"
    OTRO = "OTRO", "Otro"


class CicloVidaProducto(models.TextChoices):
    """Vocabulario del catálogo de software de Backstage (`lifecycle`)."""

    EN_DESARROLLO = "EN_DESARROLLO", "En desarrollo"
    PRODUCCION = "PRODUCCION", "En producción"
    SOPORTE = "SOPORTE", "En soporte"
    DEPRECADO = "DEPRECADO", "Deprecado"
    RETIRADO = "RETIRADO", "Retirado"


class CriticidadProducto(models.TextChoices):
    ALTA = "ALTA", "Alta"
    MEDIA = "MEDIA", "Media"
    BAJA = "BAJA", "Baja"


class EstadoProductoCliente(models.TextChoices):
    ACTIVO = "ACTIVO", "Activo"
    SUSPENDIDO = "SUSPENDIDO", "Suspendido"
    FINALIZADO = "FINALIZADO", "Finalizado"


class TipoDocumentoProducto(models.TextChoices):
    """Tipos de la hoja de vida del producto (docs/plan/fase-16-hoja-de-vida-producto.md)."""

    MANUAL_TECNICO = "MANUAL_TECNICO", "Manual técnico"
    ARQUITECTURA_SOFTWARE = "ARQUITECTURA_SOFTWARE", "Arquitectura de software"
    ARQUITECTURA_INFRAESTRUCTURA = "ARQUITECTURA_INFRAESTRUCTURA", "Arquitectura de infraestructura"
    MANUAL_DESPLIEGUE = "MANUAL_DESPLIEGUE", "Manual de despliegue"
    MANUAL_OPERACION = "MANUAL_OPERACION", "Manual de operación y soporte"
    MANUAL_USUARIO = "MANUAL_USUARIO", "Manual de usuario"
    ADR = "ADR", "Decisiones de arquitectura (ADR)"
    API_MODELO_DATOS = "API_MODELO_DATOS", "API y modelo de datos"
    PLAN_PRUEBAS = "PLAN_PRUEBAS", "Plan de pruebas y resultados"
    SEGURIDAD = "SEGURIDAD", "Seguridad y dependencias (SBOM)"
    ACTA_ENTREGA = "ACTA_ENTREGA", "Acta de entrega"
    OTRO = "OTRO", "Otro"


class ProveedorRepositorio(models.TextChoices):
    GITHUB = "GITHUB", "GitHub"
    GITLAB = "GITLAB", "GitLab"
    AZURE_DEVOPS = "AZURE_DEVOPS", "Azure DevOps"
    BITBUCKET = "BITBUCKET", "Bitbucket"
    OTRO = "OTRO", "Otro"


class RolRepositorio(models.TextChoices):
    BACKEND = "BACKEND", "Backend"
    FRONTEND = "FRONTEND", "Frontend"
    MOVIL = "MOVIL", "Móvil"
    INFRAESTRUCTURA = "INFRAESTRUCTURA", "Infraestructura como código"
    DOCUMENTACION = "DOCUMENTACION", "Documentación"
    OTRO = "OTRO", "Otro"


class AmbienteInstalacion(models.TextChoices):
    DESARROLLO = "DESARROLLO", "Desarrollo"
    PRUEBAS = "PRUEBAS", "Pruebas"
    PRODUCCION = "PRODUCCION", "Producción"
    RECUPERACION = "RECUPERACION", "Recuperación"


class AlojamientoInstalacion(models.TextChoices):
    PROPIA = "PROPIA", "Infraestructura propia"
    CLIENTE = "CLIENTE", "Infraestructura del cliente"
    NUBE = "NUBE", "Nube"


class TipoAcceso(models.TextChoices):
    SERVIDOR = "SERVIDOR", "Servidor"
    BASE_DATOS = "BASE_DATOS", "Base de datos"
    PANEL = "PANEL", "Panel de administración"
    API = "API", "API o servicio externo"
    CUENTA_SERVICIO = "CUENTA_SERVICIO", "Cuenta de servicio"
    REPOSITORIO = "REPOSITORIO", "Repositorio o registro de imágenes"
    OTRO = "OTRO", "Otro"
