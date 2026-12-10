import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { EstadisticasAdmin, UsuarioAdmin } from '../../tiposAdmin';
import { bs, diasHasta, fecha } from './formato';
import { IconoAdmin, type IconoAdm } from './iconos';
import type { FiltroUsuarios } from './Usuarios';

const MES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const mesCorto = (clave: string) => { const [a, m] = clave.split('-'); return `${MES[Number(m) - 1]} ${a!.slice(2)}`; };
const COLORES = ['var(--plano)', 'var(--ok)', 'var(--obra)', 'var(--aviso)', 'var(--tinta-2)'];

function Kpi({ icono, titulo, valor, nota, tono }: { icono: IconoAdm; titulo: string; valor: string | number; nota?: string; tono?: 'ok' | 'aviso' | 'plano' }) {
  return (
    <div className={`panel adm-kpi ${tono ?? ''}`}>
      <span className="adm-kpi-ico"><IconoAdmin forma={icono} /></span>
      <div><span className="tenue">{titulo}</span><strong>{valor}</strong>{nota && <small className="tenue">{nota}</small>}</div>
    </div>
  );
}

/** Dona con la parte de cada plan sobre el total de personas. */
function Dona({ datos }: { datos: { nombre: string; personas: number }[] }) {
  const total = datos.reduce((s, d) => s + d.personas, 0);
  const r = 46, c = 2 * Math.PI * r;
  let acum = 0;
  return (
    <div className="adm-dona">
      <svg viewBox="0 0 120 120" width="150" height="150" role="img" aria-label={`${total} personas repartidas por plan`}>
        <circle cx="60" cy="60" r={r} fill="none" strokeWidth="16" className="adm-dona-fondo" />
        {total > 0 && datos.map((d, i) => {
          if (d.personas === 0) return null;
          const largo = (d.personas / total) * c;
          const el = <circle key={d.nombre} cx="60" cy="60" r={r} fill="none" strokeWidth="16" stroke={COLORES[i % COLORES.length]}
                             strokeDasharray={`${largo} ${c - largo}`} strokeDashoffset={-acum} transform="rotate(-90 60 60)" />;
          acum += largo;
          return el;
        })}
        <text x="60" y="58" textAnchor="middle" className="adm-dona-num">{total}</text>
        <text x="60" y="74" textAnchor="middle" className="adm-dona-txt">personas</text>
      </svg>
      <ul className="adm-leyenda">
        {datos.map((d, i) => (
          <li key={d.nombre}><i style={{ background: COLORES[i % COLORES.length] }} /><span>{d.nombre}</span><strong>{d.personas}</strong>{total > 0 && <small className="tenue">{Math.round((d.personas / total) * 100)}%</small>}</li>
        ))}
      </ul>
    </div>
  );
}

