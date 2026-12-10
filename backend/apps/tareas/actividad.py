"""Comentarios y actividad de una tarea (docs/plan/fase-17, fase 6).

El hilo de actividad mezcla tres fuentes: los comentarios, el tiempo registrado y la bitácora de la
tarea (creación, cambios de estado y de datos). Las reglas de quién comenta, edita o elimina viven
aquí; las vistas solo traducen la petición.
"""

from django.core.exceptions import ValidationError as ErrorValidacionDjango
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.core.choices import TipoEvento
from apps.core.roles import codigos_roles_de
from apps.ejecucion.models import RegistroTrabajo
from apps.expediente.models import EntradaBitacora

from .models import ComentarioTarea, Tarea

ROLES_QUE_COMENTAN = {"ADMIN", "PMO", "LIDER", "RECURSO"}
ROLES_QUE_MODERAN = {"ADMIN", "PMO"}
LIMITE_TEXTO = 4000
LIMITE_ACTIVIDAD = 100

# Cambios que el sistema hace solo (recalcular horas o avance, mover la tarjeta, fechas reales al
# completar): no son una decisión de nadie y llenarían el hilo de ruido.
CAMPOS_SIN_INTERES = {
    "estado",
    "avance",
    "horas_ejecutadas",
    "horas_restantes",
    "orden_tablero",
    "columna_id",
    "fecha_inicio_real",
    "fecha_fin_real",
    "orden",
    "creado_por_id",
    "actualizado_por_id",
    "creado_en",
    "actualizado_en",
}


def _nombre(usuario) -> str | None:
    return usuario.nombre_completo if usuario else None


def puede_comentar(usuario) -> bool:
    return bool(codigos_roles_de(usuario) & ROLES_QUE_COMENTAN)


def _limpiar_texto(texto) -> str:
    texto = (texto or "").strip()
    if not texto:
        raise ValidationError({"texto": ["Escriba el comentario."]})
    if len(texto) > LIMITE_TEXTO:
        raise ValidationError(
            {"texto": [f"El comentario no puede superar {LIMITE_TEXTO} caracteres."]}
        )
    return texto


def comentario_a_dict(comentario, usuario) -> dict:
    autor = comentario.creado_por_id == usuario.id
    return {
        "id": str(comentario.id),
        "tarea": str(comentario.tarea_id),
        "texto": comentario.texto,
        "autor": _nombre(comentario.creado_por),
        "autor_id": str(comentario.creado_por_id) if comentario.creado_por_id else None,
        "creado_en": comentario.creado_en.isoformat(),
        "editado_en": comentario.editado_en.isoformat() if comentario.editado_en else None,
        "puede_editar": autor,
        "puede_eliminar": autor or bool(codigos_roles_de(usuario) & ROLES_QUE_MODERAN),
    }


def listar_comentarios(tarea, usuario) -> list[dict]:
    comentarios = (
        ComentarioTarea.objects.filter(tarea=tarea, activo=True)
        .select_related("creado_por")
        .order_by("creado_en")
    )
    return [comentario_a_dict(c, usuario) for c in comentarios]


def crear_comentario(tarea, usuario, texto) -> dict:
    if not puede_comentar(usuario):
        raise PermissionDenied("Su rol no puede comentar en las tareas.")
    comentario = ComentarioTarea.objects.create(
        tarea=tarea,
        texto=_limpiar_texto(texto),
        creado_por=usuario,
        actualizado_por=usuario,
    )
    return comentario_a_dict(comentario, usuario)


def obtener_comentario(tarea, comentario_id) -> ComentarioTarea:
    try:
        return ComentarioTarea.objects.select_related("creado_por").get(
            pk=comentario_id, tarea=tarea, activo=True
        )
    except (ComentarioTarea.DoesNotExist, ValueError, ErrorValidacionDjango):
        raise NotFound("El comentario no existe.") from None


def editar_comentario(comentario, usuario, texto) -> dict:
    if comentario.creado_por_id != usuario.id:
        raise PermissionDenied("Solo el autor puede editar su comentario.")
    comentario.texto = _limpiar_texto(texto)
    comentario.editado_en = timezone.now()
    comentario.actualizado_por = usuario
    comentario.save()
    return comentario_a_dict(comentario, usuario)


