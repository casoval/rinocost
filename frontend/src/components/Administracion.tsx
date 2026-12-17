import { useCallback, useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import type { ConfiguracionAdmin, DuracionAdmin, PlanAdmin, PromocionAdmin, SuscripcionAdmin, UsuarioAdmin } from '../tiposAdmin';
import { Auditoria } from './admin/Auditoria';
import { IaAdmin } from './admin/IaAdmin';
import { Planes } from './admin/Planes';
import { Promociones } from './admin/Promociones';
import { Reportes } from './admin/Reportes';
import { Resumen } from './admin/Resumen';
import { Suscripciones } from './admin/Suscripciones';
import { Usuarios, type FiltroUsuarios } from './admin/Usuarios';
import './administracion.css';

type Pestana = 'resumen' | 'usuarios' | 'planes' | 'promociones' | 'suscripciones' | 'ia' | 'reportes' | 'auditoria';
const PESTANAS: { id: Pestana; texto: string }[] = [
  { id: 'resumen', texto: 'Resumen' }, { id: 'usuarios', texto: 'Usuarios' }, { id: 'planes', texto: 'Planes y precios' },
  { id: 'promociones', texto: 'Promociones' }, { id: 'suscripciones', texto: 'Suscripciones' }, { id: 'ia', texto: 'IA' }, { id: 'reportes', texto: 'Reportes' }, { id: 'auditoria', texto: 'Auditoría' },
];

/** Panel de la cuenta administradora: personas, planes, promociones, suscripciones y registro de cambios. El servidor exige el rol en cada ruta. */
export function Administracion() {
  const [pestana, setPestana] = useState<Pestana>('resumen');
  // En el teléfono la fila de pestañas se desliza de lado: la elegida se trae a la vista
  useEffect(() => { document.querySelector('.adm-pestanas button.activa')?.scrollIntoView?.({ inline: 'center', block: 'nearest' }); }, [pestana]);
  const [planes, setPlanes] = useState<PlanAdmin[]>([]);
  const [duraciones, setDuraciones] = useState<DuracionAdmin[]>([]);
  const [config, setConfig] = useState<ConfiguracionAdmin | null>(null);
  const [promos, setPromos] = useState<PromocionAdmin[]>([]);
  const [subs, setSubs] = useState<SuscripcionAdmin[]>([]);
  const [usuarios, setUsuarios] = useState<UsuarioAdmin[]>([]);
  const [filtroUsuarios, setFiltroUsuarios] = useState<FiltroUsuarios>('todas');
  const [error, setError] = useState('');
  const [reportesPendientes, setReportesPendientes] = useState(0);
  const [version, setVersion] = useState(0);  // cambia cuando algo se guarda: obliga a las pestañas que dependen de otras a volver a pedir sus datos

  const cargar = useCallback(async () => {
    try {
      const [p, d, c, pr, s, u] = await Promise.all([api.adminPlanes(), api.adminDuraciones(), api.adminConfiguracion(), api.adminPromociones(), api.adminSuscripciones(), api.adminUsuarios()]);
      setPlanes(p); setDuraciones(d); setConfig(c); setPromos(pr); setSubs(s); setUsuarios(u); setError(''); setVersion((v) => v + 1);
    } catch (x) { setError(mensajeDe(x)); }
  }, []);
  useEffect(() => { void cargar(); }, [cargar]);
  useEffect(() => { api.comunidadReportes('pendiente').then((r) => setReportesPendientes(r.pendientes)).catch(() => undefined); }, []);   // para el número junto a «Reportes»

  const mesesOfrecidos = duraciones.filter((d) => d.activo).map((d) => d.meses);
  return (
    <section aria-labelledby="t-adm" className="adm">
      <header className="cabecera">
        <div>
          <h2 id="t-adm">Administración</h2>
          <p className="tenue">Personas, planes, promociones y suscripciones. Solo ves totales y datos de cuenta: los proyectos de cada persona son privados.</p>
        </div>
      </header>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      <div className="adm-pestanas" role="tablist" aria-label="Secciones de administración">
        {PESTANAS.map((p) => (
          <button key={p.id} type="button" role="tab" id={`pest-${p.id}`} aria-selected={pestana === p.id} aria-controls="adm-panel"
                  className={pestana === p.id ? 'activa' : undefined} onClick={() => { if (p.id === 'usuarios') setFiltroUsuarios('todas'); setPestana(p.id); }}>{p.texto}{p.id === 'reportes' && reportesPendientes > 0 ? ` (${reportesPendientes})` : ''}</button>
        ))}
      </div>
      <div id="adm-panel" role="tabpanel" aria-labelledby={`pest-${pestana}`} className="adm-panel">
        {pestana === 'resumen' && <Resumen key={version} onIr={(f) => { setFiltroUsuarios(f); setPestana('usuarios'); }} />}
        {pestana === 'usuarios' && <Usuarios key={`${version}-${filtroUsuarios}`} filtroInicial={filtroUsuarios} planes={planes} meses={mesesOfrecidos} />}
        {pestana === 'planes' && <Planes planes={planes} duraciones={duraciones} config={config} onCambio={() => void cargar()} />}
        {pestana === 'promociones' && <Promociones promos={promos} planes={planes} usuarios={usuarios} onCambio={() => void cargar()} />}
        {pestana === 'ia' && <IaAdmin usuarios={usuarios} />}
        {pestana === 'suscripciones' && <Suscripciones subs={subs} planes={planes} usuarios={usuarios} onCambio={() => void cargar()} />}
        {pestana === 'reportes' && <Reportes onCambio={setReportesPendientes} />}
        {pestana === 'auditoria' && <Auditoria key={version} usuarios={usuarios} />}
      </div>
    </section>
  );
}
