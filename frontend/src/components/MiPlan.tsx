import { useEffect, useMemo, useState } from 'react';
import { api, mensajeDe } from '../api';
import { useSesion } from '../sesion';
import type { CotizacionOut, MiSuscripcion, PlanOferta, UsoRecurso } from '../tiposAdmin';
import { ComplementoIa, creditosMes, separarPlanes } from './ComplementoIa';
import { Ventana } from './Ventana';
import { bs, diasHasta, fecha, limite, textoMeses } from './admin/formato';
import './administracion.css';
import './miplan.css';

const ESTADO: Record<MiSuscripcion['estado'], string> = { gratis: 'Sin suscripción de pago', vigente: 'Plan vigente', en_gracia: 'Vencido · en días de gracia' };
const USOS = [['proyectos', 'Proyectos'], ['plantillas', 'Plantillas'], ['bibliotecas', 'Bibliotecas']] as const;

const Marca = ({ ok = true }: { ok?: boolean }) => (
  <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={ok ? 'mp-si' : 'mp-no'}>
    {ok ? <path d="M5 12.5l4.5 4.5L19 7.5" /> : <path d="M6 6l12 12M18 6L6 18" />}
  </svg>
);

/** Anillo con el tiempo que va de la suscripción (de su inicio a su fin). */
function Anillo({ fraccion, centro, pie }: { fraccion: number; centro: string; pie: string }) {
  const r = 38, c = 2 * Math.PI * r, f = Math.min(1, Math.max(0, fraccion));
  return (
    <div className="mp-anillo" role="img" aria-label={`${centro} ${pie}`}>
      <svg viewBox="0 0 92 92" width="104" height="104" aria-hidden="true">
        <circle cx="46" cy="46" r={r} fill="none" strokeWidth="9" className="mp-anillo-fondo" />
        <circle cx="46" cy="46" r={r} fill="none" strokeWidth="9" strokeLinecap="round" className="mp-anillo-valor"
                strokeDasharray={c} strokeDashoffset={c * (1 - f)} transform="rotate(-90 46 46)" />
      </svg>
      <div><strong>{centro}</strong><span>{pie}</span></div>
    </div>
  );
}

/** Medidor de uso: se pone ámbar al 80 % y rojo al llegar al tope. */
function Medidor({ titulo, uso }: { titulo: string; uso: UsoRecurso }) {
  const lim = uso.limite;
  const pct = lim === null ? 0 : lim === 0 ? 100 : Math.round((uso.usados / lim) * 100);
  const nivel = lim === null ? 'libre' : pct >= 100 ? 'lleno' : pct >= 80 ? 'casi' : 'bien';
  return (
    <div className={`mp-medidor ${nivel}`}>
      <div className="mp-medidor-cab"><span>{titulo}</span><strong>{uso.usados}<small> / {lim === null ? '∞' : lim}</small></strong></div>
      <div className="mp-barra" role="img" aria-label={`${titulo}: ${uso.usados} de ${limite(lim)}`}><span style={{ width: `${lim === null ? Math.min(100, uso.usados * 4 + 4) : Math.max(pct, uso.usados ? 5 : 0)}%` }} /></div>
      <small className="tenue">{nivel === 'lleno' ? 'Llegaste al tope' : nivel === 'casi' ? 'Cerca del tope' : nivel === 'libre' ? 'Sin límite' : (() => { const d = Math.max(0, (lim ?? 0) - uso.usados); return `${d} disponible${d === 1 ? '' : 's'}`; })()}</small>
    </div>
  );
}

function opcion(p: PlanOferta, meses: number): CotizacionOut | undefined { return p.opciones.find((o) => o.meses === meses); }

