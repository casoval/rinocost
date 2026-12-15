import { useCallback, useEffect, useMemo, useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { CotizacionOut, PlanAdmin, UsuarioAdmin } from '../../tiposAdmin';
import { bs, diasHasta, fecha, fechaHora, textoMeses } from './formato';
import { IconoAdmin } from './iconos';
import { pedirTexto } from '../../avisos';
import { nombrePais } from '../../paises';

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

export type FiltroUsuarios = 'todas' | 'activas' | 'suspendidas' | 'por_vencer' | 'en_gracia' | 'de_pago';
const CHIPS: { id: FiltroUsuarios; texto: string }[] = [
  { id: 'todas', texto: 'Todas' }, { id: 'activas', texto: 'Activas' }, { id: 'de_pago', texto: 'Con plan de pago' },
  { id: 'por_vencer', texto: 'Por vencer (7 días)' }, { id: 'en_gracia', texto: 'En gracia' }, { id: 'suspendidas', texto: 'Suspendidas' },
];
type Orden = 'reciente' | 'nombre' | 'vence' | 'acceso';
const iniciales = (n: string) => n.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]!.toUpperCase()).join('') || '?';

function cumple(u: UsuarioAdmin, f: FiltroUsuarios): boolean {
  switch (f) {
    case 'activas': return u.activo;
    case 'suspendidas': return !u.activo;
    case 'de_pago': return u.estado_plan !== 'gratis';
    case 'en_gracia': return u.estado_plan === 'en_gracia';
    case 'por_vencer': return u.estado_plan === 'vigente' && (diasHasta(u.plan_fin) ?? 99) <= 7;
    default: return true;
  }
}

/** Texto para la celda de Excel: se entrecomilla y se neutraliza una fórmula (=, +, -, @) al inicio. */
const celda = (v: string | number) => { let t = String(v); if (/^[=+\-@]/.test(t)) t = `'${t}`; return `"${t.replace(/"/g, '""')}"`; };

/** El celular ya viene validado por el servidor («+» y dígitos): se escribe como texto para que Excel no le quite el «+», y sin el apóstrofo que pone `celda`. */
const celdaTelefono = (t: string | null | undefined) => (t && /^\+\d{6,15}$/.test(t) ? `"=""${t}"""` : celda(t ?? ''));

