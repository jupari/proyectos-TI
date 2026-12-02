import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, OnInit, computed, inject, input, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

import {
  Acceso,
  AlertaAcceso,
  ErrorApi,
  ETIQUETAS_ALERTA_ACCESO,
  ETIQUETAS_TIPO_ACCESO,
  Instalacion,
} from '../../../../core/models';
import { ConfirmacionService } from '../../../../core/ui/confirmacion.service';
import { ToastService } from '../../../../core/ui/toast.service';
import { FechaCortaPipe } from '../../../../shared/pipes';
import { Badge } from '../../../../shared/ui/badge/badge';
import { Boton } from '../../../../shared/ui/boton/boton';
import { Card } from '../../../../shared/ui/card/card';
import { Datepicker } from '../../../../shared/ui/datepicker/datepicker';
import { EstadoVacio } from '../../../../shared/ui/estado-vacio/estado-vacio';
import { Input } from '../../../../shared/ui/input/input';
import { Modal } from '../../../../shared/ui/modal/modal';
import { OpcionSelect, Select } from '../../../../shared/ui/select/select';
import { UsuariosService } from '../../../admin/data/usuarios.service';
import { AccesosService, InstalacionesService } from '../../data/productos.service';

const CATEGORIA_ALERTA: Record<AlertaAcceso, string> = {
  vencido: 'ROJO',
  por_vencer: 'AMARILLO',
  sin_rotar: 'AMARILLO',
  sin_responsable: 'AMARILLO',
};

function hoyIso(): string {
  const hoy = new Date();
  const mes = String(hoy.getMonth() + 1).padStart(2, '0');
  const dia = String(hoy.getDate()).padStart(2, '0');
  return `${hoy.getFullYear()}-${mes}-${dia}`;
}

/** Accesos del producto: **dónde vive** cada clave, con qué usuario, quién la maneja y cuándo se
 * rotó o vence. La aplicación no guarda ni muestra claves: esta pestaña no tiene campo para ellas. */
@Component({
  selector: 'app-accesos-producto',
  templateUrl: './accesos.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    FormsModule,
    Badge,
    Boton,
    Card,
    Datepicker,
    EstadoVacio,
    Input,
    Modal,
    Select,
    FechaCortaPipe,
  ],
})
export class AccesosProducto implements OnInit {
  private readonly accesosService = inject(AccesosService);
  private readonly instalacionesService = inject(InstalacionesService);
  private readonly usuariosService = inject(UsuariosService);
  private readonly toast = inject(ToastService);
  private readonly confirmacion = inject(ConfirmacionService);

  readonly productoId = input.required<string>();
  readonly puedeEditar = input(false);
  readonly puedeBorrar = input(false);

  protected readonly ETIQUETAS_ALERTA_ACCESO = ETIQUETAS_ALERTA_ACCESO;
  protected readonly categoriaAlerta = CATEGORIA_ALERTA;

  protected readonly cargando = signal(true);
  protected readonly accesos = signal<Acceso[]>([]);
  protected readonly instalaciones = signal<Instalacion[]>([]);
  protected readonly usuarios = signal<OpcionSelect[]>([]);

  protected readonly opcionesInstalacion = computed<OpcionSelect[]>(() =>
    this.instalaciones().map((i) => ({
      valor: i.id,
      etiqueta: `${i.ambiente_etiqueta} · ${i.cliente_nombre ?? i.alojamiento_etiqueta}`,
    })),
  );
  protected readonly opcionesTipo: OpcionSelect[] = Object.entries(ETIQUETAS_TIPO_ACCESO).map(
    ([valor, etiqueta]) => ({ valor, etiqueta }),
  );
  protected readonly conAlertas = computed(() => this.accesos().filter((a) => a.alertas.length > 0).length);

  // --- Formulario ---------------------------------------------------------------------
  protected readonly dialogoAbierto = signal(false);
  protected readonly editandoId = signal<string | null>(null);
  protected readonly guardando = signal(false);
  protected readonly errorDialogo = signal('');
  protected readonly instalacion = signal<string | null>(null);
  protected readonly tipo = signal('SERVIDOR');
  protected readonly descripcion = signal('');
  protected readonly usuario = signal('');
  protected readonly dondeVive = signal('');
  protected readonly responsable = signal<string | null>(null);
  protected readonly ultimaRotacion = signal<string | null>(null);
  protected readonly venceEn = signal<string | null>(null);

