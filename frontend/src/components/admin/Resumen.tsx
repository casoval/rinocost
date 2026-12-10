import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { EstadisticasAdmin } from '../../tiposAdmin';
import { bs } from './formato';

const MES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const mesCorto = (clave: string) => { const [a, m] = clave.split('-'); return `${MES[Number(m) - 1]} ${a.slice(2)}`; };

function Dato({ titulo, valor, nota }: { titulo: string; valor: string | number; nota?: string }) {
  return <div className="panel adm-dato"><span className="tenue">{titulo}</span><strong>{valor}</strong>{nota && <span className="tenue">{nota}</span>}</div>;
}

/** Cifras generales: personas, planes, ingresos y contenido. Todo calculado en el servidor. */
export function Resumen() {
  const [e, setE] = useState<EstadisticasAdmin | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { api.adminEstadisticas().then(setE).catch((x) => setError(mensajeDe(x))); }, []);
  if (error) return <p className="mensaje error" role="alert">{error}</p>;
  if (!e) return <p className="tenue" role="status">Cargando…</p>;
  const maxMes = Math.max(1, ...e.ingresos.por_mes.map((m) => m.monto));
  const maxPlan = Math.max(1, ...e.planes.map((p) => p.personas));
  return (
    <div className="adm-resumen">
      <div className="adm-datos">
        <Dato titulo="Personas registradas" valor={e.usuarios.total} nota={`${e.usuarios.administradores} administrador${e.usuarios.administradores === 1 ? '' : 'es'}`} />
        <Dato titulo="Cuentas activas" valor={e.usuarios.activos} nota={`${e.usuarios.suspendidos} suspendida${e.usuarios.suspendidos === 1 ? '' : 's'}`} />
        <Dato titulo="Nuevas en 30 días" valor={e.usuarios.nuevos_30_dias} />
        <Dato titulo="Entraron en 7 días" valor={e.usuarios.con_acceso_7_dias} />
        <Dato titulo="Suscripciones vigentes" valor={e.suscripciones_vigentes} />
        <Dato titulo="Acreditado en 30 días" valor={bs(e.ingresos.ultimos_30_dias)} nota={`Total: ${bs(e.ingresos.total)}`} />
      </div>
      <div className="adm-dos">
        <div className="panel adm-tarjeta">
          <h3>Personas por plan</h3>
          <ul className="adm-barras">
            {e.planes.map((p) => (
              <li key={p.codigo}><span>{p.nombre}</span><div className="adm-barra"><span style={{ width: `${(p.personas / maxPlan) * 100}%` }} /></div><strong>{p.personas}</strong></li>
            ))}
          </ul>
        </div>
        <div className="panel adm-tarjeta">
          <h3>Acreditado por mes</h3>
          <ul className="adm-barras">
            {e.ingresos.por_mes.map((m) => (
              <li key={m.mes}><span>{mesCorto(m.mes)}</span><div className="adm-barra"><span style={{ width: `${(m.monto / maxMes) * 100}%` }} /></div><strong>{bs(m.monto)}</strong></li>
            ))}
          </ul>
          <p className="tenue">Suma lo cobrado al acreditar cada suscripción, con sus descuentos. No descuenta reembolsos.</p>
        </div>
      </div>
      <div className="panel adm-tarjeta">
        <h3>Contenido en la plataforma</h3>
        <p>{e.contenido.proyectos} proyectos · {e.contenido.plantillas} plantillas · {e.contenido.bibliotecas} bibliotecas</p>
        <p className="tenue">Solo se muestran totales: el contenido de cada persona es privado y el administrador no lo ve.</p>
      </div>
    </div>
  );
}
