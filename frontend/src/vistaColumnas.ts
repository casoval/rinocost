/** Vista de columnas de la tabla del presupuesto (sin pantalla): qué columnas hay, en qué orden y cuáles se ven. Es POR PROYECTO.
 *  El servidor (services/vista_columnas.py) es quien guarda y valida; aquí solo se acomoda la lista antes de mandarla y se la lee para dibujar la tabla. */
import type { ValorCelda } from './reglas';
import type { ClaveAnalisis, ColumnaOut, CostosItem, ItemOut, VistaColumna } from './types';

export const PREFIJO_PROPIA = 'x:';
export const idDePropia = (c: ColumnaOut) => PREFIJO_PROPIA + c.clave;

export type GrupoColumna = 'presupuesto' | 'analisis' | 'obra' | 'costo_unitario' | 'costo_parcial';

export interface Integrada {
  id: string;
  titulo: string;
  ayuda: string;
  numerica: boolean;
  grupo: GrupoColumna;
  ocultable: boolean;
  /** De dónde sale su valor: la clave en `costos_unitarios` / `costos_parciales` del ítem. Solo las de costos. */
  costo?: { clave: keyof CostosItem; parcial: boolean };
  /** La clave en `analisis` del ítem. Solo las de incidencia y Pareto. */
  analisis?: ClaveAnalisis;
  /** El campo del ítem. Solo las de obra (horas-hombre y estado del APU). */
  obra?: 'horas_hombre' | 'horas_hombre_parcial' | 'estado_apu';
}

const VACIO_DIRECTO = 'Vacío si el ítem no tiene un APU completo.';
const VACIO_MODELO = 'Vacío si el precio se escribió a mano, el APU no está completo o el modelo de costos del proyecto no tiene esa sección.';
const AYUDAS: Record<keyof CostosItem, string> = {
  materiales: `Materiales por unidad, según el APU. ${VACIO_DIRECTO}`,
  mano_obra: `Jornales del APU por unidad, SIN cargas sociales ni impuestos de mano de obra. El total que imprime la hoja B-2 está en «Total mano de obra (B-2)». ${VACIO_DIRECTO}`,
  equipo: `Equipo del APU por unidad, SIN el porcentaje de herramientas. El total que imprime la hoja B-2 está en «Total equipo (B-2)». ${VACIO_DIRECTO}`,
  directo: `Materiales + mano de obra + equipo del APU, por unidad. ${VACIO_DIRECTO}`,
  b2_materiales: `Total de la sección «Materiales» de la hoja B-2, tal como se imprime. ${VACIO_MODELO}`,
  b2_mano_obra: `Total de la sección «Mano de obra» de la hoja B-2, tal como se imprime: los jornales más las cargas sociales y el IVA de mano de obra que defina el modelo de costos. ${VACIO_MODELO}`,
  b2_equipo: `Total de la sección «Equipo» de la hoja B-2, tal como se imprime: el equipo más el porcentaje de herramientas que defina el modelo de costos. ${VACIO_MODELO}`,
  gastos_generales: `Total de gastos generales por unidad, como lo imprime la hoja B-2. ${VACIO_MODELO}`,
  utilidad: `Total de utilidad por unidad, como lo imprime la hoja B-2. ${VACIO_MODELO}`,
  impuestos: `Total de impuestos por unidad, como lo imprime la hoja B-2. ${VACIO_MODELO}`,
};
const NOTA_PARCIAL = ' Aquí multiplicado por la cantidad del ítem; se suma por módulo y en todo el proyecto, solo con los ítems que tienen dato.';
/** Las claves que salen del modelo de costos del proyecto (no de los recursos del APU directamente). */
export const DEL_MODELO: (keyof CostosItem)[] = ['b2_materiales', 'b2_mano_obra', 'b2_equipo', 'gastos_generales', 'utilidad', 'impuestos'];
/** Las seis secciones de la hoja B-2: sumadas dan el precio unitario del ítem. */
export const COMPOSICION_B2 = ['b2_materiales', 'b2_mano_obra', 'b2_equipo', 'gastos_generales', 'utilidad', 'impuestos'];
export const COMPOSICION_B2_PARCIAL = COMPOSICION_B2.map((i) => 'parcial_' + i);

