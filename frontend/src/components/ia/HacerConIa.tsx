import { useCallback, useEffect, useState, type Dispatch, type SetStateAction } from 'react';
import { api, mensajeDe } from '../../api';
import type { ConsentimientoIa, EstimacionIa, NivelElegido, PropuestaIa, SaldoIa, SugerenciaCronograma } from '../../tiposIa';
import type { ProyectoOut } from '../../types';
import { NIVELES, creditos, guardarNivel, nivelDisponible, nivelGuardado, nivelUsado } from './formatoIa';
import { SelectorNivel } from './SelectorNivel';
import { PropuestaTarjeta } from './PropuestaTarjeta';
import { TextoAsistente } from './TextoAsistente';
import { BotonVoz } from './BotonVoz';
import '../ia.css';

/** Las tareas que la IA puede hacer aquí. Cada una es un agente distinto en el servidor, con sus propias operaciones permitidas. */
export type TareaIa = 'presupuesto' | 'apu' | 'materiales' | 'especificaciones' | 'cronograma' | 'calculo' | 'bim';
export const TODAS_LAS_TAREAS: TareaIa[] = ['presupuesto', 'apu', 'materiales', 'especificaciones', 'cronograma', 'calculo', 'bim'];
/** El ítem desde el que se abrió el panel (si se abrió desde un ítem). */
export interface ItemRef { id: number; numero: number; descripcion: string }

interface Props {
  proyecto: ProyectoOut;
  /** Después de aplicar o deshacer, el proyecto cambió: se vuelve a pedir y se entrega aquí. */
  onActualizar: (p: ProyectoOut) => void;
  /** Tarea con la que se abre el panel (la persona puede cambiarla arriba). */
  tarea?: TareaIa;
  /** Si se abre desde un ítem, la IA trabaja sobre ese ítem. */
  item?: ItemRef;
  /** Qué tareas se ofrecen en el panel (por defecto, las del proyecto; desde un ítem, las del ítem). */
  tareas?: TareaIa[];
  /** Qué hacer con una sugerencia de cronograma cuando la persona pulsa «Probar en el cronograma». */
  onSugerencia?: (s: SugerenciaCronograma) => void;
  textoInicial?: string;
  etiqueta?: string;
}

