import { useCallback, useEffect, useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { CotizacionOut, PlanAdmin, UsuarioAdmin } from '../../tiposAdmin';
import { bs, fecha, fechaHora, textoMeses } from './formato';

const ESTADO_PLAN: Record<UsuarioAdmin['estado_plan'], string> = { gratis: 'Gratis', vigente: 'Vigente', en_gracia: 'En gracia' };

/** Acreditar un plan a mano: pago en efectivo, cortesía… Muestra el precio exacto antes de confirmar. */
function Acreditar({ usuario, planes, meses, alTerminar }: { usuario: UsuarioAdmin; planes: PlanAdmin[]; meses: number[]; alTerminar: (aviso: string) => void }) {
  const contratables = planes.filter((p) => p.activo && p.codigo !== 'gratis');
  const [planId, setPlanId] = useState(contratables[0]?.id ?? 0);
  const [dur, setDur] = useState(meses[0] ?? 1);
  const [ref, setRef] = useState('');
  const [cot, setCot] = useState<CotizacionOut | null>(null);
  const [error, setError] = useState('');
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    if (!planId) return;
    let vivo = true;
    setCot(null);
    api.adminCotizar(planId, dur, usuario.id).then((c) => { if (vivo) { setCot(c); setError(''); } }).catch((x) => { if (vivo) setError(mensajeDe(x)); });
    return () => { vivo = false; };
  }, [planId, dur, usuario.id]);

  async function confirmar() {
    setOcupado(true);
    try {
      await api.adminAcreditar(usuario.id, planId, dur, ref.trim());
      alTerminar(`Plan acreditado a ${usuario.correo}.`);
    } catch (x) { setError(mensajeDe(x)); } finally { setOcupado(false); }
  }

  return (
    <div className="adm-acreditar">
      <label>Plan
        <select value={planId} onChange={(e) => setPlanId(Number(e.target.value))}>
          {contratables.map((p) => <option key={p.id} value={p.id}>{p.nombre}</option>)}
        </select>
      </label>
      <label>Duración
        <select value={dur} onChange={(e) => setDur(Number(e.target.value))}>
          {meses.map((m) => <option key={m} value={m}>{textoMeses(m)}</option>)}
        </select>
      </label>
      <label className="ancho">Referencia <span className="tenue">(pago en efectivo, cortesía…)</span>
        <input value={ref} maxLength={120} onChange={(e) => setRef(e.target.value)} />
      </label>
      <div className="adm-acreditar-precio" aria-live="polite">
        {cot && <>Total <strong>{bs(cot.total)}</strong>{cot.ahorro > 0 && <span className="tenue"> (lista {bs(cot.lista)}, ahorra {bs(cot.ahorro)}{cot.promocion ? ` · ${cot.promocion}` : ''})</span>}</>}
      </div>
      <button type="button" className="boton primario" disabled={ocupado || !cot} onClick={() => void confirmar()}>Acreditar plan</button>
      {error && <p className="mensaje error" role="alert">{error}</p>}
    </div>
  );
}

