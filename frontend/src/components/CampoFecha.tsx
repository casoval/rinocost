import { useEffect, useId, useMemo, useRef, useState, type ChangeEvent, type ClipboardEvent, type FocusEvent, type KeyboardEvent } from 'react';
import { createPortal } from 'react-dom';
import { hoy } from '../fechas';
import {
  aISO, aTexto, aTextoLargo, DIAS_CORTOS, DIAS_LARGOS, desdeISO, deTexto, diaDeLaSemana, diasDelMes, enmascarar, enmascararHora, fueraDeRango, horaValida, limitar, MESES,
  semanasDelMes, sumarDias, sumarMeses,
} from '../fechaCampo';
import { useFlotante } from './useFlotante';
import './campoFecha.css';

interface Props {
  /** La fecha como «AAAA-MM-DD» (o '' si no hay). Es el mismo formato de `<input type="date">`; aquí se escribe y se ve como «dd/mm/aaaa». */
  valor: string;
  /** Se llama cada vez que lo escrito (o elegido) pasa a ser una fecha válida, o se vacía. Mientras la fecha está incompleta no se llama. */
  alCambiar?: (iso: string) => void;
  /** Se llama al elegir en el calendario o al salir del campo, solo si la fecha cambió (para guardar en el servidor). Nunca con una fecha incompleta. */
  alConfirmar?: (iso: string) => void;
  min?: string;
  max?: string;
  /** Mes que muestra el calendario si todavía no hay fecha (por defecto, el de hoy). Para un cumpleaños conviene abrir cerca de la edad típica. */
  vistaInicial?: string;
  mensajeMax?: string;
  mensajeMin?: string;
  /** Nombre del campo para lectores de pantalla. */
  etiqueta: string;
  id?: string;
  className?: string;
  deshabilitado?: boolean;
  /** El campo ocupa todo el ancho de su contenedor (por ejemplo, una celda de tabla) en vez de su ancho mínimo. */
  llena?: boolean;
  /** Para celdas de una hoja: atributo `data-grupo` de la caja de texto (la navegación con Enter y flechas busca las celdas de la misma columna). */
  grupo?: string;
  /** Se llama primero con cada tecla de la caja de texto; si la maneja (preventDefault), el campo no hace nada más con ella. */
  alTeclear?: (e: KeyboardEvent<HTMLInputElement>) => void;
  /** Se llama al pegar en la caja de texto. Sin esto, pegar escribe el texto como siempre (y se le da forma de día/mes/año). */
  alPegar?: (e: ClipboardEvent<HTMLInputElement>) => void;
}

const IconoCalendario = () => (
  <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true" focusable="false">
    <rect x="2.5" y="4" width="15" height="13.5" rx="2" fill="none" stroke="currentColor" strokeWidth="1.5" />
    <path d="M2.5 8h15M6.5 2.5v3M13.5 2.5v3" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
  </svg>
);

/**
 * Campo de fecha en día/mes/año, con calendario en español (semana desde el lunes, meses y año a elegir).
 * Reemplaza a `<input type="date">`, que muestra la fecha en el idioma del navegador (mm/dd/aaaa en uno en inglés).
 * Se puede escribir (las barras se ponen solas) o elegir en el calendario, que se maneja también con el teclado.
 */