export const TAREAS: Record<TareaIa, { pestana: string; ayuda: string; placeholder: string; ejemplos: string[]; boton: string; esperando: string; enCurso: string; propone: boolean; bibliotecas?: boolean }> = {
  presupuesto: {
    pestana: 'Armar el presupuesto',
    ayuda: 'La IA arma o completa módulos e ítems con los APU de tus bibliotecas.',
    placeholder: 'Describe la obra o lo que falta. Ej.: vivienda de 80 m², un piso, con cubierta de calamina…',
    ejemplos: [
      'Arma el presupuesto de una vivienda de 80 m² de un piso: obras preliminares, obra gruesa y acabados.',
      'Completa lo que falte en las obras preliminares usando mis bibliotecas.',
    ],
    boton: 'Armar con IA', enCurso: 'Armando…', esperando: 'La IA está consultando tu proyecto y tus bibliotecas. Puede tardar un minuto.', propone: true, bibliotecas: true,
  },
  apu: {
    pestana: 'APU y rendimientos',
    ayuda: 'La IA vincula APU de tus bibliotecas a ítems sin precio y propone ajustes a rendimientos, solo donde tus datos den una base. No fija precios.',
    placeholder: 'Qué revisar. Ej.: vincula APU a los ítems sin precio, o revisa los rendimientos que son estimaciones…',
    ejemplos: [
      'Vincula un APU de mis bibliotecas a los ítems que todavía no tienen precio.',
      'Revisa los rendimientos estimados o sin cantidad y propón ajustes solo donde mis bibliotecas den una base.',
    ],
    boton: 'Revisar con IA', enCurso: 'Revisando…', esperando: 'La IA está revisando los APU de tu proyecto y comparando con tus bibliotecas. Puede tardar un minuto.', propone: true, bibliotecas: true,
  },
  materiales: {
    pestana: 'Costos de materiales',
    ayuda: 'La IA busca en tus bibliotecas el precio de los recursos que no lo tienen y propone aplicarlo. El precio sale de tu biblioteca: la IA no lo escribe ni lo estima.',
    placeholder: 'Qué preciar. Ej.: pon precio a los recursos que no lo tienen usando mis bibliotecas…',
    ejemplos: [
      'Pon precio a los materiales que no tienen, usando los precios de mis bibliotecas.',
      'Revisa los recursos que tienen varios precios y propón el de mi biblioteca cuando haya uno equivalente.',
    ],
    boton: 'Preciar con IA', enCurso: 'Buscando precios…', esperando: 'La IA está revisando la lista de precios y buscando en tus bibliotecas. Puede tardar un minuto.', propone: true, bibliotecas: true,
  },
  especificaciones: {
    pestana: 'Especificaciones',
    ayuda: 'La IA redacta borradores de especificación para los ítems que no tienen una. Quedan marcados como «Borrador de IA» y nunca reemplazan una existente. Revísalos antes de usarlos.',
    placeholder: 'Qué redactar. Ej.: especificaciones de los ítems de obra gruesa que no tengan…',
    ejemplos: [
      'Redacta un borrador de especificación para los ítems que todavía no tienen una.',
      'Redacta las especificaciones de los ítems de obra gruesa que no tengan.',
    ],
    boton: 'Redactar con IA', enCurso: 'Redactando…', esperando: 'La IA está leyendo tus ítems y redactando los borradores. Puede tardar un minuto.', propone: true,
  },
  calculo: {
    pestana: 'Cálculo',
    ayuda: 'La IA te explica cómo se llega del costo directo al precio de un ítem y compara modelos de cálculo. Si lo pides, propone cambiar a un modelo que ya existe (predefinido o uno tuyo). No inventa porcentajes.',
    placeholder: 'Qué quieres saber o hacer. Ej.: explícame cómo se calcula el precio del ítem 3, o compara mi modelo con el privado simple…',
    ejemplos: [
      'Explícame paso a paso cómo se calcula el precio del primer ítem con APU.',
      'Compara cuánto cambiaría el total del presupuesto con cada modelo de cálculo que tengo.',
    ],
    boton: 'Consultar a la IA', enCurso: 'Calculando…', esperando: 'La IA está consultando el cálculo de tu proyecto. Puede tardar un minuto.', propone: true,
  },
  bim: {
    pestana: 'Modelo BIM',
    ayuda: 'La IA propone vincular elementos de tu modelo IFC con los ítems del presupuesto. La cantidad la calcula la app y solo se compara con el B-1: nunca cambia las cantidades del presupuesto.',
    placeholder: 'Qué vincular. Ej.: vincula los muros y las losas del modelo con los ítems que correspondan…',
    ejemplos: [
      'Vincula con el modelo los ítems que todavía no tienen vínculo, solo donde la correspondencia sea clara.',
      'Revisa qué clases del modelo quedaron sin vincular y propón vínculos para los ítems que correspondan.',
    ],
    boton: 'Vincular con IA', enCurso: 'Vinculando…', esperando: 'La IA está revisando el modelo y los ítems del presupuesto. Puede tardar un minuto.', propone: true,
  },
  cronograma: {
    pestana: 'Cronograma',
    ayuda: 'La IA calcula escenarios con el mismo motor del cronograma y te deja sugerencias que pruebas con un botón. No cambia ningún dato de tu proyecto.',
    placeholder: 'Qué plazo o restricción tienes. Ej.: la obra debe terminar en 90 días calendario…',
    ejemplos: [
      'La obra debe terminar en 90 días calendario. ¿Con cuánta gente y qué método lo logro?',
      'Compara avanzar más rápido contra gastar menos, con 2 personas por actividad.',
    ],
    boton: 'Calcular con IA', enCurso: 'Calculando…', esperando: 'La IA está calculando escenarios del cronograma. Puede tardar un minuto.', propone: false,
  },
};

/** La conversación de cada tarea: se conserva al cerrar el panel, así la persona puede contestar lo que la IA pregunte. */
interface Turno { pedido: string; respuesta: string; costo: number; nivel?: string }
type Conversaciones = Partial<Record<TareaIa, { sesionId: number; turnos: Turno[] }>>;