/** Cifras generales, gráficos y alertas de vencimiento. Todo calculado en el servidor, salvo las alertas (salen de la lista de usuarios). */
export function Resumen({ onIr }: { onIr: (f: FiltroUsuarios) => void }) {
  const [e, setE] = useState<EstadisticasAdmin | null>(null);
  const [u, setU] = useState<UsuarioAdmin[]>([]);
  const [error, setError] = useState('');
  useEffect(() => { Promise.all([api.adminEstadisticas(), api.adminUsuarios()]).then(([a, b]) => { setE(a); setU(b); }).catch((x) => setError(mensajeDe(x))); }, []);
  if (error) return <p className="mensaje error" role="alert">{error}</p>;
  if (!e) return <p className="tenue" role="status">Cargando…</p>;

  const maxMes = Math.max(1, ...e.ingresos.por_mes.map((m) => m.monto));
  const porVencer = u.filter((x) => x.estado_plan === 'vigente' && (diasHasta(x.plan_fin) ?? 99) <= 7).sort((a, b) => (diasHasta(a.plan_fin) ?? 0) - (diasHasta(b.plan_fin) ?? 0));
  const enGracia = u.filter((x) => x.estado_plan === 'en_gracia');
  const susp = e.usuarios.suspendidos;
  return (
    <div className="adm-resumen">
      <div className="adm-kpis">
        <Kpi icono="personas" titulo="Personas registradas" valor={e.usuarios.total} nota={`${e.usuarios.administradores} administrador${e.usuarios.administradores === 1 ? '' : 'es'}`} />
        <Kpi icono="activas" titulo="Cuentas activas" valor={e.usuarios.activos} nota={`${susp} suspendida${susp === 1 ? '' : 's'}`} tono="ok" />
        <Kpi icono="nuevas" titulo="Nuevas en 30 días" valor={e.usuarios.nuevos_30_dias} />
        <Kpi icono="reloj" titulo="Entraron en 7 días" valor={e.usuarios.con_acceso_7_dias} />
        <Kpi icono="recibo" titulo="Suscripciones vigentes" valor={e.suscripciones_vigentes} tono="plano" />
        <Kpi icono="dinero" titulo="Acreditado en 30 días" valor={bs(e.ingresos.ultimos_30_dias)} nota={`Total: ${bs(e.ingresos.total)}`} tono="plano" />
      </div>

      {(porVencer.length > 0 || enGracia.length > 0) && (
        <div className="panel adm-alertas" role="region" aria-label="Alertas de vencimiento">
          <h3><IconoAdmin forma="aviso" /> Requieren atención</h3>
          {porVencer.length > 0 && (
            <div>
              <p><strong>{porVencer.length}</strong> plan{porVencer.length === 1 ? '' : 'es'} vence{porVencer.length === 1 ? '' : 'n'} en 7 días o menos
                <button type="button" className="adm-enlace" onClick={() => onIr('por_vencer')}>Ver todos</button></p>
              <ul>{porVencer.slice(0, 4).map((x) => <li key={x.id}>{x.nombre} · {x.plan_nombre} · <span className="tenue">vence {fecha(x.plan_fin)}</span></li>)}</ul>
            </div>
          )}
          {enGracia.length > 0 && (
            <div>
              <p><strong>{enGracia.length}</strong> cuenta{enGracia.length === 1 ? '' : 's'} en días de gracia
                <button type="button" className="adm-enlace" onClick={() => onIr('en_gracia')}>Ver todas</button></p>
              <ul>{enGracia.slice(0, 4).map((x) => <li key={x.id}>{x.nombre} · {x.plan_nombre} · <span className="tenue">venció {fecha(x.plan_fin)}</span></li>)}</ul>
            </div>
          )}
        </div>
      )}

      <div className="adm-dos">
        <div className="panel adm-tarjeta">
          <h3>Personas por plan</h3>
          <Dona datos={e.planes} />
        </div>
        <div className="panel adm-tarjeta">
          <h3>Acreditado por mes</h3>
          <div className="adm-columnas" role="img" aria-label="Montos acreditados por mes">
            {e.ingresos.por_mes.map((m) => (
              <div key={m.mes} className="adm-col" title={`${mesCorto(m.mes)}: ${bs(m.monto)}`}>
                <span className="adm-col-monto">{m.monto > 0 ? bs(m.monto) : ''}</span>
                <div className="adm-col-barra"><span style={{ height: `${m.monto > 0 ? Math.max(6, (m.monto / maxMes) * 100) : 0}%` }} /></div>
                <span className="adm-col-mes">{mesCorto(m.mes)}</span>
              </div>
            ))}
          </div>
          <p className="tenue">Suma lo cobrado al acreditar cada suscripción, con sus descuentos. No descuenta reembolsos.</p>
        </div>
      </div>

      <div className="panel adm-tarjeta">
        <h3>Contenido en la plataforma</h3>
        <div className="adm-contenido">
          <div><strong>{e.contenido.proyectos}</strong><span className="tenue">proyectos</span></div>
          <div><strong>{e.contenido.plantillas}</strong><span className="tenue">plantillas</span></div>
          <div><strong>{e.contenido.bibliotecas}</strong><span className="tenue">bibliotecas</span></div>
        </div>
        <p className="tenue">Solo se muestran totales: el contenido de cada persona es privado y el administrador no lo ve.</p>
      </div>
    </div>
  );
}
