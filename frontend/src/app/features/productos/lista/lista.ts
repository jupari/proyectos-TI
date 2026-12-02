import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

import { AuthService } from '../../../core/auth/auth.service';
import {
  ETIQUETAS_CICLO_VIDA_PRODUCTO,
  ETIQUETAS_CRITICIDAD_PRODUCTO,
  ETIQUETAS_TIPO_PRODUCTO,
  Producto,
  RespuestaPaginada,
  ResumenAlertasAccesos,
} from '../../../core/models';
import { ToastService } from '../../../core/ui/toast.service';
import { EtiquetaEnumPipe } from '../../../shared/pipes';
import { Badge } from '../../../shared/ui/badge/badge';
import { Boton } from '../../../shared/ui/boton/boton';
import { Input } from '../../../shared/ui/input/input';
import { OpcionSelect, Select } from '../../../shared/ui/select/select';
import { ColumnaTabla, Tabla } from '../../../shared/ui/tabla/tabla';
import { AccesosService, ProductosService } from '../data/productos.service';

function opciones(etiquetas: Record<string, string>): OpcionSelect[] {
  return Object.entries(etiquetas).map(([valor, etiqueta]) => ({ valor, etiqueta }));
}

/** Catálogo de productos: lo que dejan los proyectos y cada uno con su hoja de vida. */
@Component({
  selector: 'app-lista-productos',
  templateUrl: './lista.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, RouterLink, Tabla, Boton, Badge, Input, Select, EtiquetaEnumPipe],
})
export class ListaProductos {
  private readonly productosService = inject(ProductosService);
  private readonly accesosService = inject(AccesosService);
  private readonly auth = inject(AuthService);
  private readonly toast = inject(ToastService);

  protected readonly ETIQUETAS_CICLO_VIDA_PRODUCTO = ETIQUETAS_CICLO_VIDA_PRODUCTO;
  protected readonly ETIQUETAS_TIPO_PRODUCTO = ETIQUETAS_TIPO_PRODUCTO;
  protected readonly ETIQUETAS_CRITICIDAD_PRODUCTO = ETIQUETAS_CRITICIDAD_PRODUCTO;

  protected readonly cargando = signal(false);
  protected readonly respuesta = signal<RespuestaPaginada<Producto> | null>(null);
  protected readonly paginaActual = signal(1);

  protected readonly busqueda = signal('');
  protected readonly cicloVida = signal<string | null>(null);
  protected readonly tipo = signal<string | null>(null);
  protected readonly criticidad = signal<string | null>(null);

  protected readonly opcionesCicloVida = opciones(ETIQUETAS_CICLO_VIDA_PRODUCTO);
  protected readonly opcionesTipo = opciones(ETIQUETAS_TIPO_PRODUCTO);
  protected readonly opcionesCriticidad = opciones(ETIQUETAS_CRITICIDAD_PRODUCTO);

  protected readonly puedeCrear = computed(() => this.auth.tienePermiso('productos.crear'));

  protected readonly columnas: ColumnaTabla<Producto>[] = [
    { clave: 'codigo', titulo: 'Código', ordenable: false, ancho: '110px' },
    { clave: 'nombre', titulo: 'Producto' },
    { clave: 'tipo', titulo: 'Tipo' },
    { clave: 'ciclo_vida', titulo: 'Ciclo de vida' },
    { clave: 'criticidad', titulo: 'Criticidad' },
    { clave: 'version_actual', titulo: 'Versión' },
    { clave: 'proyectos', titulo: 'Proyectos', alinear: 'derecha' },
    { clave: 'clientes', titulo: 'Clientes', alinear: 'derecha' },
    { clave: 'acciones', titulo: '', alinear: 'derecha' },
  ];

  /** Accesos vencidos o sin responsable; solo para quien puede verlos. */
  protected readonly alertasAccesos = signal<ResumenAlertasAccesos | null>(null);

  constructor() {
    this.cargar();
    if (this.auth.tienePermiso('productos.accesos')) {
      this.accesosService.alertas().subscribe({
        next: (resumen) => this.alertasAccesos.set(resumen),
        error: () => this.alertasAccesos.set(null),
      });
    }
  }

  protected cargar(): void {
    this.cargando.set(true);
    this.productosService
      .listar({
        search: this.busqueda() || undefined,
        ciclo_vida: this.cicloVida() ?? undefined,
        tipo: this.tipo() ?? undefined,
        criticidad: this.criticidad() ?? undefined,
        page: this.paginaActual() > 1 ? this.paginaActual() : undefined,
      })
      .subscribe({
        next: (respuesta) => {
          this.respuesta.set(respuesta);
          this.cargando.set(false);
        },
        error: () => {
          this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudo cargar los productos.' });
          this.cargando.set(false);
        },
      });
  }

  protected aplicarFiltros(): void {
    this.paginaActual.set(1);
    this.cargar();
  }

  protected alCambiarPagina(pagina: number): void {
    this.paginaActual.set(pagina);
    this.cargar();
  }

  protected limpiarFiltros(): void {
    this.busqueda.set('');
    this.cicloVida.set(null);
    this.tipo.set(null);
    this.criticidad.set(null);
    this.aplicarFiltros();
  }
}
