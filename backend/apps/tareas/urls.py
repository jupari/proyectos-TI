from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    BacklogReordenarView,
    BacklogView,
    DependenciaTareaViewSet,
    SprintAsignarView,
    SprintCerrarView,
    SprintDetalleView,
    SprintIniciarView,
    SprintsProyectoView,
    TableroProyectoView,
    TableroTarjetasView,
    TareaViewSet,
)

router = DefaultRouter()
router.register("tareas", TareaViewSet, basename="tarea")
router.register("dependencias-tarea", DependenciaTareaViewSet, basename="dependencia-tarea")

urlpatterns = [
    path(
        "proyectos/<uuid:proyecto_id>/tablero/",
        TableroProyectoView.as_view(),
        name="tablero-proyecto",
    ),
    path(
        "proyectos/<uuid:proyecto_id>/tablero/tarjetas/",
        TableroTarjetasView.as_view(),
        name="tablero-tarjetas",
    ),
    path("proyectos/<uuid:proyecto_id>/backlog/", BacklogView.as_view(), name="backlog"),
    path(
        "proyectos/<uuid:proyecto_id>/backlog/reordenar/",
        BacklogReordenarView.as_view(),
        name="backlog-reordenar",
    ),
    path(
        "proyectos/<uuid:proyecto_id>/sprints/",
        SprintsProyectoView.as_view(),
        name="sprints-proyecto",
    ),
    path(
        "proyectos/<uuid:proyecto_id>/sprints/asignar/",
        SprintAsignarView.as_view(),
        name="sprints-asignar",
    ),
    path("sprints/<uuid:sprint_id>/", SprintDetalleView.as_view(), name="sprint-detalle"),
    path("sprints/<uuid:sprint_id>/iniciar/", SprintIniciarView.as_view(), name="sprint-iniciar"),
    path("sprints/<uuid:sprint_id>/cerrar/", SprintCerrarView.as_view(), name="sprint-cerrar"),
    *router.urls,
]
