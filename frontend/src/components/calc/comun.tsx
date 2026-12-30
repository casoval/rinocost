import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { api, mensajeDe } from '../../api';
import type { AvisoNorma, ItemOut, LineaApuOut, LineaPropuestaOut, OrigenSupuesto, ProyectoOut, RangoBibliotecaOut, ResultadoCalculoOut } from '../../types';
import './../hojab2.css';
import './../calculadora.css';

/** La unidad del ítem sin tildes ni superíndices: «m²» → «m2», «M3» → «m3». */
export const unidadClave = (u: string | null | undefined): string => (u ?? '').toLowerCase().replace(/²/g, '2').replace(/³/g, '3').replace(/\s/g, '');

/** Acepta coma o punto decimal y devuelve el número, o undefined si está vacío o no es un número. */
export const num = (v: string): number | undefined => {
  const t = v.trim().replace(',', '.');
  if (t === '') return undefined;
  const n = Number(t);
  return Number.isFinite(n) ? n : undefined;
};
/** «120.0000» → «120»: el número tal como lo escribiría una persona. */
export const limpio = (v: string | null | undefined): string => (v == null || v === '' ? '' : String(Number(v)));
/** Decimales según el tamaño: 120,00 · 8,820 · 0,0550 · 0,008925 (las horas de equipo por m³ son muy pequeñas). */
export const decCant = (v: string | number): number => { const n = Math.abs(Number(v)); return n >= 100 ? 2 : n >= 1 ? 3 : n >= 0.01 ? 4 : 6; };
export const fmtCant = (v: string | number | null | undefined): string => (v == null ? '—' : fmt(v, decCant(v)));
export const fmt = (v: string | number | null | undefined, dec = 2) =>
  v == null ? '—' : new Intl.NumberFormat('es-BO', { minimumFractionDigits: dec, maximumFractionDigits: dec }).format(Number(v));

export function Avisos({ avisos }: { avisos: AvisoNorma[] }) {
  if (avisos.length === 0) return null;
  return (
    <ul className="calc-avisos">
      {avisos.map((a, i) => (
        <li key={i} className={a.nivel}>
          {a.mensaje} {a.articulo && <span className="tenue">NB 1225001, art. {a.articulo}</span>}
        </li>
      ))}
    </ul>
  );
}

/** Etiqueta que dice de dónde salió un valor. */
export function Chip({ origen, pagina }: { origen: OrigenSupuesto; pagina?: number | null }) {
  if (origen === 'usuario') return null;
  return origen === 'pliego'
    ? <span className="calc-chip pliego" title="Tomado de las especificaciones técnicas">Pliego{pagina ? ` p. ${pagina}` : ''}</span>
    : <span className="calc-chip defecto" title="Valor típico de la app: cámbialo o confírmalo para hacerlo tuyo">por defecto</span>;
}

export function Campo({ etiqueta, valor, onCambio, ayuda, corto, chip, area }: {
  etiqueta: string; valor: string; onCambio: (v: string) => void; ayuda?: string; corto?: boolean; chip?: ReactNode; area?: boolean;
}) {
  return (
    <label className="calc-campo" title={ayuda}>
      <span>{etiqueta} {chip}</span>
      <input className={`mini${corto ? ' corto' : ''}`} inputMode={area ? 'text' : 'decimal'} value={valor} onChange={(e) => onCambio(e.target.value)} />
    </label>
  );
}

export function Selector({ etiqueta, valor, onCambio, opciones }: { etiqueta: string; valor: string; onCambio: (v: string) => void; opciones: { clave: string; nombre: string }[] }) {
  return (
    <label className="calc-campo">
      <span>{etiqueta}</span>
      <select className="mini" value={valor} onChange={(e) => onCambio(e.target.value)}>
        {opciones.map((o) => <option key={o.clave} value={o.clave}>{o.nombre}</option>)}
      </select>
    </label>
  );
}

// ---------------------------------------------------------------- estado de una calculadora con supuestos

export type Edicion = { valor: string; origen: OrigenSupuesto; pagina?: number | null };

