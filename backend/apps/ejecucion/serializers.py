from rest_framework import serializers

from apps.core.choices import OrigenTrabajo

from .models import GastoEjecutado, RegistroEjecucion, RegistroTrabajo
from .services import (
    preparar_registro,
    validar_rango_proyecto,
    validar_rubro,
    validar_solapamiento,
    validar_tarea,
    validar_topes,
)


class RegistroEjecucionSerializer(serializers.ModelSerializer):
    """`registrado_por` siempre lo fija `create()` con el usuario de la
    petición (nunca el cliente); `periodo_fin`, `valor_hora_aplicado` y
    `costo` los resuelve `preparar_registro` (servicio), no el cliente."""

    proyecto_codigo = serializers.CharField(source="proyecto.codigo", read_only=True)
    proyecto_nombre = serializers.CharField(source="proyecto.nombre", read_only=True)
    tarea_codigo = serializers.CharField(source="tarea.codigo", read_only=True, default=None)
    recurso_nombre = serializers.CharField(source="recurso.nombre", read_only=True)
    registrado_por_nombre = serializers.SerializerMethodField()
    aprobado_por_nombre = serializers.SerializerMethodField()
    trabajos = serializers.SerializerMethodField()
    posible_duplicado = serializers.SerializerMethodField()

    class Meta:
        model = RegistroEjecucion
        fields = [
            "id",
            "proyecto",
            "proyecto_codigo",
            "proyecto_nombre",
            "tarea",
            "tarea_codigo",
            "recurso",
            "recurso_nombre",
            "periodicidad",
            "periodo_inicio",
            "periodo_fin",
            "horas",
            "valor_hora_aplicado",
            "costo",
            "descripcion",
            "estado_aprobacion",
            "motivo_rechazo",
            "aprobado_por",
            "aprobado_por_nombre",
            "aprobado_en",
            "registrado_por",
            "registrado_por_nombre",
            "origen",
            "activo",
            "trabajos",
            "posible_duplicado",
        ]
        read_only_fields = [
            "id",
            "periodo_fin",
            "valor_hora_aplicado",
            "costo",
            "estado_aprobacion",
            "motivo_rechazo",
            "aprobado_por",
            "aprobado_en",
            "registrado_por",
            "origen",
        ]

    def get_registrado_por_nombre(self, obj) -> str | None:
        return obj.registrado_por.nombre_completo if obj.registrado_por else None

    def get_trabajos(self, obj) -> list[dict]:
        """Detalle del tiempo registrado en las tareas que compone un consolidado del tablero."""
        trabajos = getattr(obj, "trabajos_activos", None)
        if trabajos is None:
            trabajos = obj.trabajos.filter(activo=True).order_by("fecha", "creado_en")
        return [
            {
                "id": str(t.id),
                "fecha": t.fecha.isoformat(),
                "horas": str(t.horas),
                "comentario": t.comentario,
                "hora_inicio": t.hora_inicio.isoformat() if t.hora_inicio else None,
            }
            for t in trabajos
        ]

    def get_posible_duplicado(self, obj) -> bool:
        """`True` si el mismo recurso tiene, sobre la misma tarea y fechas, horas del tablero y
        de Jira/Tempo a la vez (se calcula en el queryset de la vista)."""
        return bool(getattr(obj, "posible_duplicado", False))

    def get_aprobado_por_nombre(self, obj) -> str | None:
        return obj.aprobado_por.nombre_completo if obj.aprobado_por else None

    def create(self, validated_data):
        request = self.context.get("request")
        usuario = getattr(request, "user", None) if request else None

        instancia = RegistroEjecucion(**validated_data, registrado_por=usuario)
        preparar_registro(instancia)
        validar_rango_proyecto(instancia)
        validar_tarea(instancia)
        validar_solapamiento(instancia)
        self.advertencias = validar_topes(instancia)
        instancia.save()
        return instancia

    def update(self, instance, validated_data):
        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)
        preparar_registro(instance)
        validar_rango_proyecto(instance)
        validar_tarea(instance)
        validar_solapamiento(instance)
        self.advertencias = validar_topes(instance)
        instance.save()
        return instance


