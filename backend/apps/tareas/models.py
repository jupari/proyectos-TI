from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from apps.core.choices import (
    EstadoSprint,
    EstadoTarea,
    OrigenSprint,
    Prioridad,
    TipoDependencia,
    TipoTablero,
    TipoTarea,
)
from apps.core.models import ModeloBase
from apps.core.validators import validar_porcentaje, validar_positivo
from apps.proyectos.models import FaseProyecto, Proyecto
from apps.recursos.models import Recurso


class Sprint(ModeloBase):
    """Sprint de un proyecto. `origen=JIRA` (fase 14): lo crea la importación y la aplicación
    no lo edita. `origen=APLICACION` (fase 17): se crea, inicia y cierra desde el tablero."""

    proyecto = models.ForeignKey(Proyecto, on_delete=models.CASCADE, related_name="sprints")
    id_jira = models.PositiveIntegerField(null=True, blank=True)
    origen = models.CharField(
        max_length=12, choices=OrigenSprint.choices, default=OrigenSprint.JIRA
    )
    # Horas estimadas comprometidas al iniciar el sprint: base del burndown y la velocidad.
    horas_comprometidas = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    nombre = models.CharField(max_length=200)
    estado = models.CharField(
        max_length=10, choices=EstadoSprint.choices, default=EstadoSprint.FUTURO
    )
    fecha_inicio = models.DateField(null=True, blank=True)
    fecha_fin = models.DateField(null=True, blank=True)
    fecha_cierre = models.DateField(null=True, blank=True)
    meta = models.TextField(blank=True)

    class Meta:
        verbose_name = "sprint"
        verbose_name_plural = "sprints"
        ordering = ["proyecto", "-fecha_inicio", "nombre"]
        constraints = [
            models.UniqueConstraint(fields=["proyecto", "id_jira"], name="sprint_jira_unico"),
            models.CheckConstraint(
                condition=Q(origen=OrigenSprint.APLICACION) | Q(id_jira__isnull=False),
                name="sprint_origen_jira_requiere_id",
            ),
        ]

    def __str__(self):
        return f"{self.proyecto.codigo} — {self.nombre}"


class TableroProyecto(ModeloBase):
    """Configuración del tablero ágil de un proyecto (fase 17). Hay uno por proyecto; se crea
    solo (`servicios.asegurar_tablero`) con las columnas por defecto."""

    proyecto = models.OneToOneField(Proyecto, on_delete=models.CASCADE, related_name="tablero")
    tipo = models.CharField(max_length=10, choices=TipoTablero.choices, default=TipoTablero.KANBAN)
    duracion_sprint_dias = models.PositiveSmallIntegerField(default=14)
    # Horas que equivalen a «1d» al registrar tiempo («1d 2h» = 10 h con 8 h por jornada).
    horas_por_jornada = models.DecimalField(max_digits=4, decimal_places=2, default=8)

    class Meta:
        verbose_name = "tablero de proyecto"
        verbose_name_plural = "tableros de proyecto"
        constraints = [
            models.CheckConstraint(
                condition=Q(duracion_sprint_dias__gte=1) & Q(duracion_sprint_dias__lte=60),
                name="tableroproyecto_duracion_sprint_valida",
            ),
            models.CheckConstraint(
                condition=Q(horas_por_jornada__gte=1) & Q(horas_por_jornada__lte=24),
                name="tableroproyecto_jornada_valida",
            ),
        ]

    def __str__(self):
        return f"{self.proyecto.codigo} — tablero {self.get_tipo_display()}"


class ColumnaTablero(ModeloBase):
    """Columna de un tablero. Cada una equivale a un `EstadoTarea`: varias columnas pueden
    compartir estado (p. ej. «Code review» y «QA» → `EN_REVISION`)."""

    tablero = models.ForeignKey(TableroProyecto, on_delete=models.CASCADE, related_name="columnas")
    nombre = models.CharField(max_length=80)
    orden = models.PositiveIntegerField()
    estado = models.CharField(max_length=15, choices=EstadoTarea.choices)
    limite_wip = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        verbose_name = "columna de tablero"
        verbose_name_plural = "columnas de tablero"
        ordering = ["tablero", "orden"]
        constraints = [
            models.UniqueConstraint(
                fields=["tablero", "nombre"],
                condition=Q(activo=True),
                name="columnatablero_nombre_unico",
            ),
            models.UniqueConstraint(
                fields=["tablero", "orden"],
                condition=Q(activo=True),
                name="columnatablero_orden_unico",
            ),
            models.CheckConstraint(
                condition=Q(limite_wip__isnull=True) | Q(limite_wip__gt=0),
                name="columnatablero_wip_positivo",
            ),
        ]

    def __str__(self):
        return f"{self.tablero.proyecto.codigo} — {self.nombre}"