/** Texto de partida cuando se abre desde un ítem: lleva el id para que la IA lo consulte con sus herramientas. */
export function textoParaItem(item: ItemRef, tarea: TareaIa = 'apu'): string {
  if (tarea === 'especificaciones') {
    return `Redacta un borrador de especificación técnica para el ítem ${item.numero} «${item.descripcion.slice(0, 120)}» (item_id ${item.id}), si todavía no tiene una. Apóyate en su APU y en lo que pida el pliego, y deja «a definir» lo que falte.`;
  }
  return `Revisa el APU y los rendimientos del ítem ${item.numero} «${item.descripcion.slice(0, 120)}» (item_id ${item.id}). Si no tiene APU, busca uno adecuado en mis bibliotecas; si lo tiene, dime qué líneas conviene revisar y propón ajustes solo donde haya una base en mis datos.`;
}

/** «Agente IA»: el botón (del proyecto o de un ítem) y su panel. La persona elige hacerlo a mano o pedírselo a la IA; la IA solo deja propuestas que se aplican con un clic y se deshacen. */
export function HacerConIa({ proyecto, onActualizar, tarea = 'presupuesto', item, tareas, onSugerencia, textoInicial, etiqueta }: Props) {
  const [abierto, setAbierto] = useState(false);
  const [conversaciones, setConversaciones] = useState<Conversaciones>({});
  return (
    <>
      {item ? (
        <button type="button" className="boton chico ia-boton" onClick={() => setAbierto(true)} title="Pídele a la IA que revise el APU, los rendimientos o la especificación de este ítem. Tú revisas y apruebas">{etiqueta ?? <>✨ Agente IA</>}</button>
      ) : (
        <button type="button" className="boton ia-boton" onClick={() => setAbierto(true)} title="Pídele a la IA que arme el presupuesto, revise APU, ponga precio a los recursos, redacte especificaciones o calcule el cronograma. Tú revisas y apruebas">✨ Agente IA</button>
      )}
      {abierto && <Panel proyecto={proyecto} onActualizar={onActualizar} tarea={tarea} item={item} tareas={tareas} onSugerencia={onSugerencia} textoInicial={textoInicial} onCerrar={() => setAbierto(false)}
                        conversaciones={conversaciones} setConversaciones={setConversaciones} />}
    </>
  );
}

