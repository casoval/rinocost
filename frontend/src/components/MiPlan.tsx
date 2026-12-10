import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import type { MiSuscripcion, PlanOferta, UsoRecurso } from '../tiposAdmin';
import { bs, diasHasta, fecha, limite, textoMeses } from './admin/formato';
import './administracion.css';

const ESTADO: Record<MiSuscripcion['estado'], string> = { gratis: 'Sin suscripción de pago', vigente: 'Plan vigente', en_gracia: 'Vencido, en días de gracia' };

function Uso({ titulo, uso }: { titulo: string; uso: UsoRecurso }) {
  const pct = uso.limite === null ? 0 : uso.limite === 0 ? 100 : Math.min(100, Math.round((uso.usados / uso.limite) * 100));
  const lleno = uso.limite !== null && uso.usados >= uso.limite;
  return (
    <div className="adm-uso">
      <div className="adm-uso-cab"><span>{titulo}</span><strong>{uso.usados} de {limite(uso.limite)}</strong></div>
      <div className="adm-barra" role="img" aria-label={`${titulo}: ${uso.usados} de ${limite(uso.limite)}`}>
        <span className={lleno ? 'lleno' : undefined} style={{ width: `${uso.limite === null ? 4 : Math.max(pct, uso.usados ? 4 : 0)}%` }} />
      </div>
    </div>
  );
}

/** Plan de la persona: qué tiene, cuánto usa y qué cuesta cada plan (con las promociones que le tocan). */
export function MiPlan() {
  const [sus, setSus] = useState<MiSuscripcion | null>(null);
  const [planes, setPlanes] = useState<PlanOferta[]>([]);
  const [error, setError] = useState('');

  useEffect(() => {
    let vivo = true;
    Promise.all([api.miSuscripcion(), api.planesOfrecidos()])
      .then(([s, p]) => { if (vivo) { setSus(s); setPlanes(p); } })
      .catch((e) => { if (vivo) setError(mensajeDe(e)); });
    return () => { vivo = false; };
  }, []);

  const dias = diasHasta(sus?.fin ?? null);
  return (
    <section aria-labelledby="t-plan" className="adm">
      <header className="cabecera">
        <div>
          <h2 id="t-plan">Mi plan</h2>
          <p className="tenue">Qué incluye tu plan, cuánto llevas usado y lo que cuesta cada plan.</p>
        </div>
      </header>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {!sus && !error && <p className="tenue" role="status">Cargando…</p>}

      {sus && (
        <div className="adm-dos">
          <div className="panel adm-tarjeta">
            <h3>{sus.plan?.nombre ?? 'Sin plan'}</h3>
            <p><span className={`adm-etiqueta ${sus.estado}`}>{ESTADO[sus.estado]}</span></p>
            {sus.fin && (
              <p className="tenue">
                {sus.estado === 'en_gracia'
                  ? <>Venció el {fecha(sus.fin)}. Conservas el plan hasta el {fecha(sus.gracia_hasta)}.</>
                  : <>Vence el {fecha(sus.fin)}{dias !== null && dias >= 0 ? ` (${dias === 0 ? 'hoy' : dias === 1 ? 'mañana' : `en ${dias} días`})` : ''}.</>}
              </p>
            )}
            {sus.estado === 'gratis' && <p className="tenue">Con el plan gratis las exportaciones llevan marca de agua. Elige un plan para quitarla y crear más.</p>}
          </div>
          <div className="panel adm-tarjeta">
            <h3>Lo que llevas usado</h3>
            <Uso titulo="Proyectos" uso={sus.uso.proyectos} />
            <Uso titulo="Plantillas" uso={sus.uso.plantillas} />
            <Uso titulo="Bibliotecas" uso={sus.uso.bibliotecas} />
            <p className="tenue">Si llegas al tope, lo que ya tienes se conserva; solo no podrás crear más hasta cambiar de plan.</p>
          </div>
        </div>
      )}

      {planes.length > 0 && (
        <>
          <h3 className="adm-subtitulo">Planes</h3>
          <div className="adm-planes">
            {planes.map((p) => (
              <article key={p.id} className={`panel adm-plan${p.es_actual ? ' actual' : ''}`} aria-label={`Plan ${p.nombre}`}>
                <h4>{p.nombre}{p.es_actual && <span className="adm-etiqueta vigente">Tu plan</span>}</h4>
                {p.descripcion && <p className="tenue">{p.descripcion}</p>}
                <p className="adm-precio">{p.precio_mensual === 0 ? 'Gratis' : <>{bs(p.precio_mensual)}<small> / mes</small></>}</p>
                <ul className="adm-lista">
                  <li>Proyectos: <strong>{limite(p.max_proyectos)}</strong></li>
                  <li>Plantillas: <strong>{limite(p.max_plantillas)}</strong></li>
                  <li>Bibliotecas: <strong>{limite(p.max_bibliotecas)}</strong></li>
                  {p.max_usuarios !== null && p.max_usuarios > 1 && <li>Usuarios internos: <strong>{p.max_usuarios}</strong></li>}
                  <li>{p.funciones.marca_agua ? 'Exportaciones con marca de agua' : 'Exportaciones sin marca de agua'}</li>
                  {p.funciones.logo_propio && <li>Con el logo de tu empresa</li>}
                </ul>
                {p.opciones.some((o) => o.promocion) && (
                  <p className="adm-promo-aviso"><span className="adm-etiqueta promo">Promoción</span> {[...new Set(p.opciones.map((o) => o.promocion).filter(Boolean))].join(' · ')}</p>
                )}
                {p.opciones.length > 0 && (
                  <table className="adm-tabla chica" aria-label={`Precios del plan ${p.nombre}`}>
                    <thead><tr><th>Duración</th><th className="num">Total</th><th className="num">Ahorras</th></tr></thead>
                    <tbody>
                      {p.opciones.map((o) => (
                        <tr key={o.meses}>
                          <td>{textoMeses(o.meses)}</td>
                          <td className="num"><strong>{bs(o.total)}</strong></td>
                          <td className="num">{o.ahorro > 0 ? bs(o.ahorro) : '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </article>
            ))}
          </div>
          <p className="mensaje" role="note">
            El pago con QR llegará pronto. Mientras tanto, para contratar o renovar un plan escríbele al administrador: él lo activa en tu cuenta.
          </p>
        </>
      )}
    </section>
  );
}
