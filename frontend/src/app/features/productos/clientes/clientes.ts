import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

import { AuthService } from '../../../core/auth/auth.service';
import {
  Cliente,
  ErrorApi,
  ETIQUETAS_ESTADO_PRODUCTO_CLIENTE,
  Producto,
} from '../../../core/models';
import { ConfirmacionService } from '../../../core/ui/confirmacion.service';
import { ToastService } from '../../../core/ui/toast.service';
import { Boton } from '../../../shared/ui/boton/boton';
import { Datepicker } from '../../../shared/ui/datepicker/datepicker';
import { EstadoVacio } from '../../../shared/ui/estado-vacio/estado-vacio';
import { Input } from '../../../shared/ui/input/input';
import { Modal } from '../../../shared/ui/modal/modal';
import { OpcionSelect, Select } from '../../../shared/ui/select/select';
import {
  ClientesProductoService,
  ClientesService,
  ProductosService,
} from '../data/productos.service';

/** Catálogo de clientes: se crean aquí (o desde la ficha de un producto) y se les asigna uno o
 * varios productos. Cada cliente puede conocer la aplicación con su propio alias. */
@Component({
  selector: 'app-clientes-productos',
  templateUrl: './clientes.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, RouterLink, Boton, Datepicker, EstadoVacio, Input, Modal, Select],
})
export class ClientesProductos {
  private readonly clientesService = inject(ClientesService);
  private readonly productosService = inject(ProductosService);
  private readonly asociacionesService = inject(ClientesProductoService);
  private readonly auth = inject(AuthService);
  private readonly toast = inject(ToastService);
  private readonly confirmacion = inject(ConfirmacionService);

  protected readonly cargando = signal(true);
  protected readonly clientes = signal<Cliente[]>([]);
  protected readonly busqueda = signal('');
  protected readonly puedeCrear = computed(() => this.auth.tienePermiso('productos.crear'));
  protected readonly puedeEditar = computed(() => this.auth.tienePermiso('productos.editar'));

  // --- Crear o editar un cliente ---------------------------------------------------------
  protected readonly dialogoClienteAbierto = signal(false);
  protected readonly editandoCliente = signal<string | null>(null);
  protected readonly nombre = signal('');
  protected readonly nit = signal('');
  protected readonly sector = signal('');
  protected readonly contactoNombre = signal('');
  protected readonly contactoCorreo = signal('');
  protected readonly contactoTelefono = signal('');

  // --- Asignar un producto a un cliente ------------------------------------------------------
  protected readonly dialogoProductoAbierto = signal(false);
  protected readonly clienteDelDialogo = signal<Cliente | null>(null);
  protected readonly productos = signal<Producto[]>([]);
  protected readonly productoElegido = signal<string | null>(null);
  protected readonly alias = signal('');
  protected readonly desde = signal<string | null>(null);
  protected readonly version = signal('');
  protected readonly contrato = signal('');
  protected readonly estado = signal('ACTIVO');
  protected readonly opcionesEstado: OpcionSelect[] = Object.entries(
    ETIQUETAS_ESTADO_PRODUCTO_CLIENTE,
  ).map(([valor, etiqueta]) => ({ valor, etiqueta }));
  protected readonly opcionesProducto = computed<OpcionSelect[]>(() => {
    const ya = new Set(this.clienteDelDialogo()?.productos.map((p) => p.producto));
    return this.productos()
      .filter((p) => !ya.has(p.id))
      .map((p) => ({ valor: p.id, etiqueta: `${p.codigo} — ${p.nombre}` }));
  });

  protected readonly guardando = signal(false);
  protected readonly errorDialogo = signal('');

  constructor() {
    this.cargar();
  }

  protected cargar(): void {
    this.cargando.set(true);
    this.clientesService
      .listar({
        search: this.busqueda() || undefined,
        ordering: 'nombre',
        page_size: 200,
      })
      .subscribe({
        next: (r) => {
          this.clientes.set(r.results);
          this.cargando.set(false);
        },
        error: () => {
          this.cargando.set(false);
          this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudieron cargar los clientes.' });
        },
      });
  }

  // --- Cliente ----------------------------------------------------------------------------------
  protected abrirCliente(cliente?: Cliente): void {
    this.editandoCliente.set(cliente?.id ?? null);
    this.nombre.set(cliente?.nombre ?? '');
    this.nit.set(cliente?.nit ?? '');
    this.sector.set(cliente?.sector ?? '');
    this.contactoNombre.set(cliente?.contacto_nombre ?? '');
    this.contactoCorreo.set(cliente?.contacto_correo ?? '');
    this.contactoTelefono.set(cliente?.contacto_telefono ?? '');
    this.errorDialogo.set('');
    this.dialogoClienteAbierto.set(true);
  }

