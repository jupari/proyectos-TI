import { HttpErrorResponse } from '@angular/common/http';
import {
  ChangeDetectionStrategy,
  Component,
  OnInit,
  inject,
  input,
  signal,
} from '@angular/core';
import { FormsModule } from '@angular/forms';

import { Documentacion, DocumentoProducto, ErrorApi, TipoDocumentacion } from '../../../../core/models';
import { ConfirmacionService } from '../../../../core/ui/confirmacion.service';
import { ToastService } from '../../../../core/ui/toast.service';
import { FechaCortaPipe } from '../../../../shared/pipes';
import { Badge } from '../../../../shared/ui/badge/badge';
import { Boton } from '../../../../shared/ui/boton/boton';
import { Card } from '../../../../shared/ui/card/card';
import { Input } from '../../../../shared/ui/input/input';
import { Modal } from '../../../../shared/ui/modal/modal';
import { Progreso } from '../../../../shared/ui/progreso/progreso';
import { Textarea } from '../../../../shared/ui/textarea/textarea';
import { DocumentosProductoService, ProductosService } from '../../data/productos.service';

function descargarBlob(blob: Blob, nombre: string): void {
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement('a');
  enlace.href = url;
  enlace.download = nombre;
  enlace.click();
  URL.revokeObjectURL(url);
}

function tamano(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/** Documentación de la hoja de vida: qué se espera, qué hay y qué falta. Cada documento es un
 * archivo (con versiones) o un enlace al sitio donde ya vive. */
@Component({
  selector: 'app-documentacion-producto',
  templateUrl: './documentacion.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, Badge, Boton, Card, Input, Modal, Progreso, Textarea, FechaCortaPipe],
})
export class DocumentacionProducto implements OnInit {
  private readonly productosService = inject(ProductosService);
  private readonly documentosService = inject(DocumentosProductoService);
  private readonly toast = inject(ToastService);
  private readonly confirmacion = inject(ConfirmacionService);

  readonly productoId = input.required<string>();
  readonly puedeEditar = input(false);
  readonly puedeBorrar = input(false);

  protected readonly cargando = signal(true);
  protected readonly error = signal(false);
  protected readonly datos = signal<Documentacion | null>(null);
  protected readonly tamano = tamano;

  // --- Agregar un documento ----------------------------------------------------
  protected readonly dialogoAbierto = signal(false);
  protected readonly guardando = signal(false);
  protected readonly errorDialogo = signal('');
  protected readonly tipoElegido = signal<TipoDocumentacion | null>(null);
  protected readonly titulo = signal('');
  protected readonly descripcion = signal('');
  protected readonly modo = signal<'archivo' | 'enlace'>('enlace');
  protected readonly enlace = signal('');
  protected readonly archivo = signal<File | null>(null);

  ngOnInit(): void {
    this.cargar();
  }

  private cargar(): void {
    this.productosService.documentacion(this.productoId()).subscribe({
      next: (datos) => {
        this.datos.set(datos);
        this.cargando.set(false);
      },
      error: () => {
        this.error.set(true);
        this.cargando.set(false);
      },
    });
  }

  protected abrirDialogo(tipo: TipoDocumentacion): void {
    this.tipoElegido.set(tipo);
    this.titulo.set(tipo.etiqueta);
    this.descripcion.set('');
    this.modo.set('enlace');
    this.enlace.set('');
    this.archivo.set(null);
    this.errorDialogo.set('');
    this.dialogoAbierto.set(true);
  }

  protected cerrarDialogo(): void {
    this.dialogoAbierto.set(false);
  }

  protected alElegirArchivo(evento: Event): void {
    const entrada = evento.target as HTMLInputElement;
    this.archivo.set(entrada.files?.[0] ?? null);
  }

  protected guardar(): void {
    const tipo = this.tipoElegido();
    if (!tipo) return;
    if (!this.titulo().trim()) {
      this.errorDialogo.set('Escriba el título del documento.');
      return;
    }
    if (this.modo() === 'archivo' && !this.archivo()) {
      this.errorDialogo.set('Elija el archivo.');
      return;
    }
    if (this.modo() === 'enlace' && !this.enlace().trim()) {
      this.errorDialogo.set('Escriba el enlace donde está el documento.');
      return;
    }

    this.guardando.set(true);
    this.errorDialogo.set('');
    this.documentosService
      .crear({
        producto: this.productoId(),
        tipo: tipo.tipo,
        titulo: this.titulo().trim(),
        descripcion: this.descripcion(),
        enlace: this.modo() === 'enlace' ? this.enlace().trim() : undefined,
        archivo: this.modo() === 'archivo' ? this.archivo() : null,
      })
      .subscribe({
        next: () => {
          this.guardando.set(false);
          this.dialogoAbierto.set(false);
          this.toast.mostrar({ tipo: 'exito', mensaje: 'Documento agregado.' });
          this.cargar();
        },
        error: (e: unknown) => {
          this.guardando.set(false);
          this.errorDialogo.set(this.mensajeDe(e, 'No se pudo guardar el documento.'));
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

  // --- Acciones sobre un documento ----------------------------------------------
  protected descargar(documento: DocumentoProducto): void {
    this.documentosService
      .descargar(documento.id)
      .subscribe({
        next: (blob) => descargarBlob(blob, documento.nombre_original || documento.titulo),
        error: () => this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudo descargar el archivo.' }),
      });
  }

  protected descargarPlantilla(tipo: TipoDocumentacion): void {
    this.productosService.plantilla(this.productoId(), tipo.tipo).subscribe({
      next: (blob) => descargarBlob(blob, `plantilla-${tipo.tipo.toLowerCase()}.md`),
      error: () => this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudo bajar la plantilla.' }),
    });
  }

  protected marcarRevisado(documento: DocumentoProducto): void {
    this.documentosService.marcarRevisado(documento.id).subscribe({
      next: () => {
        this.toast.mostrar({ tipo: 'exito', mensaje: 'Documento marcado como revisado hoy.' });
        this.cargar();
      },
      error: () => this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudo marcar la revisión.' }),
    });
  }

  protected subirVersion(documento: DocumentoProducto, evento: Event): void {
    const entrada = evento.target as HTMLInputElement;
    const archivo = entrada.files?.[0];
    if (!archivo) return;
    this.documentosService.nuevaVersion(documento.id, archivo).subscribe({
      next: () => {
        this.toast.mostrar({ tipo: 'exito', mensaje: 'Nueva versión cargada.' });
        this.cargar();
      },
      error: (e: unknown) =>
        this.toast.mostrar({ tipo: 'error', mensaje: this.mensajeDe(e, 'No se pudo subir la versión.') }),
    });
    entrada.value = '';
  }

  protected async quitar(documento: DocumentoProducto): Promise<void> {
    const confirmado = await this.confirmacion.confirmar({
      titulo: 'Quitar documento',
      mensaje: `¿Quitar «${documento.titulo}» de la hoja de vida?`,
      variante: 'peligro',
    });
    if (!confirmado) return;
    this.documentosService.eliminar(documento.id).subscribe({
      next: () => {
        this.toast.mostrar({ tipo: 'exito', mensaje: 'Documento quitado.' });
        this.cargar();
      },
      error: () => this.toast.mostrar({ tipo: 'error', mensaje: 'No se pudo quitar el documento.' }),
    });
  }
}