class Tarea(ModeloBase):
    proyecto = models.ForeignKey(Proyecto, on_delete=models.CASCADE, related_name="tareas")
    fase = models.ForeignKey(
        FaseProyecto, null=True, blank=True, on_delete=models.SET_NULL, related_name="tareas"
    )
    tarea_padre = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.CASCADE, related_name="subtareas"
    )
    codigo = models.CharField(max_length=30)
    nombre = models.CharField(max_length=250)
    descripcion = models.TextField(blank=True)
    tipo = models.CharField(max_length=20, choices=TipoTarea.choices, default=TipoTarea.TAREA)
    estado = models.CharField(
        max_length=20, choices=EstadoTarea.choices, default=EstadoTarea.PENDIENTE
    )
    prioridad = models.CharField(max_length=10, choices=Prioridad.choices, default=Prioridad.MEDIA)
    responsable = models.ForeignKey(
        Recurso, null=True, blank=True, on_delete=models.SET_NULL, related_name="tareas"
    )
    fecha_inicio_plan = models.DateField()
    fecha_fin_plan = models.DateField()
    fecha_inicio_real = models.DateField(null=True, blank=True)
    fecha_fin_real = models.DateField(null=True, blank=True)
    horas_estimadas = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[validar_positivo]
    )
    horas_ejecutadas = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, editable=False
    )
    avance = models.DecimalField(
        max_digits=5, decimal_places=2, default=0, validators=[validar_porcentaje]
    )
    orden = models.PositiveIntegerField(default=0)
    creada_durante_ejecucion = models.BooleanField(default=False)
    motivo_creacion = models.TextField(blank=True)
    clave_jira = models.CharField(max_length=30, null=True, blank=True, unique=True)
    # Tablero ágil (fase 17): columna actual y tiempo que falta según quien trabaja la tarea.
    columna = models.ForeignKey(
        ColumnaTablero, null=True, blank=True, on_delete=models.SET_NULL, related_name="tareas"
    )
    horas_restantes = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    # Posición de la tarjeta dentro de su columna del tablero (fase 17).
    orden_tablero = models.PositiveIntegerField(default=0)
    # Datos que llegan de Jira (fase 14); la aplicación no los edita.
    sprint = models.ForeignKey(
        Sprint, null=True, blank=True, on_delete=models.SET_NULL, related_name="tareas"
    )
    # Horas que el equipo registró en Jira sobre esta incidencia (`timespent`). Es solo
    # de consulta: `horas_ejecutadas` sigue siendo lo aprobado en la aplicación.
    horas_jira = models.DecimalField(max_digits=10, decimal_places=2, default=0, editable=False)
    epica_clave = models.CharField(max_length=30, blank=True, default="")
    epica_nombre = models.CharField(max_length=250, blank=True, default="")

    class Meta:
        verbose_name = "tarea"
        verbose_name_plural = "tareas"
        ordering = ["proyecto", "orden"]
        constraints = [
            models.UniqueConstraint(fields=["proyecto", "codigo"], name="tarea_codigo_unico"),
        ]
        indexes = [
            models.Index(fields=["proyecto", "estado"]),
            models.Index(fields=["responsable", "estado"]),
        ]

    def __str__(self):
        return f"{self.codigo} — {self.nombre}"


class DependenciaTarea(ModeloBase):
    tarea_origen = models.ForeignKey(
        Tarea, on_delete=models.CASCADE, related_name="dependencias_salientes"
    )
    tarea_destino = models.ForeignKey(
        Tarea, on_delete=models.CASCADE, related_name="dependencias_entrantes"
    )
    tipo = models.CharField(max_length=10, choices=TipoDependencia.choices)
    dias_desfase = models.IntegerField(default=0)

    class Meta:
        verbose_name = "dependencia de tarea"
        verbose_name_plural = "dependencias de tarea"
        ordering = ["tarea_origen", "tarea_destino"]
        constraints = [
            models.UniqueConstraint(
                fields=["tarea_origen", "tarea_destino"], name="dependenciatarea_par_unico"
            ),
            models.CheckConstraint(
                condition=~Q(tarea_origen=models.F("tarea_destino")),
                name="dependenciatarea_no_autodependencia",
            ),
        ]

    def __str__(self):
        return f"{self.tarea_origen.codigo} → {self.tarea_destino.codigo} ({self.tipo})"


class ComentarioTarea(ModeloBase):
    """Comentario sobre una tarea (fase 17). El autor es `creado_por`."""

    tarea = models.ForeignKey(Tarea, on_delete=models.CASCADE, related_name="comentarios")
    texto = models.TextField()
    editado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "comentario de tarea"
        verbose_name_plural = "comentarios de tarea"
        ordering = ["tarea", "creado_en"]
        indexes = [models.Index(fields=["tarea", "creado_en"])]

    def __str__(self):
        return f"{self.tarea.codigo}: {self.texto[:40]}"
