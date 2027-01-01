/** Seguimiento global de lo que la API está haciendo: alimenta la barra superior, el aviso flotante («Calculando…» → «✓ Listo»)
 *  y el giro en el botón que se pulsó. Se engancha en un solo lugar (api.ts), así sirve para todos los botones de la app. */
import { useSyncExternalStore } from 'react';

export interface EstadoActividad {
  fase: 'inactivo' | 'trabajando' | 'listo';
  texto: string;
  /** Frases que se van alternando bajo el título mientras el cálculo sigue en marcha (vacío = ninguna). */
  pasos: string[];
  desde: number; // marca de tiempo en que empezó a trabajar
}

const INACTIVO: EstadoActividad = { fase: 'inactivo', texto: '', pasos: [], desde: 0 };
const RETARDO_ESPECIFICA_MS = 300;  // un cálculo conocido avisa casi de inmediato…
const RETARDO_GUARDAR_MS = 700;     // …un guardado genérico espera un poco…
const RETARDO_LEER_MS = 1600;       // …y una simple consulta solo avisa si de verdad tarda (así nada parpadea)
const DURACION_LISTO_MS = 2600;
const RETARDO_BOTON_MS = 250;

// Estas tres solo cuentan como «cálculo» cuando la llamada escribe (POST…): las consultas GET de opciones y listados son instantáneas.
const CALCULO_ACERO = /\/rendimientos\/acero\/(planilla|verificar|desde-cuantia)/;
const CALCULO_RENDIMIENTO = /\/rendimientos\/(?!opciones|acero\/referencia)/;
const CONSULTA_IA = /\/ia\/(chat|sesiones\/\d+\/mensajes|propuestas\/\d+\/(aplicar|deshacer))/;
const SOLO_AL_ESCRIBIR = new Set<RegExp>([CALCULO_ACERO, CALCULO_RENDIMIENTO, CONSULTA_IA]);

