"""Registro de actividades y tiempos del tablero (docs/plan/fase-17-*.md).

Cada `RegistroTrabajo` es un «log work»: horas que un recurso dedicó a una tarea un día. Lo que
se aprueba y se costea es el `RegistroEjecucion` DIARIO en el que se consolidan (`origen=TABLERO`),
así que el costo, la aprobación, `Tarea.horas_ejecutadas`, el SPI/CPI y el semáforo funcionan
sin cambios.

Reglas de consolidación para un mismo (recurso, tarea, día):

* El tiempo nuevo se suma al registro consolidado **abierto** (borrador o rechazado).
* Si el día ya estaba **aprobado**, el tiempo nuevo va en otro consolidado, que se aprueba aparte.
* Si el consolidado abierto ya está **enviado** a aprobación no se toca: hay que esperar a que se
  apruebe o se rechace (cambiar horas bajo revisión dejaría al aprobador viendo otra cosa).
"""

from decimal import Decimal
from types import SimpleNamespace

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.core.choices import (
    EstadoAprobacion,
    EstadoProyecto,
    EstadoTarea,
    OrigenRegistro,
    OrigenTrabajo,
    Periodicidad,
)
from apps.core.exceptions import ErrorConflicto, ErrorReglaNegocio
from apps.recursos.services import valor_hora_vigente
from apps.tareas.services import cambiar_estado_tarea

from .models import RegistroEjecucion, RegistroTrabajo
from .services import enviar, validar_rango_proyecto

CERO = Decimal("0")
TOPE_DIARIO = Decimal("24")
ESTADOS_ABIERTOS = (EstadoAprobacion.BORRADOR, EstadoAprobacion.RECHAZADO)
ESTADOS_PROYECTO_SIN_TIEMPO = (EstadoProyecto.CERRADO, EstadoProyecto.CANCELADO)


def _decimal(valor, campo):
    try:
        return Decimal(str(valor))
    except Exception:
        raise ValidationError({campo: ["Debe ser un número."]}) from None


def estado_del_trabajo(trabajo):
    """Estado de aprobación del consolidado al que pertenece (BORRADOR si aún no tiene)."""
    if trabajo.registro_id is None:
        return EstadoAprobacion.BORRADOR
    return trabajo.registro.estado_aprobacion


def trabajo_editable(trabajo):
    return estado_del_trabajo(trabajo) in ESTADOS_ABIERTOS


def _validar_puede_registrar(tarea, fecha):
    if tarea.estado == EstadoTarea.CANCELADA:
        raise ValidationError({"tarea": ["No se puede registrar tiempo en una tarea cancelada."]})
    if tarea.proyecto.estado in ESTADOS_PROYECTO_SIN_TIEMPO:
        raise ValidationError(
            {"tarea": ["No se puede registrar tiempo en un proyecto cerrado o cancelado."]}
        )
    if fecha > timezone.localdate():
        raise ValidationError({"fecha": ["No se puede registrar tiempo en una fecha futura."]})
    validar_rango_proyecto(
        SimpleNamespace(proyecto=tarea.proyecto, periodo_inicio=fecha, periodo_fin=fecha)
    )


def _validar_horas(horas):
    horas = _decimal(horas, "horas")
    if horas <= 0 or horas > TOPE_DIARIO:
        raise ValidationError({"horas": ["Debe ser mayor que cero y no pasar de 24 horas."]})
    return horas


def _validar_sin_conflicto_manual(tarea, recurso, fecha):
    """Un registro MANUAL (p. ej. uno semanal) que cubre el día ya cuenta esas horas: sumar
    tiempo del tablero las contaría dos veces. Lo de Jira no bloquea (solo advierte)."""
    conflictos = RegistroEjecucion.objects.filter(
        activo=True,
        recurso=recurso,
        proyecto=tarea.proyecto,
        origen=OrigenRegistro.MANUAL,
        periodo_inicio__lte=fecha,
        periodo_fin__gte=fecha,
    ).exclude(estado_aprobacion=EstadoAprobacion.RECHAZADO)
    if conflictos.exists():
        raise ErrorReglaNegocio(
            {
                "fecha": [
                    "Ya hay horas registradas a mano que cubren ese día para este recurso y "
                    "proyecto; cuentan las mismas horas dos veces."
                ]
            }
        )