  protected guardarCliente(): void {
    if (!this.nombre().trim()) {
      this.errorDialogo.set('Escriba el nombre del cliente.');
      return;
    }
    const cuerpo: Partial<Cliente> = {
      nombre: this.nombre().trim(),
      nit: this.nit().trim(),
      sector: this.sector().trim(),
      contacto_nombre: this.contactoNombre().trim(),
      contacto_correo: this.contactoCorreo().trim(),
      contacto_telefono: this.contactoTelefono().trim(),
    };
    this.guardando.set(true);
    const id = this.editandoCliente();
    const peticion = id
      ? this.clientesService.actualizar(id, cuerpo)
      : this.clientesService.crear(cuerpo);
    peticion.subscribe({
      next: () => {
        this.guardando.set(false);
        this.dialogoClienteAbierto.set(false);
        this.toast.mostrar({ tipo: 'exito', mensaje: id ? 'Cliente actualizado.' : 'Cliente creado.' });
        this.cargar();
      },
      error: (e: unknown) => {
        this.guardando.set(false);
        this.errorDialogo.set(this.mensajeDe(e, 'No se pudo guardar el cliente.'));
      },
    });
  }

  protected async quitarCliente(cliente: Cliente): Promise<void> {
    const confirmado = await this.confirmacion.confirmar({
      titulo: 'Quitar cliente',
      mensaje: `¿Quitar a «${cliente.nombre}» del catálogo?`,
      variante: 'peligro',
    });
    if (!confirmado) return;
    this.clientesService.eliminar(cliente.id).subscribe({
      next: () => {
        this.toast.mostrar({ tipo: 'exito', mensaje: 'Cliente quitado.' });
        this.cargar();
      },
      error: (e: unknown) =>
        this.toast.mostrar({ tipo: 'error', mensaje: this.mensajeDe(e, 'No se pudo quitar el cliente.') }),
    });
  }

  // --- Asignar un producto ------------------------------------------------------------------------
  protected abrirProducto(cliente: Cliente): void {
    this.clienteDelDialogo.set(cliente);
    this.productoElegido.set(null);
    this.alias.set('');
    this.desde.set(null);
    this.version.set('');
    this.contrato.set('');
    this.estado.set('ACTIVO');
    this.errorDialogo.set('');
    if (this.productos().length === 0) {
      this.productosService
        .listar({ page_size: 200, ordering: 'codigo' })
        .subscribe((r) => this.productos.set(r.results));
    }
    this.dialogoProductoAbierto.set(true);
  }

  protected alElegirProducto(id: string | null): void {
    this.productoElegido.set(id);
    const producto = this.productos().find((p) => p.id === id);
    if (producto && !this.version()) this.version.set(producto.version_actual);
  }

  protected guardarProducto(): void {
    const cliente = this.clienteDelDialogo();
    const producto = this.productoElegido();
    if (!cliente || !producto) {
      this.errorDialogo.set('Elija el producto.');
      return;
    }
    this.guardando.set(true);
    this.asociacionesService
      .crear({
        producto,
        cliente: cliente.id,
        alias: this.alias().trim(),
        desde: this.desde(),
        version_entregada: this.version().trim(),
        referencia_contrato: this.contrato().trim(),
        estado: this.estado() as never,
      })
      .subscribe({
        next: () => {
          this.guardando.set(false);
          this.dialogoProductoAbierto.set(false);
          this.toast.mostrar({ tipo: 'exito', mensaje: 'Producto asignado al cliente.' });
          this.cargar();
        },
        error: (e: unknown) => {
          this.guardando.set(false);
          this.errorDialogo.set(this.mensajeDe(e, 'No se pudo asignar el producto.'));
        },
      });
  }

  private mensajeDe(error: unknown, porDefecto: string): string {
    if (error instanceof HttpErrorResponse) {
      const cuerpo = error.error as Partial<ErrorApi> | null;
      const detalles = cuerpo?.error?.detalles;
      return (detalles && Object.values(detalles)[0]?.[0]) ?? cuerpo?.error?.mensaje ?? porDefecto;
    }
    return porDefecto;
  }
}
