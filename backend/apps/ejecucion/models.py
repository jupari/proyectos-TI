from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.choices import EstadoAprobacion, OrigenRegistro, OrigenTrabajo, Periodicidad
from apps.core.models import ModeloBase
from apps.core.validators import validar_positivo
from apps.proyectos.models import Proyecto, RubroPresupuesto
from apps.recursos.models import Recurso
from apps.tareas.models import Tarea


class RegistroEjecucion(ModeloBase):
    proyecto = models.ForeignKey(
        Proyecto, on_delete=models.CASCADE, related_name="registros_ejecucion"
    )
    tarea = models.ForeignKey(
        Tarea, null=True, blank=True, on_delete=models.SET_NULL, related_name="registros_ejecucion"
    )
    recurso = models.ForeignKey(
        Recurso, on_delete=models.CASCADE, related_name="registros_ejecucion"
    )
    periodicidad = models.CharField(max_length=10, choices=Periodicidad.choices)
    periodo_inicio = models.DateField()
    periodo_fin = models.DateField()
    horas = models.DecimalField(max_digits=10, decimal_places=2, validators=[validar_positivo])
    valor_hora_aplicado = models.DecimalField(max_digits=18, decimal_places=2, editable=False)
    costo = models.DecimalField(max_digits=18, decimal_places=2, editable=False)
    descripcion = models.TextField(blank=True)
    estado_aprobacion = models.CharField(
        max_length=10, choices=EstadoAprobacion.choices, default=EstadoAprobacion.BORRADOR
    )
    motivo_rechazo = models.TextField(blank=True)
    aprobado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="registros_ejecucion_aprobados",
    )
    aprobado_en = models.DateTimeField(null=True, blank=True)
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="registros_ejecucion_registrados",
    )
    origen = models.CharField(
        max_length=10, choices=OrigenRegistro.choices, default=OrigenRegistro.MANUAL
    )
    id_externo = models.CharField(max_length=100, null=True, blank=True)  # noqa: DJ001

    class Meta:
        verbose_name = "registro de ejecución"
        verbose_name_plural = "registros de ejecución"
        ordering = ["-periodo_inicio"]
        constraints = [
            # Solo impide duplicar registros que siguen abiertos: un día ya aprobado admite más
            # tiempo (fase 17), que se registra aparte y se aprueba aparte.
            models.UniqueConstraint(
                fields=["recurso", "proyecto", "tarea", "periodicidad", "periodo_inicio"],
                condition=~Q(estado_aprobacion=EstadoAprobacion.APROBADO),
                name="registroejecucion_unico",
            ),
            models.CheckConstraint(
                condition=Q(horas__gt=0), name="registroejecucion_horas_positivas"
            ),
            models.CheckConstraint(
                condition=Q(periodo_fin__gte=models.F("periodo_inicio")),
                name="registroejecucion_fin_despues_de_inicio",
            ),
            models.UniqueConstraint(
                fields=["origen", "id_externo"],
                condition=Q(id_externo__isnull=False),
                name="registroejecucion_origen_id_externo_unico",
            ),
        ]
        indexes = [
            models.Index(fields=["proyecto", "periodo_inicio"]),
            models.Index(fields=["recurso", "periodo_inicio"]),
            models.Index(fields=["estado_aprobacion"]),
        ]

    def __str__(self):
        return f"{self.recurso.nombre} — {self.periodo_inicio} ({self.horas} h)"

    def save(self, *args, **kwargs):
        self.costo = self.horas * self.valor_hora_aplicado
        super().save(*args, **kwargs)