def _advertencias(tarea, recurso, fecha, horas):
    avisos = []
    del_dia = (
        RegistroTrabajo.objects.filter(activo=True, recurso=recurso, fecha=fecha).aggregate(
            total=Sum("horas")
        )["total"]
        or CERO
    )
    if del_dia > TOPE_DIARIO:
        avisos.append(f"Ese día suma {del_dia} horas, más que el tope diario de 24 horas.")
    if tarea.horas_estimadas and tarea.horas_estimadas > 0:
        total = (
            RegistroTrabajo.objects.filter(activo=True, tarea=tarea).aggregate(
                total=Sum("horas")
            )["total"]
            or CERO
        )
        if total > tarea.horas_estimadas:
            avisos.append(
                f"Las horas registradas en la tarea ({total}) superan lo estimado "
                f"({tarea.horas_estimadas})."
            )
    de_jira = RegistroEjecucion.objects.filter(
        activo=True,
        recurso=recurso,
        proyecto=tarea.proyecto,
        origen=OrigenRegistro.JIRA,
        periodo_inicio__lte=fecha,
        periodo_fin__gte=fecha,
    ).exclude(estado_aprobacion=EstadoAprobacion.RECHAZADO)
    if de_jira.exists():
        avisos.append(
            "Ya hay horas importadas de Jira/Tempo de ese día en este proyecto; si son las "
            "mismas, quedarían contadas dos veces."
        )
    return avisos


def _pendientes(tarea, recurso, fecha):
    """Trabajos del día que aún no están congelados en un consolidado aprobado."""
    return RegistroTrabajo.objects.filter(
        activo=True, tarea=tarea, recurso=recurso, fecha=fecha
    ).filter(Q(registro__isnull=True) | Q(registro__estado_aprobacion__in=ESTADOS_ABIERTOS))


def _consolidado_no_aprobado(tarea, recurso, fecha):
    """Cualquier registro diario NO aprobado de la misma clave que `registroejecucion_unico`
    (sin importar su origen ni si está activo): es el único que puede ocupar esa clave."""
    return (
        RegistroEjecucion.objects.select_for_update()
        .filter(
            tarea=tarea,
            recurso=recurso,
            proyecto=tarea.proyecto,
            periodicidad=Periodicidad.DIARIA,
            periodo_inicio=fecha,
        )
        .exclude(estado_aprobacion=EstadoAprobacion.APROBADO)
        .first()
    )


def _sincronizar_consolidado(tarea, recurso, fecha, usuario):
    pendientes = list(_pendientes(tarea, recurso, fecha).order_by("creado_en"))
    existente = _consolidado_no_aprobado(tarea, recurso, fecha)

    if existente is not None and existente.estado_aprobacion == EstadoAprobacion.ENVIADO:
        raise ErrorConflicto(
            "Las horas de ese día para esta tarea están enviadas a aprobación. Espere a que "
            "se aprueben o se rechacen para registrar o cambiar tiempo en ese día."
        )
    if existente is not None and existente.origen != OrigenRegistro.TABLERO:
        raise ErrorReglaNegocio(
            {
                "fecha": [
                    "Ya existe un registro de ejecución abierto de ese día para esta tarea, "
                    "cargado fuera del tablero."
                ]
            }
        )

    if not pendientes:
        if existente is not None:
            existente.delete()
        return None

    total = sum((t.horas for t in pendientes), CERO)
    descripcion = "; ".join(t.comentario for t in pendientes if t.comentario)

    if existente is None:
        consolidado = RegistroEjecucion(
            proyecto=tarea.proyecto,
            tarea=tarea,
            recurso=recurso,
            periodicidad=Periodicidad.DIARIA,
            periodo_inicio=fecha,
            periodo_fin=fecha,
            horas=total,
            descripcion=descripcion,
            origen=OrigenRegistro.TABLERO,
            registrado_por=usuario,
            valor_hora_aplicado=valor_hora_vigente(recurso, fecha),
        )
        consolidado.save()
    else:
        consolidado = existente
        consolidado.horas = total
        consolidado.descripcion = descripcion
        consolidado.estado_aprobacion = EstadoAprobacion.BORRADOR
        consolidado.motivo_rechazo = ""
        consolidado.save()

    RegistroTrabajo.objects.filter(pk__in=[t.pk for t in pendientes]).update(registro=consolidado)
    return consolidado