class GastoEjecutadoSerializer(serializers.ModelSerializer):
    proyecto_codigo = serializers.CharField(source="proyecto.codigo", read_only=True)
    rubro_descripcion = serializers.CharField(source="rubro.descripcion", read_only=True)
    aprobado_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = GastoEjecutado
        fields = [
            "id",
            "proyecto",
            "proyecto_codigo",
            "rubro",
            "rubro_descripcion",
            "fecha",
            "monto",
            "proveedor",
            "numero_documento",
            "descripcion",
            "estado_aprobacion",
            "aprobado_por",
            "aprobado_por_nombre",
            "aprobado_en",
            "activo",
        ]
        read_only_fields = ["id", "estado_aprobacion", "aprobado_por", "aprobado_en"]

    def get_aprobado_por_nombre(self, obj) -> str | None:
        return obj.aprobado_por.nombre_completo if obj.aprobado_por else None

    def create(self, validated_data):
        instancia = GastoEjecutado(**validated_data)
        validar_rubro(instancia)
        instancia.save()
        return instancia

    def update(self, instance, validated_data):
        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)
        validar_rubro(instance)
        instance.save()
        return instance


class RegistroTrabajoSerializer(serializers.ModelSerializer):
    """Lectura de un «log work» del tablero (fase 17)."""

    tarea_codigo = serializers.CharField(source="tarea.codigo", read_only=True)
    tarea_nombre = serializers.CharField(source="tarea.nombre", read_only=True)
    proyecto = serializers.UUIDField(source="tarea.proyecto_id", read_only=True)
    proyecto_codigo = serializers.CharField(source="tarea.proyecto.codigo", read_only=True)
    recurso_nombre = serializers.CharField(source="recurso.nombre", read_only=True)
    estado_aprobacion = serializers.SerializerMethodField()
    motivo_rechazo = serializers.SerializerMethodField()
    editable = serializers.SerializerMethodField()

    class Meta:
        model = RegistroTrabajo
        fields = [
            "id",
            "tarea",
            "tarea_codigo",
            "tarea_nombre",
            "proyecto",
            "proyecto_codigo",
            "recurso",
            "recurso_nombre",
            "fecha",
            "horas",
            "comentario",
            "hora_inicio",
            "origen",
            "registro",
            "estado_aprobacion",
            "motivo_rechazo",
            "editable",
        ]
        read_only_fields = fields

    def get_estado_aprobacion(self, obj) -> str:
        from .trabajo import estado_del_trabajo

        return estado_del_trabajo(obj)

    def get_motivo_rechazo(self, obj) -> str:
        return obj.registro.motivo_rechazo if obj.registro_id else ""

    def get_editable(self, obj) -> bool:
        from .trabajo import trabajo_editable

        return trabajo_editable(obj)


class RegistroTrabajoEntradaSerializer(serializers.Serializer):
    """Datos que envía el cliente al registrar tiempo. El recurso es opcional: quien tiene rol
    RECURSO siempre registra a su nombre."""

    tarea = serializers.UUIDField()
    fecha = serializers.DateField()
    horas = serializers.DecimalField(max_digits=5, decimal_places=2)
    comentario = serializers.CharField(required=False, allow_blank=True, default="")
    hora_inicio = serializers.TimeField(required=False, allow_null=True, default=None)
    horas_restantes = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, allow_null=True, default=None
    )
    recurso = serializers.UUIDField(required=False, allow_null=True, default=None)
    origen = serializers.ChoiceField(choices=OrigenTrabajo.choices, default=OrigenTrabajo.TABLERO)


class RegistroTrabajoCambioSerializer(serializers.Serializer):
    horas = serializers.DecimalField(max_digits=5, decimal_places=2, required=False)
    comentario = serializers.CharField(required=False, allow_blank=True)
    hora_inicio = serializers.TimeField(required=False, allow_null=True)
    horas_restantes = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, allow_null=True
    )


class EnviarTrabajosSerializer(serializers.Serializer):
    desde = serializers.DateField(required=False, allow_null=True)
    hasta = serializers.DateField(required=False, allow_null=True)
    proyecto = serializers.UUIDField(required=False, allow_null=True)
