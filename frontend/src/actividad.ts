/** Seguimiento global de lo que la API está haciendo: alimenta la barra superior, el aviso flotante («Calculando…» → «✓ Listo»)
 *  y el giro en el botón que se pulsó. Se engancha en un solo lugar (api.ts), así sirve para todos los botones de la app. */
import { useSyncExternalStore } from 'react';

export interface EstadoActividad {
  fase: 'inactivo' | 'trabajando' | 'listo';
  texto: string;
  desde: number; // marca de tiempo en que empezó a trabajar
}

const INACTIVO: EstadoActividad = { fase: 'inactivo', texto: '', desde: 0 };
const RETARDO_MOSTRAR_MS = 350; // lo que responde al instante no parpadea
const DURACION_LISTO_MS = 2600;
const RETARDO_BOTON_MS = 250;

/** [mientras trabaja, al terminar]; `null` al terminar = no se avisa. El orden importa: gana la primera que coincide. */
const ETIQUETAS: [RegExp, [string, string | null]][] = [
  [/\/cronograma\/pdf/, ['Preparando el PDF del cronograma', 'PDF del cronograma listo']],
  [/\/cronograma/, ['Calculando el cronograma', 'Cronograma calculado']],
  [/\/exportar/, ['Preparando el Excel', 'Excel listo']],
  [/\/pdf/, ['Preparando el PDF', 'PDF listo']],
  [/\/vincular-auto/, ['Vinculando con tus bibliotecas', 'Vinculación terminada']],
  [/\/unificar-recursos/, ['Unificando los precios de los recursos', 'Precios unificados']],
  [/\/completar-con-estimaciones/, ['Calculando las estimaciones', 'Estimaciones aplicadas']],
  [/\/importar-b1/, ['Leyendo el B-1', 'B-1 importado']],
  [/\/importar-excel/, ['Importando la biblioteca', 'Biblioteca importada']],
  [/\/especificaciones/, ['Leyendo las especificaciones', 'Especificaciones leídas']],
  [/\/preguntas\/(responder|omitir|restaurar)/, ['Aplicando tu respuesta', 'Respuesta aplicada']],
  [/\/restablecer/, ['Restableciendo al valor original', 'Valor restablecido']],
  [/\/duplicar/, ['Duplicando', 'Duplicado']],
  [/\/desde-biblioteca/, ['Trayendo ítems de la biblioteca', 'Ítems agregados']],
  [/\/mover/, ['Moviendo', 'Movido']],
  [/^\/proyectos$/, ['Creando el proyecto', 'Proyecto creado']],
  [/\/hoja-b2/, ['Calculando la hoja B-2', null]],
  [/\/(vincular|precio|precio-recurso|modelo-costos|agregar-desde-apu|agregar-recurso)(\?|$)/, ['Aplicando el cambio', 'Cambio aplicado']],
];

function etiqueta(ruta: string, metodo: string): { trabaja: string; listo: string | null; especifica: boolean } {
  for (const [re, [t, l]] of ETIQUETAS) if (re.test(ruta)) return { trabaja: t, listo: l, especifica: true };
  return metodo === 'GET' ? { trabaja: 'Cargando', listo: null, especifica: false } : { trabaja: 'Guardando', listo: 'Guardado', especifica: false };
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
  window.clearTimeout(temporizadorMostrar);
  temporizadorMostrar = window.setTimeout(() => {
    if (activas > 0) { mostradoTrabajando = true; poner({ fase: 'trabajando', texto: actual.trabaja, desde }); }
  }, RETARDO_MOSTRAR_MS);
  if (metodo !== 'GET' && e.listo) avisoListo = e.listo;  // solo las acciones que cambian algo avisan «listo»
}

function terminar(exito: boolean) {
  activas = Math.max(0, activas - 1);
  if (!exito) huboFallo = true;
  if (activas > 0) return;
  window.clearTimeout(temporizadorMostrar);
  soltarBotones(!huboFallo);
  // Un cálculo o una exportación avisa siempre; un guardado genérico solo si tardó lo bastante como para verse «trabajando».
  if (!huboFallo && avisoListo && (actual.especifica || mostradoTrabajando)) {
    poner({ fase: 'listo', texto: avisoListo, desde });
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