const costo = (id: string, titulo: string, clave: keyof CostosItem, parcial: boolean): Integrada => ({
  id, titulo, ayuda: AYUDAS[clave] + (parcial ? NOTA_PARCIAL : ''), numerica: true, grupo: parcial ? 'costo_parcial' : 'costo_unitario', ocultable: true, costo: { clave, parcial },
});

const analisis = (id: ClaveAnalisis, titulo: string, ayuda: string): Integrada => ({ id, titulo, ayuda, numerica: id !== 'abc', grupo: 'analisis', ocultable: true, analisis: id });
export const COLUMNAS_ANALISIS: ClaveAnalisis[] = ['inc_modulo', 'inc_proyecto', 'inc_acumulada', 'abc'];

/** Las columnas que trae la aplicación, en el orden en que se ofrecen (el mismo del servidor). */
export const CATALOGO: Integrada[] = [
  { id: 'n', titulo: 'N°', ayuda: 'Número del ítem.', numerica: true, grupo: 'presupuesto', ocultable: true },
  { id: 'descripcion', titulo: 'Descripción', ayuda: 'Siempre se ve: ahí están las acciones de cada ítem.', numerica: false, grupo: 'presupuesto', ocultable: false },
  { id: 'unidad', titulo: 'Unidad', ayuda: 'Unidad de medida del ítem.', numerica: false, grupo: 'presupuesto', ocultable: true },
  { id: 'cantidad', titulo: 'Cantidad', ayuda: 'Cantidad del ítem.', numerica: true, grupo: 'presupuesto', ocultable: true },
  { id: 'precio', titulo: 'Precio unitario', ayuda: 'Precio final por unidad, con gastos generales, utilidad e impuestos si el proyecto los tiene.', numerica: true, grupo: 'presupuesto', ocultable: true },
  { id: 'total', titulo: 'Total', ayuda: 'Cantidad × precio unitario.', numerica: true, grupo: 'presupuesto', ocultable: true },
  costo('materiales', 'Materiales (directos)', 'materiales', false),
  costo('mano_obra', 'Mano de obra (directa)', 'mano_obra', false),
  costo('equipo', 'Equipo (directo)', 'equipo', false),
  costo('costo_directo', 'Costo directo', 'directo', false),
  costo('b2_materiales', 'Total materiales (B-2)', 'b2_materiales', false),
  costo('b2_mano_obra', 'Total mano de obra (B-2)', 'b2_mano_obra', false),
  costo('b2_equipo', 'Total equipo (B-2)', 'b2_equipo', false),
  costo('gastos_generales', 'Gastos generales', 'gastos_generales', false),
  costo('utilidad', 'Utilidad', 'utilidad', false),
  costo('impuestos', 'Impuestos', 'impuestos', false),
  costo('parcial_materiales', 'Materiales directos (parcial)', 'materiales', true),
  costo('parcial_mano_obra', 'Mano de obra directa (parcial)', 'mano_obra', true),
  costo('parcial_equipo', 'Equipo directo (parcial)', 'equipo', true),
  costo('parcial_directo', 'Costo directo (parcial)', 'directo', true),
  costo('parcial_b2_materiales', 'Total materiales B-2 (parcial)', 'b2_materiales', true),
  costo('parcial_b2_mano_obra', 'Total mano de obra B-2 (parcial)', 'b2_mano_obra', true),
  costo('parcial_b2_equipo', 'Total equipo B-2 (parcial)', 'b2_equipo', true),
  costo('parcial_gastos_generales', 'Gastos generales (parcial)', 'gastos_generales', true),
  costo('parcial_utilidad', 'Utilidad (parcial)', 'utilidad', true),
  costo('parcial_impuestos', 'Impuestos (parcial)', 'impuestos', true),
  analisis('inc_modulo', 'Incidencia en el módulo', 'Cuánto pesa el total del ítem dentro de su módulo.'),
  analisis('inc_proyecto', 'Incidencia en el proyecto', 'Cuánto pesa el total del ítem en todo el proyecto. En la fila del módulo: el peso del módulo.'),
  analisis('inc_acumulada', 'Acumulado (Pareto)', 'Sumando los ítems del más caro al más barato, qué parte del proyecto va cubierta hasta este. Ordena por esta columna para ver el Pareto.'),
  analisis('abc', 'Clase ABC', 'A: los ítems más caros que juntos llegan al 80 % del proyecto. B: los siguientes hasta el 95 %. C: el resto.'),
  { id: 'horas_hombre', titulo: 'Horas-hombre por unidad', ayuda: 'Suma de la mano de obra del APU por unidad del ítem (una línea en días cuenta 8 horas). Vacía si falta algún dato.', numerica: true, grupo: 'obra', ocultable: true, obra: 'horas_hombre' },
  { id: 'parcial_horas_hombre', titulo: 'Horas-hombre (parcial)', ayuda: 'Las horas-hombre por unidad por la cantidad del ítem; se suman por módulo y en todo el proyecto.', numerica: true, grupo: 'obra', ocultable: true, obra: 'horas_hombre_parcial' },
  { id: 'estado_apu', titulo: 'Estado del APU', ayuda: 'Completo, Con pendientes, Sin APU o Precio directo.', numerica: false, grupo: 'obra', ocultable: true, obra: 'estado_apu' },
];
export const INTEGRADAS = new Map(CATALOGO.map((c) => [c.id, c]));
export const FIJAS = ['n', 'descripcion', 'unidad', 'cantidad', 'precio', 'total'];

