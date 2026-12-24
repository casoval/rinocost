// Sugerencias mientras se escribe una fórmula. Lógica pura: qué se está escribiendo en el cursor y con qué se completa.

export interface Sugerencia {
  texto: string; // lo que se ve
  ayuda: string;
  insertar: string; // lo que reemplaza al trozo escrito
  cursor: number; // dónde queda el cursor, contado desde el inicio de lo insertado
}

interface Catalogo {
  columnas: { nombre: string; ayuda: string }[];
  funciones: { nombre: string; ayuda: string; maximo: number | null; agregado: string | null }[];
}

export interface Trozo {
  tipo: 'columna' | 'funcion';
  ini: number; // desde dónde se reemplaza
  fin: number;
  escrito: string;
}

const PALABRA = /[A-Za-zÁÉÍÓÚÜÑáéíóúüñ_][A-Za-zÁÉÍÓÚÜÑáéíóúüñ_0-9.]*$/;
const llano = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

/** Qué se está escribiendo justo antes del cursor: el nombre de una columna (tras «[»), el de una función, o nada. */
export function trozoEnCursor(formula: string, cursor: number): Trozo | null {
  const antes = formula.slice(0, cursor);
  let comillas = false;
  let corchete = -1;
  for (let i = 0; i < antes.length; i++) {
    const c = antes[i];
    if (corchete >= 0) { if (c === ']') corchete = -1; }
    else if (c === '"') comillas = !comillas;
    else if (c === '[' && !comillas) corchete = i;
  }
  if (comillas) return null;
  // si el cursor está en medio de una palabra no se sugiere nada: se estaría reescribiendo lo ya escrito
  if (/^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ_0-9.]/.test(formula.slice(cursor))) return null;
  if (corchete >= 0) {
    const cierra = formula.slice(cursor).startsWith(']') ? 1 : 0; // ya estaba cerrado: se reemplaza también ese «]»
    return { tipo: 'columna', ini: corchete, fin: cursor + cierra, escrito: antes.slice(corchete + 1) };
  }
  const palabra = PALABRA.exec(antes)?.[0];
  if (!palabra || /\d$/.test(antes.slice(0, antes.length - palabra.length))) return null;
  return { tipo: 'funcion', ini: cursor - palabra.length, fin: cursor, escrito: palabra };
}

/** Las sugerencias para ese trozo: primero lo que empieza igual, después lo que lo contiene (sin importar tildes). */
export function sugerencias(trozo: Trozo | null, catalogo: Catalogo, cuantas = 8): Sugerencia[] {
  if (!trozo) return [];
  const q = llano(trozo.escrito);
  const puntos = (nombre: string) => (llano(nombre).startsWith(q) ? 0 : llano(nombre).includes(q) ? 1 : 2);
  const elegir = <T extends { nombre: string }>(lista: T[]) =>
    lista.map((x) => [puntos(x.nombre), x] as const).filter(([p]) => p < 2).sort((a, b) => a[0] - b[0]).slice(0, cuantas).map(([, x]) => x);
  if (trozo.tipo === 'columna') {
    return elegir(catalogo.columnas).map((c) => ({ texto: c.nombre, ayuda: c.ayuda, insertar: `[${c.nombre}]`, cursor: c.nombre.length + 2 }));
  }
  if (q.length < 2) return [];
  return elegir(catalogo.funciones).map((f) => {
    const insertar = f.maximo === 0 ? `${f.nombre}()` : f.agregado ? `${f.nombre}([` : `${f.nombre}(`;
    return { texto: f.nombre, ayuda: f.ayuda, insertar, cursor: insertar.length };
  });
}
