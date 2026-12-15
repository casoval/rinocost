/** Mensajes propios de la app, en lugar de los cuadros del navegador (alert / confirm / prompt):
 *   · «avisos»: tarjetas que aparecen un momento (éxito, error, información) y se van solas;
 *   · «confirmar» y «pedirTexto»: cuadros de diálogo que devuelven una promesa, así se usan igual que los del navegador:
 *        if (!(await confirmar({ mensaje: '¿Borrar?', peligro: true }))) return;
 *        const nombre = await pedirTexto({ titulo: 'Nombre del grupo' });   // null si se cancela
 *  El almacén es global (como actividad.ts): no hace falta pasar nada por props. Se dibuja una sola vez, en CapaAvisos. */
import { useSyncExternalStore } from 'react';

export type TipoAviso = 'ok' | 'error' | 'info' | 'aviso';

export interface Aviso {
  id: number;
  tipo: TipoAviso;
  texto: string;
  titulo?: string;
  /** Milisegundos que se queda en pantalla; 0 = hasta que se cierre. */
  duracion: number;
  /** Con la misma clave, un aviso nuevo reemplaza al anterior (p. ej. «Leyendo el archivo…» → «Listo»). */
  clave?: string;
}

export interface OpcionesAviso { titulo?: string; duracion?: number; clave?: string }

export interface OpcionesConfirmar {
  titulo?: string;
  mensaje: string;
  /** Texto del botón que confirma («Borrar», «Continuar»…). */
  aceptar?: string;
  cancelar?: string;
  /** Acción que destruye algo: el botón sale en rojo y el foco queda en «Cancelar». */
  peligro?: boolean;
}

export interface OpcionesTexto {
  titulo: string;
  mensaje?: string;
  valor?: string;
  etiqueta?: string;
  /** Texto de ayuda dentro del campo vacío. */
  ejemplo?: string;
  aceptar?: string;
  /** Si es true, se puede aceptar vacío (devuelve «»); si no, el botón espera a que haya texto. */
  opcional?: boolean;
  multilinea?: boolean;
}

export interface OpcionesInforme {
  titulo: string;
  /** Una línea de resumen sobre la lista (p. ej. «803 avisos»). */
  resumen?: string;
  /** TODAS las líneas, sin recortar: la ventana se desplaza y se pueden copiar o descargar. */
  lineas: string[];
  /** Nombre del .txt al descargar (sin extensión). */
  archivo?: string;
}

export type Dialogo =
  | ({ clase: 'confirmar'; id: number; resolver: (v: boolean) => void } & OpcionesConfirmar)
  | ({ clase: 'texto'; id: number; resolver: (v: string | null) => void } & OpcionesTexto)
  | ({ clase: 'informe'; id: number; resolver: () => void } & OpcionesInforme);

interface Estado { avisos: Aviso[]; dialogos: Dialogo[] }

const MAX_AVISOS = 4;
const MAX_DURACION = 16000;
const DURACION: Record<TipoAviso, number> = { ok: 5000, info: 6000, aviso: 9000, error: 12000 };

let estado: Estado = { avisos: [], dialogos: [] };
const oyentes = new Set<() => void>();
const poner = (e: Estado) => { estado = e; oyentes.forEach((f) => f()); };
let siguiente = 1;

export function useAvisos(): Estado {
  return useSyncExternalStore(
    (f) => { oyentes.add(f); return () => { oyentes.delete(f); }; },
    () => estado,
  );
}

/** Muestra una tarjeta. Devuelve su id (sirve para cerrarla antes con `cerrarAviso`). */
export function avisar(tipo: TipoAviso, texto: string, op: OpcionesAviso = {}): number {
  // Un texto largo necesita más tiempo para leerse (≈ 60 ms por letra, con un tope).
  const duracion = op.duracion ?? Math.min(MAX_DURACION, Math.max(DURACION[tipo], texto.length * 60));
  const resto = op.clave ? estado.avisos.filter((a) => a.clave !== op.clave) : estado.avisos;
  const nuevo: Aviso = { id: siguiente++, tipo, texto, titulo: op.titulo, duracion, clave: op.clave };
  poner({ ...estado, avisos: [...resto, nuevo].slice(-MAX_AVISOS) });
  return nuevo.id;
}

export const exito = (texto: string, op?: OpcionesAviso) => avisar('ok', texto, op);
export const fallo = (texto: string, op?: OpcionesAviso) => avisar('error', texto, op);
export const info = (texto: string, op?: OpcionesAviso) => avisar('info', texto, op);
export const advertir = (texto: string, op?: OpcionesAviso) => avisar('aviso', texto, op);

export function cerrarAviso(id: number): void {
  if (estado.avisos.some((a) => a.id === id)) poner({ ...estado, avisos: estado.avisos.filter((a) => a.id !== id) });
}
export function cerrarAvisoDe(clave: string): void {
  if (estado.avisos.some((a) => a.clave === clave)) poner({ ...estado, avisos: estado.avisos.filter((a) => a.clave !== clave) });
}

/** Pregunta «¿seguro?». Devuelve true si la persona acepta; false si cancela, pulsa Esc o toca fuera. */
export function confirmar(op: OpcionesConfirmar | string): Promise<boolean> {
  const o = typeof op === 'string' ? { mensaje: op } : op;
  return new Promise<boolean>((resolver) => {
    poner({ ...estado, dialogos: [...estado.dialogos, { clase: 'confirmar', id: siguiente++, resolver, ...o }] });
  });
}

/** Pide un texto. Devuelve lo escrito (sin espacios sobrantes), o null si se cancela. */
export function pedirTexto(op: OpcionesTexto): Promise<string | null> {
  return new Promise<string | null>((resolver) => {
    poner({ ...estado, dialogos: [...estado.dialogos, { clase: 'texto', id: siguiente++, resolver, ...op }] });
  });
}

/** Muestra una lista larga completa (avisos de una importación, por ejemplo) en una ventana con desplazamiento, con «Copiar» y «Descargar». */
export function mostrarInforme(op: OpcionesInforme): Promise<void> {
  return new Promise<void>((resolver) => {
    poner({ ...estado, dialogos: [...estado.dialogos, { clase: 'informe', id: siguiente++, resolver, ...op }] });
  });
}

/** La capa de avisos llama a esto al cerrar un diálogo: lo quita de la cola (el siguiente, si hay, se muestra enseguida). */
export function resolverDialogo(id: number, valor: boolean | string | null): void {
  const d = estado.dialogos.find((x) => x.id === id);
  if (!d) return;
  poner({ ...estado, dialogos: estado.dialogos.filter((x) => x.id !== id) });
  if (d.clase === 'confirmar') d.resolver(valor === true);
  else if (d.clase === 'informe') d.resolver();
  else d.resolver(typeof valor === 'string' ? valor : null);
}
