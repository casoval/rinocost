import { useMemo, useState } from 'react';
import { api, mensajeDe } from '../../api';
import type { PlanAdmin, SuscripcionAdmin, UsuarioAdmin } from '../../tiposAdmin';
import { bs, fecha, textoMeses } from './formato';
import { confirmar } from '../../avisos';

const ETIQUETA: Record<SuscripcionAdmin['estado'], { texto: string; clase: string }> = {
  activa: { texto: 'Activa', clase: 'vigente' }, reemplazada: { texto: 'Reemplazada', clase: 'cancelada' }, cancelada: { texto: 'Cancelada', clase: 'cancelada' },
};

export function Suscripciones({ subs, planes, usuarios, onCambio }: { subs: SuscripcionAdmin[]; planes: PlanAdmin[]; usuarios: UsuarioAdmin[]; onCambio: () => void }) {
  const [texto, setTexto] = useState('');
  const [error, setError] = useState('');
  const persona = (id: number) => usuarios.find((u) => u.id === id);
  const filas = useMemo(() => {
    const t = texto.trim().toLowerCase();
    return t ? subs.filter((s) => { const u = persona(s.usuario_id); return !!u && (u.correo.toLowerCase().includes(t) || u.nombre.toLowerCase().includes(t)); }) : subs;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [subs, texto, usuarios]);

  async function cancelar(s: SuscripcionAdmin) {
    const u = persona(s.usuario_id);
    if (!(await confirmar({ titulo: 'Cancelar la suscripción', mensaje: `¿Cancelar esta suscripción de ${u?.correo ?? `la cuenta ${s.usuario_id}`}? Pasará al plan gratis desde hoy; sus datos se conservan. No se devuelve dinero automáticamente.`, peligro: true, aceptar: 'Cancelar suscripción', cancelar: 'Volver' }))) return;
    try { await api.adminCancelarSuscripcion(s.id); onCambio(); } catch (x) { setError(mensajeDe(x)); }
  }

  return (
    <div>
      <div className="adm-filtros">
        <label>Buscar persona <input type="search" value={texto} placeholder="Correo o nombre" onChange={(e) => setTexto(e.target.value)} /></label>
        <span className="tenue">{filas.length} suscripcion{filas.length === 1 ? '' : 'es'}</span>
      </div>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      <div className="adm-tabla-caja">
        <table className="adm-tabla">
          <thead><tr><th>Persona</th><th>Plan</th><th>Periodo</th><th className="num">Precio</th><th>Origen</th><th>Estado</th><th><span className="solo-lector">Acciones</span></th></tr></thead>
          <tbody>
            {filas.length === 0 && <tr><td colSpan={7} className="tenue">No hay suscripciones.</td></tr>}
            {filas.map((s) => {
              const u = persona(s.usuario_id);
              const e = ETIQUETA[s.estado];
              return (
                <tr key={s.id}>
                  <td><strong>{u?.nombre ?? `Cuenta ${s.usuario_id}`}</strong><div className="tenue">{u?.correo}</div></td>
                  <td>{planes.find((p) => p.id === s.plan_id)?.nombre ?? `Plan ${s.plan_id}`}<div className="tenue">{textoMeses(s.meses)}</div></td>
                  <td>{fecha(s.inicio)} → {fecha(s.fin)}</td>
                  <td className="num"><strong>{bs(s.precio_final)}</strong>{s.precio_lista !== s.precio_final && <div className="tenue">lista {bs(s.precio_lista)}</div>}</td>
                  <td>{s.origen === 'qr' ? 'Pago QR' : 'Manual'}{s.referencia && <div className="tenue">{s.referencia}</div>}</td>
                  <td><span className={`adm-etiqueta ${e.clase}`}>{e.texto}</span></td>
                  <td>{s.estado === 'activa' && <button type="button" className="boton chico peligro" onClick={() => void cancelar(s)}>Cancelar</button>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
