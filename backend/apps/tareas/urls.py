from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    BacklogReordenarView,
    BacklogView,
    BurndownSprintView,
    DependenciaTareaViewSet,
    FlujoAcumuladoView,
    SprintAsignarView,
    SprintCerrarView,
    SprintDetalleView,
    SprintIniciarView,
    SprintsProyectoView,
    TableroProyectoView,
    TableroTarjetasView,
    TareaViewSet,
    TiempoCicloView,
    VelocidadView,
)

router = DefaultRouter()
router.register("tareas", TareaViewSet, basename="tarea")
router.register("dependencias-tarea", DependenciaTareaViewSet, basename="dependencia-tarea")

urlpatterns = [
    path(
        "sprints/<uuid:sprint_id>/burndown/",
        BurndownSprintView.as_view(),
        name="sprint-burndown",
    ),
    path("proyectos/<uuid:proyecto_id>/velocidad/", VelocidadView.as_view(), name="velocidad"),
    path(
        "proyectos/<uuid:proyecto_id>/flujo-acumulado/",
        FlujoAcumuladoView.as_view(),
        name="flujo-acumulado",
    ),
    path(
        "proyectos/<uuid:proyecto_id>/tiempo-ciclo/",
        TiempoCicloView.as_view(),
        name="tiempo-ciclo",
    ),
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
