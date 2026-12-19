/** Vista de columnas de la tabla del presupuesto (sin pantalla): qué columnas hay, en qué orden y cuáles se ven. Es POR PROYECTO.
 *  El servidor (services/vista_columnas.py) es quien guarda y valida; aquí solo se acomoda la lista antes de mandarla y se la lee para dibujar la tabla. */
import type { ColumnaOut, CostosItem, VistaColumna } from './types';

export const PREFIJO_PROPIA = 'x:';
export const idDePropia = (c: ColumnaOut) => PREFIJO_PROPIA + c.clave;

export type GrupoColumna = 'presupuesto' | 'costo_unitario' | 'costo_parcial';

export interface Integrada {
  id: string;
  titulo: string;
  ayuda: string;
  numerica: boolean;
  grupo: GrupoColumna;
  ocultable: boolean;
  /** De dónde sale su valor: la clave en `costos_unitarios` / `costos_parciales` del ítem. Solo las de costos. */
  costo?: { clave: keyof CostosItem; parcial: boolean };
}

const VACIO_DIRECTO = 'Vacío si el ítem no tiene un APU completo.';
const VACIO_INDIRECTO = 'Vacío si el precio se escribió a mano, el APU no está completo o el modelo de costos del proyecto no tiene esa sección.';
const AYUDAS: Record<keyof CostosItem, string> = {
  materiales: `Materiales por unidad, según el APU. ${VACIO_DIRECTO}`,
  mano_obra: `Jornales del APU por unidad, SIN cargas sociales ni impuestos de mano de obra (la hoja B-2 los suma dentro de «Mano de obra»). ${VACIO_DIRECTO}`,
  equipo: `Equipo del APU por unidad, SIN el porcentaje de herramientas que la hoja B-2 suma después. ${VACIO_DIRECTO}`,
  directo: `Materiales + mano de obra + equipo del APU, por unidad. ${VACIO_DIRECTO}`,
  gastos_generales: `Gastos generales por unidad, según el modelo de costos del proyecto. ${VACIO_INDIRECTO}`,
  utilidad: `Utilidad por unidad, según el modelo de costos del proyecto. ${VACIO_INDIRECTO}`,
  impuestos: `Impuestos por unidad, según el modelo de costos del proyecto. ${VACIO_INDIRECTO}`,
};
const NOTA_PARCIAL = ' Aquí multiplicado por la cantidad del ítem; se suma por módulo y en todo el proyecto, solo con los ítems que tienen dato.';
/** Las claves que vienen del modelo de costos del proyecto (no del APU directamente). */
export const INDIRECTOS: (keyof CostosItem)[] = ['gastos_generales', 'utilidad', 'impuestos'];

const costo = (id: string, titulo: string, clave: keyof CostosItem, parcial: boolean): Integrada => ({
  id, titulo, ayuda: AYUDAS[clave] + (parcial ? NOTA_PARCIAL : ''), numerica: true, grupo: parcial ? 'costo_parcial' : 'costo_unitario', ocultable: true, costo: { clave, parcial },
});

/** Las columnas que trae la aplicación, en el orden en que se ofrecen (el mismo del servidor). */
export const CATALOGO: Integrada[] = [
  { id: 'n', titulo: 'N°', ayuda: 'Número del ítem.', numerica: true, grupo: 'presupuesto', ocultable: true },
  { id: 'descripcion', titulo: 'Descripción', ayuda: 'Siempre se ve: ahí están las acciones de cada ítem.', numerica: false, grupo: 'presupuesto', ocultable: false },
  { id: 'unidad', titulo: 'Unidad', ayuda: 'Unidad de medida del ítem.', numerica: false, grupo: 'presupuesto', ocultable: true },
  { id: 'cantidad', titulo: 'Cantidad', ayuda: 'Cantidad del ítem.', numerica: true, grupo: 'presupuesto', ocultable: true },
  { id: 'precio', titulo: 'Precio unitario', ayuda: 'Precio final por unidad, con gastos generales, utilidad e impuestos si el proyecto los tiene.', numerica: true, grupo: 'presupuesto', ocultable: true },
  { id: 'total', titulo: 'Total', ayuda: 'Cantidad × precio unitario.', numerica: true, grupo: 'presupuesto', ocultable: true },
  costo('materiales', 'Materiales', 'materiales', false),
  costo('mano_obra', 'Mano de obra', 'mano_obra', false),
  costo('equipo', 'Equipo', 'equipo', false),
  costo('costo_directo', 'Costo directo', 'directo', false),
  costo('gastos_generales', 'Gastos generales', 'gastos_generales', false),
  costo('utilidad', 'Utilidad', 'utilidad', false),
  costo('impuestos', 'Impuestos', 'impuestos', false),
  costo('parcial_materiales', 'Materiales (parcial)', 'materiales', true),
  costo('parcial_mano_obra', 'Mano de obra (parcial)', 'mano_obra', true),
  costo('parcial_equipo', 'Equipo (parcial)', 'equipo', true),
  costo('parcial_directo', 'Costo directo (parcial)', 'directo', true),
  costo('parcial_gastos_generales', 'Gastos generales (parcial)', 'gastos_generales', true),
  costo('parcial_utilidad', 'Utilidad (parcial)', 'utilidad', true),
  costo('parcial_impuestos', 'Impuestos (parcial)', 'impuestos', true),
];
export const INTEGRADAS = new Map(CATALOGO.map((c) => [c.id, c]));
export const FIJAS = ['n', 'descripcion', 'unidad', 'cantidad', 'precio', 'total'];