def eliminar_comentario(comentario, usuario) -> None:
    es_autor = comentario.creado_por_id == usuario.id
    if not es_autor and not (codigos_roles_de(usuario) & ROLES_QUE_MODERAN):
        raise PermissionDenied("Solo el autor o la PMO pueden eliminar este comentario.")
    comentario.eliminar_logico(usuario)


# --- hilo de actividad ------------------------------------------------------------------


def _etiqueta_campo(attname: str) -> str:
    nombre = attname[:-3] if attname.endswith("_id") else attname
    try:
        return str(Tarea._meta.get_field(nombre).verbose_name).capitalize()
    except Exception:  # noqa: BLE001 - un campo desconocido se muestra con su nombre interno
        return nombre.replace("_", " ").capitalize()


def _cambios(antes, despues) -> list[dict]:
    cambios = []
    for clave, valor_antes in (antes or {}).items():
        if clave in CAMPOS_SIN_INTERES:
            continue
        item = {"campo": _etiqueta_campo(clave), "antes": None, "despues": None}
        if not clave.endswith("_id"):
            item["antes"] = None if valor_antes is None else str(valor_antes)
            nuevo = (despues or {}).get(clave)
            item["despues"] = None if nuevo is None else str(nuevo)
        cambios.append(item)
    return cambios


def _ve_solo_su_tiempo(usuario) -> bool:
    codigos = codigos_roles_de(usuario)
    return "RECURSO" in codigos and not codigos & {"ADMIN", "PMO", "LIDER", "CONSULTA"}


def actividad(tarea, usuario, limite: int = LIMITE_ACTIVIDAD) -> list[dict]:
    """Hilo de la tarea, del más reciente al más antiguo."""
    items = []

    comentarios = (
        ComentarioTarea.objects.filter(tarea=tarea, activo=True)
        .select_related("creado_por")
        .order_by("-creado_en")[:limite]
    )
    for c in comentarios:
        items.append(
            {
                "tipo": "COMENTARIO",
                "id": str(c.id),
                "fecha": c.creado_en.isoformat(),
                "autor": _nombre(c.creado_por),
                "texto": c.texto,
                "editado": c.editado_en is not None,
            }
        )

    trabajos = RegistroTrabajo.objects.filter(tarea=tarea, activo=True).select_related("recurso")
    if _ve_solo_su_tiempo(usuario):
        recurso = getattr(usuario, "recurso", None)
        trabajos = trabajos.filter(recurso=recurso) if recurso else trabajos.none()
    for t in trabajos.order_by("-creado_en")[:limite]:
        items.append(
            {
                "tipo": "TIEMPO",
                "id": str(t.id),
                "fecha": t.creado_en.isoformat(),
                "autor": t.recurso.nombre,
                "texto": t.comentario,
                "horas": str(t.horas),
                "dia": t.fecha.isoformat(),
            }
        )

    eventos = EntradaBitacora.objects.filter(entidad="Tarea", entidad_id=tarea.id).select_related(
        "usuario"
    )
    for e in eventos.order_by("-ocurrido_en")[:limite]:
        base = {"id": str(e.id), "fecha": e.ocurrido_en.isoformat(), "autor": _nombre(e.usuario)}
        if e.tipo_evento == TipoEvento.CREACION:
            items.append({**base, "tipo": "CREACION", "texto": "Creó la tarea."})
        elif e.tipo_evento == TipoEvento.CAMBIO_ESTADO:
            items.append(
                {
                    **base,
                    "tipo": "ESTADO",
                    "de": (e.datos_antes or {}).get("estado"),
                    "a": (e.datos_despues or {}).get("estado"),
                    "texto": (e.datos_despues or {}).get("nota", ""),
                }
            )
        elif e.tipo_evento == TipoEvento.ACTUALIZACION:
            cambios = _cambios(e.datos_antes, e.datos_despues)
            if cambios:
                items.append({**base, "tipo": "CAMBIO", "cambios": cambios})

    items.sort(key=lambda i: i["fecha"], reverse=True)
    return items[:limite]
