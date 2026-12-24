import { vistaActual } from '../moneda';
import { useEffect, useLayoutEffect, useRef, useState, type ClipboardEvent, type KeyboardEvent } from 'react';
import { esNumerica, esPegadoDeCeldas, formatearNumero, leerPegado, textoParaEditar } from '../columnas';
import type { ColumnaOut, ValorExtra } from '../types';
import { CampoFecha as CampoDeFecha } from './CampoFecha';

interface Props {
  columna: ColumnaOut;
  valor: ValorExtra | undefined;
  etiqueta: string; // para lectores de pantalla: «Proveedor del ítem 3»
  onGuardar: (nuevo: ValorExtra) => Promise<void>; // rechaza si la API no lo acepta (el error ya se muestra arriba)
  onPegar: (matriz: string[][]) => void; // pegado de varias celdas desde Excel, a partir de esta celda
  soloLectura?: boolean; // vista de referencia en otra moneda
}

/** Enter y las flechas arriba/abajo se mueven por las celdas de la misma columna (como en Excel). */
function irA(e: KeyboardEvent<HTMLElement>, grupo: string, paso: number) {
  const campos = Array.from(document.querySelectorAll<HTMLElement>(`[data-grupo="${grupo}"]`));
  e.preventDefault();
  campos[campos.indexOf(e.currentTarget) + paso]?.focus();
}

/** Valor que se ve al instante mientras la API responde; se sincroniza con lo que llega de la API. */
function useEspejo<T>(valor: T) {
  const [v, setV] = useState(valor);
  useEffect(() => setV(valor), [valor]);
  return [v, setV] as const;
}

/** Celda editable de una columna propia: el control depende del tipo (texto, número, fecha, casilla, lista). */
export function CeldaExtra(props: Props) {
  const { columna } = props;
  if (columna.tipo === 'casilla') return <CampoCasilla {...props} />;
  if (columna.tipo === 'lista') return <CampoLista {...props} />;
  if (columna.tipo === 'multiple') return <CampoMultiple {...props} />;
  if (columna.tipo === 'enlace') return <CampoEnlace {...props} />;
  if (columna.tipo === 'fecha') return <CampoFecha {...props} />;
  return <CampoTexto {...props} />;
}

function CampoCasilla({ columna, valor, etiqueta, onGuardar }: Props) {
  const [marcada, setMarcada] = useEspejo(valor === true);
  return (
    <input type="checkbox" className="extra-casilla" data-grupo={`x:${columna.clave}`} checked={marcada} aria-label={etiqueta}
           onChange={(e) => {
             setMarcada(e.target.checked);
             onGuardar(e.target.checked ? true : null).catch(() => setMarcada(valor === true));
           }}
           onKeyDown={(e) => { if (e.key === 'ArrowDown' || e.key === 'Enter') irA(e, `x:${columna.clave}`, 1); else if (e.key === 'ArrowUp') irA(e, `x:${columna.clave}`, -1); }} />
  );
}

/** Varias opciones: se guardan como «A; B». La lista se abre dentro de la celda (un menú flotante lo recortaría la caja de la tabla). */
function CampoMultiple({ columna, valor, etiqueta, onGuardar, soloLectura }: Props) {
  const actual = typeof valor === 'string' ? valor : '';
  const [texto, setTexto] = useEspejo(actual);
  const elegidas = texto ? texto.split('; ') : [];
  const opciones = columna.config.opciones ?? [];
  function alternar(o: string, marcada: boolean) {
    const nuevo = opciones.filter((x) => (x === o ? marcada : elegidas.includes(x))).join('; ');
    setTexto(nuevo);
    onGuardar(nuevo || null).catch(() => setTexto(actual));
  }
  return (
    <details className="extra-multiple">
      <summary aria-label={etiqueta}>{texto || '—'}</summary>
      {opciones.map((o) => (
        <label key={o}><input type="checkbox" checked={elegidas.includes(o)} disabled={soloLectura} onChange={(e) => alternar(o, e.target.checked)} /> {o}</label>
      ))}
    </details>
  );
}

/** El campo de texto de siempre, con un botón para abrir la dirección guardada. Solo se abre lo que es web o correo. */
function CampoEnlace(props: Props) {
  const v = typeof props.valor === 'string' ? props.valor : '';
  return (
    <span className="extra-enlace">
      <CampoTexto {...props} />
      {/^(https?:\/\/|mailto:)/i.test(v) && <a href={v} target="_blank" rel="noopener noreferrer" title={v} aria-label={`Abrir ${props.etiqueta}`}>↗</a>}
    </span>
  );
}

function CampoLista({ columna, valor, etiqueta, onGuardar }: Props) {
  const actual = typeof valor === 'string' ? valor : '';
  const [elegida, setElegida] = useEspejo(actual);
  const opciones = columna.config.opciones ?? [];
  return (
    <select className="extra" data-grupo={`x:${columna.clave}`} value={elegida} aria-label={etiqueta}
            onChange={(e) => {
              setElegida(e.target.value);
              onGuardar(e.target.value || null).catch(() => setElegida(actual));
            }}>
      <option value="">—</option>
      {actual && !opciones.includes(actual) && <option value={actual}>{actual}</option>}
      {opciones.map((o) => <option key={o} value={o}>{o}</option>)}
    </select>
  );
}