/** Plan de la persona: qué tiene, cuánto usa y qué cuesta cada plan según la duración que elija. */
export function MiPlan() {
  const { usuario } = useSesion();
  const [sus, setSus] = useState<MiSuscripcion | null>(null);
  const [planes, setPlanes] = useState<PlanOferta[]>([]);
  const [error, setError] = useState('');
  const [meses, setMeses] = useState<number | null>(null);
  const [elegido, setElegido] = useState<PlanOferta | null>(null);
  const [comparar, setComparar] = useState(false);

  useEffect(() => {
    let vivo = true;
    Promise.all([api.miSuscripcion(), api.planesOfrecidos()])
      .then(([s, p]) => { if (vivo) { setSus(s); setPlanes(p); } })
      .catch((e) => { if (vivo) setError(mensajeDe(e)); });
    return () => { vivo = false; };
  }, []);

  const { base, complementos } = useMemo(() => separarPlanes(planes), [planes]);  // el complemento de IA no cuenta como «tu plan»
  const duraciones = useMemo(() => [...new Set(planes.flatMap((p) => p.opciones.map((o) => o.meses)))].sort((a, b) => a - b), [planes]);
  const dur = meses ?? duraciones[0] ?? 1;
  /** Mayor % ahorrado entre los planes de pago para cada duración (para la etiqueta del selector). */
  const ahorroPct = (m: number) => Math.max(0, ...planes.map((p) => { const o = opcion(p, m); return o && o.lista > 0 ? Math.round((o.ahorro / o.lista) * 100) : 0; }));

  // Recomendación según lo que usa: si llegó al 80 % de algún tope, el siguiente plan con más capacidad.
  const recomendado = useMemo(() => {
    if (!sus || !sus.plan || usuario.rol === 'admin') return null;
    const apretado = (['proyectos', 'plantillas', 'bibliotecas'] as const).some((k) => { const u = sus.uso[k]; return u.limite !== null && u.limite > 0 && u.usados / u.limite >= 0.8; });
    if (!apretado) return null;
    const actual = base.find((p) => p.es_actual);
    return base.find((p) => actual && p.precio_mensual > actual.precio_mensual) ?? null;
  }, [sus, base, usuario.rol]);

  const esAdmin = usuario.rol === 'admin';
  const dias = diasHasta(sus?.fin ?? null);
  const fraccion = sus?.inicio && sus.fin ? (Date.now() - new Date(sus.inicio).getTime()) / (new Date(sus.fin).getTime() - new Date(sus.inicio).getTime()) : 0;
  const hayPago = !!sus?.fin;

  return (
    <section aria-labelledby="t-plan" className="adm mp">
      <header className="cabecera">
        <div>
          <h2 id="t-plan">Mi plan</h2>
          <p className="tenue">Qué incluye tu plan, cuánto llevas usado y lo que cuesta cada plan.</p>
        </div>
      </header>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {!sus && !error && <p className="tenue" role="status">Cargando…</p>}

      {sus && (
        <>
          <div className={`mp-hero ${esAdmin ? 'admin' : sus.estado}`}>
            <div className="mp-hero-texto">
              <span className="mp-etiqueta">{esAdmin ? 'Cuenta administradora' : ESTADO[sus.estado]}</span>
              <h3>{esAdmin ? 'Administrador' : sus.plan?.nombre ?? 'Sin plan'}</h3>
              {esAdmin ? <p>Tus proyectos, plantillas y bibliotecas no tienen tope. Abajo ves los planes tal como los ve un cliente.</p> : hayPago ? (
                <p>{sus.estado === 'en_gracia'
                  ? <>Venció el {fecha(sus.fin)}. Conservas el plan hasta el {fecha(sus.gracia_hasta)}.</>
                  : <>Activo hasta el {fecha(sus.fin)}.</>}</p>
              ) : <p>{sus.plan?.funciones.marca_agua ? 'Las exportaciones llevan marca de agua. Elige un plan para quitarla y crear más.' : 'Elige un plan para crear más proyectos, plantillas y bibliotecas.'}</p>}
              {sus.ia && <p className="mp-ia-actual">Complemento de IA: <strong>{sus.ia.nombre}</strong> · {creditosMes(sus.ia.creditos_mensuales)} créditos al mes · hasta el {fecha(sus.ia.fin)}</p>}
              <a className="boton primario" href="#mp-planes" onClick={(e) => { e.preventDefault(); document.getElementById('mp-planes')?.scrollIntoView({ behavior: 'smooth' }); }}>
                {esAdmin ? 'Ver los planes de los clientes' : hayPago ? 'Renovar o cambiar de plan' : 'Ver los planes'}
              </a>
            </div>
            {!esAdmin && hayPago && dias !== null && (
              <Anillo fraccion={sus.estado === 'en_gracia' ? 1 : fraccion}
                      centro={sus.estado === 'en_gracia' ? '0' : String(Math.max(0, dias))} pie={sus.estado === 'en_gracia' ? 'días' : dias === 1 ? 'día' : 'días'} />
            )}
          </div>

          <div className="mp-medidores">
            {USOS.map(([k, t]) => <Medidor key={k} titulo={t} uso={esAdmin ? { ...sus.uso[k], limite: null } : sus.uso[k]} />)}
          </div>
          <p className="tenue mp-nota">{esAdmin
            ? 'Eres administrador: tus propios proyectos, plantillas y bibliotecas no tienen tope, sea cual sea tu plan. Los planes de abajo son los que ve un cliente.'
            : 'Si llegas al tope, lo que ya tienes se conserva; solo no podrás crear más hasta cambiar de plan.'}</p>
        </>
      )}

      {planes.length > 0 && (
        <>
          <div className="mp-cab" id="mp-planes">
            <h3>Elige tu plan</h3>
            {duraciones.length > 0 && (
              <div className="mp-segmentos" role="radiogroup" aria-label="Duración del plan">
                {duraciones.map((m) => (
                  <button key={m} type="button" role="radio" aria-checked={dur === m} className={dur === m ? 'activo' : undefined} onClick={() => setMeses(m)}>
                    {textoMeses(m)}{ahorroPct(m) > 0 && <span className="mp-ahorro-chip">−{ahorroPct(m)}%</span>}
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="mp-planes">
            {base.map((p) => {
              const o = opcion(p, dur);
              const gratis = p.precio_mensual === 0;
              return (
                <article key={p.id} className={['mp-plan', gratis && 'gratis', p.es_actual && !esAdmin && 'actual', recomendado?.id === p.id && 'recomendado'].filter(Boolean).join(' ')} aria-label={`Plan ${p.nombre}`}>
                  {p.es_actual && !esAdmin && <span className="mp-cinta">Tu plan</span>}
                  {!p.es_actual && recomendado?.id === p.id && <span className="mp-cinta rec">Recomendado para ti</span>}
                  <h4>{p.nombre}</h4>
                  {p.descripcion && <p className="tenue mp-desc">{p.descripcion}</p>}
                  <div className="mp-precio">
                    {gratis ? <strong>Gratis</strong> : o ? (
                      <>
                        <strong>{bs(o.total / dur)}</strong><small> / mes</small>
                        <div className="mp-total">
                          {o.ahorro > 0 && <s>{bs(o.lista)}</s>} <b>{bs(o.total)}</b> por {textoMeses(dur)}
                        </div>
                        {o.ahorro > 0 && <span className="mp-ahorro">Ahorras {bs(o.ahorro)}{o.promocion ? ` · ${o.promocion}` : ''}</span>}
                      </>
                    ) : <><strong>{bs(p.precio_mensual)}</strong><small> / mes</small></>}
                  </div>
                  <ul className="mp-lista">
                    <li><Marca /><span>Proyectos</span><strong>{limite(p.max_proyectos)}</strong></li>
                    <li><Marca /><span>Plantillas</span><strong>{limite(p.max_plantillas)}</strong></li>
                    <li><Marca /><span>Bibliotecas</span><strong>{limite(p.max_bibliotecas)}</strong></li>
                    {p.max_usuarios !== null && p.max_usuarios > 1 && <li><Marca /><span>Usuarios internos</span><strong>{p.max_usuarios}</strong></li>}
                    <li className={p.funciones.marca_agua ? 'apagada' : undefined}><Marca ok={!p.funciones.marca_agua} /><span>{p.funciones.marca_agua ? 'Exporta con marca de agua' : 'Exporta sin marca de agua'}</span></li>
                    <li className={p.funciones.logo_propio ? undefined : 'apagada'}><Marca ok={!!p.funciones.logo_propio} /><span>Logo de tu empresa</span></li>
                  </ul>
                  {gratis ? <button type="button" className="boton" disabled>{p.es_actual && !esAdmin ? 'Plan actual' : 'Incluido'}</button>
                    : <button type="button" className={p.es_actual ? 'boton' : 'boton primario'} onClick={() => setElegido(p)}>{p.es_actual ? 'Renovar' : 'Elegir este plan'}</button>}
                </article>
              );
            })}
          </div>

          <div className="mp-comparar">
            <button type="button" className="boton chico" aria-expanded={comparar} onClick={() => setComparar((c) => !c)}>{comparar ? 'Ocultar comparación' : 'Comparar planes lado a lado'}</button>
            {comparar && (
              <div className="adm-tabla-caja">
                <table className="adm-tabla mp-tabla">
                  <thead><tr><th>Incluye</th>{base.map((p) => <th key={p.id} className={p.es_actual && !esAdmin ? 'actual' : undefined}>{p.nombre}</th>)}</tr></thead>
                  <tbody>
                    <tr><th scope="row">Precio por mes</th>{base.map((p) => <td key={p.id}>{p.precio_mensual === 0 ? 'Gratis' : bs(p.precio_mensual)}</td>)}</tr>
                    <tr><th scope="row">Proyectos</th>{base.map((p) => <td key={p.id}>{limite(p.max_proyectos)}</td>)}</tr>
                    <tr><th scope="row">Plantillas</th>{base.map((p) => <td key={p.id}>{limite(p.max_plantillas)}</td>)}</tr>
                    <tr><th scope="row">Bibliotecas</th>{base.map((p) => <td key={p.id}>{limite(p.max_bibliotecas)}</td>)}</tr>
                    <tr><th scope="row">Usuarios internos</th>{base.map((p) => <td key={p.id}>{p.max_usuarios ?? '—'}</td>)}</tr>
                    <tr><th scope="row">Sin marca de agua</th>{base.map((p) => <td key={p.id}><Marca ok={!p.funciones.marca_agua} /></td>)}</tr>
                    <tr><th scope="row">Logo propio</th>{base.map((p) => <td key={p.id}><Marca ok={!!p.funciones.logo_propio} /></td>)}</tr>
                  </tbody>
                </table>
              </div>
            )}
          </div>
          <ComplementoIa planes={complementos} meses={dur} onElegir={setElegido} />
          <p className="mensaje" role="note">El pago con QR llegará pronto. Mientras tanto, el administrador activa tu plan: elige uno y te mostramos qué enviarle.</p>
        </>
      )}

      {elegido && <Solicitud plan={elegido} meses={dur} correo={usuario.correo} nombre={usuario.nombre} onCerrar={() => setElegido(null)} />}
    </section>
  );
}

/** Resumen de lo elegido y un mensaje listo para copiar y mandarle al administrador (hasta que llegue el pago con QR). */
function Solicitud({ plan, meses, correo, nombre, onCerrar }: { plan: PlanOferta; meses: number; correo: string; nombre: string; onCerrar: () => void }) {
  const o = opcion(plan, meses);
  const [copiado, setCopiado] = useState(false);
  const mensaje = `Hola, quiero activar ${plan.tipo === 'ia' ? 'el complemento de IA' : 'el plan'} ${plan.nombre} por ${textoMeses(meses)}${o ? ` (${bs(o.total)})` : ''} en mi cuenta de RinoCost.\nNombre: ${nombre}\nCorreo de la cuenta: ${correo}`;
  async function copiar() {
    try { await navigator.clipboard.writeText(mensaje); setCopiado(true); } catch { setCopiado(false); }
  }
  return (
    <Ventana titulo={plan.tipo === 'ia' ? `Complemento ${plan.nombre}` : `Plan ${plan.nombre}`} navegar={false} onCerrar={onCerrar}
             pie={<><button type="button" className="boton" onClick={onCerrar}>Cerrar</button><button type="button" className="boton primario" onClick={() => void copiar()}>{copiado ? '¡Copiado!' : 'Copiar mensaje'}</button></>}>
      <div className="mp-solicitud">
        {o && (
          <div className="mp-resumen">
            <div><span className="tenue">Duración</span><strong>{textoMeses(meses)}</strong></div>
            <div><span className="tenue">Total a pagar</span><strong>{bs(o.total)}</strong></div>
            {o.ahorro > 0 && <div><span className="tenue">Ahorras</span><strong className="mp-verde">{bs(o.ahorro)}</strong></div>}
          </div>
        )}
        <p>Aún no hay pago en línea. Envía este mensaje al administrador de RinoCost y él lo activa en tu cuenta:</p>
        <pre className="mp-mensaje">{mensaje}</pre>
      </div>
    </Ventana>
  );
}