/** Una columna de la tabla, lista para dibujar: integrada o propia. */
export type ColTabla =
  | { id: string; propia: false; def: Integrada; visible: boolean; ancho?: number }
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
    if (def) salida.push({ id: e.id, visible: def.ocultable ? e.visible : true, ...(e.ancho ? { ancho: e.ancho } : {}) });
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
    if (def) salida.push({ id: e.id, propia: false, def, visible: e.visible, ...(e.ancho ? { ancho: e.ancho } : {}) });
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

/** Muestra además estas columnas (un atajo para un grupo, p. ej. la composición del precio de la hoja B-2). No cambia el orden. */
export const mostrarIds = (vista: VistaColumna[], ids: string[]): VistaColumna[] => vista.map((e) => (ids.includes(e.id) ? { ...e, visible: true } : e));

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

// ---- Ancho y arrastre ----

/** Los mismos límites que el servidor (vista_columnas.py): las propias no bajan de 60. */
export const ANCHO_MIN = 40;
export const ANCHO_MIN_PROPIA = 60;
export const ANCHO_MAX = 600;
export const acotarAncho = (id: string, px: number) =>
  Math.round(Math.max(id.startsWith(PREFIJO_PROPIA) ? ANCHO_MIN_PROPIA : ANCHO_MIN, Math.min(ANCHO_MAX, px)));

/** Pide un ancho para una columna (null = volver al automático). */
export const ponerAncho = (vista: VistaColumna[], id: string, ancho: number | null): VistaColumna[] =>
  vista.map((e) => (e.id === id ? { ...e, ancho: ancho === null ? null : acotarAncho(id, ancho) } : e));

/** Deja la columna `id` justo antes o justo después de `destino` (al soltarla sobre ese encabezado). */
export function moverJunto(vista: VistaColumna[], id: string, destino: string, antes: boolean): VistaColumna[] {
  const movida = vista.find((e) => e.id === id);
  if (!movida || id === destino || !vista.some((e) => e.id === destino)) return vista;
  const sig = vista.filter((e) => e.id !== id);
  sig.splice(sig.findIndex((e) => e.id === destino) + (antes ? 0 : 1), 0, movida);
  return sig.every((e, k) => e === vista[k]) ? vista : sig;
}

// ---- Columnas que se quedan fijas a la izquierda al desplazar de lado ----

export const ANCHO_N = 64; // px: el mismo del CSS (th.col-n), salvo que la persona le haya dado otro ancho

/** N° y Descripción se inmovilizan SOLO si abren la tabla (como «inmovilizar paneles»): N° en 0, Descripción a continuación.
 *  Si la persona pone otra columna antes, no se inmoviliza nada: no hay un ancho conocido sobre el cual apoyar la siguiente. */