function CampoFecha({ columna, valor, etiqueta, onGuardar, onPegar }: Props) {
  const actual = typeof valor === 'string' ? valor : '';
  const [reinicio, setReinicio] = useState(0);   // al rechazar la API, el campo vuelve a mostrar lo guardado
  const grupo = `x:${columna.clave}`;
  // La fecha se escribe como día/mes/año (o se elige en el calendario) y se guarda al salir de la celda, no en cada cambio: al teclear el año, cada
  // tecla daría una fecha válida (0002, 0020, 0202…) y la respuesta de la API pisaría lo que la persona todavía está escribiendo.
  return (
    <CampoDeFecha key={reinicio} className="extra extra-fecha" llena grupo={grupo} etiqueta={etiqueta} valor={actual}
                  alConfirmar={(v) => { onGuardar(v || null).catch(() => setReinicio((n) => n + 1)); }}
                  // Se lee aquí el texto pegado (por ejemplo «15/03/2026» o varias celdas desde Excel) y lo valida la API.
                  alPegar={(e) => { e.preventDefault(); const m = leerPegado(e.clipboardData.getData('text')); if (m.length) onPegar(m); }}
                  alTeclear={(e) => { if (e.key === 'Enter') irA(e, grupo, 1); }} />
  );
}

function CampoTexto({ columna, valor, etiqueta, onGuardar, onPegar, soloLectura }: Props) {
  const numerica = esNumerica(columna.tipo);
  const largo = columna.tipo === 'texto_largo';
  const grupo = `x:${columna.clave}`;
  const [editando, setEditando] = useState(false);
  const [guardando, setGuardando] = useState(false);
  const [texto, setTexto] = useState(textoParaEditar(valor, columna));
  const cancelado = useRef(false);
  const campo = useRef<HTMLInputElement & HTMLTextAreaElement>(null);

  // Sin editar, el campo muestra lo que dice la API (los números, con su formato); al editar, lo que se escribe.
  useEffect(() => { if (!editando && !guardando) setTexto(textoParaEditar(valor, columna)); }, [valor, editando, guardando, vistaActual().principal.tc]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (editando) campo.current?.select(); }, [editando]);
  // Lo que se ve: mientras se edita (o se guarda), lo que la persona escribe; si no, el valor con su formato. El texto de una columna
  // de texto se muestra tal cual: solo los números llevan formato y coma decimal.
  const visible = editando || guardando ? texto : numerica ? formatearNumero(typeof valor === 'string' ? valor : null, columna) : typeof valor === 'string' ? valor : '';

  // El área de texto largo crece con su contenido.
  useLayoutEffect(() => {
    const el = campo.current;
    if (largo && el) { el.style.height = 'auto'; el.style.height = `${el.scrollHeight + 2}px`; }
  }, [largo, visible]);

  function empezar() {
    cancelado.current = false;
    setTexto(numerica ? textoParaEditar(valor, columna) : typeof valor === 'string' ? valor : '');
    setEditando(true);
  }

  async function terminar() {
    setEditando(false);
    if (soloLectura) return;
    if (cancelado.current) { cancelado.current = false; return; }
    const limpio = texto.trim();
    const anterior = numerica ? textoParaEditar(valor, columna) : typeof valor === 'string' ? valor : '';
    if (limpio === anterior.trim()) return;
    setGuardando(true);
    try {
      await onGuardar(limpio === '' ? null : limpio);
    } catch {
      /* el error ya se muestra arriba; vuelve el valor anterior */
    } finally {
      setGuardando(false);
    }
  }

  function teclas(e: KeyboardEvent<HTMLInputElement & HTMLTextAreaElement>) {
    if (e.key === 'Escape') {
      cancelado.current = true;
      e.currentTarget.blur();
    } else if (e.key === 'Enter' && !(largo && e.shiftKey)) {
      irA(e, grupo, 1); // en el texto largo, Mayús+Enter agrega una línea
    } else if (!largo && e.key === 'ArrowDown') {
      irA(e, grupo, 1);
    } else if (!largo && e.key === 'ArrowUp') {
      irA(e, grupo, -1);
    }
  }

  function alPegar(e: ClipboardEvent<HTMLElement>) {
    const pegado = e.clipboardData.getData('text');
    if (!esPegadoDeCeldas(pegado)) return; // un texto normal se pega como siempre
    e.preventDefault();
    const matriz = leerPegado(pegado);
    if (matriz.length === 1 && matriz[0].length === 1) {
      setTexto(matriz[0][0]); // una sola celda (Excel la entrecomilla si tiene saltos de línea): sigue la edición normal
    } else if (matriz.length) {
      // Esta celda también recibe lo pegado (desde la API): su edición pendiente ya no vale. Si no se descarta, al salir de la celda se
      // compararía el texto viejo con el valor pegado y se guardaría como si la persona lo hubiera borrado.
      cancelado.current = true;
      setEditando(false);
      onPegar(matriz);
    }
  }

  const comunes = {
    ref: campo,
    className: `extra${numerica ? ' num' : ''}`,
    'data-grupo': grupo,
    readOnly: soloLectura,
    value: visible,
    placeholder: '—',
    'aria-label': etiqueta,
    onChange: (e: { target: { value: string } }) => { cancelado.current = false; setEditando(true); setTexto(e.target.value); },
    onFocus: empezar,
    onBlur: () => void terminar(),
    onKeyDown: teclas,
    onPaste: alPegar,
  };
  return largo
    ? <textarea {...comunes} rows={1} title="Enter guarda y baja; Mayús+Enter agrega una línea" maxLength={3000} />
    : <input {...comunes} type="text" inputMode={numerica ? 'decimal' : undefined} maxLength={numerica ? 40 : 300} />;
}