function Panel({ proyecto, onActualizar, tarea: tareaInicial = 'presupuesto', item, tareas, onSugerencia, textoInicial, onCerrar, conversaciones, setConversaciones }: Props & { onCerrar: () => void; conversaciones: Conversaciones; setConversaciones: Dispatch<SetStateAction<Conversaciones>> }) {
  const ofrecidas: TareaIa[] = tareas ?? (item ? ['apu', 'especificaciones'] : TODAS_LAS_TAREAS);
  const [tarea, setTarea] = useState<TareaIa>(ofrecidas.includes(tareaInicial) ? tareaInicial : ofrecidas[0]);
  const cfg = TAREAS[tarea];
  const [sugerencias, setSugerencias] = useState<SugerenciaCronograma[]>([]);
  const [saldo, setSaldo] = useState<SaldoIa | null>(null);
  const [consent, setConsent] = useState<ConsentimientoIa | null>(null);
  const [propuestas, setPropuestas] = useState<PropuestaIa[]>([]);
  const [texto, setTexto] = useState(textoInicial ?? (item ? textoParaItem(item, tarea) : ''));
  const [nivel, setNivel] = useState<NivelElegido>(nivelGuardado);
  const elegirNivel = (n: NivelElegido) => { setNivel(n); guardarNivel(n); };
  const [estimacion, setEstimacion] = useState<EstimacionIa | null>(null);
  const [trabajando, setTrabajando] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const conversacion = conversaciones[tarea];
  const olvidar = () => setConversaciones((c) => ({ ...c, [tarea]: undefined }));
  const [error, setError] = useState('');
  const [acepto, setAcepto] = useState(false);

  const cargar = useCallback(async () => {
    try {
      const [s, c, p] = await Promise.all([api.iaSaldo(), api.iaConsentimiento(), api.iaPropuestas(proyecto.id)]);
      setSaldo(s); setConsent(c); setPropuestas(p);
      setNivel((n) => (s.niveles.length === 0 || nivelDisponible(s.niveles, n) ? n : 'auto'));  // si el nivel que usaba se apagó, vuelve al automático
    } catch (e) { setError(mensajeDe(e)); }
  }, [proyecto.id]);
  useEffect(() => { void cargar(); }, [cargar]);
  useEffect(() => {
    const cerrar = (e: KeyboardEvent) => { if (e.key === 'Escape') onCerrar(); };
    window.addEventListener('keydown', cerrar);
    return () => window.removeEventListener('keydown', cerrar);
  }, [onCerrar]);

  const listo = !!saldo?.ia_disponible && !!consent?.aceptado && consent.nivel_acceso >= (cfg.bibliotecas ? 2 : 1) && (consent.permite_propuestas || !cfg.propone) && !consent.proyectos_excluidos.includes(proyecto.id);
  useEffect(() => {
    if (!listo || !saldo || !nivelDisponible(saldo.niveles, nivel)) { setEstimacion(null); return; }
    let vivo = true;
    const t = window.setTimeout(() => { api.iaEstimar(nivel, Math.min(texto.length, 49_000), tarea, conversacion?.sesionId).then((e) => { if (vivo) setEstimacion(e); }).catch(() => { if (vivo) setEstimacion(null); }); }, 400);
    return () => { vivo = false; window.clearTimeout(t); };
  }, [listo, nivel, texto.length, saldo?.niveles, tarea, conversacion?.sesionId]);

  async function activar(minimo: 1 | 2 = cfg.bibliotecas ? 2 : 1) {
    if (!consent) return;
    setOcupado(true); setError('');
    try {
      setConsent(await api.iaFijarConsentimiento({ aceptar: true, nivel_acceso: Math.max(minimo, consent.nivel_acceso) as 1 | 2, proyectos_excluidos: consent.proyectos_excluidos, permite_propuestas: cfg.propone ? true : consent.permite_propuestas }));
    } catch (e) { setError(mensajeDe(e)); } finally { setOcupado(false); }
  }

  async function pedir() {
    const t = texto.trim();
    if (!t || trabajando) return;
    setTrabajando(true); setError(''); setSugerencias([]);
    try {
      const r = await api.iaChat({ mensaje: t, sesion_id: conversacion?.sesionId ?? null, proyecto_id: conversacion ? null : proyecto.id, nivel, agente: tarea });
      const turno: Turno = { pedido: t, respuesta: r.respuesta, costo: r.creditos, nivel: r.nivel_usado ? nivelUsado(r.nivel_usado, !!r.automatico) : undefined };
      setConversaciones((c) => ({ ...c, [tarea]: { sesionId: r.sesion_id, turnos: [...(c[tarea]?.turnos ?? []), turno] } }));
      setSugerencias(r.sugerencias ?? []);
      setSaldo((s) => (s ? { ...s, saldo: r.saldo } : s));
      setTexto('');
    } catch (e) {
      if (mensajeDe(e).includes('No existe esa conversación')) olvidar();  // la borraron desde el chat: el siguiente envío empieza otra
      setError(mensajeDe(e));
    } finally {
      setTrabajando(false);
      void cargar(); // aunque falle a mitad, lo que ya quedó propuesto se puede revisar
    }
  }

  async function sobrePropuesta(accion: (id: number) => Promise<PropuestaIa>, p: PropuestaIa, cambiaProyecto: boolean) {
    setOcupado(true); setError('');
    try {
      await accion(p.id);
      if (cambiaProyecto) onActualizar(await api.obtener(proyecto.id));
    } catch (e) { setError(mensajeDe(e)); } finally { setOcupado(false); void cargar(); }
  }

  const pendientes = propuestas.filter((p) => p.estado === 'pendiente');
  const anteriores = propuestas.filter((p) => p.estado !== 'pendiente').slice(0, 8);

  return (
    <div className="ia-panel-fondo" onMouseDown={(e) => { if (e.target === e.currentTarget) onCerrar(); }}>
      <aside className="ia-panel" role="dialog" aria-modal="true" aria-labelledby="t-agente-ia">
        <header>
          <div>
            <h3 id="t-agente-ia">Agente IA</h3>
            <p className="tenue">Proyecto «{proyecto.nombre}»{item ? `, ítem ${item.numero}` : ''}. La IA propone; tú decides.</p>
          </div>
          <div className="ia-panel-cab-der">
            {saldo && <span className="ia-chip-saldo" title="Tu saldo de créditos"><span className="tenue">Saldo</span> <strong>{creditos(saldo.saldo)}</strong></span>}
            <button type="button" className="boton chico" onClick={onCerrar} aria-label="Cerrar">✕</button>
          </div>
        </header>

        <div className="ia-tareas" role="tablist" aria-label="Qué quieres hacer con la IA">
          {ofrecidas.length > 1 && ofrecidas.map((t) => (
            <button key={t} type="button" role="tab" aria-selected={tarea === t} className={`boton chico${tarea === t ? ' primario' : ''}`} disabled={trabajando}
                    onClick={() => { setTarea(t); setSugerencias([]); setTexto(item ? textoParaItem(item, t) : ''); }}>{TAREAS[t].pestana}</button>
          ))}
        </div>
        <p className="tenue ia-panel-alt">{cfg.ayuda} También puedes hacerlo a mano, como siempre: la IA es opcional y no cambia nada hasta que apruebes su propuesta.</p>
        {error && <p className="mensaje error" role="alert">{error}</p>}
        {!saldo && !error && <p className="tenue" role="status">Cargando…</p>}

        {saldo && consent && !saldo.ia_disponible && <p className="mensaje error" role="status">La IA no está disponible por ahora. La administración debe activarla.</p>}

        {saldo?.ia_disponible && consent && consent.proyectos_excluidos.includes(proyecto.id) && (
          <p className="mensaje error" role="status">Excluiste este proyecto de la IA. Quítalo de la lista en Asistente → Privacidad y acceso.</p>
        )}

        {saldo?.ia_disponible && consent && !consent.proyectos_excluidos.includes(proyecto.id) && !listo && (
          <div className="ia-activar panel">
            <p><strong>Para trabajar con la IA necesito tu permiso.</strong> La IA verá {cfg.bibliotecas ? <><strong>todos tus proyectos y bibliotecas</strong> (los necesita para buscar APU y precios; puedes excluir proyectos en Asistente → Privacidad y acceso)</> : 'este proyecto'} (y lo que le escribas, enviado a Google Gemini){cfg.propone ? <> y podrá <em>proponer</em> cambios. Nunca los aplica sola.</> : <>. Aquí no cambia nada: solo calcula y te sugiere.</>}</p>
            {!consent.aceptado && (
              <label className="adm-check ia-acepto"><input type="checkbox" checked={acepto} onChange={(e) => setAcepto(e.target.checked)} />
                <span>Entiendo y acepto que mis mensajes y los datos del proyecto se envíen a Google para procesarlos.</span></label>
            )}
            <button type="button" className="boton primario" disabled={ocupado || (!consent.aceptado && !acepto)} onClick={() => void activar()}>{cfg.bibliotecas ? 'Permitir ver mis bibliotecas y proponer cambios' : cfg.propone ? 'Permitir que la IA proponga cambios' : 'Permitir que la IA vea este proyecto'}</button>
          </div>
        )}

        {conversacion?.turnos.map((m, i) => (
          <div key={i}>
            <div className="ia-msg yo"><span className="ia-msg-quien">Tú</span><div className="ia-msg-texto"><p>{m.pedido}</p></div></div>
            <div className="ia-msg ia" role="status">
              <span className="ia-msg-quien">IA</span>
              <div className="ia-msg-texto"><TextoAsistente texto={m.respuesta} /></div>
              <small className="tenue ia-msg-pie">{m.nivel && <>Nivel {m.nivel} · </>}Costó {creditos(m.costo)} créditos</small>
            </div>
          </div>
        ))}
        {conversacion && <button type="button" className="enlace" disabled={trabajando} onClick={() => { olvidar(); setSugerencias([]); }}>＋ Nueva conversación</button>}

        {listo && consent && tarea === 'calculo' && consent.nivel_acceso < 2 && (
          <p className="tenue">Para comparar o cambiar modelos la IA necesita ver tus bibliotecas y proyectos.{' '}
            <button type="button" className="enlace" disabled={ocupado} onClick={() => void activar(2)}>Permitirlo</button></p>
        )}

        {listo && saldo && (
          <div className="ia-pedir">
            <label>¿Qué quieres que haga?
              <textarea rows={3} maxLength={4000} value={texto} disabled={trabajando} onChange={(e) => setTexto(e.target.value)}
                        placeholder={cfg.placeholder} />
            </label>
            <BotonVoz disabled={trabajando || saldo.saldo <= 0} onTexto={(t) => setTexto((a) => (a ? `${a} ${t}` : t).slice(0, 4000))}
                      onSaldo={(n) => setSaldo((s) => (s ? { ...s, saldo: n } : s))} />
            <ul className="ia-ejemplos">{cfg.ejemplos.map((e) => <li key={e}><button type="button" className="boton chico" disabled={trabajando} onClick={() => setTexto(e)}>{e}</button></li>)}</ul>
            <div className="ia-opciones">
              <SelectorNivel valor={nivel} niveles={saldo.niveles} disabled={trabajando} onCambio={elegirNivel} />
              {estimacion && <span className="tenue ia-costo" title="Es el máximo que se aparta (varios pasos); lo normal es que cueste bastante menos y lo no usado se devuelve.">Cuesta hasta {creditos(estimacion.creditos_maximo)} créditos{estimacion.automatico && <> · nivel {NIVELES[estimacion.nivel].texto}</>}</span>}
              <button type="button" className="boton primario" disabled={trabajando || !texto.trim() || saldo.saldo <= 0} onClick={() => void pedir()}>{trabajando ? cfg.enCurso : cfg.boton}</button>
            </div>
            {saldo.saldo <= 0 && <p className="mensaje error" role="status">Te quedaste sin créditos. Pide una recarga a la administración.</p>}
            {trabajando && <p className="tenue" role="status">{cfg.esperando}</p>}
          </div>
        )}

        {sugerencias.length > 0 && (
          <section aria-label="Sugerencias de cronograma" className="ia-props">
            <h4>Sugerencias para probar</h4>
            {sugerencias.map((s) => (
              <article key={s.titulo} className="ia-prop panel">
                <h5>{s.titulo}</h5>
                {s.motivo && <p className="tenue">{s.motivo}</p>}
                <p>
                  {s.resultado.dias_calendario} días calendario ({s.resultado.dias_habiles} hábiles) · hasta {s.resultado.pico_personas} personas a la vez
                  {s.resultado.cumple_plazo === true && ' · cumple el plazo'}{s.resultado.cumple_plazo === false && ' · no cumple el plazo'}
                  {s.resultado.sin_programar > 0 && ` · ${s.resultado.sin_programar} ítems sin programar`}
                </p>
                <p className="tenue">{Object.entries(s.parametros).map(([k, v]) => `${k}: ${String(v)}`).join(' · ')}</p>
                {onSugerencia
                  ? <button type="button" className="boton primario" onClick={() => { onSugerencia(s); onCerrar(); }}>Probar en el cronograma</button>
                  : <p className="tenue">Abre la pestaña Cronograma para probar esta sugerencia.</p>}
              </article>
            ))}
          </section>
        )}

        {pendientes.length > 0 && (
          <section aria-label="Propuestas pendientes" className="ia-props">
            <h4>Para revisar</h4>
            {pendientes.map((p) => (
              <PropuestaTarjeta key={p.id} propuesta={p} ocupado={ocupado} onAplicar={(x) => void sobrePropuesta(api.iaAplicarPropuesta, x, true)}
                                onRechazar={(x) => void sobrePropuesta(api.iaRechazarPropuesta, x, false)} onDeshacer={(x) => void sobrePropuesta(api.iaDeshacerPropuesta, x, true)} />
            ))}
          </section>
        )}
        {anteriores.length > 0 && (
          <section aria-label="Propuestas anteriores" className="ia-props">
            <h4>Anteriores</h4>
            {anteriores.map((p) => (
              <PropuestaTarjeta key={p.id} propuesta={p} ocupado={ocupado} onAplicar={(x) => void sobrePropuesta(api.iaAplicarPropuesta, x, true)}
                                onRechazar={(x) => void sobrePropuesta(api.iaRechazarPropuesta, x, false)} onDeshacer={(x) => void sobrePropuesta(api.iaDeshacerPropuesta, x, true)} />
            ))}
          </section>
        )}
      </aside>
    </div>
  );
}
