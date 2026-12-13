import { useCallback, useEffect, useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { ConfiguracionIaAdmin, ConsumoIaAdmin, ModeloIaAdmin, MovimientoIa, NivelModelo, ProbarModeloIa } from '../../tiposIa';
import type { UsuarioAdmin } from '../../tiposAdmin';
import { AGENTES, NIVELES, TIPO_MOVIMIENTO, claveNueva, conSigno, creditos, esApartado } from '../ia/formatoIa';
import { fechaHora } from './formato';

const num = (t: string) => Number(t.replace(',', '.'));
type Mensaje = { texto: string; error: boolean } | null;
const Linea = ({ m }: { m: Mensaje }) => (m ? <span className={m.error ? 'adm-error-linea' : 'tenue'} role={m.error ? 'alert' : 'status'}>{m.texto}</span> : null);

function Configuracion({ inicial, onGuardado }: { inicial: ConfiguracionIaAdmin; onGuardado: (c: ConfiguracionIaAdmin) => void }) {
  const [e, setE] = useState({
    activa: inicial.ia_activa, cambio: String(inicial.tipo_cambio_bob_usd), margen: String(inicial.margen), bs: String(inicial.bs_por_credito),
    tope: String(inicial.tope_solicitud_creditos), dia: String(inicial.tope_dia_creditos), bono: String(inicial.bono_bienvenida_creditos),
    llamadas: inicial.llamada_activa, modelo: inicial.llamada_modelo, voz: inicial.llamada_voz, minuto: String(inicial.llamada_usd_minuto), maximo: String(inicial.llamada_max_minutos),
  });
  const [msg, setMsg] = useState<Mensaje>(null);
  const campo = <K extends keyof typeof e>(k: K, v: (typeof e)[K]) => { setE((a) => ({ ...a, [k]: v })); setMsg(null); };
  async function guardar() {
    const c: ConfiguracionIaAdmin = { ia_activa: e.activa, tipo_cambio_bob_usd: num(e.cambio), margen: num(e.margen), bs_por_credito: num(e.bs),
      tope_solicitud_creditos: num(e.tope), tope_dia_creditos: num(e.dia), bono_bienvenida_creditos: num(e.bono),
      llamada_activa: e.llamadas, llamada_modelo: e.modelo.trim(), llamada_voz: e.voz.trim(), llamada_usd_minuto: num(e.minuto), llamada_max_minutos: num(e.maximo) };
    if (Object.values(c).some((v) => typeof v === 'number' && !Number.isFinite(v))) { setMsg({ texto: 'Revisa los números: algún campo no es válido.', error: true }); return; }
    try { onGuardado(await api.adminIaGuardarConfiguracion(c)); setMsg({ texto: 'Guardado.', error: false }); } catch (x) { setMsg({ texto: mensajeDe(x), error: true }); }
  }
  return (
    <fieldset className="panel adm-plan-edit">
      <legend>Ajustes generales y cobro</legend>
      <label className="adm-check ancho"><input type="checkbox" checked={e.activa} onChange={(ev) => campo('activa', ev.target.checked)} /> <strong>IA encendida para todas las cuentas</strong> (apagarla corta el servicio de inmediato)</label>
      <label>Tipo de cambio (Bs por dólar) <input inputMode="decimal" value={e.cambio} onChange={(ev) => campo('cambio', ev.target.value)} /></label>
      <label>Margen (veces el costo real) <input inputMode="decimal" value={e.margen} onChange={(ev) => campo('margen', ev.target.value)} /></label>
      <label>Bs que vale cada crédito <input inputMode="decimal" value={e.bs} onChange={(ev) => campo('bs', ev.target.value)} /></label>
      <label>Tope por consulta (créditos) <input inputMode="decimal" value={e.tope} onChange={(ev) => campo('tope', ev.target.value)} /></label>
      <label>Tope por día y persona (créditos) <input inputMode="decimal" value={e.dia} onChange={(ev) => campo('dia', ev.target.value)} /></label>
      <label>Bono de bienvenida (créditos) <input inputMode="decimal" value={e.bono} onChange={(ev) => campo('bono', ev.target.value)} /></label>
      <p className="tenue ancho">Créditos = costo real en dólares × tipo de cambio × margen ÷ Bs por crédito. Con margen 2 y 1 Bs por crédito, cobras el doble de lo que te cuesta.</p>
      <label className="adm-check ancho"><input type="checkbox" checked={e.llamadas} onChange={(ev) => campo('llamadas', ev.target.checked)} /> <strong>Permitir llamadas de voz</strong></label>
      <label>Modelo de la llamada <input value={e.modelo} onChange={(ev) => campo('modelo', ev.target.value)} /></label>
      <label>Voz <input value={e.voz} onChange={(ev) => campo('voz', ev.target.value)} /></label>
      <label>Costo real por minuto (USD) <input inputMode="decimal" value={e.minuto} onChange={(ev) => campo('minuto', ev.target.value)} /></label>
      <label>Duración máxima (minutos, hasta 10) <input inputMode="numeric" value={e.maximo} onChange={(ev) => campo('maximo', ev.target.value)} /></label>
      <p className="tenue ancho">La llamada se cobra por segundo con este costo, el tipo de cambio y el margen. Compara con los tokens reales en «Consumo» y ajusta el precio.</p>
      <div className="adm-pie-fila"><button type="button" className="boton primario" onClick={() => void guardar()}>Guardar ajustes</button><Linea m={msg} /></div>
    </fieldset>
  );
}

function FilaModelo({ m, alGuardar }: { m: ModeloIaAdmin; alGuardar: (m: ModeloIaAdmin) => void }) {
  const [e, setE] = useState({ id: m.modelo_id, ent: String(m.precio_entrada_usd), sal: String(m.precio_salida_usd), activo: m.activo, nota: m.nota ?? '' });
  const [msg, setMsg] = useState<Mensaje>(null);
  const [prueba, setPrueba] = useState<ProbarModeloIa | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const campo = <K extends keyof typeof e>(k: K, v: (typeof e)[K]) => { setE((a) => ({ ...a, [k]: v })); setMsg(null); };
  async function guardar() {
    setOcupado(true);
    try {
      alGuardar(await api.adminIaGuardarModelo(m.nivel, { proveedor: 'gemini', modelo_id: e.id.trim(), precio_entrada_usd: num(e.ent), precio_salida_usd: num(e.sal), activo: e.activo, nota: e.nota.trim() || null }));
      setMsg({ texto: 'Guardado.', error: false });
    } catch (x) { setMsg({ texto: mensajeDe(x), error: true }); } finally { setOcupado(false); }
  }
  async function probar() {
    setOcupado(true); setPrueba(null); setMsg(null);
    try { setPrueba(await api.adminIaProbarModelo(m.nivel)); } catch (x) { setMsg({ texto: mensajeDe(x), error: true }); } finally { setOcupado(false); }
  }
  return (
    <fieldset className="panel adm-plan-edit">
      <legend>Nivel «{NIVELES[m.nivel].texto}» {m.activo ? <span className="chip">activo</span> : <span className="chip manual">apagado</span>}</legend>
      <label className="ancho">Identificador del modelo en Gemini <input value={e.id} onChange={(ev) => campo('id', ev.target.value)} placeholder="p. ej. el nombre exacto de la lista de modelos" /></label>
      <label>Precio de entrada (USD por millón de tokens) <input inputMode="decimal" value={e.ent} onChange={(ev) => campo('ent', ev.target.value)} /></label>
      <label>Precio de salida (USD por millón de tokens) <input inputMode="decimal" value={e.sal} onChange={(ev) => campo('sal', ev.target.value)} /></label>
      <label className="ancho">Nota <input value={e.nota} maxLength={300} onChange={(ev) => campo('nota', ev.target.value)} /></label>
      <label className="adm-check"><input type="checkbox" checked={e.activo} onChange={(ev) => campo('activo', ev.target.checked)} /> Disponible para las personas</label>
      <div className="adm-pie-fila">
        <button type="button" className="boton primario" disabled={ocupado} onClick={() => void guardar()}>Guardar nivel</button>
        <button type="button" className="boton" disabled={ocupado || !m.activo} title={m.activo ? 'Hace una consulta mínima para comprobar la clave, el modelo y los precios. No se cobra a nadie.' : 'Guarda y activa el nivel para poder probarlo'} onClick={() => void probar()}>Probar</button>
        <Linea m={msg} />
      </div>
      {prueba && (
        <p className="ia-prueba ancho" role="status">
          Respondió «{prueba.texto || '(vacío)'}» · {prueba.tokens_entrada} tokens de entrada y {prueba.tokens_salida} de salida{prueba.estimado ? ' (estimados: el proveedor no informó el uso)' : ''} ·
          costo real US$ {prueba.costo_usd.toFixed(6)} · se cobraría {creditos(prueba.creditos_equivalentes)} créditos.
        </p>
      )}
    </fieldset>
  );
}

function Recargas({ usuarios }: { usuarios: UsuarioAdmin[] }) {
  const [usuarioId, setUsuarioId] = useState('');
  const [tipo, setTipo] = useState<'recarga' | 'bono' | 'reembolso' | 'ajuste'>('recarga');
  const [cantidad, setCantidad] = useState('');
  const [ref, setRef] = useState('');
  const [clave, setClave] = useState(claveNueva);
  const [movs, setMovs] = useState<MovimientoIa[]>([]);
  const [msg, setMsg] = useState<Mensaje>(null);
  const [ocupado, setOcupado] = useState(false);

  const cargar = useCallback(async (id: string) => { if (!id) { setMovs([]); return; } try { setMovs(await api.adminIaMovimientos(Number(id))); } catch (x) { setMsg({ texto: mensajeDe(x), error: true }); } }, []);
  useEffect(() => { void cargar(usuarioId); }, [usuarioId, cargar]);

  async function acreditar() {
    const n = num(cantidad);
    if (!usuarioId) { setMsg({ texto: 'Elige a la persona.', error: true }); return; }
    if (!Number.isFinite(n) || n === 0 || (n < 0 && tipo !== 'ajuste')) { setMsg({ texto: 'Escribe una cantidad válida. Solo un «ajuste» puede ser negativo.', error: true }); return; }
    setOcupado(true);
    try {
      const m = await api.adminIaAcreditar(Number(usuarioId), { tipo, creditos: n, referencia: ref.trim() || null, clave });
      setMsg({ texto: `Listo. Saldo de la persona: ${creditos(m.saldo_despues)} créditos.`, error: false });
      setCantidad(''); setRef(''); setClave(claveNueva()); // clave nueva: la siguiente carga es otra operación
      await cargar(usuarioId);
    } catch (x) { setMsg({ texto: mensajeDe(x), error: true }); } finally { setOcupado(false); }
  }
  return (
    <fieldset className="panel adm-plan-edit">
      <legend>Créditos de una persona</legend>
      <label className="ancho">Persona
        <select value={usuarioId} onChange={(e) => { setUsuarioId(e.target.value); setMsg(null); }}>
          <option value="">Elige…</option>
          {usuarios.map((u) => <option key={u.id} value={u.id}>{u.nombre} — {u.correo}</option>)}
        </select>
      </label>
      <label>Tipo
        <select value={tipo} onChange={(e) => setTipo(e.target.value as typeof tipo)}>
          <option value="recarga">Recarga (pagó)</option><option value="bono">Bono (regalo)</option><option value="reembolso">Reembolso</option><option value="ajuste">Ajuste (puede restar)</option>
        </select>
      </label>
      <label>Créditos <input inputMode="decimal" value={cantidad} onChange={(e) => { setCantidad(e.target.value); setMsg(null); }} /></label>
      <label className="ancho">Referencia (comprobante de pago o motivo) <input value={ref} maxLength={160} onChange={(e) => setRef(e.target.value)} /></label>
      <div className="adm-pie-fila"><button type="button" className="boton primario" disabled={ocupado} onClick={() => void acreditar()}>Acreditar</button><Linea m={msg} /></div>
      {usuarioId && (
        <div className="tabla-caja ancho">
          <table className="tabla-lista">
            <thead><tr><th>Fecha</th><th>Tipo</th><th className="num">Créditos</th><th className="num">Saldo</th><th>Detalle</th></tr></thead>
            <tbody>
              {movs.filter((m) => !esApartado(m.tipo)).slice(0, 15).map((m) => (
                <tr key={m.id}><td className="tenue">{fechaHora(m.fecha)}</td><td>{TIPO_MOVIMIENTO[m.tipo] ?? m.tipo}</td><td className="num">{conSigno(m.creditos)}</td><td className="num">{creditos(m.saldo_despues)}</td><td className="tenue">{m.referencia ?? ''}</td></tr>
              ))}
              {movs.length === 0 && <tr><td colSpan={5} className="tenue">Sin movimientos.</td></tr>}
            </tbody>
          </table>
        </div>
      )}
    </fieldset>
  );
}

function Consumo() {
  const [dias, setDias] = useState(30);
  const [c, setC] = useState<ConsumoIaAdmin | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { let vivo = true; api.adminIaConsumo(dias).then((r) => { if (vivo) { setC(r); setError(''); } }).catch((e) => { if (vivo) setError(mensajeDe(e)); }); return () => { vivo = false; }; }, [dias]);
  return (
    <div className="panel ia-consumo">
      <div className="adm-pie-fila">
        <h3>Consumo</h3>
        <select aria-label="Periodo" value={dias} onChange={(e) => setDias(Number(e.target.value))}>
          <option value={7}>Últimos 7 días</option><option value={30}>Últimos 30 días</option><option value={90}>Últimos 90 días</option>
        </select>
      </div>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {c && (
        <>
          <div className="adm-kpis">
            <div className="adm-kpi"><span className="tenue">Costo real (USD)</span><strong>US$ {c.costo_usd_total.toFixed(4)}</strong></div>
            <div className="adm-kpi"><span className="tenue">Créditos cobrados</span><strong>{creditos(c.creditos_cobrados_total)}</strong></div>
            <div className="adm-kpi"><span className="tenue">Créditos en circulación</span><strong>{creditos(c.creditos_en_circulacion)}</strong></div>
          </div>
          <div className="tabla-caja">
            <table className="tabla-lista">
              <thead><tr><th>Agente</th><th>Modelo</th><th>Canal</th><th className="num">Llamadas</th><th className="num">Tokens (ent. / sal.)</th><th className="num">Costo US$</th><th className="num">Créditos</th></tr></thead>
              <tbody>
                {c.grupos.map((g, i) => (
                  <tr key={i}><td>{AGENTES[g.agente] ?? g.agente}</td><td>{g.modelo}</td><td>{g.canal}</td><td className="num">{g.llamadas}</td>
                    <td className="num">{g.tokens_entrada.toLocaleString('es-BO')} / {g.tokens_salida.toLocaleString('es-BO')}</td><td className="num">{g.costo_usd.toFixed(4)}</td><td className="num">{creditos(g.creditos)}</td></tr>
                ))}
                {c.grupos.length === 0 && <tr><td colSpan={7} className="tenue">Todavía no hay consumo en este periodo.</td></tr>}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

/** Pestaña «IA» de la administración: interruptor, modelos y precios por nivel, créditos de cada persona y consumo. */
export function IaAdmin({ usuarios }: { usuarios: UsuarioAdmin[] }) {
  const [config, setConfig] = useState<ConfiguracionIaAdmin | null>(null);
  const [modelos, setModelos] = useState<ModeloIaAdmin[]>([]);
  const [error, setError] = useState('');
  useEffect(() => {
    Promise.all([api.adminIaConfiguracion(), api.adminIaModelos()]).then(([c, m]) => { setConfig(c); setModelos(m); }).catch((e) => setError(mensajeDe(e)));
  }, []);
  const orden: NivelModelo[] = ['rapido', 'estandar', 'experto'];
  return (
    <div className="ia-admin">
      {error && <p className="mensaje error" role="alert">{error}</p>}
      <p className="tenue">Los modelos arrancan apagados. Antes de activar un nivel, copia el identificador y el precio vigentes de la lista de Gemini (los precios cambian), guarda y usa «Probar».</p>
      {config && <Configuracion inicial={config} onGuardado={setConfig} />}
      {orden.map((n) => modelos.find((m) => m.nivel === n)).filter((m): m is ModeloIaAdmin => !!m).map((m) => (
        <FilaModelo key={m.nivel} m={m} alGuardar={(nuevo) => setModelos((l) => l.map((x) => (x.nivel === nuevo.nivel ? nuevo : x)))} />
      ))}
      <Recargas usuarios={usuarios} />
      <Consumo />
    </div>
  );
}
