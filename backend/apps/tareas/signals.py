"""Mantiene `Proyecto.avance_tareas` al día cuando cambia una tarea. Se conecta
en `TareasConfig.ready()` (igual que las señales de auditoría de `core`)."""

from apps.proyectos.services import recalcular_avance_proyecto


def recalcular_avance_del_proyecto(sender, instance, **kwargs):
    recalcular_avance_proyecto(instance.proyecto)


def crear_tablero_del_proyecto(sender, instance, created, **kwargs):
    """Todo proyecto nuevo nace con su tablero Kanban y las columnas por defecto (fase 17)."""
    if created:
        from apps.tareas.services import asegurar_tablero

        asegurar_tablero(instance)
