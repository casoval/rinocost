import { textoEditable, vistaActual } from './moneda';
import { esErrorCalculo, esTextoCalculado, type ColumnaOut, type TipoColumna, type TotalValor, type ValorCalculado, type ValorExtra } from './types';

/** Tipos de columna propia, con la ayuda que se muestra al elegirlos. */
export const TIPOS_COLUMNA: { valor: TipoColumna; titulo: string; ayuda: string }[] = [
  { valor: 'texto', titulo: 'Texto corto', ayuda: 'Una línea: proveedor, marca, código…' },
  { valor: 'texto_largo', titulo: 'Texto largo', ayuda: 'Varias líneas: observaciones, notas…' },
  { valor: 'numero', titulo: 'Número', ayuda: 'Cantidades o cálculos auxiliares, con suma o promedio opcional.' },
  { valor: 'moneda', titulo: 'Monto (dinero)', ayuda: 'Dinero con decimales; suma por módulo y total.' },
  { valor: 'porcentaje', titulo: 'Porcentaje', ayuda: 'Avance, descuento… se escribe 15 para 15 %.' },
  { valor: 'fecha', titulo: 'Fecha', ayuda: 'Día/mes/año (por ejemplo, cuándo cotizaste).' },
  { valor: 'casilla', titulo: 'Casilla', ayuda: 'Sí o no: revisado, aprobado, comprado…' },
  { valor: 'enlace', titulo: 'Enlace', ayuda: 'Una dirección web o de correo: ficha técnica, cotización, proveedor…' },
  { valor: 'multiple', titulo: 'Selección múltiple', ayuda: 'Varias opciones a la vez de una lista que tú defines: etiquetas, frentes…' },
  { valor: 'lista', titulo: 'Lista de opciones', ayuda: 'Eliges de una lista que tú defines: estado, prioridad…' },
  { valor: 'formula', titulo: 'Fórmula (calculada)', ayuda: 'Se calcula sola con las demás columnas: incidencia, costo de materiales, recargos…' },
];

const NUMERICOS: TipoColumna[] = ['numero', 'moneda', 'porcentaje'];
const GRUPOS: TipoColumna[][] = [['texto', 'texto_largo'], NUMERICOS];

export const esNumerica = (t: TipoColumna) => NUMERICOS.includes(t);
export const esCalculada = (c: ColumnaOut) => c.tipo === 'formula';
/** ¿El resultado se muestra en puntos con « %»? (una columna Porcentaje, o una fórmula con ese formato) */
const conSimboloPorcentaje = (c: ColumnaOut) => c.tipo === 'porcentaje' || (c.tipo === 'formula' && c.config.formato === 'porcentaje');

/** ¿Se puede pasar de un tipo a otro cuando la columna ya tiene valores? Solo dentro del mismo grupo. */
export const tipoCompatible = (a: TipoColumna, b: TipoColumna) => a === b || GRUPOS.some((g) => g.includes(a) && g.includes(b));

export const visibles = (columnas: ColumnaOut[] | undefined) => (columnas ?? []).filter((c) => c.config.visible !== false);

const formatos = new Map<number, Intl.NumberFormat>();
function formatoNumero(decimales: number) {
  let f = formatos.get(decimales);
  if (!f) formatos.set(decimales, (f = new Intl.NumberFormat('es-BO', { minimumFractionDigits: decimales, maximumFractionDigits: decimales })));
  return f;
}

export const esMonto = (c: ColumnaOut) => c.tipo === 'moneda' || (c.tipo === 'formula' && c.config.formato === 'moneda');

/** «1250.5» → «1.250,50» (según los decimales de la columna). Porcentaje lleva « %». */
export function formatearNumero(valor: string | null | undefined, c: ColumnaOut): string {
  if (valor == null || valor === '') return '';
  const crudo = Number(valor);
  if (!Number.isFinite(crudo)) return String(valor);
  const n = esMonto(c) ? crudo / vistaActual().principal.tc : crudo; // los montos llegan en bolivianos
  const t = formatoNumero(c.config.decimales ?? 2).format(n);
  if (conSimboloPorcentaje(c)) return `${t} %`;
  return c.config.unidad ? `${t} ${c.config.unidad}` : t;
}