class RegistroTrabajo(ModeloBase):
    """Tiempo que un recurso dedicó a una tarea un día concreto («log work» de Jira, fase 17).

    Es el detalle; lo que se aprueba y costea es el `RegistroEjecucion` diario en el que se
    consolida (`registro`)."""

    tarea = models.ForeignKey(Tarea, on_delete=models.CASCADE, related_name="registros_trabajo")
    recurso = models.ForeignKey(
        Recurso, on_delete=models.CASCADE, related_name="registros_trabajo"
    )
    fecha = models.DateField()
    horas = models.DecimalField(max_digits=5, decimal_places=2, validators=[validar_positivo])
    comentario = models.TextField(blank=True)
    hora_inicio = models.TimeField(null=True, blank=True)
    origen = models.CharField(
        max_length=12, choices=OrigenTrabajo.choices, default=OrigenTrabajo.TABLERO
    )
    registro = models.ForeignKey(
        RegistroEjecucion,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="trabajos",
    )

    class Meta:
        verbose_name = "registro de trabajo"
        verbose_name_plural = "registros de trabajo"
        ordering = ["-fecha", "-creado_en"]
        constraints = [
            models.CheckConstraint(
                condition=Q(horas__gt=0) & Q(horas__lte=24),
                name="registrotrabajo_horas_validas",
            ),
        ]
        indexes = [
            models.Index(fields=["recurso", "fecha"]),
            models.Index(fields=["tarea", "fecha"]),
        ]

    def __str__(self):
        return f"{self.recurso.nombre} — {self.tarea.codigo} {self.fecha} ({self.horas} h)"


class CronometroTrabajo(ModeloBase):
    """Cronómetro en marcha de un recurso sobre una tarea (fase 17, fase 10).

    Hay uno solo por recurso. Vive en el servidor para que sobreviva a recargar la página o
    cambiar de equipo; al detenerlo se borra y el tiempo medido pasa al formulario de registro."""

    recurso = models.OneToOneField(Recurso, on_delete=models.CASCADE, related_name="cronometro")
    tarea = models.ForeignKey(Tarea, on_delete=models.CASCADE, related_name="cronometros")
    iniciado_en = models.DateTimeField()

    class Meta:
        verbose_name = "cronómetro de trabajo"
        verbose_name_plural = "cronómetros de trabajo"

    def __str__(self):
        return f"{self.recurso.nombre} — {self.tarea.codigo} desde {self.iniciado_en:%H:%M}"


class GastoEjecutado(ModeloBase):
    proyecto = models.ForeignKey(
        Proyecto, on_delete=models.CASCADE, related_name="gastos_ejecutados"
    )
    rubro = models.ForeignKey(
        RubroPresupuesto, on_delete=models.CASCADE, related_name="gastos_ejecutados"
    )
    fecha = models.DateField()
    monto = models.DecimalField(max_digits=18, decimal_places=2, validators=[validar_positivo])
    proveedor = models.CharField(max_length=200, blank=True)
    numero_documento = models.CharField(max_length=60, blank=True)
    descripcion = models.TextField(blank=True)
    estado_aprobacion = models.CharField(
        max_length=10, choices=EstadoAprobacion.choices, default=EstadoAprobacion.BORRADOR
    )
    aprobado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="gastos_ejecutados_aprobados",
    )
    aprobado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "gasto ejecutado"
        verbose_name_plural = "gastos ejecutados"
        ordering = ["-fecha"]

    def __str__(self):
        return f"{self.proyecto.codigo} — {self.rubro.descripcion}: {self.monto}"


class ConfiguracionImportacionJira(models.Model):
    """Fila única (singleton, `pk=1`): interruptor global de la importación de
    horas desde Jira/Tempo (docs/modelo-datos.md §6, fase 12). No hereda de
    `ModeloBase`: no tiene dueño, ni borrado lógico, ni auditoría de quién la
    creó; solo existe para guardar esta única bandera."""

    auto_aprobar_importados = models.BooleanField(default=False)

    class Meta:
        verbose_name = "configuración de importación de Jira"
        verbose_name_plural = "configuración de importación de Jira"

    def __str__(self):
        return "Configuración de importación de Jira/Tempo"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def obtener(cls):
        instancia, _ = cls.objects.get_or_create(pk=1)
        return instancia
