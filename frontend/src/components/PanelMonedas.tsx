import { useEffect, useState } from 'react';
import { mensajeDe } from '../api';
import { cambioDe, useMonedas } from '../monedaContexto';
import type { CotizacionMoneda } from '../moneda';
import './monedas.css';

const fecha = (iso: string | null) => (iso ? iso.split('-').reverse().join('/') : '—');
const num = (t: string | null) => (t == null ? '—' : Number(t).toLocaleString('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 6 }));

function FilaCotizacion({ c, nombre, manual, onManual }: { c: CotizacionMoneda; nombre: string; manual: string | undefined; onManual: (valor: string | null) => Promise<void> }) {
  const [texto, setTexto] = useState(manual ?? '');
  const [error, setError] = useState('');
  useEffect(() => setTexto(manual ?? ''), [manual]);
  const guardar = async () => {
    setError('');
    try { await onManual(texto.trim() === '' ? null : texto.trim()); } catch (e) { setError(mensajeDe(e)); }
  };
  return (
    <tr>
      <td><strong>{c.moneda}</strong> <span className="tenue">{nombre}</span></td>
      <td className="num" title={c.detalle ?? undefined}>{num(c.bob_por_unidad)}</td>
      <td>
        {c.fuente ?? <span className="tenue">sin fuente automática</span>}
        {c.tipo && <span className={`chip mon-${c.tipo}`} title={c.tipo === 'cruzado' ? 'No es una cotización oficial de este par: se calcula pasando por el dólar. Pasa el cursor sobre el valor para ver el cálculo.' : 'Lo publica el Banco Central de Bolivia.'}>{c.tipo}</span>}
        {c.desactualizada && <span className="chip mon-viejo" title="Se obtuvo hace más de 2 días">desactualizada</span>}
      </td>
      <td>{fecha(c.fecha)}</td>
      <td>
        <span className="mon-manual">
          <input inputMode="decimal" value={texto} placeholder="usar la oficial" aria-label={`Mi cambio para ${c.moneda}`}
                 onChange={(e) => setTexto(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') void guardar(); }} />
          <button type="button" className="boton" onClick={() => void guardar()} disabled={texto.trim() === (manual ?? '')}>Guardar</button>
          {manual && <button type="button" className="enlace" onClick={() => void onManual(null).catch((e) => setError(mensajeDe(e)))}>Usar la oficial</button>}
        </span>
        {error && <div className="mon-error" role="alert">{error}</div>}
      </td>
    </tr>
  );
}

/** Pantalla «Monedas»: en qué moneda ve y escribe los montos esta persona, y las cotizaciones de los bancos centrales. */
export function PanelMonedas() {
  const { defs, cotizaciones, pref, cargado, actualizarCotizaciones, guardarPreferencia, fijarCambioManual } = useMonedas();
  const [principal, setPrincipal] = useState(pref.moneda);
  const [secundaria, setSecundaria] = useState(pref.secundaria ?? '');
  const [ambas, setAmbas] = useState(pref.ver_ambas);
  const [aviso, setAviso] = useState('');
  const [error, setError] = useState('');
  const [errores, setErrores] = useState<Record<string, string>>({});
  const [ocupado, setOcupado] = useState(false);
  useEffect(() => { setPrincipal(pref.moneda); setSecundaria(pref.secundaria ?? ''); setAmbas(pref.ver_ambas); }, [pref]);

  const sinCambio = (codigo: string) => !!codigo && cambioDe(codigo, pref, cotizaciones) == null;
  const sucio = principal !== pref.moneda || (secundaria || null) !== pref.secundaria || ambas !== pref.ver_ambas;

  async function guardar() {
    setError(''); setAviso('');
    try {
      await guardarPreferencia({ moneda: principal, secundaria: secundaria || null, ver_ambas: ambas && !!secundaria });
      setAviso('Listo. Así verás los montos en toda la app. Los proyectos a los que pusiste otra moneda siguen en la suya, con su cambio congelado.');
    } catch (e) { setError(mensajeDe(e)); }
  }

  async function actualizar() {
    setOcupado(true); setError(''); setAviso(''); setErrores({});
    try {
      const r = await actualizarCotizaciones();
      setErrores(r.errores);
      setAviso(r.omitido ? (r.mensaje ?? 'Ya estaban al día.') : r.guardadas > 0 ? `Se actualizaron ${r.guardadas} cotizaciones.` : 'No se pudo actualizar ninguna cotización.');
    } catch (e) { setError(mensajeDe(e)); } finally { setOcupado(false); }
  }

  if (!cargado) return <p className="tenue" role="status">Cargando…</p>;
  const sinBob = defs.filter((d) => d.codigo !== 'BOB');
  const porMoneda = new Map(cotizaciones.map((c) => [c.moneda, c]));

  return (
    <section className="panel-monedas" aria-labelledby="mon-titulo">
      <h2 id="mon-titulo">Monedas y cotizaciones</h2>
      <p className="tenue">Todo en la app se guarda y se calcula en bolivianos. Aquí eliges en qué moneda quieres ver y escribir los montos: la conversión es automática,
        y no hace falta cargar precios en otra moneda.</p>

      <div className="mon-bloque">
        <h3>Cómo veo los montos</h3>
        <div className="mon-fila">
          <label>Moneda principal
            <select value={principal} onChange={(e) => { setPrincipal(e.target.value); if (e.target.value === secundaria) setSecundaria(''); }}>
              {defs.map((d) => <option key={d.codigo} value={d.codigo}>{d.codigo} · {d.nombre}</option>)}
            </select>
          </label>
          <label>Segunda moneda <span className="tenue">(opcional)</span>
            <select value={secundaria} onChange={(e) => { setSecundaria(e.target.value); if (!e.target.value) setAmbas(false); }}>
              <option value="">Ninguna</option>
              {defs.filter((d) => d.codigo !== principal).map((d) => <option key={d.codigo} value={d.codigo}>{d.codigo} · {d.nombre}</option>)}
            </select>
          </label>
          <label className="mon-check">
            <input type="checkbox" checked={ambas && !!secundaria} disabled={!secundaria} onChange={(e) => setAmbas(e.target.checked)} />
            Ver las dos monedas juntas
          </label>
        </div>
        <p className="tenue">Para <strong>ocultar los bolivianos</strong>, elige otra moneda como principal y deja la segunda en «Ninguna».</p>
        {(sinCambio(principal) || (ambas && sinCambio(secundaria))) && (
          <p className="mensaje error" role="alert">Todavía no hay cotización de {sinCambio(principal) ? principal : secundaria}. Pulsa «Actualizar», o escribe tu propio cambio en la tabla de abajo; mientras tanto se muestra en bolivianos.</p>
        )}
        <button type="button" className="boton primario" disabled={!sucio} onClick={() => void guardar()}>Guardar</button>
      </div>

      <div className="mon-bloque">
        <h3>Cotizaciones <span className="tenue">(bolivianos por 1 unidad)</span></h3>
        <p className="tenue">El dólar es el <strong>tipo de cambio oficial del Banco Central de Bolivia</strong> (precio de compra). Las demás monedas se calculan en cruz por el dólar
          con el dato del banco central de su país. Puedes escribir <strong>tu propio cambio</strong> para cualquiera: solo lo usas tú, y puedes volver a la oficial cuando quieras.</p>
        <div className="mon-acciones">
          <button type="button" className="boton primario" onClick={() => void actualizar()} disabled={ocupado}>{ocupado ? 'Consultando…' : 'Actualizar desde los bancos centrales'}</button>
        </div>
        {error && <p className="mensaje error" role="alert">{error}</p>}
        {aviso && <p className="mensaje" role="status">{aviso}</p>}
        {Object.keys(errores).length > 0 && (
          <div className="mensaje error" role="alert">
            Algunas fuentes no respondieron y se dejó el último dato guardado:
            <ul>{Object.entries(errores).map(([f, m]) => <li key={f}><strong>{f}:</strong> {m}</li>)}</ul>
          </div>
        )}
        <div className="tabla-scroll">
          <table className="tabla mon-tabla">
            <thead><tr><th>Moneda</th><th className="num">Bs por unidad</th><th>Fuente</th><th>Fecha del dato</th><th>Mi cambio</th></tr></thead>
            <tbody>
              {sinBob.map((d) => (
                <FilaCotizacion key={d.codigo} nombre={d.nombre}
                                c={porMoneda.get(d.codigo) ?? { moneda: d.codigo, bob_por_unidad: null, fecha: null, fuente: null, tipo: null, detalle: null, obtenido_en: null, desactualizada: false }}
                                manual={pref.cambios_manuales[d.codigo]}
                                onManual={(v) => fijarCambioManual(d.codigo, v)} />
              ))}
            </tbody>
          </table>
        </div>
        <p className="tenue">Sol, peso argentino, real y euro se obtienen solos. Peso chileno, guaraní, peso colombiano y bolívar todavía se escriben a mano.</p>
      </div>
    </section>
  );
}
