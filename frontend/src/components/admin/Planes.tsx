import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { ConfiguracionAdmin, DuracionAdmin, PlanAdmin, PlanEdicion } from '../../tiposAdmin';
import { textoMeses } from './formato';

const aTexto = (n: number | null) => (n === null ? '' : String(n));
const aNumero = (t: string): number | null => (t.trim() === '' ? null : Math.max(0, Math.floor(Number(t))));

function FilaPlan({ plan, alGuardar }: { plan: PlanAdmin; alGuardar: (p: PlanAdmin) => void }) {
  const [e, setE] = useState({
    nombre: plan.nombre, descripcion: plan.descripcion ?? '', precio: String(plan.precio_mensual), proyectos: aTexto(plan.max_proyectos),
    bibliotecas: aTexto(plan.max_bibliotecas), plantillas: aTexto(plan.max_plantillas), usuarios: aTexto(plan.max_usuarios), activo: plan.activo,
    marca_agua: !!plan.funciones.marca_agua, logo_propio: !!plan.funciones.logo_propio, creditos: String(plan.creditos_mensuales),
  });
  const esIa = plan.tipo === 'ia';
  const [msg, setMsg] = useState<{ texto: string; error: boolean } | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const campo = <K extends keyof typeof e>(k: K, v: (typeof e)[K]) => { setE((a) => ({ ...a, [k]: v })); setMsg(null); };

  async function guardar() {
    const precio = Number(e.precio.replace(',', '.'));
    if (!Number.isFinite(precio) || precio < 0) { setMsg({ texto: 'El precio debe ser un número desde 0.', error: true }); return; }
    const creditos = Number(e.creditos.replace(',', '.'));
    if (esIa && (!Number.isFinite(creditos) || creditos < 0)) { setMsg({ texto: 'Los créditos por mes deben ser un número desde 0.', error: true }); return; }
    const cuerpo: PlanEdicion = {
      creditos_mensuales: esIa ? creditos : 0, nombre: e.nombre.trim(), descripcion: e.descripcion.trim() || null, precio_mensual: precio, max_proyectos: aNumero(e.proyectos),
      max_bibliotecas: aNumero(e.bibliotecas), max_plantillas: aNumero(e.plantillas), max_usuarios: aNumero(e.usuarios) === 0 ? 1 : aNumero(e.usuarios),
      funciones: { ...plan.funciones, marca_agua: e.marca_agua, logo_propio: e.logo_propio }, activo: e.activo, orden: plan.orden,
    };
    setOcupado(true);
    try { alGuardar(await api.adminEditarPlan(plan.id, cuerpo)); setMsg({ texto: 'Guardado.', error: false }); }
    catch (x) { setMsg({ texto: mensajeDe(x), error: true }); } finally { setOcupado(false); }
  }

  return (
    <fieldset className="panel adm-plan-edit">
      <legend>{plan.nombre} <span className="tenue">({plan.codigo})</span></legend>
      <label>Nombre <input value={e.nombre} maxLength={60} onChange={(ev) => campo('nombre', ev.target.value)} /></label>
      <label>Precio por mes (Bs) <input inputMode="decimal" value={e.precio} onChange={(ev) => campo('precio', ev.target.value)} /></label>
      {esIa ? (
        <label>Créditos de IA que entrega cada mes <input inputMode="decimal" value={e.creditos} onChange={(ev) => campo('creditos', ev.target.value)} /></label>
      ) : (
        <>
          <label>Proyectos <input inputMode="numeric" value={e.proyectos} placeholder="Sin límite" onChange={(ev) => campo('proyectos', ev.target.value)} /></label>
          <label>Plantillas <input inputMode="numeric" value={e.plantillas} placeholder="Sin límite" onChange={(ev) => campo('plantillas', ev.target.value)} /></label>
          <label>Bibliotecas <input inputMode="numeric" value={e.bibliotecas} placeholder="Sin límite" onChange={(ev) => campo('bibliotecas', ev.target.value)} /></label>
          <label>Usuarios internos <input inputMode="numeric" value={e.usuarios} placeholder="Sin límite" onChange={(ev) => campo('usuarios', ev.target.value)} /></label>
        </>
      )}
      <label className="ancho">Descripción <input value={e.descripcion} maxLength={300} onChange={(ev) => campo('descripcion', ev.target.value)} /></label>
      {!esIa && <label className="adm-check"><input type="checkbox" checked={e.marca_agua} onChange={(ev) => campo('marca_agua', ev.target.checked)} /> Exportaciones con marca de agua</label>}
      {!esIa && <label className="adm-check"><input type="checkbox" checked={e.logo_propio} onChange={(ev) => campo('logo_propio', ev.target.checked)} /> Permite el logo de la empresa</label>}
      <label className="adm-check"><input type="checkbox" checked={e.activo} disabled={plan.codigo === 'gratis'} onChange={(ev) => campo('activo', ev.target.checked)} /> Se ofrece a la venta</label>
      <div className="adm-pie-fila">
        <button type="button" className="boton primario" disabled={ocupado} onClick={() => void guardar()}>Guardar plan</button>
        {msg && <span className={msg.error ? 'adm-error-linea' : 'tenue'} role={msg.error ? 'alert' : 'status'}>{msg.texto}</span>}
      </div>
    </fieldset>
  );
}

