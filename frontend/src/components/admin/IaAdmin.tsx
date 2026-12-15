import { useCallback, useEffect, useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { ConfiguracionIaAdmin, ConsumoIaAdmin, ModeloIaAdmin, MovimientoIa, ProbarModeloIa } from '../../tiposIa';
import type { UsuarioAdmin } from '../../tiposAdmin';
import { AGENTES, NIVELES, TIPO_MOVIMIENTO, claveNueva, conSigno, creditos, esApartado } from '../ia/formatoIa';
import { EstadoIa } from './EstadoIa';
import { ORDEN_NIVELES, USO_AUTOMATICO, ejemploCobro, faltaParaActivar, resumenIa } from './iaAdminEstado';
import { fechaHora } from './formato';

const num = (t: string) => Number(t.replace(',', '.'));
type Mensaje = { texto: string; error: boolean } | null;
const Linea = ({ m }: { m: Mensaje }) => (m ? <span className={m.error ? 'adm-error-linea' : 'tenue'} role={m.error ? 'alert' : 'status'}>{m.texto}</span> : null);
const Seccion = ({ n, titulo, ayuda }: { n: number; titulo: string; ayuda: string }) => (
  <div className="ia-seccion"><h3><span className="ia-numero" aria-hidden="true">{n}</span> {titulo}</h3><p className="tenue">{ayuda}</p></div>
);

/** Cobro: cuánto vale un crédito y los topes. Guarda sobre la configuración vigente, sin tocar el resto. */
function Cobro({ config, onGuardado }: { config: ConfiguracionIaAdmin; onGuardado: (c: ConfiguracionIaAdmin) => void }) {
  const [e, setE] = useState({ cambio: String(config.tipo_cambio_bob_usd), margen: String(config.margen), bs: String(config.bs_por_credito), tope: String(config.tope_solicitud_creditos), dia: String(config.tope_dia_creditos), bono: String(config.bono_bienvenida_creditos) });
  const [msg, setMsg] = useState<Mensaje>(null);
  const campo = <K extends keyof typeof e>(k: K, v: (typeof e)[K]) => { setE((a) => ({ ...a, [k]: v })); setMsg(null); };
  const ejemplo = ejemploCobro(0.01, num(e.cambio), num(e.margen), num(e.bs));
  async function guardar() {
    const c: ConfiguracionIaAdmin = { ...config, tipo_cambio_bob_usd: num(e.cambio), margen: num(e.margen), bs_por_credito: num(e.bs), tope_solicitud_creditos: num(e.tope), tope_dia_creditos: num(e.dia), bono_bienvenida_creditos: num(e.bono) };
    if (Object.values(c).some((v) => typeof v === 'number' && !Number.isFinite(v))) { setMsg({ texto: 'Revisa los números: algún campo no es válido.', error: true }); return; }
    try { onGuardado(await api.adminIaGuardarConfiguracion(c)); setMsg({ texto: 'Guardado.', error: false }); } catch (x) { setMsg({ texto: mensajeDe(x), error: true }); }
  }
  return (
    <fieldset className="panel adm-plan-edit">
      <legend>Cobro a las personas</legend>
      <label>Tipo de cambio (Bs por dólar) <input inputMode="decimal" value={e.cambio} onChange={(ev) => campo('cambio', ev.target.value)} /></label>
      <label>Margen (veces lo que te cuesta; mínimo 1) <input inputMode="decimal" value={e.margen} onChange={(ev) => campo('margen', ev.target.value)} /></label>
      <label>Bs que vale cada crédito <input inputMode="decimal" value={e.bs} onChange={(ev) => campo('bs', ev.target.value)} /></label>
      <label>Bono de bienvenida (créditos) <input inputMode="decimal" value={e.bono} onChange={(ev) => campo('bono', ev.target.value)} /></label>
      <label>Tope por consulta (créditos) <input inputMode="decimal" value={e.tope} onChange={(ev) => campo('tope', ev.target.value)} /></label>
      <label>Tope por día y persona (créditos) <input inputMode="decimal" value={e.dia} onChange={(ev) => campo('dia', ev.target.value)} /></label>
      <p className="tenue ancho">
        Créditos cobrados = costo en dólares × tipo de cambio × margen ÷ Bs por crédito.
        {ejemplo && <> <strong>Ejemplo:</strong> una consulta que te cuesta US$ 0,01 se cobra {creditos(ejemplo.creditos)} créditos (Bs {ejemplo.bs.toFixed(2)}).</>}
        {' '}Los topes se comparan con lo máximo que podría costar la consulta: si lo supera, o si sumado a lo gastado hoy pasa el tope del día, la consulta no se ejecuta.
      </p>
      <div className="adm-pie-fila"><button type="button" className="boton primario" onClick={() => void guardar()}>Guardar cobro</button><Linea m={msg} /></div>
    </fieldset>
  );
}

/** Llamadas de voz: opcionales y apagadas por defecto. */
function Llamadas({ config, onGuardado }: { config: ConfiguracionIaAdmin; onGuardado: (c: ConfiguracionIaAdmin) => void }) {
  const [e, setE] = useState({ llamadas: config.llamada_activa, modelo: config.llamada_modelo, voz: config.llamada_voz, minuto: String(config.llamada_usd_minuto), maximo: String(config.llamada_max_minutos) });
  const [msg, setMsg] = useState<Mensaje>(null);
  const campo = <K extends keyof typeof e>(k: K, v: (typeof e)[K]) => { setE((a) => ({ ...a, [k]: v })); setMsg(null); };
  async function guardar() {
    const c: ConfiguracionIaAdmin = { ...config, llamada_activa: e.llamadas, llamada_modelo: e.modelo.trim(), llamada_voz: e.voz.trim(), llamada_usd_minuto: num(e.minuto), llamada_max_minutos: num(e.maximo) };
    if (Object.values(c).some((v) => typeof v === 'number' && !Number.isFinite(v))) { setMsg({ texto: 'Revisa los números: algún campo no es válido.', error: true }); return; }
    try { onGuardado(await api.adminIaGuardarConfiguracion(c)); setMsg({ texto: 'Guardado.', error: false }); } catch (x) { setMsg({ texto: mensajeDe(x), error: true }); }
  }
  return (
    <fieldset className="panel adm-plan-edit">
      <legend>Llamadas de voz</legend>
      <label className="adm-check ancho"><input type="checkbox" checked={e.llamadas} onChange={(ev) => campo('llamadas', ev.target.checked)} /> <strong>Permitir llamadas de voz</strong></label>
      <label>Modelo de la llamada <input value={e.modelo} onChange={(ev) => campo('modelo', ev.target.value)} /></label>
      <label>Voz <input value={e.voz} onChange={(ev) => campo('voz', ev.target.value)} /></label>
      <label>Costo real por minuto (USD) <input inputMode="decimal" value={e.minuto} onChange={(ev) => campo('minuto', ev.target.value)} /></label>
      <label>Duración máxima (minutos, hasta 10) <input inputMode="numeric" value={e.maximo} onChange={(ev) => campo('maximo', ev.target.value)} /></label>
      <p className="tenue ancho">
        La llamada no usa los niveles de arriba: tiene su propio modelo. Se cobra por segundo con este costo, el tipo de cambio y el margen del paso 2.
        Para que funcione, el servidor necesita el bloque de nginx de <code>tools/deploy/nginx-llamada.conf</code>. Compara con los tokens reales en «Consumo» y ajusta el precio.
      </p>
      <div className="adm-pie-fila"><button type="button" className="boton primario" onClick={() => void guardar()}>Guardar llamadas</button><Linea m={msg} /></div>
    </fieldset>
  );
}

function FilaModelo({ m, alGuardar }: { m: ModeloIaAdmin; alGuardar: (m: ModeloIaAdmin) => void }) {
  const [e, setE] = useState({ id: m.modelo_id, ent: String(m.precio_entrada_usd), sal: String(m.precio_salida_usd), activo: m.activo, nota: m.nota ?? '' });
  const [msg, setMsg] = useState<Mensaje>(null);
  const [prueba, setPrueba] = useState<ProbarModeloIa | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const campo = <K extends keyof typeof e>(k: K, v: (typeof e)[K]) => { setE((a) => ({ ...a, [k]: v })); setMsg(null); };
  const falta = faltaParaActivar(e.id, num(e.ent), num(e.sal));
  async function guardar() {
    if (e.activo && falta) { setMsg({ texto: falta, error: true }); return; }
    setOcupado(true);
    try {
      alGuardar(await api.adminIaGuardarModelo(m.nivel, { proveedor: 'gemini', modelo_id: e.id.trim(), precio_entrada_usd: num(e.ent), precio_salida_usd: num(e.sal), activo: e.activo, nota: e.nota.trim() || null }));
      setMsg({ texto: e.activo ? 'Guardado. Pulsa «Probar conexión» para comprobar que responde.' : 'Guardado. Sigue apagado: nadie lo ve todavía.', error: false });
    } catch (x) { setMsg({ texto: mensajeDe(x), error: true }); } finally { setOcupado(false); }
  }
  async function probar() {
    setOcupado(true); setPrueba(null); setMsg(null);
    try { setPrueba(await api.adminIaProbarModelo(m.nivel)); } catch (x) { setMsg({ texto: mensajeDe(x), error: true }); } finally { setOcupado(false); }
  }
  return (
    <fieldset className="panel adm-plan-edit">
      <legend>Nivel «{NIVELES[m.nivel].texto}» {m.activo ? <span className="chip verde">activo</span> : <span className="chip manual">apagado</span>}</legend>
      <p className="tenue ancho">{NIVELES[m.nivel].ayuda} {USO_AUTOMATICO[m.nivel]}</p>
      <label className="ancho">Modelo de Gemini (identificador exacto) <input value={e.id} onChange={(ev) => campo('id', ev.target.value)} placeholder="p. ej. el nombre exacto de la lista de modelos" /></label>
      <label>Precio de entrada (USD por millón de tokens) <input inputMode="decimal" value={e.ent} onChange={(ev) => campo('ent', ev.target.value)} /></label>
      <label>Precio de salida (USD por millón de tokens) <input inputMode="decimal" value={e.sal} onChange={(ev) => campo('sal', ev.target.value)} /></label>
      <label className="ancho">Nota para ti (no la ven las personas) <input value={e.nota} maxLength={300} onChange={(ev) => campo('nota', ev.target.value)} /></label>
      <label className="adm-check ancho">
        <input type="checkbox" checked={e.activo} disabled={!e.activo && !!falta} onChange={(ev) => campo('activo', ev.target.checked)} /> <strong>Ofrecer este nivel a las personas</strong>
      </label>
      {!e.activo && falta && <p className="mensaje aviso ancho" role="status">Aún no se puede activar. {falta}</p>}
      <div className="adm-pie-fila">
        <button type="button" className="boton primario" disabled={ocupado} onClick={() => void guardar()}>Guardar nivel</button>
        <button type="button" className="boton" disabled={ocupado || !m.activo} title={m.activo ? 'Hace una consulta mínima para comprobar la clave, el modelo y los precios. No se cobra a nadie.' : 'Activa el nivel y guárdalo para poder probarlo'} onClick={() => void probar()}>Probar conexión</button>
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
      <legend>Acreditar créditos</legend>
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
        <label htmlFor="ia-consumo-periodo" className="tenue">Periodo</label>
        <select id="ia-consumo-periodo" value={dias} onChange={(e) => setDias(Number(e.target.value))}>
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

/** Pestaña «IA» de la administración: estado y encendido, niveles con su modelo y precio, cobro, llamadas, créditos de cada persona y consumo. */
export function IaAdmin({ usuarios }: { usuarios: UsuarioAdmin[] }) {
  const [config, setConfig] = useState<ConfiguracionIaAdmin | null>(null);
  const [modelos, setModelos] = useState<ModeloIaAdmin[]>([]);
  const [error, setError] = useState('');
  const [ocupado, setOcupado] = useState(false);
  useEffect(() => {
    Promise.all([api.adminIaConfiguracion(), api.adminIaModelos()]).then(([c, m]) => { setConfig(c); setModelos(m); }).catch((e) => setError(mensajeDe(e)));
  }, []);
  async function alternar() {
    if (!config) return;
    if (config.ia_activa && !window.confirm('Apagar la IA corta el servicio para todas las cuentas de inmediato. ¿Continuar?')) return;
    setOcupado(true); setError('');
    try { setConfig(await api.adminIaGuardarConfiguracion({ ...config, ia_activa: !config.ia_activa })); } catch (x) { setError(mensajeDe(x)); } finally { setOcupado(false); }
  }
  return (
    <div className="ia-admin">
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {config && <EstadoIa resumen={resumenIa(config, modelos)} encendida={config.ia_activa} ocupado={ocupado} onAlternar={() => void alternar()} />}

      <Seccion n={1} titulo="Niveles de IA" ayuda="Las personas eligen entre «Automático» (la IA decide el nivel según la tarea; recomendado para quien empieza) o un nivel fijo. Nunca ven el nombre del modelo. Para activar un nivel: pon el modelo y su precio vigente de la lista de Gemini, marca «Ofrecer», guarda y pulsa «Probar conexión»." />
      {ORDEN_NIVELES.map((n) => modelos.find((m) => m.nivel === n)).filter((m): m is ModeloIaAdmin => !!m).map((m) => (
        <FilaModelo key={m.nivel} m={m} alGuardar={(nuevo) => setModelos((l) => l.map((x) => (x.nivel === nuevo.nivel ? nuevo : x)))} />
      ))}

      {config && (
        <>
          <Seccion n={2} titulo="Cobro" ayuda="Cuánto se descuenta de los créditos de la persona por cada consulta, y los límites de gasto." />
          <Cobro config={config} onGuardado={setConfig} />
          <Seccion n={3} titulo="Llamadas de voz (opcional)" ayuda="Conversación hablada en tiempo real. Puedes dejarla apagada y activarla más adelante." />
          <Llamadas config={config} onGuardado={setConfig} />
        </>
      )}

      <Seccion n={4} titulo="Créditos de una persona" ayuda="Acredita una recarga, un bono o un ajuste. Cada movimiento queda registrado." />
      <Recargas usuarios={usuarios} />
      <Seccion n={5} titulo="Consumo" ayuda="Lo que se gastó de verdad, por agente y modelo. Úsalo para comprobar que el cobro cubre tus costos." />
      <Consumo />
    </div>
  );
}