/** Una columna de la tabla, lista para dibujar: integrada o propia. */
export type ColTabla =
  | { id: string; propia: false; def: Integrada; visible: boolean }
  | { id: string; propia: true; col: ColumnaOut; visible: boolean };

/** La lista completa y válida. El servidor ya la manda así; esto cubre un proyecto que llegue sin ella (o con una propia de más o de menos),
 *  para que la tabla nunca dependa de que la lista y las columnas coincidan. */
export function vistaCompleta(vista: VistaColumna[] | undefined, columnas: ColumnaOut[] | undefined): VistaColumna[] {
  const propias = [...(columnas ?? [])].sort((a, b) => a.orden - b.orden || a.id - b.id);
  const porId = new Map(propias.map((c) => [idDePropia(c), c]));
  const visiblePropia = (c: ColumnaOut) => c.config.visible !== false;
  const salida: VistaColumna[] = [];
  const vistos = new Set<string>();
  for (const e of vista ?? []) {
    if (vistos.has(e.id)) continue;
    const def = INTEGRADAS.get(e.id);
    const propia = porId.get(e.id);
    if (def) salida.push({ id: e.id, visible: def.ocultable ? e.visible : true });
    else if (propia) salida.push({ id: e.id, visible: visiblePropia(propia) });
    else continue;
    vistos.add(e.id);
  }
  const faltan = CATALOGO.filter((c) => !vistos.has(c.id));
  if (faltan.length > 0) {
    let lugar = 0;
    salida.forEach((e, k) => { if (!e.id.startsWith(PREFIJO_PROPIA)) lugar = k + 1; });
    salida.splice(lugar, 0, ...faltan.map((c) => ({ id: c.id, visible: FIJAS.includes(c.id) })));
  }
  for (const c of propias) if (!vistos.has(idDePropia(c))) salida.push({ id: idDePropia(c), visible: visiblePropia(c) });
  return salida;
}

/** Todas las columnas con su definición, en el orden de la vista (también las ocultas: sirven para el menú «Columnas»). */
export function columnasEnOrden(vista: VistaColumna[] | undefined, columnas: ColumnaOut[] | undefined): ColTabla[] {
  const porId = new Map((columnas ?? []).map((c) => [idDePropia(c), c]));
  const salida: ColTabla[] = [];
  for (const e of vistaCompleta(vista, columnas)) {
    const def = INTEGRADAS.get(e.id);
    if (def) salida.push({ id: e.id, propia: false, def, visible: e.visible });
    else {
      const col = porId.get(e.id);
      if (col) salida.push({ id: e.id, propia: true, col, visible: e.visible });
    }
  }
  return salida;
}

export const soloVisibles = (cs: ColTabla[]) => cs.filter((c) => c.visible);
/** ¿La tabla lleva algo además de las seis de siempre? Entonces es más ancha que la pantalla y se desplaza de lado. */
export const hayColumnasExtra = (visibles: ColTabla[]) => visibles.some((c) => c.propia || c.def.grupo !== 'presupuesto');

// ---- Operaciones sobre la lista (devuelven una lista nueva; la que se manda al servidor) ----

