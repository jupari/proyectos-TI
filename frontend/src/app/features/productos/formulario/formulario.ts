import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';

import {
  BeneficioProducto,
  ErrorApi,
  ETIQUETAS_CICLO_VIDA_PRODUCTO,
  ETIQUETAS_CRITICIDAD_PRODUCTO,
  ETIQUETAS_TIPO_PRODUCTO,
  ProductoEscritura,
} from '../../../core/models';
import { ToastService } from '../../../core/ui/toast.service';
import { Boton } from '../../../shared/ui/boton/boton';
import { Datepicker } from '../../../shared/ui/datepicker/datepicker';
import { Input } from '../../../shared/ui/input/input';
import { OpcionSelect, Select } from '../../../shared/ui/select/select';
import { Textarea } from '../../../shared/ui/textarea/textarea';
import { AreasService } from '../../admin/data/catalogos.service';
import { UsuariosService } from '../../admin/data/usuarios.service';
import { ProductosService } from '../data/productos.service';

function opciones(etiquetas: Record<string, string>): OpcionSelect[] {
  return Object.entries(etiquetas).map(([valor, etiqueta]) => ({ valor, etiqueta }));
}

@Component({
  selector: 'app-formulario-producto',
  templateUrl: './formulario.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, Boton, Datepicker, Input, Select, Textarea],
})
export class FormularioProducto {
  private readonly productosService = inject(ProductosService);
  private readonly areasService = inject(AreasService);
  private readonly usuariosService = inject(UsuariosService);
  private readonly toast = inject(ToastService);
  private readonly router = inject(Router);
  private readonly ruta = inject(ActivatedRoute);

  protected readonly idProducto = signal<string | null>(this.ruta.snapshot.paramMap.get('id'));
  protected readonly esEdicion = computed(() => this.idProducto() !== null);

  protected readonly cargandoDetalle = signal(false);
  protected readonly guardando = signal(false);
  protected readonly mensajeError = signal('');
  protected readonly erroresPorCampo = signal<Record<string, string[]>>({});

  protected readonly nombre = signal('');
  protected readonly descripcion = signal('');
  protected readonly proposito = signal('');
  protected readonly tipo = signal('OTRO');
  protected readonly cicloVida = signal('EN_DESARROLLO');
  protected readonly criticidad = signal('MEDIA');
  protected readonly area = signal<string | null>(null);
  protected readonly propietario = signal<string | null>(null);
  protected readonly liderTecnico = signal<string | null>(null);
  protected readonly versionActual = signal('');
  protected readonly fechaProduccion = signal<string | null>(null);
  protected readonly stack = signal('');
  protected readonly sla = signal('');
  protected readonly capturaUrl = signal('');
  /** Siempre tres filas; las vacías no se guardan. */
  protected readonly beneficios = signal<BeneficioProducto[]>([
    { titulo: '', texto: '' },
    { titulo: '', texto: '' },
    { titulo: '', texto: '' },
  ]);

  protected cambiarBeneficio(indice: number, campo: keyof BeneficioProducto, valor: string): void {
    this.beneficios.update((lista) => lista.map((b, i) => (i === indice ? { ...b, [campo]: valor } : b)));
  }

  protected readonly opcionesTipo = opciones(ETIQUETAS_TIPO_PRODUCTO);
  protected readonly opcionesCicloVida = opciones(ETIQUETAS_CICLO_VIDA_PRODUCTO);
  protected readonly opcionesCriticidad = opciones(ETIQUETAS_CRITICIDAD_PRODUCTO);
  protected readonly opcionesAreas = signal<OpcionSelect[]>([]);
  protected readonly opcionesUsuarios = signal<OpcionSelect[]>([]);

  constructor() {
    this.areasService
      .listar({ page_size: 200 })
      .subscribe((r) =>
        this.opcionesAreas.set(r.results.map((a) => ({ valor: a.id, etiqueta: a.nombre }))),
      );
    this.usuariosService
      .listar({ page_size: 200, ordering: 'nombres' })
      .subscribe((r) =>
        this.opcionesUsuarios.set(
          r.results.map((u) => ({ valor: u.id, etiqueta: `${u.nombres} ${u.apellidos}` })),
        ),
      );

    const id = this.idProducto();
    if (id) this.cargarProducto(id);
  }

  private cargarProducto(id: string): void {
    this.cargandoDetalle.set(true);
    this.productosService.obtener(id).subscribe({
      next: (producto) => {
        this.nombre.set(producto.nombre);
        this.descripcion.set(producto.descripcion);
        this.proposito.set(producto.proposito);
        this.tipo.set(producto.tipo);
        this.cicloVida.set(producto.ciclo_vida);
        this.criticidad.set(producto.criticidad);
        this.area.set(producto.area);
        this.propietario.set(producto.propietario);
        this.liderTecnico.set(producto.lider_tecnico);
        this.versionActual.set(producto.version_actual);
        this.fechaProduccion.set(producto.fecha_produccion);
        this.stack.set(producto.stack);
        this.sla.set(producto.sla);
        this.capturaUrl.set(producto.captura_url);
        this.beneficios.set(
          [0, 1, 2].map((i) => producto.beneficios[i] ?? { titulo: '', texto: '' }),
        );
        this.cargandoDetalle.set(false);
      },
      error: () => {
        this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudo cargar el producto.' });
        this.cargandoDetalle.set(false);
      },
    });
  }

  protected async cancelar(): Promise<void> {
    const id = this.idProducto();
    await this.router.navigateByUrl(id ? `/productos/${id}` : '/productos');
  }

  protected guardar(): void {
    if (!this.nombre().trim()) {
      this.toast.mostrar({ tipo: 'error', mensaje: 'Complete el nombre del producto.' });
      return;
    }

    const cuerpo: ProductoEscritura = {
      nombre: this.nombre().trim(),
      descripcion: this.descripcion(),
      proposito: this.proposito(),
      tipo: this.tipo(),
      ciclo_vida: this.cicloVida(),
      criticidad: this.criticidad(),
      area: this.area(),
      propietario: this.propietario(),
      lider_tecnico: this.liderTecnico(),
      version_actual: this.versionActual().trim(),
      fecha_produccion: this.fechaProduccion(),
      stack: this.stack(),
      sla: this.sla(),
      captura_url: this.capturaUrl().trim(),
      beneficios: this.beneficios().filter((b) => b.titulo.trim() || b.texto.trim()),
    };

    this.guardando.set(true);
    this.mensajeError.set('');
    this.erroresPorCampo.set({});

    const id = this.idProducto();
    const peticion = id
      ? this.productosService.actualizarProducto(id, cuerpo)
      : this.productosService.crearProducto(cuerpo);

    peticion.subscribe({
      next: (producto) => {
        this.guardando.set(false);
        this.toast.mostrar({
          tipo: 'exito',
          mensaje: id ? 'Producto actualizado.' : 'Producto creado.',
        });
        void this.router.navigateByUrl(`/productos/${producto.id}`);
      },
      error: (error: unknown) => {
        this.guardando.set(false);
        if (error instanceof HttpErrorResponse) {
          const cuerpoError = error.error as Partial<ErrorApi> | null;
          this.mensajeError.set(cuerpoError?.error?.mensaje ?? 'No se pudo guardar el producto.');
          this.erroresPorCampo.set(cuerpoError?.error?.detalles ?? {});
        }
      },
    });
  }
}