@transaction.atomic
def registrar_trabajo(
    tarea,
    recurso,
    fecha,
    horas,
    usuario,
    *,
    comentario="",
    hora_inicio=None,
    horas_restantes=None,
    origen=OrigenTrabajo.TABLERO,
):
    """Registra tiempo sobre `tarea`. Devuelve `(trabajo, advertencias)`."""
    horas = _validar_horas(horas)
    _validar_puede_registrar(tarea, fecha)
    _validar_sin_conflicto_manual(tarea, recurso, fecha)

    trabajo = RegistroTrabajo.objects.create(
        tarea=tarea,
        recurso=recurso,
        fecha=fecha,
        horas=horas,
        comentario=comentario or "",
        hora_inicio=hora_inicio,
        origen=origen,
        creado_por=usuario,
        actualizado_por=usuario,
    )
    _sincronizar_consolidado(tarea, recurso, fecha, usuario)
    _aplicar_efectos_en_tarea(tarea, usuario, horas_restantes)
    trabajo.refresh_from_db()
    return trabajo, _advertencias(tarea, recurso, fecha, horas)


def _aplicar_efectos_en_tarea(tarea, usuario, horas_restantes):
    """Como en Jira: trabajar una tarea pendiente la pone en curso; y quien registra puede
    indicar cuánto falta."""
    if horas_restantes is not None:
        restantes = _decimal(horas_restantes, "horas_restantes")
        if restantes < 0:
            raise ValidationError({"horas_restantes": ["No puede ser negativo."]})
        tarea.horas_restantes = restantes
        tarea.save(update_fields=["horas_restantes", "actualizado_en"])
    tarea.refresh_from_db()
    if tarea.estado == EstadoTarea.PENDIENTE:
        cambiar_estado_tarea(tarea, EstadoTarea.EN_PROGRESO, usuario)


def _exigir_editable(trabajo):
    estado = estado_del_trabajo(trabajo)
    if estado == EstadoAprobacion.APROBADO:
        raise ErrorConflicto(
            "Ese tiempo ya fue aprobado y no se puede cambiar. Registre otro con la corrección."
        )
    if estado == EstadoAprobacion.ENVIADO:
        raise ErrorConflicto("Ese tiempo está enviado a aprobación y no se puede cambiar.")


@transaction.atomic
def actualizar_trabajo(
    trabajo,
    usuario,
    *,
    horas=None,
    comentario=None,
    hora_inicio=None,
    cambiar_hora_inicio=False,
    horas_restantes=None,
):
    """Cambia horas, comentario u hora de inicio de un trabajo que sigue abierto. Devuelve
    `(trabajo, advertencias)`."""
    _exigir_editable(trabajo)
    if horas is not None:
        trabajo.horas = _validar_horas(horas)
    if comentario is not None:
        trabajo.comentario = comentario
    if cambiar_hora_inicio:
        trabajo.hora_inicio = hora_inicio
    trabajo.actualizado_por = usuario
    trabajo.save()
    _sincronizar_consolidado(trabajo.tarea, trabajo.recurso, trabajo.fecha, usuario)
    _aplicar_efectos_en_tarea(trabajo.tarea, usuario, horas_restantes)
    trabajo.refresh_from_db()
    return trabajo, _advertencias(trabajo.tarea, trabajo.recurso, trabajo.fecha, trabajo.horas)


@transaction.atomic
def eliminar_trabajo(trabajo, usuario):
    _exigir_editable(trabajo)
    trabajo.eliminar_logico(usuario=usuario)
    _sincronizar_consolidado(trabajo.tarea, trabajo.recurso, trabajo.fecha, usuario)


@transaction.atomic
def enviar_pendientes(recurso, usuario, *, desde=None, hasta=None, proyecto=None):
    """Envía a aprobación los consolidados del tablero que siguen abiertos (borrador o
    rechazados) del recurso, opcionalmente acotados por fechas y proyecto. Devuelve los
    registros enviados."""
    registros = RegistroEjecucion.objects.filter(
        activo=True,
        recurso=recurso,
        origen=OrigenRegistro.TABLERO,
        estado_aprobacion__in=ESTADOS_ABIERTOS,
    )
    if desde:
        registros = registros.filter(periodo_inicio__gte=desde)
    if hasta:
        registros = registros.filter(periodo_inicio__lte=hasta)
    if proyecto is not None:
        registros = registros.filter(proyecto=proyecto)
    return [enviar(registro, usuario) for registro in registros.order_by("periodo_inicio")]