function exportarCsv(filas: UsuarioAdmin[]) {
  const cab = ['Nombre', 'Correo', 'Correo verificado', 'Celular', 'País', 'Ciudad', 'Profesión', 'Empresa', 'Edad', 'Cómo supo', 'Rol', 'Estado', 'Plan', 'Estado del plan', 'Vence', 'Proyectos', 'Plantillas', 'Bibliotecas', 'Registro', 'Último acceso'];
  const lineas = filas.map((u) => {
    const p = u.perfil;
    return [u.nombre, u.correo, u.correo_verificado ? 'Sí' : 'No', null, p?.pais ? nombrePais(p.pais) : '', p?.ciudad ?? '', p?.profesion ?? '', p?.empresa ?? '', p?.edad ?? '', p?.como_supo ?? '',
            u.rol, u.activo ? 'Activa' : 'Suspendida', u.plan_nombre ?? '', u.estado_plan, fecha(u.plan_fin), u.uso.proyectos, u.uso.plantillas, u.uso.bibliotecas, fecha(u.creado_en), fechaHora(u.ultimo_acceso)]
      .map((v, i) => (i === 3 ? celdaTelefono(p?.telefono) : celda(v ?? ''))).join(',');
  });
  const blob = new Blob(['\ufeff' + [cab.map(celda).join(','), ...lineas].join('\r\n')], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = `usuarios-rinocost-${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
}

export function Usuarios({ planes, meses, filtroInicial = 'todas' }: { planes: PlanAdmin[]; meses: number[]; filtroInicial?: FiltroUsuarios }) {
  const [filas, setFilas] = useState<UsuarioAdmin[]>([]);
  const [q, setQ] = useState('');
  const [filtro, setFiltro] = useState<FiltroUsuarios>(filtroInicial);
  const [orden, setOrden] = useState<Orden>('reciente');
  const [abierta, setAbierta] = useState<number | null>(null);
  const [aviso, setAviso] = useState('');
  const [error, setError] = useState('');
  const [cargando, setCargando] = useState(true);

  const cargar = useCallback(async () => {
    try { setError(''); setFilas(await api.adminUsuarios()); } catch (x) { setError(mensajeDe(x)); } finally { setCargando(false); }
  }, []);
  useEffect(() => { void cargar(); }, [cargar]);

  const visibles = useMemo(() => {
    const t = q.trim().toLowerCase();
    const l = filas.filter((u) => cumple(u, filtro) && (!t || u.correo.toLowerCase().includes(t) || u.nombre.toLowerCase().includes(t)));
    const ts = (v: string | null) => (v ? new Date(v).getTime() : 0);
    return [...l].sort((a, b) => orden === 'nombre' ? a.nombre.localeCompare(b.nombre, 'es')
      : orden === 'vence' ? (ts(a.plan_fin) || Infinity) - (ts(b.plan_fin) || Infinity)
      : orden === 'acceso' ? ts(b.ultimo_acceso) - ts(a.ultimo_acceso) : ts(b.creado_en) - ts(a.creado_en));
  }, [filas, q, filtro, orden]);
  const cuenta = (f: FiltroUsuarios) => filas.filter((u) => cumple(u, f)).length;

  async function suspender(u: UsuarioAdmin) {
    const motivo = await pedirTexto({ titulo: `Suspender a ${u.correo}`, mensaje: 'Su sesión se cierra y no podrá entrar, pero sus datos se conservan.', etiqueta: 'Motivo (opcional)', opcional: true, aceptar: 'Suspender' });
    if (motivo === null) return;
    try { await api.adminCuentaActiva(u.id, false, motivo.trim()); setAviso(`${u.correo} fue suspendida.`); await cargar(); } catch (x) { setError(mensajeDe(x)); }
  }
  async function reactivar(u: UsuarioAdmin) {
    try { await api.adminCuentaActiva(u.id, true); setAviso(`${u.correo} fue reactivada.`); await cargar(); } catch (x) { setError(mensajeDe(x)); }
  }

  return (
    <div className="adm-usuarios">
      <div className="adm-chips" role="group" aria-label="Filtrar cuentas">
        {CHIPS.map((c) => (
          <button key={c.id} type="button" aria-pressed={filtro === c.id} className={filtro === c.id ? 'activo' : undefined} onClick={() => setFiltro(c.id)}>
            {c.texto}<span>{cuenta(c.id)}</span>
          </button>
        ))}
      </div>
      <div className="adm-filtros">
        <label>Buscar <input type="search" value={q} placeholder="Correo o nombre" onChange={(e) => setQ(e.target.value)} /></label>
        <label>Ordenar por
          <select value={orden} onChange={(e) => setOrden(e.target.value as Orden)}>
            <option value="reciente">Más recientes</option><option value="nombre">Nombre</option><option value="vence">Vencimiento más próximo</option><option value="acceso">Último acceso</option>
          </select>
        </label>
        <span className="tenue">{visibles.length} cuenta{visibles.length === 1 ? '' : 's'}{filas.length >= 500 ? ' (se muestran las 500 más nuevas)' : ''}</span>
        <button type="button" className="boton chico adm-exportar" disabled={visibles.length === 0} onClick={() => exportarCsv(visibles)}><IconoAdmin forma="descargar" tam={15} /> Exportar CSV</button>
      </div>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {aviso && <p className="mensaje" role="status">{aviso}</p>}
      {cargando ? <p className="tenue" role="status">Cargando…</p> : (
        <div className="adm-tabla-caja">
          <table className="adm-tabla">
            <thead><tr><th>Persona</th><th>Plan</th><th>Vence</th><th>Uso</th><th>Último acceso</th><th><span className="solo-lector">Acciones</span></th></tr></thead>
            <tbody>
              {visibles.length === 0 && <tr><td colSpan={6} className="tenue">No hay cuentas con ese filtro.</td></tr>}
              {visibles.map((u) => (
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

/** Uso frente al tope: no conocemos el tope de cada plan aquí, así que se muestran los conteos como etiquetas compactas. */
function Uso({ u }: { u: UsuarioAdmin['uso'] }) {
  return (
    <div className="adm-uso-fila" aria-label={`${u.proyectos} proyectos, ${u.plantillas} plantillas, ${u.bibliotecas} bibliotecas`}>
      <span title="Proyectos"><b>{u.proyectos}</b> proy.</span><span title="Plantillas"><b>{u.plantillas}</b> plant.</span><span title="Bibliotecas"><b>{u.bibliotecas}</b> bibl.</span>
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
          <div className="adm-persona">
            <span className={`adm-avatar${u.rol === 'admin' ? ' admin' : ''}`} aria-hidden="true">{iniciales(u.nombre)}</span>
            <div>
              <strong>{u.nombre}</strong>{u.rol === 'admin' && <span className="adm-etiqueta promo">Administrador</span>}{!u.activo && <span className="adm-etiqueta en_gracia">Suspendida</span>}
              <div className="tenue">{u.correo}{!u.correo_verificado && <span className="adm-etiqueta en_gracia" title="Su correo nunca se confirmó con un código">Correo sin verificar</span>}</div>
              <div className="tenue">{u.perfil ? ([u.perfil.profesion, u.perfil.pais ? nombrePais(u.perfil.pais) : '', u.perfil.telefono].filter(Boolean).join(' · ') || 'Perfil sin datos') : 'Perfil sin completar'}</div>
            </div>
          </div>
        </td>
        <td>{u.plan_nombre ?? '—'} <span className={`adm-etiqueta ${u.estado_plan}`}>{ESTADO_PLAN[u.estado_plan]}</span>{u.ia_nombre && <div className="tenue">+ {u.ia_nombre} hasta {fecha(u.ia_fin)}</div>}</td>
        <td>{fecha(u.plan_fin)}</td>
        <td><Uso u={u.uso} /></td>
        <td>{fechaHora(u.ultimo_acceso)}</td>
        <td className="adm-acciones">
          <button type="button" className="boton chico" aria-expanded={abierta} onClick={onAbrir}>Acreditar plan</button>
          {u.rol !== 'admin' && (u.activo
            ? <button type="button" className="boton chico peligro" onClick={onSuspender}>Suspender</button>
            : <button type="button" className="boton chico" onClick={onReactivar}>Reactivar</button>)}
        </td>
      </tr>
      {abierta && <tr className="adm-fila-extra"><td colSpan={6}><Acreditar usuario={u} planes={planes} meses={meses} alTerminar={onAcreditado} /></td></tr>}
    </>
  );
}
