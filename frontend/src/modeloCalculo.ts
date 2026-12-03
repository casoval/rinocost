/** Lógica del editor de modelos de cálculo (sin pantalla): letras de cada concepto, qué fórmulas se pueden armar,
 *  validación y operaciones. El cálculo de importes NO está aquí: lo hace el servidor (POST /modelos-costos/probar),
 *  para que haya una sola fuente de verdad. */
import type { ModeloCostos, PasoModelo, SeccionModelo } from './types';

export const copia = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
export const num = (t: string) => Number(String(t).replace(',', '.'));
export const fmtPct = (t: string) => num(t).toLocaleString('es-BO', { maximumFractionDigits: 2 });
export const bs = (t: string | number | null | undefined) =>
  t == null || t === '' ? '—' : Number(t).toLocaleString('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const MAX_PORCENTAJE = 1000;

/** 0 → A, 25 → Z, 26 → AA… (como las columnas de una hoja de cálculo) */
export function letraDe(n: number): string {
  let s = ''; let k = n + 1;
  while (k > 0) { const r = (k - 1) % 26; s = String.fromCharCode(65 + r) + s; k = Math.floor((k - 1) / 26); }
  return s;
}

export const directoDe = (s: SeccionModelo) => `${s.codigo}.directo`;
/** El nombre de un paso sin el «= {pct}% …»: «CARGAS SOCIALES». */
export const nombreCorto = (p: PasoModelo) => p.etiqueta.split(' = ')[0].replace('{pct}', fmtPct(p.porcentaje)).trim() || p.codigo;
export const totalDe = (s: SeccionModelo) => (s.etiqueta_total && s.etiqueta_total.trim()) || `TOTAL ${s.titulo}`;
/** El nombre completo con el porcentaje puesto, para mostrar. */
export const etiquetaVista = (p: PasoModelo) => p.etiqueta.replace('{pct}', fmtPct(p.porcentaje));

export interface Ref { ref: string; letra: string; nombre: string }

/** A cada concepto le toca una letra, en el orden en que aparece. Una sección sin pasos usa la misma letra para su subtotal y su total. */
export function mapaLetras(m: ModeloCostos): Map<string, Ref> {
  const mapa = new Map<string, Ref>();
  let i = 0;
  const poner = (refs: string[], nombre: string) => { const letra = letraDe(i++); refs.forEach((r) => mapa.set(r, { ref: r, letra, nombre })); };
  for (const s of m.secciones) {
    const conPasos = s.pasos.length > 0;
    if (s.tipo_recurso && !conPasos) { poner([directoDe(s), s.codigo], totalDe(s)); continue; }
    if (s.tipo_recurso) poner([directoDe(s)], `Subtotal ${s.titulo.toLowerCase()}`);
    s.pasos.forEach((p) => poner([p.codigo], nombreCorto(p)));
    poner(conPasos ? [s.codigo] : [s.codigo, directoDe(s)], totalDe(s));
  }
  return mapa;
}

/** Valores que un paso puede citar en su fórmula: solo los de ANTES (así no hay vueltas en círculo). Sin letras repetidas. */
export function disponibles(m: ModeloCostos, si: number, pi: number, mapa = mapaLetras(m)): Ref[] {
  const refs: string[] = [];
  for (let i = 0; i <= si; i++) {
    const s = m.secciones[i];
    refs.push(directoDe(s));
    const hasta = i < si ? s.pasos.length : pi;
    for (let j = 0; j < hasta; j++) refs.push(s.pasos[j].codigo);
    if (i < si) refs.push(s.codigo);
  }
  const vistos = new Set<string>(); const out: Ref[] = [];
  for (const r of refs) {
    const x = mapa.get(r);
    if (x && !vistos.has(x.letra)) { vistos.add(x.letra); out.push(x); }
  }
  return out;
}

/** «D + G + I» */
export function formulaTexto(base: string[], mapa: Map<string, Ref>): string {
  const letras = [...new Set(base.map((r) => mapa.get(r)?.letra ?? r))];
  return letras.join(' + ');
}

/** Quita o agrega una letra de la fórmula (si dos referencias comparten letra, se tratan juntas). */
export function alternarBase(base: string[], ref: Ref, mapa: Map<string, Ref>): string[] {
  const estaba = base.some((r) => mapa.get(r)?.letra === ref.letra);
  return estaba ? base.filter((r) => mapa.get(r)?.letra !== ref.letra) : [...base, ref.ref];
}

/** Problemas de un paso (los mismos que revisa el servidor al guardar), para marcarlos en su fila. */
export function problemasPaso(m: ModeloCostos, si: number, pi: number, mapa = mapaLetras(m)): string[] {
  const p = m.secciones[si].pasos[pi];
  const out: string[] = [];
  const v = num(p.porcentaje);
  if (String(p.porcentaje).trim() === '' || Number.isNaN(v)) out.push('Escribe el porcentaje (un número).');
  else if (v < 0) out.push('El porcentaje no puede ser negativo.');
  else if (v > MAX_PORCENTAJE) out.push(`El porcentaje no puede pasar de ${MAX_PORCENTAJE} %.`);
  if (!p.etiqueta.trim()) out.push('Falta el nombre.');
  if (p.base.length === 0) out.push('Elige sobre qué se calcula (la fórmula está vacía).');
  const validas = new Set(disponibles(m, si, pi, mapa).flatMap((r) => [...mapa.entries()].filter(([, x]) => x.letra === r.letra).map(([k]) => k)));
  const malas = p.base.filter((r) => !validas.has(r));
  if (malas.length) out.push(`Se calcula sobre «${malas.map((r) => mapa.get(r)?.nombre ?? r).join('», «')}», que viene después: mueve este concepto más abajo o quítalo de la fórmula.`);
  return out;
}

/** Aviso (no bloquea) si el porcentaje queda fuera del rango de referencia. */
export function avisoRango(p: PasoModelo): string {
  if (!p.activo || p.minimo === undefined || p.maximo === undefined) return '';
  const v = num(p.porcentaje);
  if (Number.isNaN(v)) return '';
  return v < num(p.minimo) || v > num(p.maximo) ? `Fuera del rango de referencia (${fmtPct(p.minimo)} %–${fmtPct(p.maximo)} %). Verifica el documento de la licitación.` : '';
}

/** Todos los problemas del modelo; vacío = se puede guardar. */
export function problemasModelo(m: ModeloCostos): string[] {
  const mapa = mapaLetras(m);
  const out: string[] = [];
  if (!m.secciones.length) out.push('El modelo no tiene ninguna sección.');
  m.secciones.forEach((s, si) => s.pasos.forEach((p, pi) => {
    for (const t of problemasPaso(m, si, pi, mapa)) out.push(`${mapa.get(p.codigo)?.letra ?? '?'} · ${nombreCorto(p)}: ${t}`);
  }));
  return out;
}

/** «Todo lo anterior»: el total de cada sección que está antes de la `si`. */
export const todoAnterior = (m: ModeloCostos, si: number): string[] => m.secciones.slice(0, si).map((s) => s.codigo);

const codigoNuevo = (m: ModeloCostos, prefijo: string) => {
  const usados = new Set(m.secciones.flatMap((s) => [s.codigo, ...s.pasos.map((p) => p.codigo)]));
  let n = 1; while (usados.has(`${prefijo}_${n}`)) n++;
  return `${prefijo}_${n}`;
};

export const TIPOS_SECCION: { id: string; nombre: string }[] = [
  { id: 'material', nombre: 'Materiales' }, { id: 'mano_obra', nombre: 'Mano de obra' }, { id: 'equipo', nombre: 'Equipo' },
];

/** Tipos de recurso que todavía no tiene ninguna sección (cada tipo solo puede sumarse una vez). */
export const tiposLibres = (m: ModeloCostos) => TIPOS_SECCION.filter((t) => !m.secciones.some((s) => s.tipo_recurso === t.id));

export function agregarPaso(m: ModeloCostos, si: number): ModeloCostos {
  const x = copia(m); const s = x.secciones[si];
  // por defecto: el subtotal de la propia sección (si suma recursos) o el total de todo lo anterior
  const base = s.tipo_recurso ? [directoDe(s)] : [...todoAnterior(x, si), ...s.pasos.map((q) => q.codigo)];
  s.pasos.push({ codigo: codigoNuevo(x, 'paso'), etiqueta: 'NUEVO CONCEPTO = {pct}%', porcentaje: '0', base, activo: true });
  return x;
}

/** ¿Cuántas fórmulas de otros conceptos usan este paso? (para avisar antes de borrarlo) */
export const usosDePaso = (m: ModeloCostos, codigo: string) =>
  m.secciones.reduce((n, s) => n + s.pasos.filter((p) => p.base.includes(codigo)).length, 0);

export function borrarPaso(m: ModeloCostos, si: number, pi: number): ModeloCostos {
  const x = copia(m); const [p] = x.secciones[si].pasos.splice(pi, 1);
  for (const s of x.secciones) for (const q of s.pasos) q.base = q.base.filter((r) => r !== p.codigo);
  return x;
}

export function moverPaso(m: ModeloCostos, si: number, pi: number, d: -1 | 1): ModeloCostos {
  const x = copia(m); const l = x.secciones[si].pasos; const j = pi + d;
  if (j < 0 || j >= l.length) return m;
  [l[pi], l[j]] = [l[j], l[pi]];
  return x;
}

/** Modo simple: agrega un cargo «sobre todo lo anterior» en una sección final de porcentajes (la crea si hace falta). */
export function agregarCargoFinal(m: ModeloCostos): ModeloCostos {
  let x = copia(m);
  const ultima = x.secciones[x.secciones.length - 1];
  if (!ultima || ultima.tipo_recurso) x = agregarSeccion(x, 'OTROS CARGOS', null);
  return agregarPaso(x, x.secciones.length - 1);
}

/** Lo que se ve y se edita del nombre en modo simple: lo que va antes de « = ». */
export const nombreEditable = (p: PasoModelo) => p.etiqueta.split(' = ')[0];

/** Cambia solo el nombre y conserva el resto de la etiqueta («= {pct}% DEL SUBTOTAL…»). */
export function renombrarPaso(p: PasoModelo, nombre: string): string {
  const i = p.etiqueta.indexOf(' = ');
  return i < 0 ? nombre : `${nombre}${p.etiqueta.slice(i)}`;
}

/** «Se calcula sobre», en palabras y sin letras. */
export function baseTexto(m: ModeloCostos, si: number, p: PasoModelo, mapa: Map<string, Ref>): string {
  if (!p.base.length) return '—';
  const s = m.secciones[si];
  // «todo lo anterior»: el total de las secciones previas y, si esta sección solo tiene porcentajes, los conceptos que están antes
  const previas = [...todoAnterior(m, si), ...(s.tipo_recurso ? [] : s.pasos.slice(0, s.pasos.indexOf(p)).map((q) => q.codigo))];
  if (previas.length && p.base.length === previas.length && previas.every((c) => p.base.includes(c))) return 'todo lo anterior';
  const nombres = [...new Set(p.base.map((r) => (mapa.get(r)?.nombre ?? r).replace(/^TOTAL\s+/i, '').toLowerCase()))];
  return nombres.join(' + ');
}

export function agregarSeccion(m: ModeloCostos, titulo: string, tipo: string | null): ModeloCostos {
  const x = copia(m);
  const t = titulo.trim().toUpperCase() || 'NUEVA SECCIÓN';
  x.secciones.push({ codigo: codigoNuevo(x, 'seccion'), titulo: t, tipo_recurso: tipo, activo: true, etiqueta_total: `TOTAL ${t}`, pasos: [] });
  return x;
}

export function borrarSeccion(m: ModeloCostos, si: number): ModeloCostos {
  const x = copia(m); const [s] = x.secciones.splice(si, 1);
  const fuera = new Set<string>([s.codigo, directoDe(s), ...s.pasos.map((p) => p.codigo)]);
  for (const o of x.secciones) for (const p of o.pasos) p.base = p.base.filter((r) => !fuera.has(r));
  return x;
}

/** Cuántas fórmulas de otras secciones dependen de esta (para avisar antes de borrar). */
export function usosDeSeccion(m: ModeloCostos, si: number): number {
  const s = m.secciones[si];
  const propios = new Set<string>([s.codigo, directoDe(s), ...s.pasos.map((p) => p.codigo)]);
  return m.secciones.reduce((n, o, i) => n + (i === si ? 0 : o.pasos.filter((p) => p.base.some((r) => propios.has(r))).length), 0);
}

export function moverSeccion(m: ModeloCostos, si: number, d: -1 | 1): ModeloCostos {
  const x = copia(m); const j = si + d;
  if (j < 0 || j >= x.secciones.length) return m;
  [x.secciones[si], x.secciones[j]] = [x.secciones[j], x.secciones[si]];
  return x;
}
