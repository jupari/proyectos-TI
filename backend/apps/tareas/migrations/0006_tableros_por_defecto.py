"""Crea el tablero Kanban con sus columnas por defecto para los proyectos que ya existen."""

from django.db import migrations

COLUMNAS = [
    ("Por hacer", "PENDIENTE"),
    ("En curso", "EN_PROGRESO"),
    ("En revisión", "EN_REVISION"),
    ("Bloqueada", "BLOQUEADA"),
    ("Hecha", "COMPLETADA"),
    ("Cancelada", "CANCELADA"),
]


def crear_tableros(apps, schema_editor):
    Proyecto = apps.get_model("proyectos", "Proyecto")
    Tablero = apps.get_model("tareas", "TableroProyecto")
    Columna = apps.get_model("tareas", "ColumnaTablero")
    Tarea = apps.get_model("tareas", "Tarea")

    for proyecto in Proyecto.objects.filter(tablero__isnull=True):
        tablero = Tablero.objects.create(proyecto=proyecto, tipo="KANBAN")
        por_estado = {}
        for orden, (nombre, estado) in enumerate(COLUMNAS, start=1):
            por_estado[estado] = Columna.objects.create(
                tablero=tablero, nombre=nombre, orden=orden, estado=estado
            )
        for estado, columna in por_estado.items():
            Tarea.objects.filter(proyecto=proyecto, estado=estado).update(columna=columna)


class Migration(migrations.Migration):

    dependencies = [
        ("tareas", "0005_tablero_agil_registro_trabajo"),
    ]

    operations = [
        migrations.RunPython(crear_tableros, migrations.RunPython.noop),
    ]
