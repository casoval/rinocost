import { useCallback, useEffect, useState } from 'react';
import { api, mensajeDe } from '../../api';
import { enlaces } from '../../ruta';
import type { EstadoReporte, ReporteAdmin, ReportesOut } from '../../tiposComunidad';
import { confirmar } from '../../avisos';

const fechaHora = new Intl.DateTimeFormat('es-BO', { dateStyle: 'medium', timeStyle: 'short' });
const FILTROS: { id: EstadoReporte | 'todos'; texto: string }[] = [
  { id: 'pendiente', texto: 'Pendientes' }, { id: 'atendido', texto: 'Atendidos' }, { id: 'descartado', texto: 'Descartados' }, { id: 'todos', texto: 'Todos' },
];

interface Decision { nota: string; retirar: boolean; suspender: boolean }
const vacia: Decision = { nota: '', retirar: false, suspender: false };

/** Quejas de la comunidad. Aquí sí se ven los nombres reales y los correos; la persona reportada nunca sabe quién reportó. */
export function Reportes({ onCambio }: { onCambio?: (pendientes: number) => void }) {
  const [estado, setEstado] = useState<EstadoReporte | 'todos'>('pendiente');
  const [datos, setDatos] = useState<ReportesOut | null>(null);
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const [ocupado, setOcupado] = useState<number | null>(null);
  const [decisiones, setDecisiones] = useState<Record<number, Decision>>({});

  const cargar = useCallback(async () => {
    try { const d = await api.comunidadReportes(estado); setDatos(d); setError(''); onCambio?.(d.pendientes); } catch (e) { setError(mensajeDe(e)); }
  }, [estado, onCambio]);
  useEffect(() => { setDatos(null); void cargar(); }, [cargar]);

  const de = (id: number) => decisiones[id] ?? vacia;
  const poner = (id: number, c: Partial<Decision>) => setDecisiones((d) => ({ ...d, [id]: { ...(d[id] ?? vacia), ...c } }));

  async function resolver(r: ReporteAdmin, decision: 'atendido' | 'descartado') {
    const d = de(r.id);
    if (decision === 'atendido' && d.suspender && !(await confirmar({ titulo: 'Suspender la cuenta', mensaje: `¿Suspender la cuenta de ${r.reportado?.nombre}? Se cierran sus sesiones; sus datos se conservan.`, peligro: true, aceptar: 'Suspender' }))) return;
    setOcupado(r.id); setAviso(''); setError('');
    try {
      await api.comunidadResolverReporte(r.id, { decision, nota: d.nota.trim(), retirar_publicacion: decision === 'atendido' && d.retirar, suspender_cuenta: decision === 'atendido' && d.suspender });
      setAviso(decision === 'atendido' ? 'Reporte marcado como atendido.' : 'Reporte descartado.');
      await cargar();
    } catch (e) { setError(mensajeDe(e)); } finally { setOcupado(null); }
  }

  return (
    <section className="adm-resumen" aria-labelledby="t-rep-adm">
      <h3 id="t-rep-adm" className="adm-subtitulo">Reportes de la comunidad</h3>
      <p className="tenue">Quejas de una persona sobre otra. Revisa lo ocurrido y decide: no hacer nada (descartar) o actuar (retirar la publicación y/o suspender la cuenta).</p>
      <div className="adm-pestanas" role="tablist" aria-label="Estado del reporte">
        {FILTROS.map((f) => <button key={f.id} type="button" role="tab" aria-selected={estado === f.id} className={estado === f.id ? 'activa' : undefined} onClick={() => setEstado(f.id)}>{f.texto}{f.id === 'pendiente' && datos ? ` (${datos.pendientes})` : ''}</button>)}
      </div>
      {aviso && <p className="mensaje" role="status">{aviso}</p>}
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {!datos && !error && <p className="tenue" role="status">Cargando…</p>}
      {datos && datos.reportes.length === 0 && <p className="panel">{estado === 'pendiente' ? 'No hay reportes pendientes. 🎉' : 'No hay reportes en esta lista.'}</p>}
      {datos?.reportes.map((r) => {
        const d = de(r.id);
        const pendiente = r.estado === 'pendiente';
        const puedeSuspender = !!r.reportado && r.reportado.activo && r.reportado.rol !== 'admin';
        return (
          <article key={r.id} className="panel adm-reporte" aria-label={`Reporte ${r.id}`}>
            <header className="adm-reporte-cab">
              <span className="adm-etiqueta promo">{r.motivo_texto}</span>
              <span className={`adm-etiqueta ${r.estado === 'pendiente' ? 'en_gracia' : r.estado === 'atendido' ? 'vigente' : 'gratis'}`}>{r.estado}</span>
              <span className="tenue">{fechaHora.format(new Date(r.creado_en))}</span>
            </header>
            <p><strong>Reportada:</strong> {r.reportado ? <>
              {r.reportado.nombre}{r.reportado.alias ? ` (alias «${r.reportado.alias}»)` : ''} · {r.reportado.correo}{!r.reportado.activo && ' · cuenta suspendida'}{' '}
              <a href={enlaces.perfil(r.reportado.id)} target="_blank" rel="noopener noreferrer">ver perfil</a>
              {r.reportado.pendientes > 1 && <span className="adm-etiqueta en_gracia"> {r.reportado.pendientes} reportes pendientes</span>}</> : 'cuenta eliminada'}</p>
            <p><strong>Reporta:</strong> {r.reportante ? `${r.reportante.nombre} · ${r.reportante.correo}` : 'cuenta eliminada'}</p>
            {r.tema_foro && <p><strong>Foro:</strong> <a href={enlaces.tema(r.tema_foro.id)} target="_blank" rel="noopener noreferrer">{r.tema_foro.titulo}</a>{r.tema_foro.estado === 'oculto' && ' (retirado)'}{r.respuesta_foro && ' · una respuesta del tema'}</p>}
            {r.respuesta_foro && <p className="tenue">«{r.respuesta_foro.texto.slice(0, 300)}»{r.respuesta_foro.oculta && ' (retirada)'}</p>}
            {r.publicacion && <p><strong>Publicación:</strong> <a href={enlaces.publicacion(r.publicacion.id)} target="_blank" rel="noopener noreferrer">{r.publicacion.titulo}</a>{r.publicacion.estado === 'retirada' && ' (retirada)'}</p>}
            {r.evidencia && <blockquote className="adm-evidencia"><small className="tenue">Copia al momento del reporte</small><br />{r.evidencia}</blockquote>}
            {r.detalle && <p><strong>Lo que cuenta:</strong> {r.detalle}</p>}
            {pendiente ? (
              <div className="adm-reporte-acciones">
                <label className="campo-bloque">Nota para el registro <span className="tenue">(opcional; si retiras la publicación la verá su autor)</span>
                  <textarea className="campo" rows={2} maxLength={500} value={d.nota} onChange={(e) => poner(r.id, { nota: e.target.value })} />
                </label>
                {r.respuesta_foro && !r.respuesta_foro.oculta && <label className="check-linea"><input type="checkbox" checked={d.retirar} onChange={(e) => poner(r.id, { retirar: e.target.checked })} /><span>Retirar la respuesta del foro</span></label>}
                {!r.respuesta_foro && r.tema_foro && r.tema_foro.estado !== 'oculto' && <label className="check-linea"><input type="checkbox" checked={d.retirar} onChange={(e) => poner(r.id, { retirar: e.target.checked })} /><span>Retirar el tema del foro</span></label>}
                {r.publicacion && r.publicacion.estado === 'activa' && <label className="check-linea"><input type="checkbox" checked={d.retirar} onChange={(e) => poner(r.id, { retirar: e.target.checked })} /><span>Retirar la publicación de la comunidad</span></label>}
                {puedeSuspender && <label className="check-linea"><input type="checkbox" checked={d.suspender} onChange={(e) => poner(r.id, { suspender: e.target.checked })} /><span>Suspender la cuenta de {r.reportado!.nombre}<small>Cierra sus sesiones; sus datos se conservan.</small></span></label>}
                <div className="acciones">
                  <button type="button" className="boton primario" disabled={ocupado === r.id} onClick={() => void resolver(r, 'atendido')}>Marcar atendido</button>
                  <button type="button" className="boton" disabled={ocupado === r.id || d.retirar || d.suspender} title={d.retirar || d.suspender ? 'Quita las acciones para descartar' : undefined} onClick={() => void resolver(r, 'descartado')}>Descartar</button>
                </div>
              </div>
            ) : <p className="tenue">Resuelto {r.resuelto_en ? fechaHora.format(new Date(r.resuelto_en)) : ''}{r.resuelto_por ? ` por ${r.resuelto_por}` : ''}{r.nota_admin ? ` · «${r.nota_admin}»` : ''}</p>}
          </article>
        );
      })}
    </section>
  );
}