/** Cómo se ve el resultado de una celda calculada: número con su formato, texto, Sí/No, o el código del error. */
export function formatearCalculado(c: ColumnaOut, v: ValorCalculado | undefined): { texto: string; clase: 'num' | 'texto' | 'logico' | 'error' | 'vacio' } {
  if (v === undefined || v === null) return { texto: '', clase: 'vacio' };
  if (esErrorCalculo(v)) return { texto: v.error, clase: 'error' };
  if (esTextoCalculado(v)) return { texto: v.texto, clase: 'texto' };
  if (typeof v === 'boolean') return { texto: v ? 'Sí' : 'No', clase: 'logico' };
  return { texto: formatearNumero(v, c), clase: 'num' };
}

/** Texto de un total (suma o promedio) de una columna: el número con su formato, o «#error» si alguna celda dio error. */
export function formatearTotal(c: ColumnaOut, v: TotalValor | undefined): { texto: string; error?: string } {
  if (v === undefined || v === null) return { texto: '' };
  if (esErrorCalculo(v)) return { texto: v.error, error: v.mensaje };
  if (c.config.total === 'contar') return { texto: `Cant. ${String(v)}` }; // cuántos hay: ni decimales, ni moneda, ni unidad
  const rotulo = { promedio: 'Prom. ', minimo: 'Mín. ', maximo: 'Máx. ' }[c.config.total as string] ?? '';
  return { texto: `${rotulo}${formatearNumero(v, c)}` };
}

/** Lo que se escribe al editar: el valor tal cual, con coma decimal. */
export const textoParaEditar = (valor: ValorExtra | undefined, c?: ColumnaOut): string =>
  typeof valor !== 'string' ? '' : c && esMonto(c) ? textoEditable(valor) : valor.replace('.', ',');

/** «2026-03-15» → «15/03/2026». */
export function formatearFecha(iso: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso ?? '');
  return m ? `${m[3]}/${m[2]}/${m[1]}` : (iso ?? '');
}

/** Texto de un valor para mostrarlo fuera de una celda (totales, ayudas). */
export function valorLegible(c: ColumnaOut, valor: ValorExtra | undefined): string {
  if (valor == null) return '';
  if (c.tipo === 'casilla') return valor ? 'Sí' : '';
  if (esNumerica(c.tipo)) return formatearNumero(String(valor), c);
  if (c.tipo === 'fecha') return formatearFecha(String(valor));
  return String(valor);
}

/**
 * Lee el texto que Excel (o Google Sheets) deja en el portapapeles: columnas separadas por tabulador, filas por salto de línea.
 * Las celdas con saltos de línea, tabuladores o comillas vienen entre comillas (con "" para una comilla): se respetan.
 */
export function leerPegado(texto: string): string[][] {
  const filas: string[][] = [];
  let fila: string[] = [];
  let celda = '';
  let entreComillas = false;
  const t = texto.replace(/\r\n?/g, '\n');
  for (let i = 0; i < t.length; i++) {
    const ch = t[i];
    if (entreComillas) {
      if (ch === '"' && t[i + 1] === '"') { celda += '"'; i++; }
      else if (ch === '"') entreComillas = false;
      else celda += ch;
    } else if (ch === '"' && celda === '') {
      entreComillas = true;
    } else if (ch === '\t') {
      fila.push(celda); celda = '';
    } else if (ch === '\n') {
      fila.push(celda); filas.push(fila); fila = []; celda = '';
    } else {
      celda += ch;
    }
  }
  if (celda !== '' || fila.length > 0) { fila.push(celda); filas.push(fila); }
  return filas;
}

/** ¿Es un pegado de varias celdas (o una sola, pero entre comillas)? Un texto normal se pega como siempre. */
export const esPegadoDeCeldas = (texto: string) => /[\t\n]/.test(texto.replace(/\r?\n$/, '')) || /^".*"$/s.test(texto.trim());
