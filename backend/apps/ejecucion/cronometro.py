"""Cronómetro del tablero (docs/plan/fase-17, fase 10).

Un recurso tiene como máximo un cronómetro en marcha. Al detenerlo se calcula el tiempo
medido y se borra: el recurso lo confirma en el formulario de registro de tiempo, que es el que
valida y guarda (origen `CRONOMETRO`).
"""

import math

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.core.exceptions import ErrorConflicto

from .models import CronometroTrabajo
from .trabajo import _validar_puede_registrar

TOPE_HORAS = 24


def activo(recurso) -> CronometroTrabajo | None:
    return (
        CronometroTrabajo.objects.select_related("tarea", "tarea__proyecto")
        .filter(recurso=recurso, activo=True)
        .first()
    )


def descripcion(cronometro: CronometroTrabajo, ahora=None) -> dict:
    ahora = ahora or timezone.now()
    tarea = cronometro.tarea
    return {
        "tarea": str(tarea.id),
        "tarea_codigo": tarea.codigo,
        "tarea_nombre": tarea.nombre,
        "proyecto": str(tarea.proyecto_id),
        "proyecto_codigo": tarea.proyecto.codigo,
        "iniciado_en": cronometro.iniciado_en.isoformat(),
        "segundos": max(int((ahora - cronometro.iniciado_en).total_seconds()), 0),
        "ahora": ahora.isoformat(),
    }


def iniciar(recurso, tarea, usuario) -> CronometroTrabajo:
    """Pone en marcha el cronómetro sobre `tarea`. Falla si ya hay otro en marcha."""
    hoy = timezone.localdate()
    _validar_puede_registrar(tarea, hoy)

    existente = activo(recurso)
    if existente is not None:
        raise ErrorConflicto(
            f"Ya tiene un cronómetro en marcha en {existente.tarea.codigo}. Deténgalo antes de "
            "iniciar otro."
        )
    try:
        with transaction.atomic():
            return CronometroTrabajo.objects.create(
                recurso=recurso,
                tarea=tarea,
                iniciado_en=timezone.now(),
                creado_por=usuario,
                actualizado_por=usuario,
            )
    except IntegrityError:  # dos clics a la vez: gana el primero
        raise ErrorConflicto("Ya tiene un cronómetro en marcha.") from None


def detener(recurso) -> dict:
    """Detiene el cronómetro y devuelve lo medido, listo para precargar el registro de tiempo.

    Cuenta minutos completos hacia arriba (mínimo uno) y, como un registro no puede pasar de 24
    horas, recorta lo que lo supere (un cronómetro que quedó encendido toda la noche)."""
    cronometro = activo(recurso)
    if cronometro is None:
        raise NotFound("No tiene un cronómetro en marcha.")

    ahora = timezone.now()
    segundos = max((ahora - cronometro.iniciado_en).total_seconds(), 0)
    minutos = max(math.ceil(segundos / 60), 1)
    horas = round(minutos / 60, 2)
    recortado = horas > TOPE_HORAS
    inicio = timezone.localtime(cronometro.iniciado_en)
    resultado = {
        "tarea": str(cronometro.tarea_id),
        "tarea_codigo": cronometro.tarea.codigo,
        "tarea_nombre": cronometro.tarea.nombre,
        "proyecto": str(cronometro.tarea.proyecto_id),
        "fecha": inicio.date().isoformat(),
        "hora_inicio": inicio.strftime("%H:%M"),
        "horas": min(horas, TOPE_HORAS),
        "recortado": recortado,
    }
    cronometro.delete()
    return resultado


def descartar(recurso) -> None:
    CronometroTrabajo.objects.filter(recurso=recurso).delete()


def exigir_recurso(usuario):
    recurso = getattr(usuario, "recurso", None)
    if recurso is None:
        raise ValidationError({"recurso": ["Su usuario no tiene un recurso asociado."]})
    return recurso