/** [mientras trabaja, al terminar, frases que se alternan]; `null` al terminar = no se avisa. El orden importa: gana la primera que coincide. */
const ETIQUETAS: [RegExp, [string, string | null, string[]?]][] = [
  [/^\/ia\/voz/, ['Transcribiendo tu nota de voz', null]],
  [/\/cronograma\/pdf/, ['Preparando el PDF del cronograma', 'PDF del cronograma listo', ['Dibujando el diagrama de barras', 'Ajustando las páginas', 'Casi listo, armando el archivo']]],
  [/\/cronograma/, ['Calculando el cronograma', 'Cronograma calculado', ['Ordenando las actividades', 'Buscando la ruta crítica', 'Repartiendo las cuadrillas', 'Ajustando el plazo de la obra']]],
  [/\/exportar/, ['Preparando el Excel', 'Excel listo', ['Armando las hojas del presupuesto', 'Calculando los totales', 'Dando formato a las tablas']]],
  [/\/pdf/, ['Preparando el PDF', 'PDF listo', ['Armando el formulario', 'Calculando los totales', 'Ajustando las páginas']]],
  [/\/vincular-auto/, ['Vinculando con tus bibliotecas', 'Vinculación terminada', ['Comparando cada ítem con tus APU', 'Buscando las mejores coincidencias', 'Revisando unidades y precios']]],
  [/\/unificar-recursos/, ['Unificando los precios de los recursos', 'Precios unificados', ['Agrupando los recursos repetidos', 'Recalculando los análisis de precios']]],
  [/\/completar-con-estimaciones/, ['Calculando las estimaciones', 'Estimaciones aplicadas', ['Buscando referencias de precio', 'Estimando cantidades faltantes', 'Recalculando el presupuesto']]],
  [/\/(importar-)?licitacion/, ['Leyendo la licitación', 'Documentos importados', ['Reconociendo DBC y especificaciones', 'Buscando los volúmenes de obra', 'Uniendo cada especificación con su ítem']]],
  [/\/importar-b1/, ['Leyendo el B-1', 'B-1 importado', ['Abriendo el PDF', 'Reconociendo módulos e ítems', 'Leyendo cantidades y unidades']]],
  [/\/importar-form100/, ['Leyendo el formulario', 'Formulario importado', ['Abriendo el archivo', 'Reconociendo los ítems', 'Leyendo cantidades y unidades']]],
  [/\/importar-excel/, ['Importando la biblioteca', 'Biblioteca importada', ['Leyendo las filas del Excel', 'Armando los análisis de precios', 'Revisando que todo cuadre']]],
  [/\/especificaciones/, ['Leyendo las especificaciones', 'Especificaciones leídas', ['Abriendo el documento', 'Buscando lo que pide cada ítem']]],
  [/\/bim\/.*\/(lote|finalizar)/, ['Guardando el modelo BIM', 'Modelo guardado', ['Enviando los elementos del modelo', 'Calculando las cantidades']]],
  [/\/bim\/(comparacion|vinculos\/previsualizar)/, ['Comparando con el modelo BIM', null, ['Cruzando ítems y elementos', 'Sumando las cantidades del modelo']]],
  [/\/ajuste\/(simular|aplicar)/, ['Calculando el ajuste del presupuesto', 'Ajuste calculado', ['Probando el ajuste', 'Recalculando los precios', 'Comparando con el total que buscas']]],
  [CALCULO_ACERO, ['Calculando el acero', null, ['Aplicando la norma', 'Haciendo las cuentas']]],
  [CALCULO_RENDIMIENTO, ['Calculando el rendimiento', null, ['Aplicando la fórmula', 'Sumando materiales, mano de obra y equipo']]],
  [CONSULTA_IA, ['Consultando al asistente', null, ['Leyendo tu consulta', 'Revisando tu proyecto', 'Pensando la respuesta']]],
  [/\/preguntas\/(responder|omitir|restaurar)/, ['Aplicando tu respuesta', 'Respuesta aplicada', ['Recalculando los precios afectados']]],
  [/\/restablecer/, ['Restableciendo al valor original', 'Valor restablecido']],
  [/\/duplicar/, ['Duplicando', 'Duplicado', ['Copiando módulos e ítems', 'Copiando los análisis de precios']]],
  [/\/desde-biblioteca/, ['Trayendo ítems de la biblioteca', 'Ítems agregados']],
  [/\/mover/, ['Moviendo', 'Movido']],
  [/^\/proyectos$/, ['Creando el proyecto', 'Proyecto creado', ['Preparando los módulos', 'Aplicando el modelo de costos']]],
  [/\/hoja-b2/, ['Calculando la hoja B-2', null, ['Sumando materiales', 'Sumando mano de obra y equipo', 'Aplicando beneficios e impuestos']]],
  [/\/(vincular|precio|precio-recurso|modelo-costos|agregar-desde-apu|agregar-recurso)(\?|$)/, ['Aplicando el cambio', 'Cambio aplicado', ['Recalculando el presupuesto']]],
];

interface Etiqueta { trabaja: string; listo: string | null; pasos: string[]; especifica: boolean; retardo: number }

function etiqueta(ruta: string, metodo: string): Etiqueta {
  for (const [re, [t, l, p]] of ETIQUETAS) if (re.test(ruta) && !(metodo === 'GET' && SOLO_AL_ESCRIBIR.has(re))) return { trabaja: t, listo: l, pasos: p ?? [], especifica: true, retardo: RETARDO_ESPECIFICA_MS };
  return metodo === 'GET'
    ? { trabaja: 'Cargando', listo: null, pasos: [], especifica: false, retardo: RETARDO_LEER_MS }
    : { trabaja: 'Guardando', listo: 'Guardado', pasos: [], especifica: false, retardo: RETARDO_GUARDAR_MS };
}

let estado = INACTIVO;
const oyentes = new Set<() => void>();
const poner = (e: EstadoActividad) => { estado = e; oyentes.forEach((f) => f()); };

let activas = 0;
let actual = etiqueta('', 'GET');
let desde = 0;
let temporizadorMostrar: number | undefined;
let temporizadorListo: number | undefined;
let avisoListo: string | null = null;
let mostradoTrabajando = false;
let huboFallo = false;