function FilaDuracion({ d, alGuardar }: { d: DuracionAdmin; alGuardar: (d: DuracionAdmin) => void }) {
  const [pct, setPct] = useState(String(d.descuento_pct));
  const [activo, setActivo] = useState(d.activo);
  const [msg, setMsg] = useState('');
  const sucio = Number(pct) !== d.descuento_pct || activo !== d.activo;
  async function guardar() {
    const n = Number(pct.replace(',', '.'));
    if (!Number.isFinite(n) || n < 0 || n > 100) { setMsg('El descuento va de 0 a 100.'); return; }
    try { alGuardar(await api.adminGuardarDuracion(d.meses, n, activo)); setMsg('Guardado.'); } catch (x) { setMsg(mensajeDe(x)); }
  }
  return (
    <tr>
      <td><strong>{textoMeses(d.meses)}</strong></td>
      <td><input inputMode="decimal" aria-label={`Descuento de ${textoMeses(d.meses)} en porcentaje`} value={pct} onChange={(e) => { setPct(e.target.value); setMsg(''); }} /> %</td>
      <td><label className="adm-check"><input type="checkbox" checked={activo} onChange={(e) => { setActivo(e.target.checked); setMsg(''); }} /> Se ofrece</label></td>
      <td><button type="button" className="boton chico" disabled={!sucio} onClick={() => void guardar()}>Guardar</button> <span className="tenue" role="status">{msg}</span></td>
    </tr>
  );
}

export function Planes({ planes, duraciones, config, onCambio }: {
  planes: PlanAdmin[]; duraciones: DuracionAdmin[]; config: ConfiguracionAdmin | null; onCambio: () => void;
}) {
  const [nuevaMeses, setNuevaMeses] = useState('');
  const [cfg, setCfg] = useState<ConfiguracionAdmin | null>(config);
  const [msgCfg, setMsgCfg] = useState('');
  const [errorGlobal, setErrorGlobal] = useState('');
  useEffect(() => { setCfg(config); }, [config]);  // llega después de abrir la pestaña si la carga aún no había terminado

  async function agregarDuracion() {
    const m = Math.floor(Number(nuevaMeses));
    if (!Number.isFinite(m) || m < 1 || m > 60) { setErrorGlobal('Escribe los meses (de 1 a 60).'); return; }
    try { setErrorGlobal(''); await api.adminGuardarDuracion(m, 0, true); setNuevaMeses(''); onCambio(); } catch (x) { setErrorGlobal(mensajeDe(x)); }
  }
  async function guardarCfg() {
    if (!cfg) return;
    try { setCfg(await api.adminGuardarConfiguracion(cfg)); setMsgCfg('Guardado.'); onCambio(); } catch (x) { setMsgCfg(mensajeDe(x)); }
  }

  return (
    <div>
      <p className="tenue">Los cambios de precio no alteran lo que ya se cobró: cada suscripción guarda el precio con que se vendió. Un tope vacío significa sin límite.</p>
      {errorGlobal && <p className="mensaje error" role="alert">{errorGlobal}</p>}
      <h3 className="adm-subtitulo">Planes de la cuenta</h3>
      <div className="adm-planes-edit">{planes.filter((p) => p.tipo !== 'ia').map((p) => <FilaPlan key={`${p.id}-${p.nombre}-${p.precio_mensual}`} plan={p} alGuardar={() => onCambio()} />)}</div>

      <h3 className="adm-subtitulo">Complementos de IA</h3>
      <p className="tenue">Se contratan aparte del plan de la cuenta (una persona puede tener un plan y un complemento a la vez). Entregan sus créditos al empezar cada mes contratado y los créditos no vencen. Cuánto vale cada crédito se fija en la pestaña IA («Bs que vale cada crédito» y margen): revisa que el precio cubra el costo real. Las personas solo ven estos complementos cuando la IA está encendida y hay al menos un nivel activo (pestaña IA); mientras tanto quedan guardados, listos para editar.</p>
      <div className="adm-planes-edit">{planes.filter((p) => p.tipo === 'ia').map((p) => <FilaPlan key={`${p.id}-${p.nombre}-${p.precio_mensual}-${p.creditos_mensuales}`} plan={p} alGuardar={() => onCambio()} />)}</div>

      <h3 className="adm-subtitulo">Duraciones y descuentos</h3>
      <div className="adm-tabla-caja">
        <table className="adm-tabla chica">
          <thead><tr><th>Duración</th><th>Descuento sobre el precio mensual</th><th>Estado</th><th><span className="solo-lector">Acciones</span></th></tr></thead>
          <tbody>{duraciones.map((d) => <FilaDuracion key={`${d.id}-${d.descuento_pct}-${d.activo}`} d={d} alGuardar={() => onCambio()} />)}</tbody>
        </table>
      </div>
      <div className="adm-pie-fila">
        <label>Agregar otra duración (meses) <input inputMode="numeric" value={nuevaMeses} onChange={(e) => setNuevaMeses(e.target.value)} placeholder="p. ej. 2" /></label>
        <button type="button" className="boton chico" onClick={() => void agregarDuracion()}>Agregar</button>
      </div>

      <h3 className="adm-subtitulo">Cómo se combinan los descuentos</h3>
      {cfg && (
        <div className="adm-config">
          <label>Descuento por duración y promoción
            <select value={cfg.combinar_descuentos} onChange={(e) => { setCfg({ ...cfg, combinar_descuentos: e.target.value as ConfiguracionAdmin['combinar_descuentos'] }); setMsgCfg(''); }}>
              <option value="acumular">Se acumulan (primero la duración, luego la promoción)</option>
              <option value="mayor">Vale solo el mayor de los dos</option>
            </select>
          </label>
          <label>Días de gracia tras vencer <input inputMode="numeric" value={cfg.dias_gracia} onChange={(e) => { setCfg({ ...cfg, dias_gracia: Math.max(0, Math.min(90, Math.floor(Number(e.target.value) || 0))) }); setMsgCfg(''); }} /></label>
          <button type="button" className="boton primario" onClick={() => void guardarCfg()}>Guardar ajustes</button>
          <span className="tenue" role="status">{msgCfg}</span>
        </div>
      )}
    </div>
  );
}
