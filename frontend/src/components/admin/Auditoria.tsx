import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { RegistroAuditoria, UsuarioAdmin } from '../../tiposAdmin';
import { fechaHora } from './formato';

const ACCIONES: Record<string, string> = {
  PLAN_CREADO: 'Plan creado', PLAN_EDITADO: 'Plan editado', DURACION_GUARDADA: 'Duración guardada', PROMOCION_CREADA: 'Promoción creada',
  PROMOCION_EDITADA: 'Promoción editada', PROMOCION_DESACTIVADA: 'Promoción desactivada', CONFIGURACION_EDITADA: 'Ajustes editados',
  SUSCRIPCION_ACREDITADA: 'Suscripción acreditada', SUSCRIPCION_CANCELADA: 'Suscripción cancelada', CUENTA_SUSPENDIDA: 'Cuenta suspendida', CUENTA_REACTIVADA: 'Cuenta reactivada',
};

export function Auditoria({ usuarios }: { usuarios: UsuarioAdmin[] }) {
  const [filas, setFilas] = useState<RegistroAuditoria[]>([]);
  const [accion, setAccion] = useState('');
  const [error, setError] = useState('');
  useEffect(() => { api.adminAuditoria(accion).then((r) => { setFilas(r); setError(''); }).catch((x) => setError(mensajeDe(x))); }, [accion]);
  const actor = (id: number | null) => (id === null ? 'Sistema' : usuarios.find((u) => u.id === id)?.correo ?? `Cuenta ${id}`);
  return (
    <div>
      <div className="adm-filtros">
        <label>Acción
          <select value={accion} onChange={(e) => setAccion(e.target.value)}>
            <option value="">Todas</option>
            {Object.entries(ACCIONES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <span className="tenue">Las últimas {filas.length}. El registro solo crece: nada se edita ni se borra.</span>
      </div>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      <div className="adm-tabla-caja">
        <table className="adm-tabla chica">
          <thead><tr><th>Fecha</th><th>Quién</th><th>Qué</th><th>Sobre</th><th>Detalle</th></tr></thead>
          <tbody>
            {filas.length === 0 && <tr><td colSpan={5} className="tenue">Sin registros.</td></tr>}
            {filas.map((r) => (
              <tr key={r.id}>
                <td>{fechaHora(r.fecha)}</td><td>{actor(r.actor_id)}{r.ip && <div className="tenue">{r.ip}</div>}</td>
                <td>{ACCIONES[r.accion] ?? r.accion}</td><td>{r.objeto ?? '—'}</td>
                <td>{r.detalle ? <details><summary>Ver</summary><pre className="adm-json">{JSON.stringify(r.detalle, null, 2)}</pre></details> : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