export function Usuarios({ planes, meses }: { planes: PlanAdmin[]; meses: number[] }) {
  const [filas, setFilas] = useState<UsuarioAdmin[]>([]);
  const [q, setQ] = useState('');
  const [estado, setEstado] = useState<'todos' | 'activos' | 'suspendidos'>('todos');
  const [abierta, setAbierta] = useState<number | null>(null);
  const [aviso, setAviso] = useState('');
  const [error, setError] = useState('');
  const [cargando, setCargando] = useState(true);

  const cargar = useCallback(async () => {
    try {
      setError('');
      setFilas(await api.adminUsuarios(q.trim(), estado === 'todos' ? undefined : estado === 'activos'));
    } catch (x) { setError(mensajeDe(x)); } finally { setCargando(false); }
  }, [q, estado]);

  useEffect(() => { const t = window.setTimeout(() => void cargar(), 250); return () => window.clearTimeout(t); }, [cargar]);

  async function suspender(u: UsuarioAdmin) {
    const motivo = window.prompt(`Suspender a ${u.correo}. Su sesión se cierra y no podrá entrar, pero sus datos se conservan.\n\nMotivo (opcional):`);
    if (motivo === null) return;
    try { await api.adminCuentaActiva(u.id, false, motivo.trim()); setAviso(`${u.correo} fue suspendida.`); await cargar(); } catch (x) { setError(mensajeDe(x)); }
  }
  async function reactivar(u: UsuarioAdmin) {
    try { await api.adminCuentaActiva(u.id, true); setAviso(`${u.correo} fue reactivada.`); await cargar(); } catch (x) { setError(mensajeDe(x)); }
  }

  return (
    <div>
      <div className="adm-filtros">
        <label>Buscar <input type="search" value={q} placeholder="Correo o nombre" onChange={(e) => setQ(e.target.value)} /></label>
        <label>Estado
          <select value={estado} onChange={(e) => setEstado(e.target.value as typeof estado)}>
            <option value="todos">Todas</option><option value="activos">Activas</option><option value="suspendidos">Suspendidas</option>
          </select>
        </label>
        <span className="tenue">{filas.length} cuenta{filas.length === 1 ? '' : 's'}{filas.length >= 500 ? ' (se muestran las 500 más nuevas)' : ''}</span>
      </div>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {aviso && <p className="mensaje" role="status">{aviso}</p>}
      {cargando ? <p className="tenue" role="status">Cargando…</p> : (
        <div className="adm-tabla-caja">
          <table className="adm-tabla">
            <thead><tr><th>Persona</th><th>Plan</th><th>Vence</th><th className="num">Proyectos</th><th className="num">Biblioteca</th><th>Último acceso</th><th><span className="solo-lector">Acciones</span></th></tr></thead>
            <tbody>
              {filas.length === 0 && <tr><td colSpan={7} className="tenue">No hay cuentas con ese filtro.</td></tr>}
              {filas.map((u) => (
                <FilaUsuario key={u.id} u={u} abierta={abierta === u.id} planes={planes} meses={meses}
                  onAbrir={() => setAbierta(abierta === u.id ? null : u.id)} onSuspender={() => void suspender(u)} onReactivar={() => void reactivar(u)}
                  onAcreditado={(m) => { setAviso(m); setAbierta(null); void cargar(); }} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function FilaUsuario({ u, abierta, planes, meses, onAbrir, onSuspender, onReactivar, onAcreditado }: {
  u: UsuarioAdmin; abierta: boolean; planes: PlanAdmin[]; meses: number[];
  onAbrir: () => void; onSuspender: () => void; onReactivar: () => void; onAcreditado: (m: string) => void;
}) {
  return (
    <>
      <tr className={u.activo ? undefined : 'adm-suspendida'}>
        <td>
          <strong>{u.nombre}</strong>{u.rol === 'admin' && <span className="adm-etiqueta promo">Administrador</span>}{!u.activo && <span className="adm-etiqueta en_gracia">Suspendida</span>}
          <div className="tenue">{u.correo}</div>
        </td>
        <td>{u.plan_nombre ?? '—'} <span className={`adm-etiqueta ${u.estado_plan}`}>{ESTADO_PLAN[u.estado_plan]}</span></td>
        <td>{fecha(u.plan_fin)}</td>
        <td className="num">{u.uso.proyectos}{u.uso.plantillas ? ` + ${u.uso.plantillas} pl.` : ''}</td>
        <td className="num">{u.uso.bibliotecas}</td>
        <td>{fechaHora(u.ultimo_acceso)}</td>
        <td className="adm-acciones">
          <button type="button" className="boton chico" aria-expanded={abierta} onClick={onAbrir}>Acreditar plan</button>
          {u.rol !== 'admin' && (u.activo
            ? <button type="button" className="boton chico peligro" onClick={onSuspender}>Suspender</button>
            : <button type="button" className="boton chico" onClick={onReactivar}>Reactivar</button>)}
        </td>
      </tr>
      {abierta && <tr className="adm-fila-extra"><td colSpan={7}><Acreditar usuario={u} planes={planes} meses={meses} alTerminar={onAcreditado} /></td></tr>}
    </>
  );
}