export const alternarVisible = (vista: VistaColumna[], id: string, visible: boolean): VistaColumna[] =>
  vista.map((e) => (e.id === id ? { ...e, visible: INTEGRADAS.get(id)?.ocultable === false ? true : visible } : e));

export const mostrarTodas = (vista: VistaColumna[]): VistaColumna[] => vista.map((e) => ({ ...e, visible: true }));

/** Mueve una columna al lado de su vecina VISIBLE (las ocultas se saltan: así un clic siempre cambia algo en pantalla). */
export function moverVisible(vista: VistaColumna[], id: string, direccion: 'izquierda' | 'derecha'): VistaColumna[] {
  const i = vista.findIndex((e) => e.id === id);
  if (i < 0) return vista;
  const paso = direccion === 'izquierda' ? -1 : 1;
  let j = i + paso;
  while (j >= 0 && j < vista.length && !vista[j].visible) j += paso;
  if (j < 0 || j >= vista.length) return vista;
  const sig = vista.slice();
  const [e] = sig.splice(i, 1);
  sig.splice(j, 0, e); // sin la columna movida, el lugar de la vecina ya corrió una posición: este índice la deja justo al otro lado
  return sig;
}

/** Cambia de lugar con la columna de al lado en la lista completa (para las flechas del menú «Columnas», que muestra también las ocultas). */
export function intercambiar(vista: VistaColumna[], id: string, direccion: 'arriba' | 'abajo'): VistaColumna[] {
  const i = vista.findIndex((e) => e.id === id);
  const j = direccion === 'arriba' ? i - 1 : i + 1;
  if (i < 0 || j < 0 || j >= vista.length) return vista;
  const sig = vista.slice();
  [sig[i], sig[j]] = [sig[j], sig[i]];
  return sig;
}

// ---- Columnas que se quedan fijas a la izquierda al desplazar de lado ----

export const ANCHO_N = 64; // px: el mismo del CSS (th.col-n)

/** N° y Descripción se inmovilizan SOLO si abren la tabla (como «inmovilizar paneles»): N° en 0, Descripción a continuación.
 *  Si la persona pone otra columna antes, no se inmoviliza nada: no hay un ancho conocido sobre el cual apoyar la siguiente. */
export function pegadas(visibles: ColTabla[]): { izquierda: Map<string, number>; ultima: string | null } {
  const izquierda = new Map<string, number>();
  let ultima: string | null = null;
  let borde = 0;
  for (const c of visibles) {
    if (c.id === 'n') { izquierda.set(c.id, borde); borde += ANCHO_N; ultima = c.id; continue; }
    if (c.id === 'descripcion') { izquierda.set(c.id, borde); ultima = c.id; }
    break; // tras la descripción (de ancho variable) no se apoya nada más
  }
  return { izquierda, ultima };
}

// ---- Módulo y pie: cuántas celdas ocupa el rótulo antes de la primera columna con total ----

/** Las columnas que llevan total en la fila del módulo y al pie: las propias numéricas que lo piden y las de costos parciales. */
export const llevaTotal = (c: ColTabla): boolean => (c.propia ? !!c.col.config.total && c.col.config.total !== 'ninguno' : c.def.grupo === 'costo_parcial');

export interface RepartoRotulo {
  antes: ColTabla[]; // celdas sueltas a la izquierda del rótulo (solo si una columna con total quedó antes de la Descripción)
  span: number; // cuántas columnas ocupa el rótulo
  despues: ColTabla[]; // celdas sueltas a la derecha: aquí van los totales
}

/** Cómo se reparten las celdas de la fila del módulo y del pie. Normalmente el rótulo empieza en la primera columna y llega hasta la primera con total.
 *  Si la persona puso una columna con total ANTES de la Descripción, el rótulo empieza en la Descripción y esa columna conserva su propia celda
 *  (si no, su total quedaría tapado por el rótulo y no se vería en ningún lado). */
export function repartoDelRotulo(visibles: ColTabla[]): RepartoRotulo {
  const desc = Math.max(0, visibles.findIndex((c) => c.id === 'descripcion'));
  const primero = visibles.findIndex(llevaTotal);
  const inicio = primero >= 0 && primero < desc ? desc : 0;
  const siguiente = visibles.findIndex((c, i) => i > inicio && llevaTotal(c));
  const fin = siguiente < 0 ? visibles.length : siguiente;
  return { antes: visibles.slice(0, inicio), span: Math.max(1, fin - inicio), despues: visibles.slice(fin) };
}
