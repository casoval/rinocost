import { useState } from 'react';
import { CampoFechaHora } from '../CampoFecha';
import { api, mensajeDe } from '../../api';
import type { PlanAdmin, PromocionAdmin, PromocionNueva, UsuarioAdmin } from '../../tiposAdmin';
import { bs, fecha } from './formato';
import { confirmar } from '../../avisos';

const VACIA = { nombre: '', tipo: 'porcentaje' as 'porcentaje' | 'monto', valor: '', plan_id: '', usuario_id: '', inicio: '', fin: '' };

function estadoDe(p: PromocionAdmin): { texto: string; clase: string } {
  if (!p.activa) return { texto: 'Desactivada', clase: 'cancelada' };
  const ahora = Date.now();
  if (p.inicio && new Date(p.inicio).getTime() > ahora) return { texto: 'Programada', clase: 'en_gracia' };
  if (p.fin && new Date(p.fin).getTime() <= ahora) return { texto: 'Terminó', clase: 'cancelada' };
  return { texto: 'En curso', clase: 'vigente' };
}

export function Promociones({ promos, planes, usuarios, onCambio }: { promos: PromocionAdmin[]; planes: PlanAdmin[]; usuarios: UsuarioAdmin[]; onCambio: () => void }) {
  const [f, setF] = useState(VACIA);
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const nombrePlan = (id: number | null) => (id === null ? 'Todos los planes' : planes.find((p) => p.id === id)?.nombre ?? `Plan ${id}`);
  const nombrePersona = (id: number | null) => (id === null ? 'Todas las personas' : usuarios.find((u) => u.id === id)?.correo ?? `Cuenta ${id}`);
  const campo = (k: keyof typeof VACIA, v: string) => { setF((a) => ({ ...a, [k]: v })); setError(''); setAviso(''); };

  async function crear(ev: React.FormEvent) {
    ev.preventDefault();
    const valor = Number(f.valor.replace(',', '.'));
    if (!f.nombre.trim()) return setError('Ponle un nombre a la promoción.');
    if (!Number.isFinite(valor) || valor <= 0) return setError('El valor debe ser mayor que 0.');
    if (f.tipo === 'porcentaje' && valor > 100) return setError('Un porcentaje no puede pasar de 100.');
    if (f.inicio && f.fin && new Date(f.fin) <= new Date(f.inicio)) return setError('Debe terminar después de empezar.');
    const cuerpo: PromocionNueva = {
      nombre: f.nombre.trim(), tipo: f.tipo, valor, plan_id: f.plan_id ? Number(f.plan_id) : null, usuario_id: f.usuario_id ? Number(f.usuario_id) : null,
      inicio: f.inicio || null, fin: f.fin || null, activa: true,
    };
    try { await api.adminCrearPromocion(cuerpo); setF(VACIA); setAviso('Promoción creada. Ya se aplica a los precios que le corresponden.'); onCambio(); } catch (x) { setError(mensajeDe(x)); }
  }
  async function desactivar(p: PromocionAdmin) {
    if (!(await confirmar({ titulo: 'Desactivar la promoción', mensaje: `¿Desactivar «${p.nombre}»? Las suscripciones que ya la usaron conservan su precio.`, peligro: true, aceptar: 'Desactivar' }))) return;
    try { await api.adminDesactivarPromocion(p.id); onCambio(); } catch (x) { setError(mensajeDe(x)); }
  }

  return (
    <div>
      <form className="panel adm-form-promo" onSubmit={(e) => void crear(e)}>
        <h3>Nueva promoción</h3>
        <label>Nombre <input value={f.nombre} maxLength={120} placeholder="p. ej. Mes del ingeniero" onChange={(e) => campo('nombre', e.target.value)} /></label>
        <label>Tipo
          <select value={f.tipo} onChange={(e) => campo('tipo', e.target.value)}><option value="porcentaje">Porcentaje (%)</option><option value="monto">Monto fijo (Bs)</option></select>
        </label>
        <label>{f.tipo === 'porcentaje' ? 'Descuento (%)' : 'Descuento (Bs)'} <input inputMode="decimal" value={f.valor} onChange={(e) => campo('valor', e.target.value)} /></label>
        <label>Plan
          <select value={f.plan_id} onChange={(e) => campo('plan_id', e.target.value)}>
            <option value="">Todos los planes</option>
            {planes.filter((p) => p.codigo !== 'gratis').map((p) => <option key={p.id} value={p.id}>{p.nombre}</option>)}
          </select>
        </label>
        <label>Para
          <select value={f.usuario_id} onChange={(e) => campo('usuario_id', e.target.value)}>
            <option value="">Todas las personas</option>
            {usuarios.map((u) => <option key={u.id} value={u.id}>{u.correo}</option>)}
          </select>
        </label>
        <label>Desde <span className="tenue">(vacío = ya)</span> <CampoFechaHora etiqueta="Desde" valor={f.inicio} alCambiar={(v) => campo('inicio', v)} /></label>
        <label>Hasta <span className="tenue">(vacío = sin fin)</span> <CampoFechaHora etiqueta="Hasta" valor={f.fin} alCambiar={(v) => campo('fin', v)} /></label>
        <div className="adm-pie-fila ancho">
          <button type="submit" className="boton primario">Crear promoción</button>
          <span className="tenue">La promoción para una persona gana sobre la general. Las horas son de Bolivia.</span>
        </div>
        {error && <p className="mensaje error ancho" role="alert">{error}</p>}
        {aviso && <p className="mensaje ancho" role="status">{aviso}</p>}
      </form>

      <h3 className="adm-subtitulo">Promociones</h3>
      <div className="adm-tabla-caja">
        <table className="adm-tabla">
          <thead><tr><th>Nombre</th><th>Descuento</th><th>Plan</th><th>Para</th><th>Vigencia</th><th>Estado</th><th><span className="solo-lector">Acciones</span></th></tr></thead>
          <tbody>
            {promos.length === 0 && <tr><td colSpan={7} className="tenue">Todavía no hay promociones.</td></tr>}
            {promos.map((p) => {
              const e = estadoDe(p);
              return (
                <tr key={p.id}>
                  <td><strong>{p.nombre}</strong></td>
                  <td>{p.tipo === 'porcentaje' ? `${p.valor}%` : bs(p.valor)}</td>
                  <td>{nombrePlan(p.plan_id)}</td>
                  <td>{nombrePersona(p.usuario_id)}</td>
                  <td>{p.inicio || p.fin ? `${fecha(p.inicio)} → ${p.fin ? fecha(p.fin) : 'sin fin'}` : 'Siempre'}</td>
                  <td><span className={`adm-etiqueta ${e.clase}`}>{e.texto}</span></td>
                  <td>{p.activa && <button type="button" className="boton chico peligro" onClick={() => void desactivar(p)}>Desactivar</button>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
