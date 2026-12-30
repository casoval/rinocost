import { useContext, useEffect, useMemo, useState } from 'react';
import { api, mensajeDe } from '../api';
import type {
  CuantiaAceroOut, ItemOut, LineaApuOut, PlanillaAceroOut, ProyectoOut, PropuestaCantidad, ReferenciaAceroOut, VerificacionAceroOut,
} from '../types';
import { Avisos, RangoBiblioteca, fmt, limpio, num , RecursoInicial } from './calc/comun';

type Pestana = 'planilla' | 'cuantia' | 'norma';
interface FilaForm { elemento: string; diametro: string; barras: string; longitud: string; piezas: string }
const FILA_VACIA: FilaForm = { elemento: '', diametro: '12', barras: '', longitud: '', piezas: '1' };
const ES_ACERO = /fierro|acero|barra|corrugad|armadura/i;

/** Calculadora de acero de refuerzo. Es OPCIONAL: solo propone una cantidad y su fórmula; la persona decide si la aplica a una línea. */
export function CuerpoAcero({ item, onActualizar }: { item: ItemOut; onActualizar: (p: ProyectoOut) => void }) {
  const [ref, setRef] = useState<ReferenciaAceroOut | null>(null);
  const [pestana, setPestana] = useState<Pestana>('planilla');
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const [ocupado, setOcupado] = useState(false);

  // destino
  const lineas = useMemo(() => (item.apu?.lineas ?? []).filter((l) => l.tipo === 'material'), [item.apu]);
  const inicial = useContext(RecursoInicial);
  const [lineaId, setLineaId] = useState<number | null>(inicial?.id ?? null);
  useEffect(() => {
    if (lineaId == null || !lineas.some((l) => l.id === lineaId)) setLineaId((lineas.find((l) => ES_ACERO.test(l.descripcion)) ?? lineas[0])?.id ?? null);
  }, [lineas, lineaId]);

  // común
  const [elemento, setElemento] = useState('columna');
  const [desperdicio, setDesperdicio] = useState('');

  // planilla
  const [filas, setFilas] = useState<FilaForm[]>([{ ...FILA_VACIA }]);
  const [volumen, setVolumen] = useState('');
  const [cantItem, setCantItem] = useState(limpio(item.cantidad));
  const [planilla, setPlanilla] = useState<PlanillaAceroOut | null>(null);

  // por kg/m³
  const [kgm3, setKgm3] = useState('');
  const [espesor, setEspesor] = useState('');
  const [seccion, setSeccion] = useState('');
  const [deLaTabla, setDeLaTabla] = useState(false);
  const [cuantia, setCuantia] = useState<CuantiaAceroOut | null>(null);

  // norma
  const [v, setV] = useState<Record<string, string>>({});
  const [flags, setFlags] = useState({ sismica: false, demuestra: false, traslape: false });
  const [verif, setVerif] = useState<VerificacionAceroOut | null>(null);

  useEffect(() => {
    let vivo = true;
    api.referenciaAcero().then((r) => vivo && setRef(r)).catch((e) => vivo && setError(mensajeDe(e)));
    return () => { vivo = false; };
  }, []);

  const refElemento = ref?.referencia.find((r) => r.elemento === elemento);
  const unidad = (item.unidad ?? '').toLowerCase().replace(/[²]/g, '2').replace(/[³]/g, '3');

  async function correr(accion: () => Promise<void>) {
    try { setError(''); setAviso(''); setOcupado(true); await accion(); } catch (e) { setError(mensajeDe(e)); } finally { setOcupado(false); }
  }

  const calcularPlanilla = () => correr(async () => {
    const validas = filas.filter((f) => num(f.barras) !== undefined && num(f.longitud) !== undefined);
    setPlanilla(await api.planillaAcero({
      filas: validas.map((f) => ({ elemento: f.elemento, diametro_mm: num(f.diametro), barras: Math.round(num(f.barras)!), longitud_m: num(f.longitud), piezas: Math.round(num(f.piezas) ?? 1) })),
      volumen_m3: num(volumen), elemento: num(volumen) ? elemento : undefined,
      unidad_item: item.unidad, cantidad_item: num(cantItem), desperdicio_pct: num(desperdicio) ?? 0,
    }));
  });

  const calcularCuantia = () => correr(async () => {
    setCuantia(await api.cuantiaAcero({
      kg_m3: num(kgm3), unidad_item: item.unidad, espesor_m: num(espesor), seccion_m2: num(seccion), desperdicio_pct: num(desperdicio) ?? 0, elemento,
    }));
  });

  const verificar = () => correr(async () => {
    const n = (k: string) => num(v[k] ?? '');
    setVerif(await api.verificarAcero({
      elemento, ag_cm2: n('ag'), as_cm2: n('as'), fy_mpa: n('fy') ?? 420, fc_mpa: n('fc'), bw_cm: n('bw'), d_cm: n('d'), as_requerida_cm2: n('asreq'),
      as_horizontal_cm2: n('ash'), db_mm: n('db'), sismica: flags.sismica, demuestra_fluencia_retraccion: flags.demuestra, empalme_traslape: flags.traslape,
    }));
  });

  const aplicar = (p: PropuestaCantidad, referencial: boolean) => correr(async () => {
    if (lineaId == null) return;
    const l = lineas.find((x) => x.id === lineaId) as LineaApuOut;
    const cambios = referencial && refElemento
      ? {
          cantidad: p.cantidad, origen_rendimiento: 'referencial', formula: `Referencia de la práctica (no es la norma): ${p.formula}`,
          estimacion: {
            minimo: String(Math.min(...refElemento.fuentes.map((f) => Number(f.minimo)))), maximo: String(Math.max(...refElemento.fuentes.map((f) => Number(f.maximo)))),
            n: refElemento.fuentes.length, nota: `${refElemento.nombre}: ${fmt(refElemento.minimo, 0)}–${fmt(refElemento.maximo, 0)} kg/m³ según ${refElemento.fuentes.length} fuentes de otros países.`,
          },
        }
      : { cantidad: p.cantidad, origen_rendimiento: 'calculado', formula: p.formula };
    onActualizar(await api.editarLinea(l.id, cambios));
    setAviso(`Aplicado a «${l.descripcion}»: ${fmt(p.cantidad, 3)} ${l.unidad} por ${item.unidad}. Puedes volver al valor anterior con la flecha circular de la línea.`);
  });

  const propuesta: PropuestaCantidad | null = pestana === 'planilla' ? planilla?.propuesta ?? null : pestana === 'cuantia' ? cuantia : null;
  const referencial = pestana === 'cuantia' && deLaTabla;
  const campo = (k: string, etiqueta: string, ayuda?: string) => (
    <label className="calc-campo" title={ayuda}>
      <span>{etiqueta}</span>
      <input className="mini" inputMode="decimal" value={v[k] ?? ''} onChange={(e) => setV({ ...v, [k]: e.target.value })} />
    </label>
  );
  const selectorElemento = (
    <label className="calc-campo">
      <span>Elemento</span>
      <select className="mini" value={elemento} onChange={(e) => { setElemento(e.target.value); setVerif(null); }}>
        {Object.entries(ref?.elementos ?? { columna: 'Columnas' }).map(([k, n]) => <option key={k} value={k}>{n}</option>)}
      </select>
    </label>
  );

  return (
    <div className="calc-cuerpo">
          <div className="calc-tabs" role="tablist">
            {([['planilla', 'Planilla de fierros'], ['cuantia', 'Por kg/m³'], ['norma', 'Verificar con la norma']] as const).map(([k, t]) => (
              <button key={k} type="button" role="tab" aria-selected={pestana === k} className={pestana === k ? 'activa' : ''} onClick={() => setPestana(k)}>{t}</button>
            ))}
          </div>
          {error && <p className="mensaje error" role="alert">{error}</p>}
          {aviso && <p className="mensaje ok" role="status">{aviso}</p>}

          {pestana === 'planilla' && (
            <section className="calc-bloque">
              <p className="tenue">Dato real de tu proyecto: lo que dice la planilla de armaduras o el cómputo de los planos (NB 1225001, art. 1.6.6.1).</p>
              <table className="calc-tabla">
                <thead><tr><th>Elemento</th><th>Ø mm</th><th>Barras</th><th>Largo c/u (m)</th><th>Piezas iguales</th><th /></tr></thead>
                <tbody>
                  {filas.map((f, i) => {
                    const cambiar = (c: Partial<FilaForm>) => setFilas(filas.map((x, j) => (j === i ? { ...x, ...c } : x)));
                    return (
                      <tr key={i}>
                        <td><input className="mini" aria-label="Elemento" placeholder="C1" value={f.elemento} onChange={(e) => cambiar({ elemento: e.target.value })} /></td>
                        <td>
                          <select className="mini" aria-label="Diámetro" value={f.diametro} onChange={(e) => cambiar({ diametro: e.target.value })}>
                            {(ref?.diametros ?? [6, 8, 10, 12, 16, 20, 25, 32]).map((d) => <option key={d} value={d}>{d}</option>)}
                          </select>
                        </td>
                        <td><input className="mini corto" inputMode="numeric" aria-label="Barras" value={f.barras} onChange={(e) => cambiar({ barras: e.target.value })} /></td>
                        <td><input className="mini corto" inputMode="decimal" aria-label="Largo" value={f.longitud} onChange={(e) => cambiar({ longitud: e.target.value })} /></td>
                        <td><input className="mini corto" inputMode="numeric" aria-label="Piezas" value={f.piezas} onChange={(e) => cambiar({ piezas: e.target.value })} /></td>
                        <td><button type="button" className="enlace" disabled={filas.length === 1} onClick={() => setFilas(filas.filter((_, j) => j !== i))} aria-label="Quitar fila">✕</button></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <button type="button" className="enlace" onClick={() => setFilas([...filas, { ...FILA_VACIA }])}>+ Agregar fila</button>
              <div className="calc-grid">
                <label className="calc-campo" title="Opcional: con él se calcula la cuantía en kg/m³ y se compara con la norma">
                  <span>Volumen de hormigón (m³)</span>
                  <input className="mini" inputMode="decimal" value={volumen} onChange={(e) => setVolumen(e.target.value)} />
                </label>
                {num(volumen) !== undefined && selectorElemento}
                <label className="calc-campo" title="Cantidad total de este ítem en su unidad; sirve para pasar los kg a kg por unidad">
                  <span>Cantidad del ítem ({item.unidad})</span>
                  <input className="mini" inputMode="decimal" value={cantItem} onChange={(e) => setCantItem(e.target.value)} />
                </label>
                <label className="calc-campo" title="Recortes y pérdidas: lo decides tú; vacío = 0 %">
                  <span>Desperdicio (%)</span>
                  <input className="mini corto" inputMode="decimal" value={desperdicio} onChange={(e) => setDesperdicio(e.target.value)} />
                </label>
              </div>
              <button type="button" className="boton primario" disabled={ocupado} onClick={() => void calcularPlanilla()}>Calcular</button>
              {planilla && (
                <div className="calc-resultado">
                  <div className="b2-resumen">
                    <div className="b2-dato"><span>Total</span><strong>{fmt(planilla.kg_total)} kg</strong></div>
                    {planilla.cuantia_kg_m3 && <div className="b2-dato"><span>Cuantía</span><strong>{fmt(planilla.cuantia_kg_m3)} kg/m³</strong></div>}
                    {planilla.propuesta && <div className="b2-dato precio"><span>Por {item.unidad}</span><strong>{fmt(planilla.propuesta.cantidad, 3)} kg</strong></div>}
                  </div>
                  <table className="calc-tabla">
                    <thead><tr><th>Ø mm</th><th>kg/m</th><th>Metros</th><th>kg</th></tr></thead>
                    <tbody>{planilla.por_diametro.map((d) => <tr key={d.diametro_mm}><td>{fmt(d.diametro_mm, 0)}</td><td className="num">{fmt(d.peso_m, 3)}</td><td className="num">{fmt(d.metros)}</td><td className="num">{fmt(d.kg)}</td></tr>)}</tbody>
                  </table>
                  <Avisos avisos={planilla.avisos} />
                  {planilla.propuesta ? <p className="calc-formula">{planilla.propuesta.formula}</p> : <p className="tenue">Indica la cantidad del ítem para obtener los kg por {item.unidad}.</p>}
                </div>
              )}
            </section>
          )}

          {pestana === 'cuantia' && (
            <section className="calc-bloque">
              <p className="tenue">Cuando no tienes planos ni cómputo. Escribe la cuantía que usas, o toma una de la tabla de referencia.</p>
              <div className="calc-grid">
                {selectorElemento}
                <label className="calc-campo"><span>Acero (kg por m³ de hormigón)</span>
                  <input className="mini" inputMode="decimal" value={kgm3} onChange={(e) => setKgm3(e.target.value)} /></label>
                {unidad === 'm2' && <label className="calc-campo"><span>Espesor (m)</span><input className="mini" inputMode="decimal" value={espesor} onChange={(e) => setEspesor(e.target.value)} /></label>}
                {unidad === 'm' && <label className="calc-campo"><span>Sección (m²)</span><input className="mini" inputMode="decimal" value={seccion} onChange={(e) => setSeccion(e.target.value)} /></label>}
                <label className="calc-campo"><span>Desperdicio (%)</span>
                  <input className="mini corto" inputMode="decimal" value={desperdicio} onChange={(e) => setDesperdicio(e.target.value)} /></label>
              </div>
              {refElemento && (
                <details className="calc-ref" open>
                  <summary>Referencia de la práctica para {refElemento.nombre.toLowerCase()}: {fmt(refElemento.minimo, 0)}–{fmt(refElemento.maximo, 0)} kg/m³</summary>
                  <p className="tenue">{ref?.aviso}</p>
                  <ul>
                    {refElemento.fuentes.map((f) => (
                      <li key={f.fuente}>
                        <strong>{f.tipo === 'medido' ? fmt(f.minimo, 0) : `${fmt(f.minimo, 0)}–${fmt(f.maximo, 0)}`}</strong> kg/m³ ·{' '}
                        <a href={f.url} target="_blank" rel="noreferrer">{f.fuente}</a>{f.tipo === 'medido' && <span className="tenue"> (caso medido)</span>}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
              <RangoBiblioteca consulta={`acero_${elemento}`} etiqueta={`Acero por m³ de hormigón de ${(ref?.elementos[elemento] ?? elemento).toLowerCase()}`} unidad="kg/m³" dec={1} onUsar={(v) => { setKgm3(v); setDeLaTabla(false); }} />
              <label className="calc-check">
                <input type="checkbox" checked={deLaTabla} onChange={(e) => setDeLaTabla(e.target.checked)} />
                El valor lo tomé de esta tabla de referencia (quedará como estimación, en naranja)
              </label>
              <button type="button" className="boton primario" disabled={ocupado} onClick={() => void calcularCuantia()}>Calcular</button>
              {cuantia && (
                <div className="calc-resultado">
                  <div className="b2-resumen"><div className="b2-dato precio"><span>Por {item.unidad}</span><strong>{fmt(cuantia.cantidad, 3)} kg</strong></div></div>
                  <Avisos avisos={cuantia.avisos} />
                  <p className="calc-formula">{cuantia.formula}</p>
                </div>
              )}
            </section>
          )}

          {pestana === 'norma' && (
            <section className="calc-bloque">
              <p className="tenue">Compara tu armadura con los mínimos de la NB 1225001. Son avisos: no bloquean nada.</p>
              <div className="calc-grid">
                {selectorElemento}
                {(elemento === 'columna' || elemento === 'losa' || elemento === 'zapata' || elemento === 'muro') && campo('ag', elemento === 'columna' ? 'Sección Ag (cm²)' : 'Franja de 100 cm × espesor (cm²)', 'Área bruta de hormigón')}
                {(elemento === 'columna' || elemento === 'losa' || elemento === 'zapata' || elemento === 'muro' || elemento === 'viga') && campo('as', elemento === 'muro' ? 'Acero vertical (cm²)' : elemento === 'viga' ? 'Acero a tracción (cm²)' : 'Acero (cm²)', 'Área de acero longitudinal')}
                {elemento === 'viga' && <>{campo('bw', 'bw (cm)')}{campo('d', 'd (cm)')}{campo('fc', "f'c (MPa)")}{campo('asreq', 'As requerida (cm²), opcional', 'Para aplicar 9.6.1.3')}</>}
                {elemento === 'muro' && <>{campo('ash', 'Acero horizontal (cm²)')}{campo('db', 'Ø de barra (mm)')}</>}
                {elemento !== 'columna' && campo('fy', 'fy (MPa)', 'Vacío = 420')}
              </div>
              {elemento === 'columna' && (
                <div className="calc-checks">
                  <label className="calc-check"><input type="checkbox" checked={flags.sismica} onChange={(e) => setFlags({ ...flags, sismica: e.target.checked })} />Estructura sometida a sismo</label>
                  <label className="calc-check"><input type="checkbox" checked={flags.demuestra} onChange={(e) => setFlags({ ...flags, demuestra: e.target.checked })} />Se demostró que fluencia lenta y retracción no producen tensiones excesivas</label>
                  <label className="calc-check"><input type="checkbox" checked={flags.traslape} onChange={(e) => setFlags({ ...flags, traslape: e.target.checked })} />Barras empalmadas por traslape</label>
                </div>
              )}
              <button type="button" className="boton primario" disabled={ocupado} onClick={() => void verificar()}>Verificar</button>
              {verif && (
                <div className="calc-resultado">
                  <p className={verif.cumple ? 'mensaje ok' : 'mensaje error'}>{verif.cumple ? 'No se encontró nada bajo los límites de la norma.' : 'Hay valores fuera de los límites de la norma.'}</p>
                  <Avisos avisos={verif.avisos} />
                </div>
              )}
              {ref && (
                <details className="calc-ref">
                  <summary>Qué fija la norma y su equivalente en kg/m³ (solo armadura longitudinal)</summary>
                  <table className="calc-tabla">
                    <thead><tr><th>Elemento</th><th>Art.</th><th>Límite</th><th>kg/m³</th></tr></thead>
                    <tbody>
                      {ref.norma.map((n) => (
                        <tr key={n.elemento} title={n.nota}>
                          <td>{ref.elementos[n.elemento] ?? n.elemento}</td><td>{n.articulo}</td><td>{n.texto}</td>
                          <td className="num">{n.kg_m3_minimo ? `${fmt(n.kg_m3_minimo, 1)}${n.kg_m3_maximo ? ` – ${fmt(n.kg_m3_maximo, 1)}` : ' (mín.)'}` : '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p className="tenue">La norma fija cuantías mínimas (y un máximo en columnas), no kg/m³ típicos. Confirma los valores contra tu ejemplar impreso antes de usarlos en un contrato.</p>
                </details>
              )}
            </section>
          )}

          {pestana !== 'norma' && (
            <footer className="calc-aplicar">
              {item.apu && lineas.length > 0 ? (
                <>
                  <label className="calc-campo">
                    <span>Aplicar a la línea</span>
                    <select className="mini ancho" value={lineaId ?? ''} onChange={(e) => setLineaId(Number(e.target.value))}>
                      {lineas.map((l) => <option key={l.id} value={l.id}>{l.descripcion} ({l.unidad})</option>)}
                    </select>
                  </label>
                  <button type="button" className="boton primario" disabled={ocupado || !propuesta || lineaId == null} onClick={() => propuesta && void aplicar(propuesta, referencial)}>
                    Aplicar{propuesta ? ` ${fmt(propuesta.cantidad, 3)}` : ''}
                  </button>
                </>
              ) : (
                <p className="tenue">Este ítem aún no tiene una línea de material donde aplicar el resultado: vincúlale un APU o agrégale la línea de acero.</p>
              )}
            </footer>
          )}
    </div>
  );
}