/** Maneja una calculadora: corre el cálculo en el servidor, guarda el resultado y los supuestos que la persona cambió o confirmó. */
export function useCalculadora(ruta: Parameters<typeof api.calcular>[0], inicial: Record<string, Edicion> = {}) {
  const [resultado, setResultado] = useState<ResultadoCalculoOut | null>(null);
  const [ediciones, setEdiciones] = useState<Record<string, Edicion>>(inicial);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');

  const correr = useCallback(async (cuerpo: object, edic: Record<string, Edicion> = ediciones) => {
    try {
      setError(''); setOcupado(true);
      const params: Record<string, number> = {}; const origenes: Record<string, string> = {};
      for (const [k, e] of Object.entries(edic)) {
        const n = num(e.valor);
        if (n !== undefined) { params[k] = n; origenes[k] = e.origen; }
      }
      setResultado(await api.calcular(ruta, { ...cuerpo, params, origenes }));
    } catch (e) { setError(mensajeDe(e)); setResultado(null); } finally { setOcupado(false); }
  }, [ruta, ediciones]);

  const reiniciar = useCallback((nuevas: Record<string, Edicion> = {}) => { setResultado(null); setEdiciones(nuevas); setError(''); }, []);
  const cambiar = useCallback((clave: string, valor: string) => setEdiciones((e) => ({ ...e, [clave]: { valor, origen: 'usuario' } })), []);
  /** Hace «mío» todo lo que se ve en pantalla (los supuestos por defecto pasan a ser del usuario). */
  const confirmarTodo = useCallback(() => {
    if (!resultado) return {};
    const nuevas = { ...ediciones };
    for (const s of resultado.supuestos) nuevas[s.clave] = { valor: ediciones[s.clave]?.valor ?? s.valor, origen: ediciones[s.clave]?.origen === 'pliego' ? 'pliego' : 'usuario', pagina: ediciones[s.clave]?.pagina };
    setEdiciones(nuevas);
    return nuevas;
  }, [resultado, ediciones]);
  return { resultado, ediciones, ocupado, error, correr, reiniciar, cambiar, confirmarTodo, setError };
}