// Botón pulsado: se le pone el giro si la API empieza a trabajar justo después del clic.
let ultimoClic: { boton: HTMLButtonElement; t: number } | null = null;
const botonesGirando = new Set<HTMLButtonElement>();
let temporizadorBoton: number | undefined;

if (typeof document !== 'undefined') {
  document.addEventListener('click', (e) => {
    const b = (e.target as Element | null)?.closest?.('button');
    if (b && !b.disabled) ultimoClic = { boton: b, t: Date.now() };
  }, true);
}

function girar(b: HTMLButtonElement) {
  b.classList.add('cargando');
  b.setAttribute('aria-busy', 'true');
  botonesGirando.add(b);
}

function soltarBotones(exito: boolean) {
  window.clearTimeout(temporizadorBoton);
  botonesGirando.forEach((b) => {
    b.classList.remove('cargando');
    b.removeAttribute('aria-busy');
    if (exito && b.isConnected) {  // destello verde de «hecho» en el mismo botón
      b.classList.add('hecho');
      window.setTimeout(() => b.classList.remove('hecho'), 1400);
    }
  });
  botonesGirando.clear();
}

function empezar(ruta: string, metodo: string) {
  const e = etiqueta(ruta, metodo);
  if (activas === 0) {
    desde = Date.now();
    huboFallo = false;
    mostradoTrabajando = false;
    window.clearTimeout(temporizadorListo);
    if (estado.fase === 'listo') poner(INACTIVO);
  }
  activas += 1;
  if (e.especifica || !actual.especifica || activas === 1) actual = e;
  if (ultimoClic && Date.now() - ultimoClic.t < 700 && botonesGirando.size === 0) {
    const b = ultimoClic.boton;
    window.clearTimeout(temporizadorBoton);
    temporizadorBoton = window.setTimeout(() => { if (activas > 0 && b.isConnected) girar(b); }, RETARDO_BOTON_MS);
  }
  // Si ya se está mostrando y llega una operación más específica, se actualiza el texto al momento; si no, se espera su retardo.
  window.clearTimeout(temporizadorMostrar);
  const mostrar = () => {
    if (activas > 0) { mostradoTrabajando = true; poner({ fase: 'trabajando', texto: actual.trabaja, pasos: actual.pasos, desde }); }
  };
  if (mostradoTrabajando) mostrar();
  else temporizadorMostrar = window.setTimeout(mostrar, actual.retardo);
  if (metodo !== 'GET' && e.listo) avisoListo = e.listo;  // solo las acciones que cambian algo avisan «listo»
}

function terminar(exito: boolean) {
  activas = Math.max(0, activas - 1);
  if (!exito) huboFallo = true;
  if (activas > 0) return;
  window.clearTimeout(temporizadorMostrar);
  soltarBotones(!huboFallo);
  // Un cálculo o una exportación (las que tienen frases de espera) avisa siempre; lo demás, solo si tardó lo bastante como para verse «trabajando»
  // (así editar un precio, que responde al instante, no muestra un «listo» a cada cambio).
  if (!huboFallo && avisoListo && (actual.pasos.length > 0 || mostradoTrabajando)) {
    poner({ fase: 'listo', texto: avisoListo, pasos: [], desde });
    window.clearTimeout(temporizadorListo);
    temporizadorListo = window.setTimeout(() => poner(INACTIVO), DURACION_LISTO_MS);
  } else {
    poner(INACTIVO);
  }
  avisoListo = null;
}

/** Marca una llamada a la API como «en curso» mientras la promesa no termina. */
export function rastrear<T>(ruta: string, metodo: string, promesa: Promise<T>): Promise<T> {
  const m = metodo.toUpperCase();
  empezar(ruta, m);
  return promesa.then(
    (v) => { terminar(true); return v; },
    (e) => { terminar(false); throw e; },
  );
}

export function useActividad(): EstadoActividad {
  return useSyncExternalStore(
    (f) => { oyentes.add(f); return () => { oyentes.delete(f); }; },
    () => estado,
  );
}