  ngOnInit(): void {
    this.usuariosService
      .listar({ page_size: 200, ordering: 'nombres' })
      .subscribe((r) =>
        this.usuarios.set(
          r.results.map((u) => ({ valor: u.id, etiqueta: `${u.nombres} ${u.apellidos}` })),
        ),
      );
    this.instalacionesService
      .listar({ producto: this.productoId(), page_size: 200 })
      .subscribe((r) => this.instalaciones.set(r.results));
    this.cargar();
  }

  private cargar(): void {
    this.accesosService.listar({ producto: this.productoId(), page_size: 200 }).subscribe({
      next: (r) => {
        this.accesos.set(r.results);
        this.cargando.set(false);
      },
      error: () => {
        this.cargando.set(false);
        this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudieron cargar los accesos.' });
      },
    });
  }

  protected abrir(acceso?: Acceso): void {
    this.editandoId.set(acceso?.id ?? null);
    this.instalacion.set(acceso?.instalacion ?? this.instalaciones()[0]?.id ?? null);
    this.tipo.set(acceso?.tipo ?? 'SERVIDOR');
    this.descripcion.set(acceso?.descripcion ?? '');
    this.usuario.set(acceso?.usuario ?? '');
    this.dondeVive.set(acceso?.donde_vive_la_clave ?? '');
    this.responsable.set(acceso?.responsable ?? null);
    this.ultimaRotacion.set(acceso?.ultima_rotacion ?? null);
    this.venceEn.set(acceso?.vence_en ?? null);
    this.errorDialogo.set('');
    this.dialogoAbierto.set(true);
  }

  protected cerrar(): void {
    this.dialogoAbierto.set(false);
  }

  protected guardar(): void {
    if (!this.instalacion()) {
      this.errorDialogo.set('Elija la instalación. Si no hay ninguna, regístrela primero en «Operación».');
      return;
    }
    if (!this.usuario().trim() || !this.dondeVive().trim()) {
      this.errorDialogo.set('Indique el usuario y dónde vive la clave.');
      return;
    }
    const cuerpo: Partial<Acceso> = {
      instalacion: this.instalacion()!,
      tipo: this.tipo(),
      descripcion: this.descripcion().trim(),
      usuario: this.usuario().trim(),
      donde_vive_la_clave: this.dondeVive().trim(),
      responsable: this.responsable(),
      ultima_rotacion: this.ultimaRotacion(),
      vence_en: this.venceEn(),
    };
    this.guardando.set(true);
    const id = this.editandoId();
    const peticion = id
      ? this.accesosService.actualizar(id, cuerpo)
      : this.accesosService.crear(cuerpo);
    peticion.subscribe({
      next: () => {
        this.guardando.set(false);
        this.dialogoAbierto.set(false);
        this.toast.mostrar({ tipo: 'exito', mensaje: id ? 'Cambios guardados.' : 'Acceso registrado.' });
        this.cargar();
      },
      error: (e: unknown) => {
        this.guardando.set(false);
        this.errorDialogo.set(this.mensajeDe(e));
      },
    });
  }

  private mensajeDe(error: unknown): string {
    if (error instanceof HttpErrorResponse) {
      const cuerpo = error.error as Partial<ErrorApi> | null;
      const detalles = cuerpo?.error?.detalles;
      return (
        (detalles && Object.values(detalles)[0]?.[0]) ??
        cuerpo?.error?.mensaje ??
        'No se pudo guardar.'
      );
    }
    return 'No se pudo guardar.';
  }

  /** Para cuando se cambió la clave: deja la fecha de hoy como última rotación. */
  protected registrarRotacion(acceso: Acceso): void {
    this.accesosService.actualizar(acceso.id, { ultima_rotacion: hoyIso() }).subscribe({
      next: () => {
        this.toast.mostrar({ tipo: 'exito', mensaje: 'Rotación registrada con la fecha de hoy.' });
        this.cargar();
      },
      error: () => this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudo registrar la rotación.' }),
    });
  }

  protected async quitar(acceso: Acceso): Promise<void> {
    const confirmado = await this.confirmacion.confirmar({
      titulo: 'Quitar acceso',
      mensaje: `¿Quitar el acceso «${acceso.usuario}» de ${acceso.instalacion_etiqueta}?`,
      variante: 'peligro',
    });
    if (!confirmado) return;
    this.accesosService.eliminar(acceso.id).subscribe({
      next: () => {
        this.toast.mostrar({ tipo: 'exito', mensaje: 'Acceso quitado.' });
        this.cargar();
      },
      error: () => this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudo quitar el acceso.' }),
    });
  }
}