export function pegadas(visibles: ColTabla[]): { izquierda: Map<string, number>; ultima: string | null } {
  const izquierda = new Map<string, number>();
  let ultima: string | null = null;
  let borde = 0;
  for (const c of visibles) {
    if (c.id === 'n') { izquierda.set(c.id, borde); borde += (!c.propia && c.ancho) || ANCHO_N; ultima = c.id; continue; }
    if (c.id === 'descripcion') { izquierda.set(c.id, borde); ultima = c.id; }
    break; // tras la descripción (de ancho variable) no se apoya nada más
  }
  return { izquierda, ultima };
}

// ---- Módulo y pie: cuántas celdas ocupa el rótulo antes de la primera columna con total ----

/** Las columnas que llevan total en la fila del módulo y al pie: las propias numéricas que lo piden y las de costos parciales. */
export const llevaTotal = (c: ColTabla): boolean => (c.propia ? !!c.col.config.total && c.col.config.total !== 'ninguno' : c.def.grupo === 'costo_parcial' || c.id === 'inc_proyecto' || c.id === 'parcial_horas_hombre');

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

// ---- Filtrar y ordenar por una columna integrada ----
// El filtro y el orden (vista.ts) trabajan con columnas propias. Para no duplicarlos, cada integrada se presenta como una «columna virtual»
// (clave «@id», con su tipo) y un lector que toma su valor del ítem: así sirven el mismo filtro, el mismo orden y los mismos campos del menú.

export const PREFIJO_VIRTUAL = '@';
const TIPO_VIRTUAL: Record<string, ColumnaOut['tipo']> = { n: 'numero', descripcion: 'texto', unidad: 'texto', cantidad: 'numero', precio: 'moneda', total: 'moneda' };

export function columnaFiltrable(def: Integrada): ColumnaOut {
  return { id: -1, clave: PREFIJO_VIRTUAL + def.id, titulo: def.titulo, tipo: def.costo ? 'moneda' : def.analisis || def.obra ? (def.numerica ? 'numero' : 'texto') : TIPO_VIRTUAL[def.id], orden: 0, config: {}, en_uso: 0 };
}

/** El valor de una columna integrada en un ítem (vacío si no hay dato: así «vacías» y el orden se portan como en las columnas propias). */
export function valorIntegrada(it: ItemOut, id: string): ValorCelda {
  switch (id) {
    case 'n': return String(it.numero);
    case 'descripcion': return it.descripcion;
    case 'unidad': return it.unidad || null;
    case 'cantidad': return it.cantidad ?? null; // «por definir» y otros textos no son un número
    case 'precio': return it.precio_unitario ?? null;
    case 'total': return it.total ?? null;
    default: {
      const def = INTEGRADAS.get(id);
      if (def?.obra) return it[def.obra] ?? null;
      if (def?.analisis) return it.analisis?.[def.analisis] ?? null;
      const costo = def?.costo;
      if (!costo) return null;
      return (costo.parcial ? it.costos_parciales : it.costos_unitarios)?.[costo.clave] ?? null;
    }
  }
}

// ---- Menú «Columnas»: grupos y buscador ----

export const GRUPOS_MENU: { id: GrupoColumna | 'propias'; titulo: string }[] = [
  { id: 'presupuesto', titulo: 'Presupuesto' }, { id: 'analisis', titulo: 'Incidencia y Pareto' }, { id: 'obra', titulo: 'Obra' }, { id: 'costo_unitario', titulo: 'Costos por unidad' },
  { id: 'costo_parcial', titulo: 'Costos parciales (× cantidad)' }, { id: 'propias', titulo: 'Mis columnas' },
];

const sinTildes = (t: string) => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

/** Las columnas repartidas por grupo y filtradas por lo que se escribió (sin importar tildes ni mayúsculas). Los grupos vacíos no salen. */
export function agrupar(todas: ColTabla[], busqueda = '') {
  const q = sinTildes(busqueda.trim());
  return GRUPOS_MENU.map((g) => ({
    ...g,
    columnas: todas.filter((c) => (c.propia ? 'propias' : c.def.grupo) === g.id && (!q || sinTildes(c.propia ? c.col.titulo : c.def.titulo).includes(q))),
  })).filter((g) => g.columnas.length > 0);
}