export function CampoFecha({ valor, alCambiar, alConfirmar, min, max, vistaInicial, mensajeMax, mensajeMin, etiqueta, id, className, deshabilitado, llena, grupo, alTeclear, alPegar }: Props) {
  const [texto, setTexto] = useState(aTexto(valor));
  const [tocado, setTocado] = useState(false);
  const [abierto, setAbierto] = useState(false);
  const [visto, setVisto] = useState({ a: 2000, m: 1 });
  const [foco, setFoco] = useState('');
  const raiz = useRef<HTMLSpanElement>(null);
  const entrada = useRef<HTMLInputElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const confirmada = useRef(valor);
  const pedirFoco = useRef(false);   // solo se mueve el foco al día cuando se abre o se navega con teclas, no cuando se toca el mes o el año
  const idBase = useId();
  const pos = useFlotante(raiz, panel, abierto, 300);

  // Si el valor cambia desde afuera (otra pantalla, un reinicio) se rehace el texto; lo que la persona está escribiendo a medias no se pisa.
  useEffect(() => {
    const actual = deTexto(texto) ?? '';
    if (valor !== actual && !(valor === '' && texto !== '' && actual === '')) setTexto(aTexto(valor));
    confirmada.current = valor;
    // eslint-disable-next-line react-hooks/exhaustive-deps -- solo cuando cambia el valor que llega de afuera
  }, [valor]);

  const iso = texto === '' ? '' : deTexto(texto);   // null: incompleta o una fecha que no existe
  const rango = iso ? fueraDeRango(iso, min, max) : null;
  let mensaje = '';
  if (iso === null && (tocado || texto.length >= 10)) mensaje = 'Escribe la fecha como día/mes/año, por ejemplo 15/03/1990.';
  else if (rango === 'despues') mensaje = mensajeMax ?? `La fecha no puede ser posterior al ${aTexto(max)}.`;
  else if (rango === 'antes') mensaje = mensajeMin ?? `La fecha no puede ser anterior al ${aTexto(min)}.`;

  function confirmar(valorActual: string | null) {
    if (valorActual === null) return;   // incompleta o inexistente: no se guarda
    if (valorActual !== '' && fueraDeRango(valorActual, min, max)) return;
    if (valorActual !== confirmada.current) {
      confirmada.current = valorActual;
      alConfirmar?.(valorActual);
    }
  }

  function escribir(e: ChangeEvent<HTMLInputElement>) {
    const t = enmascarar(e.target.value);
    setTexto(t);
    if (!alCambiar) return;
    const nuevo = t === '' ? '' : deTexto(t) ?? '';
    if (nuevo !== valor) alCambiar(nuevo);
  }

  function alSalir(e: FocusEvent) {
    const sig = e.relatedTarget as Node | null;
    if (sig && (raiz.current?.contains(sig) || panel.current?.contains(sig))) return;   // el foco sigue en el campo o en su calendario
    setTocado(true);
    setAbierto(false);
    confirmar(texto === '' ? '' : deTexto(texto));
  }

  // Al salir del cuadro de texto (aunque el foco pase al botón del calendario, que es parte del mismo campo) se confirma lo escrito y se avisa si falta algo,
  // igual que hacía el campo nativo. `confirmar` no repite una fecha que ya se confirmó.
  function alSalirDelTexto() {
    setTocado(true);
    confirmar(texto === '' ? '' : deTexto(texto));
  }

  // ---- calendario ----
  function abrir() {
    if (deshabilitado) return;
    const base = limitar(iso || vistaInicial || hoy(), min, max);
    const d = desdeISO(base)!;
    setVisto({ a: d.a, m: d.m });
    setFoco(base);
    pedirFoco.current = true;
    setAbierto(true);
  }

  function cerrar(devolverFoco = true) {
    setAbierto(false);
    if (devolverFoco) entrada.current?.focus();
  }

  function elegir(dia: string) {
    setTexto(aTexto(dia));
    alCambiar?.(dia);
    confirmar(dia);
    cerrar();
  }

  function borrar() {
    setTexto('');
    alCambiar?.('');
    confirmar('');
    cerrar();
  }

  useEffect(() => {
    if (!abierto) return;
    const fuera = (e: PointerEvent) => {
      const t = e.target as Node;
      if (!raiz.current?.contains(t) && !panel.current?.contains(t)) setAbierto(false);
    };
    document.addEventListener('pointerdown', fuera);
    return () => document.removeEventListener('pointerdown', fuera);
  }, [abierto]);

  useEffect(() => {
    if (!abierto || !pos || !pedirFoco.current) return;
    pedirFoco.current = false;
    panel.current?.querySelector<HTMLButtonElement>(`button[data-fecha="${foco}"]`)?.focus({ preventScroll: true });
  }, [abierto, pos, foco, visto]);

  function irA(a: number, m: number) {
    const dia = Math.min(desdeISO(foco)?.d ?? 1, diasDelMes(a, m));
    const nuevo = limitar(aISO(a, m, dia), min, max);
    const d = desdeISO(nuevo)!;
    setVisto({ a: d.a, m: d.m });
    setFoco(nuevo);
  }

  function teclasDelCalendario(e: KeyboardEvent<HTMLTableElement>) {
    let n: string;
    switch (e.key) {
      case 'ArrowLeft': n = sumarDias(foco, -1); break;
      case 'ArrowRight': n = sumarDias(foco, 1); break;
      case 'ArrowUp': n = sumarDias(foco, -7); break;
      case 'ArrowDown': n = sumarDias(foco, 7); break;
      case 'Home': n = sumarDias(foco, -diaDeLaSemana(foco)); break;
      case 'End': n = sumarDias(foco, 6 - diaDeLaSemana(foco)); break;
      case 'PageUp': n = sumarMeses(foco, e.shiftKey ? -12 : -1); break;
      case 'PageDown': n = sumarMeses(foco, e.shiftKey ? 12 : 1); break;
      default: return;
    }
    e.preventDefault();
    n = limitar(n, min, max);
    const d = desdeISO(n)!;
    pedirFoco.current = true;
    setFoco(n);
    setVisto({ a: d.a, m: d.m });
  }

  const semanas = useMemo(() => semanasDelMes(visto.a, visto.m), [visto]);
  const hoyISO = hoy();
  const anioHoy = Number(hoyISO.slice(0, 4));
  const aMin = Math.min(min ? desdeISO(min)?.a ?? anioHoy - 100 : anioHoy - 100, visto.a);
  const aMax = Math.max(max ? desdeISO(max)?.a ?? anioHoy + 20 : anioHoy + 20, visto.a);
  const anios = Array.from({ length: aMax - aMin + 1 }, (_, i) => aMin + i);
  if (max && max <= hoyISO) anios.reverse();   // fechas pasadas (cumpleaños, cotizaciones): lo más reciente arriba
  const [mesAntA, mesAntM] = visto.m === 1 ? [visto.a - 1, 12] : [visto.a, visto.m - 1];
  const [mesSigA, mesSigM] = visto.m === 12 ? [visto.a + 1, 1] : [visto.a, visto.m + 1];
  const sinMesAnterior = !!min && aISO(mesAntA, mesAntM, diasDelMes(mesAntA, mesAntM)) < min;
  const sinMesSiguiente = !!max && aISO(mesSigA, mesSigM, 1) > max;
  const host = abierto ? entrada.current?.closest('dialog') ?? document.body : null;   // dentro de una ventana modal, el calendario tiene que vivir en ella

  const calendario = (
    <div ref={panel} className="fecha-panel" role="dialog" aria-label={`Elegir fecha: ${etiqueta}`} tabIndex={-1}
         style={pos ? { top: pos.top, left: pos.left, width: pos.ancho } : { top: 0, left: 0, visibility: 'hidden' }}
         onKeyDown={(e) => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); cerrar(); } }}>
      <div className="fecha-cab">
        <button type="button" className="fecha-nav" aria-label="Mes anterior" disabled={sinMesAnterior} onClick={() => irA(mesAntA, mesAntM)}>‹</button>
        <select className="fecha-select" aria-label="Mes" value={visto.m} onChange={(e) => irA(visto.a, Number(e.target.value))}>
          {MESES.map((nombre, i) => <option key={nombre} value={i + 1}>{nombre[0]!.toUpperCase() + nombre.slice(1)}</option>)}
        </select>
        <select className="fecha-select" aria-label="Año" value={visto.a} onChange={(e) => irA(Number(e.target.value), visto.m)}>
          {anios.map((a) => <option key={a} value={a}>{a}</option>)}
        </select>
        <button type="button" className="fecha-nav" aria-label="Mes siguiente" disabled={sinMesSiguiente} onClick={() => irA(mesSigA, mesSigM)}>›</button>
      </div>
      <table className="fecha-tabla" role="grid" aria-label={`${MESES[visto.m - 1]} de ${visto.a}`} onKeyDown={teclasDelCalendario}>
        <thead>
          <tr>{DIAS_CORTOS.map((c, i) => <th key={c} scope="col" abbr={DIAS_LARGOS[i]}>{c}</th>)}</tr>
        </thead>
        <tbody>
          {semanas.map((semana, i) => (
            <tr key={i}>
              {semana.map((dia) => {
                const x = desdeISO(dia)!;
                const clases = ['fecha-dia', x.m !== visto.m ? 'fuera' : '', dia === hoyISO ? 'hoy' : '', dia === iso ? 'elegido' : ''].filter(Boolean).join(' ');
                return (
                  <td key={dia} role="gridcell" aria-selected={dia === iso}>
                    <button type="button" data-fecha={dia} className={clases} tabIndex={dia === foco ? 0 : -1} disabled={fueraDeRango(dia, min, max) !== null}
                            aria-label={aTextoLargo(dia)} aria-current={dia === hoyISO ? 'date' : undefined} onClick={() => elegir(dia)}>{x.d}</button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="fecha-pie">
        <button type="button" disabled={fueraDeRango(hoyISO, min, max) !== null} onClick={() => elegir(hoyISO)}>Hoy</button>
        <button type="button" onClick={borrar}>Borrar</button>
      </div>
    </div>
  );

  return (
    <span className={`fecha-campo${llena ? ' fecha-llena' : ''}`} ref={raiz} onBlur={alSalir}>
      <span className="fecha-fila">
        <input ref={entrada} id={id} type="text" inputMode="numeric" autoComplete="off" placeholder="dd/mm/aaaa" className={`fecha-entrada${className ? ` ${className}` : ''}`}
               value={texto} disabled={deshabilitado} aria-label={etiqueta} aria-invalid={mensaje ? true : undefined} aria-describedby={mensaje ? `${idBase}-error` : undefined}
               data-grupo={grupo} onChange={escribir} onBlur={alSalirDelTexto} onPaste={alPegar}
               onKeyDown={(e) => { alTeclear?.(e); if (!e.defaultPrevented && e.key === 'ArrowDown' && e.altKey) { e.preventDefault(); abrir(); } }} />
        <button type="button" className="fecha-boton" aria-label={`Abrir calendario: ${etiqueta}`} aria-haspopup="dialog" aria-expanded={abierto} disabled={deshabilitado}
                onClick={() => (abierto ? cerrar() : abrir())}><IconoCalendario /></button>
      </span>
      {mensaje && <span id={`${idBase}-error`} className="fecha-error" role="alert">{mensaje}</span>}
      {abierto && host && createPortal(calendario, host)}
    </span>
  );
}

/** Fecha y hora («AAAA-MM-DDTHH:MM», como `<input type="datetime-local">`) con la fecha en día/mes/año y la hora en 24 horas. */
export function CampoFechaHora({ valor, alCambiar, etiqueta }: { valor: string; alCambiar: (v: string) => void; etiqueta: string }) {
  const f = valor.slice(0, 10);
  const horaDelValor = valor.slice(11, 16);
  const [hora, setHora] = useState(horaDelValor);
  const previo = useRef(valor);

  useEffect(() => {
    const antes = previo.current;
    previo.current = valor;
    if (valor === '') { if (antes !== '') setHora(''); return; }   // se borró la fecha o se reinició el formulario: la hora también
    setHora((a) => (a !== '' && !horaValida(a) ? a : valor.slice(11, 16)));   // si está escribiendo la hora a medias, no se le pisa
  }, [valor]);

  const con = (fecha: string, h: string) => (fecha ? `${fecha}T${horaValida(h) ? h : '00:00'}` : '');

  return (
    <span className="fecha-hora-fila">
      <CampoFecha valor={f} etiqueta={`${etiqueta}: fecha`} alCambiar={(iso) => alCambiar(con(iso, hora))} />
      <input type="text" inputMode="numeric" autoComplete="off" placeholder="hh:mm" className="fecha-hora" aria-label={`${etiqueta}: hora (24 horas)`} value={hora}
             onChange={(e) => {
               const t = enmascararHora(e.target.value);
               setHora(t);
               if (f && (t === '' || horaValida(t))) alCambiar(con(f, t));
             }}
             onFocus={(e) => e.currentTarget.select()}   // la hora ya viene con «00:00»: lo que se escribe la reemplaza
             onBlur={() => { if (hora !== '' && !horaValida(hora)) setHora(horaDelValor); }} />
    </span>
  );
}
