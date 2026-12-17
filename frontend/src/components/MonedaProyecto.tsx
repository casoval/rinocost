import { useState } from 'react';
import { api, mensajeDe } from '../api';
import { cambioDe, useMonedas } from '../monedaContexto';
import { LADO_BOB } from '../moneda';
import type { ProyectoOut } from '../types';
import './monedas.css';

const fecha = (iso: string | null | undefined) => (iso ? iso.split('-').reverse().join('/') : '');
const num = (t: string) => Number(t).toLocaleString('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 6 });

interface Props {
  proyecto: ProyectoOut;
  /** Moneda en la que se está viendo el proyecto SOLO como referencia (no se guarda), o null. */
  referencia: string | null;
  onReferencia: (codigo: string | null) => void;
  onActualizar: (p: ProyectoOut) => void;
}

/** Moneda del proyecto: se elige una vez y su cambio queda congelado (no se mueve solo). Se puede actualizar a la cotización de hoy,
 *  escribir otro cambio, o ver el proyecto en otra moneda solo como referencia sin guardar nada. Todo sigue guardado en bolivianos. */
export function MonedaProyecto({ proyecto, referencia, onReferencia, onActualizar }: Props) {
  const { defs, pref, cotizaciones, vistaUsuario } = useMonedas();
  const actual = proyecto.moneda ?? 'BOB';
  const defActual = defs.find((d) => d.codigo === actual);
  const [abierto, setAbierto] = useState(false);
  const [moneda, setMoneda] = useState(actual);
  const [modo, setModo] = useState<'mio' | 'otro'>('mio');
  const [otro, setOtro] = useState('');
  const [mantener, setMantener] = useState<'bs' | 'origen'>('bs');
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const [ocupado, setOcupado] = useState(false);

  const miCambio = moneda === 'BOB' ? null : cambioDe(moneda, pref, cotizaciones);
  const licitacion = !!proyecto.cuce || proyecto.modalidad === 'virtual' || !!proyecto.archivo_b1;
  const actualizando = moneda === actual && actual !== 'BOB';
  // Un proyecto en bolivianos se ve como la persona eligió en «Monedas»: se dice aquí, con el cambio que se está usando.
  const ajenas = actual === 'BOB' && !referencia ? [vistaUsuario.principal, vistaUsuario.secundaria].filter((l) => l != null && l.codigo !== LADO_BOB.codigo) : [];

  function abrir() {
    setMoneda(actual); setModo('mio'); setOtro(''); setMantener('bs'); setError(''); setAviso(''); setAbierto(true);
  }

  async function aplicar() {
    setOcupado(true); setError(''); setAviso('');
    try {
      const r = await api.fijarMonedaProyecto(proyecto.id, { moneda, valor: moneda !== 'BOB' && (modo === 'otro' || miCambio == null) ? otro : null, mantener });
      onActualizar(await api.obtener(proyecto.id));
      const rc = r.recalculo;
      if (rc) setAviso(`Cambio actualizado. Se recalcularon ${rc.lineas_recalculadas} líneas y ${rc.items_recalculados} ítems escritos en ${moneda}${rc.omitidos_otra_moneda ? `; ${rc.omitidos_otra_moneda} escritos en otra moneda no se tocaron` : ''}.`);
      else setAviso('Listo.');
      setAbierto(false);
    } catch (e) { setError(mensajeDe(e)); } finally { setOcupado(false); }
  }

  return (
    <>
      <div className="mon-linea" aria-label="Moneda del proyecto">
        <span className="tenue">Moneda del proyecto:</span>{' '}
        <strong>{defActual ? `${defActual.codigo} (${defActual.simbolo})` : actual}</strong>
        {actual !== 'BOB' && proyecto.tc_valor && (
          <span className="tenue" title={`Cambio congelado en el proyecto. Fuente: ${proyecto.tc_fuente ?? '—'}`}> · 1 {defActual?.simbolo ?? actual} = Bs {num(proyecto.tc_valor)} ({proyecto.tc_fuente}, {fecha(proyecto.tc_fecha)})</span>
        )}
        {ajenas.map((l) => l && (
          <span key={l.codigo} className="tenue" title="Según lo que elegiste en «Monedas». No queda congelado: para congelarlo, pon esa moneda al proyecto."> · lo ves {vistaUsuario.secundaria ? 'también ' : ''}en {l.codigo}: 1 {l.simbolo} = Bs {num(String(l.tc))} (tu cambio de hoy)</span>
        ))}
        {referencia && <span className="chip mon-chip-proyecto" title="Solo para mirar: no se guarda">vista de referencia en {referencia}</span>}
        {' '}<button type="button" className="enlace" onClick={() => (abierto ? setAbierto(false) : abrir())}>{abierto ? 'Cerrar' : 'Cambiar moneda o cambio'}</button>
      </div>

      {(proyecto.avisos_moneda ?? []).map((a) => <p key={a.codigo} className={`mensaje${a.nivel === 'advertencia' ? ' error' : ''}`} role="note">{a.nivel === 'advertencia' ? '⚠ ' : ''}{a.mensaje}</p>)}
      {referencia && (
        <p className="mensaje" role="status">
          Estás viendo este presupuesto en <strong>{referencia}</strong> solo como referencia, con tu cambio de hoy. No se guardó nada y los precios no se pueden editar aquí.{' '}
          <button type="button" className="enlace" onClick={() => onReferencia(null)}>Volver a la moneda del proyecto</button>
        </p>
      )}
      {aviso && <p className="mensaje" role="status">{aviso}</p>}

      {abierto && (
        <div className="mon-proyecto">
          <h4>Moneda y cambio de este proyecto</h4>
          <label>Moneda{' '}
            <select value={moneda} onChange={(e) => { setMoneda(e.target.value); setModo('mio'); setError(''); }}>
              {defs.map((d) => <option key={d.codigo} value={d.codigo}>{d.codigo} · {d.nombre}</option>)}
            </select>
          </label>
          {moneda !== 'BOB' && licitacion && (
            <p className="mensaje error" role="alert">⚠ Es una licitación pública: los formularios oficiales (B-1, B-2, Formulario 100) se presentan en <strong>bolivianos</strong>. Puedes trabajar en otra moneda, pero úsalo como referencia o vuelve a bolivianos antes de presentar.</p>
          )}
          {moneda !== 'BOB' && (
            <fieldset>
              <legend>Cambio que se guarda en el proyecto</legend>
              <label className="opcion">
                <input type="radio" name="mon-modo" checked={modo === 'mio' && miCambio != null} disabled={miCambio == null} onChange={() => setModo('mio')} />
                <span>{miCambio != null ? <>Mi cambio de hoy: <strong>Bs {num(miCambio)}</strong> por {moneda} <span className="tenue">({pref.cambios_manuales[moneda] ? 'escrito por mí' : 'oficial'})</span></> : <>No hay cotización de {moneda} todavía: actualízalas en «Monedas» o escribe un cambio.</>}</span>
              </label>
              <label className="opcion">
                <input type="radio" name="mon-modo" checked={modo === 'otro' || miCambio == null} onChange={() => setModo('otro')} />
                <span>Otro cambio para este proyecto: Bs <input type="text" inputMode="decimal" value={otro} onChange={(e) => { setOtro(e.target.value); setModo('otro'); }} aria-label={`Bolivianos por 1 ${moneda}`} /> por {moneda}</span>
              </label>
            </fieldset>
          )}
          {actualizando && (
            <fieldset>
              <legend>Al actualizar el cambio, ¿qué se queda fijo?</legend>
              <label className="opcion"><input type="radio" name="mon-mant" checked={mantener === 'bs'} onChange={() => setMantener('bs')} />
                <span><strong>Mis precios en bolivianos</strong> <span className="tenue">(lo normal para materiales locales: lo que se ve en {moneda} se mueve)</span></span></label>
              <label className="opcion"><input type="radio" name="mon-mant" checked={mantener === 'origen'} onChange={() => setMantener('origen')} />
                <span><strong>Lo que escribí en {moneda}</strong> <span className="tenue">(p. ej. un equipo cotizado en {moneda}: sus bolivianos se recalculan)</span></span></label>
            </fieldset>
          )}
          {error && <p className="mensaje error" role="alert">{error}</p>}
          <div className="mon-acciones">
            <button type="button" className="boton primario" disabled={ocupado || (moneda !== 'BOB' && (modo === 'otro' || miCambio == null) && !otro.trim())} onClick={() => void aplicar()}>
              {actualizando ? 'Actualizar cambio' : 'Aplicar'}
            </button>{' '}
            <button type="button" className="boton" onClick={() => setAbierto(false)}>Cancelar</button>
          </div>
          <hr />
          <label>Solo ver en otra moneda como referencia <span className="tenue">(no guarda nada)</span>{' '}
            <select value={referencia ?? ''} onChange={(e) => { onReferencia(e.target.value || null); }}>
              <option value="">— la del proyecto —</option>
              {defs.filter((d) => d.codigo !== actual && cambioDe(d.codigo, pref, cotizaciones) != null).map((d) => <option key={d.codigo} value={d.codigo}>{d.codigo} · {d.nombre}</option>)}
            </select>
          </label>
        </div>
      )}
    </>
  );
}
