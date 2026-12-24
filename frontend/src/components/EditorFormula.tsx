import { Fragment, useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { api } from '../api';
import { sugerencias, trozoEnCursor, type Sugerencia, type Trozo } from '../autocompletarFormula';
import { formatearCalculado } from '../columnas';
import type { ColumnaOut, FormulaAyuda, FormulaPrueba } from '../types';

// La ayuda (funciones y valores que se pueden citar) es la misma para todos los proyectos: se pide una sola vez.
let ayudaEnCurso: Promise<FormulaAyuda> | null = null;
const pedirAyuda = () => (ayudaEnCurso ??= api.ayudaFormulas().catch((e) => { ayudaEnCurso = null; throw e; }));

interface Props {
  proyectoId: number;
  columnaId?: number; // al editar una columna que ya existe
  titulo: string; // nombre de la columna (para detectar que se cita a sí misma)
  columnas: ColumnaOut[]; // las columnas propias del proyecto
  formula: string;
  onFormula: (f: string) => void;
  formato: 'numero' | 'moneda' | 'porcentaje'; // solo para mostrar las muestras como se verán
  decimales: number;
  onValida: (ok: boolean) => void; // false mientras la fórmula tenga un error de escritura
  children?: ReactNode; // opciones del resultado (formato, decimales, total): van justo debajo de la vista previa, antes de la ayuda larga
}

type Estado = { tipo: 'vacia' } | { tipo: 'probando' } | { tipo: 'error'; error: string; posicion: number | null } | { tipo: 'ok'; prueba: FormulaPrueba } | { tipo: 'fallo'; mensaje: string };

/** Escribe una fórmula con ayuda: inserta columnas y funciones con un clic, y la prueba contra los primeros ítems mientras se escribe. */
export function EditorFormula({ proyectoId, columnaId, titulo, columnas, formula, onFormula, formato, decimales, onValida, children }: Props) {
  const caja = useRef<HTMLTextAreaElement>(null);
  const [ayuda, setAyuda] = useState<FormulaAyuda | null>(null);
  const [busca, setBusca] = useState('');
  const [estado, setEstado] = useState<Estado>({ tipo: 'vacia' });
  const turno = useRef(0);
  const [trozo, setTrozo] = useState<Trozo | null>(null); // lo que se está escribiendo, si hay algo que sugerir
  const [marcada, setMarcada] = useState(0);

  useEffect(() => { void pedirAyuda().then(setAyuda).catch(() => undefined); }, []);

  // Prueba la fórmula 450 ms después de que la persona deja de escribir. Si llega una respuesta vieja (ya escribió otra cosa), se descarta.
  useEffect(() => {
    if (formula.trim() === '') { setEstado({ tipo: 'vacia' }); onValida(false); return; }
    setEstado({ tipo: 'probando' });
    const mio = ++turno.current;
    const t = window.setTimeout(() => {
      api.probarFormula(proyectoId, { formula, columna_id: columnaId, titulo })
        .then((p) => {
          if (mio !== turno.current) return;
          setEstado(p.ok ? { tipo: 'ok', prueba: p } : { tipo: 'error', error: p.error ?? 'La fórmula no es válida.', posicion: p.posicion });
          onValida(p.ok);
        })
        .catch((e) => { if (mio === turno.current) { setEstado({ tipo: 'fallo', mensaje: e instanceof Error ? e.message : String(e) }); onValida(true); } });
    }, 450);
    return () => window.clearTimeout(t);
  // onValida cambia en cada render del padre; solo importa lo que se escribe
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [formula, proyectoId, columnaId, titulo]);

  function insertar(texto: string, cursorDentro = 0) {
    const el = caja.current;
    const ini = el?.selectionStart ?? formula.length;
    const fin = el?.selectionEnd ?? formula.length;
    onFormula(formula.slice(0, ini) + texto + formula.slice(fin));
    requestAnimationFrame(() => { el?.focus(); const pos = ini + texto.length - cursorDentro; el?.setSelectionRange(pos, pos); });
  }

  const otras = columnas.filter((c) => c.id !== columnaId);
  const propuestas = sugerencias(trozo, {
    columnas: [...(ayuda?.variables ?? []), ...otras.map((c) => ({ nombre: c.titulo, ayuda: c.tipo === 'formula' ? 'Columna calculada' : 'Tu columna' }))],
    funciones: ayuda?.funciones ?? [],
  });

  function mirar(el: HTMLTextAreaElement) {
    setTrozo(el.selectionStart === el.selectionEnd ? trozoEnCursor(el.value, el.selectionStart) : null);
    setMarcada(0);
  }

  function aceptar(s: Sugerencia) {
    if (!trozo) return;
    onFormula(formula.slice(0, trozo.ini) + s.insertar + formula.slice(trozo.fin));
    // tras «SUMA.PROYECTO([» se sigue sugiriendo, ahora columnas
    const pos = trozo.ini + s.cursor;
    setTrozo(s.insertar.endsWith('[') ? { tipo: 'columna', ini: pos - 1, fin: pos, escrito: '' } : null);
    setMarcada(0);
    requestAnimationFrame(() => { caja.current?.focus(); caja.current?.setSelectionRange(pos, pos); });
  }

  function tecla(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (propuestas.length === 0) return;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      setMarcada((m) => (m + (e.key === 'ArrowDown' ? 1 : propuestas.length - 1)) % propuestas.length);
    } else if (e.key === 'Enter' || (e.key === 'Tab' && !e.shiftKey)) aceptar(propuestas[marcada] ?? propuestas[0]);
    else if (e.key === 'Escape') { e.stopPropagation(); e.nativeEvent.stopImmediatePropagation(); setTrozo(null); }
    else return;
    e.preventDefault();
  }
  const funciones = useMemo(() => {
    const q = busca.trim().toLowerCase();
    const vistas = (ayuda?.funciones ?? []).filter((f) => !q || f.nombre.toLowerCase().includes(q) || f.ayuda.toLowerCase().includes(q));
    const grupos = new Map<string, typeof vistas>();
    for (const f of vistas) grupos.set(f.categoria, [...(grupos.get(f.categoria) ?? []), f]);
    return [...grupos];
  }, [ayuda, busca]);
  const columnaDeMuestra = { id: 0, clave: '', titulo, tipo: 'formula', orden: 0, en_uso: 0, config: { formato, decimales } } as ColumnaOut;

  return (
    <div className="editor-formula">
      <label className="campo-formula">
        <span>Fórmula *</span>
        <div className="caja-formula">
          <span className="igual" aria-hidden="true">=</span>
          <textarea ref={caja} value={formula} onChange={(e) => { onFormula(e.target.value); mirar(e.target); }} rows={3} spellCheck={false} maxLength={500}
                    onKeyDown={tecla} onClick={(e) => mirar(e.currentTarget)} onBlur={() => setTrozo(null)} aria-autocomplete="list"
                    aria-controls={propuestas.length > 0 ? 'sugerencias-formula' : undefined}
                    aria-activedescendant={propuestas.length > 0 ? `sugerencia-${marcada}` : undefined}
                    placeholder="Ej.: [Total]/SUMA.PROYECTO([Total])*100" aria-invalid={estado.tipo === 'error'} aria-describedby="resultado-formula" />
        </div>
      </label>
      {propuestas.length > 0 && (
        <ul id="sugerencias-formula" className="sugerencias-formula" role="listbox" aria-label="Sugerencias">
          {propuestas.map((s, i) => (
            // onMouseDown: elegir antes de que la caja pierda el foco
            <li key={s.texto} id={`sugerencia-${i}`} role="option" aria-selected={i === marcada}
                onMouseDown={(e) => { e.preventDefault(); aceptar(s); }} onMouseEnter={() => setMarcada(i)}>
              <code>{s.texto}</code><span>{s.ayuda}</span>
            </li>
          ))}
        </ul>
      )}

      <div id="resultado-formula" className="resultado-formula" role="status" aria-live="polite">
        {estado.tipo === 'vacia' && <p className="tenue">Escribe la fórmula, o elige columnas y funciones de la derecha. Las columnas se escriben entre corchetes: [Total].</p>}
        {estado.tipo === 'probando' && <p className="tenue">Probando…</p>}
        {estado.tipo === 'fallo' && <p className="tenue">No se pudo probar ahora ({estado.mensaje}). Si guardas, se revisará igual.</p>}
        {estado.tipo === 'error' && (
          <div className="mensaje error">
            <strong>{estado.error}</strong>
            {estado.posicion !== null && <MarcaError texto={formula} posicion={estado.posicion} />}
          </div>
        )}
        {estado.tipo === 'ok' && (
          <>
            <p className="ok-formula">✓ La fórmula está bien escrita. Así queda en los primeros ítems:</p>
            <ul className="muestras-formula">
              {estado.prueba.muestras.map((m) => {
                const v = formatearCalculado(columnaDeMuestra, m.valor);
                const detalle = typeof m.valor === 'object' && m.valor !== null && 'mensaje' in m.valor ? m.valor.mensaje : undefined;
                return (
                  <li key={m.item_id}>
                    <span className="num tenue">{m.numero}</span>
                    <span className="desc-muestra" title={m.descripcion}>{m.descripcion}</span>
                    <span className={`valor-muestra ${v.clase}`} title={detalle}>{v.texto || '—'}</span>
                  </li>
                );
              })}
              {estado.prueba.muestras.length === 0 && <li className="tenue">El proyecto todavía no tiene ítems para probar.</li>}
            </ul>
            {estado.prueba.muestras.some((m) => typeof m.valor === 'object' && m.valor !== null && 'error' in m.valor) && (
              <p className="tenue nota">Un error en un ítem (por ejemplo #DIV/0!) no impide guardar: se verá en esa celda. Con <code>SI.ERROR(…; 0)</code> puedes reemplazarlo.</p>
            )}
          </>
        )}
      </div>

      {children}

      <div className="ayuda-formula">
        <section aria-label="Columnas que puedes usar">
          <h4>Columnas</h4>
          <div className="fichas">
            {(ayuda?.variables ?? []).map((v) => (
              <button key={v.nombre} type="button" className="ficha" title={v.ayuda} onClick={() => insertar(`[${v.nombre}]`)}>{v.nombre}</button>
            ))}
            {otras.map((c) => (
              <button key={c.id} type="button" className="ficha propia" title={c.tipo === 'formula' ? 'Columna calculada' : 'Tu columna'}
                      onClick={() => insertar(`[${c.titulo}]`)}>{c.titulo}</button>
            ))}
          </div>
          <p className="tenue nota">Costo directo, Materiales, Mano de obra y Equipo son por unidad y salen del APU; quedan vacíos si el ítem no tiene un APU completo.</p>
        </section>
        <section aria-label="Funciones">
          <h4>Funciones</h4>
          <input type="search" className="campo" value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="Buscar una función…" aria-label="Buscar una función" />
          <ul className="lista-funciones">
            {funciones.map(([grupo, lista]) => (
              <Fragment key={grupo}>
                <li className="grupo-funciones">{grupo}</li>
                {lista.map((f) => (
                  <li key={f.nombre}>
                    <button type="button" className="funcion" title={`Ejemplo: ${f.ejemplo}`}
                            onClick={() => insertar(f.maximo === 0 ? `${f.nombre}()` : f.agregado ? `${f.nombre}([` : `${f.nombre}(`, 0)}>
                      <code>{f.nombre}</code><span>{f.ayuda}</span>
                    </button>
                  </li>
                ))}
              </Fragment>
            ))}
            {ayuda && funciones.length === 0 && <li className="tenue">Ninguna función se parece a «{busca}».</li>}
          </ul>
          <p className="tenue nota">Los argumentos se separan con punto y coma (;) y los decimales con coma: <code>REDONDEAR([Total]*1,13; 2)</code>. Pasa el mouse sobre una función para ver un ejemplo.</p>
        </section>
      </div>
    </div>
  );
}

/** Muestra la fórmula con el lugar del error resaltado. */
function MarcaError({ texto, posicion }: { texto: string; posicion: number }) {
  const p = Math.min(Math.max(posicion, 0), texto.length);
  const antes = texto.slice(Math.max(0, p - 30), p);
  const aqui = texto[p] ?? '⏎';
  const despues = texto.slice(p + 1, p + 30);
  return (
    <code className="marca-error" aria-label={`El error está cerca del carácter ${p + 1}`}>
      {p > 30 && '…'}{antes}<mark>{aqui === ' ' ? '·' : aqui}</mark>{despues}{texto.length > p + 30 && '…'}
    </code>
  );
}