/** Tabla de supuestos: cada valor se puede cambiar; lo que se toca pasa a ser del usuario. */
export function Supuestos({ calc, cuerpo }: { calc: ReturnType<typeof useCalculadora>; cuerpo: () => object }) {
  const r = calc.resultado;
  if (!r || r.supuestos.length === 0) return null;
  const hayDefecto = r.por_defecto.length > 0;
  return (
    <details className="calc-ref" open={hayDefecto}>
      <summary>Supuestos del cálculo{hayDefecto ? ` · ${r.por_defecto.length} por defecto` : ' · todos tuyos o del pliego'}</summary>
      <p className="tenue">Son valores típicos de la práctica, no la norma. Cámbialos por los de tu obra o tu proveedor; al cambiarlos o confirmarlos pasan a ser tuyos.</p>
      <table className="calc-tabla">
        <thead><tr><th>Supuesto</th><th>Valor</th><th>Rango citado</th><th /></tr></thead>
        <tbody>
          {r.supuestos.map((s) => {
            const e = calc.ediciones[s.clave];
            const origen: OrigenSupuesto = e ? e.origen : s.origen;
            return (
              <tr key={s.clave} title={s.nota}>
                <td>{s.etiqueta}<br /><span className="tenue">{s.nota}</span>
                  {s.fuentes.length > 0 && <span className="tenue"> Fuentes: {s.fuentes.map((f, i) => <span key={f.url}>{i > 0 && ', '}<a href={f.url} target="_blank" rel="noreferrer">{f.fuente}</a></span>)}</span>}
                </td>
                <td><input className="mini corto" inputMode="decimal" aria-label={s.etiqueta} value={e ? e.valor : s.valor} onChange={(ev) => calc.cambiar(s.clave, ev.target.value)} /> <span className="tenue">{s.unidad}</span></td>
                <td className="num">{s.minimo === s.maximo ? '—' : `${fmt(s.minimo, 2)} – ${fmt(s.maximo, 2)}`}</td>
                <td><Chip origen={origen} pagina={e?.pagina} /></td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className="calc-grid">
        <button type="button" className="boton" disabled={calc.ocupado} onClick={() => void calc.correr(cuerpo())}>Recalcular con estos valores</button>
        {hayDefecto && <button type="button" className="boton" disabled={calc.ocupado} onClick={() => { const n = calc.confirmarTodo(); void calc.correr(cuerpo(), n); }}>Confirmar estos supuestos como míos</button>}
      </div>
    </details>
  );
}

// ---------------------------------------------------------------- aplicar al APU

const ALIAS: Record<string, string[]> = {
  bolsa: ['bolsa', 'bolsas', 'bls', 'bol', 'saco', 'sacos'], kg: ['kg', 'kgs', 'kilo', 'kilos', 'kilogramo', 'kilogramos'],
  m3: ['m3', 'metrocubico', 'metroscubicos'], l: ['l', 'lt', 'lts', 'litro', 'litros'], gal: ['gal', 'gl', 'galon', 'galones'],
  pza: ['pza', 'pz', 'pieza', 'piezas', 'u', 'un', 'und', 'unidad'], m: ['m', 'ml', 'metro', 'metros', 'mt', 'mts'], hr: ['hr', 'hrs', 'h', 'hora', 'horas'],
  pt: ['pt', 'p2', 'pie2', 'pie', 'pies', 'pietablar', 'pietabla', 'piestablares'], saco: ['saco', 'sacos', 'bolsa', 'bolsas', 'bls', 'bol'], m2: ['m2', 'metrocuadrado'],
};
const limpiar = (t: string) => t.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/³/g, '3').replace(/²/g, '2').replace(/[\s.]/g, '');
/** La clave de `valores` que corresponde a la unidad de una línea del APU, o null si no hay equivalencia conocida. */
export function claveDeUnidad(unidadLinea: string, claves: string[]): string | null {
  const u = limpiar(unidadLinea);
  for (const c of claves) if (limpiar(c) === u || (ALIAS[c] ?? []).includes(u)) return c;
  return null;
}
/** Palabras de 4 letras o más, sin tildes ni mayúsculas: «Pintura látex interior» → [pintura, latex, interior]. */
const palabrasDe = (t: string): string[] => t.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').match(/[a-z]{4,}/g) ?? [];
const PATRON: Record<string, RegExp> = {
  cemento: /cemento/i, arena: /arena/i, grava: /grava|ripio|piedra|agregado/i, agua: /agua/i, fragua: /fragua|pastina|junta/i,
  ladrillos: /ladrillo|bloque/i, mortero: /mortero/i, asiento_cemento: /cemento/i, asiento_arena: /arena/i, asiento_grava: /grava|ripio/i,
  mortero_cemento: /cemento/i, mortero_arena: /arena/i, piedra: /piedra/i, madera: /madera|tabla|cuart[oó]n|tabl[oó]n|pie tablar/i, puntilla: /puntilla|clavo/i,
  tablero: /tablero|panel|fen[oó]lic|triplay|plywood|molde/i, operador: /operador|chofer|conductor/i,
};
function mejorLinea(p: LineaPropuestaOut, existentes: LineaApuOut[]): LineaApuOut | undefined {
  const candidatas = existentes.filter((l) => l.tipo === p.tipo);
  const patron = PATRON[p.clave];
  if (patron) {
    // los de asiento o de mortero de junta se distinguen por la descripción del propio ítem; aquí basta el recurso
    const hit = candidatas.find((l) => patron.test(l.descripcion));
    if (hit) return hit;
  }
  const mias = palabrasDe(p.descripcion);
  return candidatas.find((l) => palabrasDe(l.descripcion).some((w) => mias.includes(w)));
}

/** El recurso desde el que se abrió la calculadora (null = se abrió con el botón general). */
export const RecursoInicial = createContext<LineaApuOut | null>(null);

/** Muestra las líneas propuestas y deja a la persona decidir, una por una, dónde se aplican (línea existente, línea nueva o ninguna). */
export function AplicarLineas({ item, resultado, onActualizar, etiquetas }: {
  item: ItemOut; resultado: ResultadoCalculoOut; onActualizar: (p: ProyectoOut) => void; etiquetas?: Record<string, string>;
}) {
  const existentes = useMemo(() => item.apu?.lineas ?? [], [item.apu]);
  const [destinos, setDestinos] = useState<Record<string, string>>({});
  const [aviso, setAviso] = useState(''); const [error, setError] = useState(''); const [ocupado, setOcupado] = useState(false);

  const inicial = useContext(RecursoInicial);
  const recurso = existentes.find((l) => l.id === inicial?.id);
  // qué propuesta corresponde al recurso elegido: la que coincide por nombre o, si es la única genérica de su tipo, esa
  const delTipo = resultado.lineas.filter((p) => p.tipo === recurso?.tipo);
  const objetivo = recurso && (delTipo.find((p) => mejorLinea(p, [recurso])) ?? (delTipo.length === 1 && !PATRON[delTipo[0].clave] ? delTipo[0] : undefined));

  const filas = resultado.lineas.map((p) => {
    // abierta desde un recurso, por defecto solo se toca ese recurso: las demás quedan en «No aplicar»
    const porDefecto = !recurso ? String(mejorLinea(p, existentes)?.id ?? 'nueva') : p === objetivo ? String(recurso.id) : 'ninguna';
    const elegido = destinos[p.clave] ?? porDefecto;
    const linea = /^\d+$/.test(elegido) ? existentes.find((l) => l.id === Number(elegido)) : undefined;
    const claves = Object.keys(p.valores);
    const clave = linea ? claveDeUnidad(linea.unidad, claves) : p.unidad;
    return { p, elegido, linea, clave, cantidad: clave ? p.valores[clave] : null, incompatible: !!linea && !clave };
  });
  const nombre = (c: string) => etiquetas?.[c] ?? c;

  async function aplicar() {
    try {
      setError(''); setAviso(''); setOcupado(true);
      const defecto = resultado.por_defecto.length > 0;
      let ultimo: ProyectoOut | null = null; let hechas = 0;
      for (const f of filas) {
        if (f.elegido === 'ninguna' || f.cantidad == null || f.incompatible) continue;
        const rango = f.clave ? f.p.rango?.[f.clave] : undefined;
        const nota = `supuestos por defecto: ${resultado.supuestos.filter((s) => resultado.por_defecto.includes(s.clave)).map((s) => s.etiqueta.toLowerCase()).join(', ')}`;
        const extra = defecto && rango
          ? { origen_rendimiento: 'referencial', formula: `${f.p.formula} · ${nota}`, estimacion: { minimo: rango[0], maximo: rango[1], n: 0, nota: `Calculada con ${nota}. Rango: ${fmtCant(rango[0])}–${fmtCant(rango[1])}.` } }
          : { origen_rendimiento: 'calculado', formula: f.p.formula };
        ultimo = f.linea
          ? await api.editarLinea(f.linea.id, { cantidad: f.cantidad, ...extra })
          : await api.agregarLinea(item.id, { tipo: f.p.tipo, descripcion: f.p.descripcion, unidad: f.clave ?? f.p.unidad, cantidad: f.cantidad, precio_unitario: null, ...extra });
        hechas += 1;
      }
      if (ultimo) onActualizar(ultimo);
      setAviso(hechas ? `Se aplicaron ${hechas} línea(s) al APU. ${defecto ? 'Quedaron en naranja porque usan supuestos por defecto: confírmalos arriba para pasarlas a verde.' : ''}` : 'No había nada que aplicar.');
    } catch (e) { setError(mensajeDe(e)); } finally { setOcupado(false); }
  }

  return (
    <div className="calc-resultado">
      {recurso && (
        <p role="status">{objetivo
          ? <>Ya está marcado <strong>{recurso.descripcion}</strong>. Las demás líneas quedan en «No aplicar»; cámbialas si también las quieres.</>
          : <>Este cálculo no reconoce <strong>{recurso.descripcion}</strong>: elige a mano dónde aplicarlo.</>}</p>
      )}
      <div className="calc-lineas">
        {filas.map(({ p, elegido, linea, clave, cantidad, incompatible }) => {
          const rango = clave ? p.rango?.[clave] : undefined;
          return (
            <div key={p.clave} className="calc-linea">
              <div className="calc-linea-datos">
                <strong>{p.descripcion}</strong>
                <span className="calc-linea-cant">
                  {cantidad != null ? `${fmtCant(cantidad)} ${clave ? nombre(clave) : ''}` : '—'}
                  {rango && rango[0] !== rango[1] && <span className="tenue"> (entre {fmtCant(rango[0])} y {fmtCant(rango[1])})</span>}
                </span>
                <span className="tenue calc-formula">{p.formula}</span>
                {incompatible && <span className="mensaje error">La línea está en «{linea?.unidad}» y el cálculo da {Object.keys(p.valores).map(nombre).join(' o ')}: elige otra línea o cambia su unidad.</span>}
              </div>
              <select className="mini" aria-label={`Dónde aplicar ${p.descripcion}`} value={elegido} onChange={(e) => setDestinos({ ...destinos, [p.clave]: e.target.value })}>
                {existentes.filter((l) => l.tipo === p.tipo).map((l) => <option key={l.id} value={l.id}>Línea: {l.descripcion} ({l.unidad})</option>)}
                <option value="nueva">+ Agregar como línea nueva</option>
                <option value="ninguna">No aplicar</option>
              </select>
            </div>
          );
        })}
      </div>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {aviso && <p className="mensaje ok" role="status">{aviso}</p>}
      <div className="calc-aplicar-fila">
        <button type="button" className="boton primario" disabled={ocupado || filas.every((f) => f.elegido === 'ninguna' || f.incompatible)} onClick={() => void aplicar()}>Aplicar al APU</button>
        <span className="tenue">La línea nueva queda sin precio hasta que se lo pongas.</span>
      </div>
    </div>
  );
}

export function Resumen({ r }: { r: ResultadoCalculoOut }) {
  if (r.resumen.length === 0) return null;
  return (
    <div className="b2-resumen">
      {r.resumen.map((x) => <div className="b2-dato" key={x.etiqueta}><span>{x.etiqueta}</span><strong>{x.valor}</strong></div>)}
    </div>
  );
}

// ---------------------------------------------------------------- lo que dicen las bibliotecas del usuario

/** «En tus bibliotecas: 90–140 kg/m³ (mediana 115, 4 APU)», con las muestras a la vista. Solo informa; con `onUsar` ofrece usar la mediana. */
export function RangoBiblioteca({ consulta, similares, etiqueta, unidad, dec = 2, kgBolsa, onUsar }: {
  consulta?: string; similares?: { descripcion: string; unidad: string; tipo?: string; unidad_resultado?: string }; etiqueta: string; unidad: string; dec?: number;
  kgBolsa?: number; onUsar?: (mediana: string) => void;
}) {
  const [r, setR] = useState<RangoBibliotecaOut | null>(null);
  const [fallo, setFallo] = useState(false);
  const clave = JSON.stringify([consulta, similares, kgBolsa]);
  useEffect(() => {
    let vivo = true; setR(null); setFallo(false);
    (consulta ? api.rangoBiblioteca(consulta, kgBolsa) : api.similaresBiblioteca(similares!)).then((x) => vivo && setR(x)).catch(() => vivo && setFallo(true));
    return () => { vivo = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave]);
  if (fallo || !r) return null;
  if (r.n === 0) return <p className="calc-biblioteca vacio">En tus bibliotecas no hay APU comparables para {etiqueta.toLowerCase()}.</p>;
  const igual = r.minimo === r.maximo;
  return (
    <div className="calc-biblioteca">
      <p>
        <strong>En tus bibliotecas</strong> ({etiqueta.toLowerCase()}): {igual ? `${fmt(r.mediana, dec)}` : `${fmt(r.minimo, dec)} – ${fmt(r.maximo, dec)}`} {unidad}
        {' '}<span className="tenue">(mediana {fmt(r.mediana, dec)}; {r.n} APU{r.descartadas > 0 ? `; ${r.descartadas} sin unidad equivalente` : ''})</span>
        {onUsar && r.mediana && <> <button type="button" className="enlace" onClick={() => onUsar(String(Number(r.mediana)))}>Usar la mediana</button></>}
      </p>
      <details>
        <summary className="tenue">Ver los APU</summary>
        <ul>{r.muestras.map((m, i) => <li key={i}>{fmt(m.valor, dec)} {unidad} · {m.apu} <span className="tenue">({m.biblioteca})</span></li>)}</ul>
      </details>
    </div>
  );
}
