import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { IconoC } from '../cintaContexto';
import type { VistaModulos } from '../vistaModulos';
import './barra-inferior.css';

export interface ModuloBarra {
  id: number;
  codigo: string;
  nombre: string;
  total: string;
  items: number;
  conPrecio: number;
  /** Ítems que cumplen la búsqueda actual (null si no se está buscando). */
  coincidencias: number | null;
}

interface Props {
  modulos: ModuloBarra[];
  vista: VistaModulos;
  onVista: (v: VistaModulos) => void;
  moduloActivo: number | null;
  /** Elegir un módulo: con pestañas lo muestra; en lista se desplaza hasta él. */
  onModulo: (id: number) => void;
  onNuevoModulo: () => void;
  onContraer: () => void;
  onExpandir: () => void;
  contraerHabilitado: boolean;
  expandirHabilitado: boolean;
  expandirAyuda: string;
  total: string;
  totalItems: number;
  itemsConPrecio: number;
  avisos: number;
  hayError: boolean;
  onAvisos?: () => void;
  referencial: string | null;
  siguientePaso: { titulo: string; detalle: string; ir: () => void } | null;
  esPlantilla: boolean;
}

const fmt = new Intl.NumberFormat('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const pct = new Intl.NumberFormat('es-BO', { minimumFractionDigits: 1, maximumFractionDigits: 1, signDisplay: 'exceptZero' });
const bs = (v: string) => fmt.format(Number(v));

function estadoModulo(m: ModuloBarra): 'ok' | 'parcial' | 'vacio' {
  if (m.items === 0) return 'vacio';
  return m.conPrecio === m.items ? 'ok' : 'parcial';
}
const TEXTO_ESTADO = { ok: 'todos con precio', parcial: 'con ítems sin precio', vacio: 'sin ítems' } as const;

/**
 * Barra inferior del proyecto (como la barra de hojas y de estado de Excel):
 * a la izquierda, cómo ver los módulos (lista o pestañas) y las pestañas de módulos;
 * a la derecha, lo importante del proyecto: avance, avisos, total.
 */
export function BarraInferior(p: Props) {
  const enPestanas = p.vista === 'pestanas';
  const tira = useRef<HTMLDivElement>(null);
  const caja = useRef<HTMLElement>(null);
  const filtro = useRef<HTMLInputElement>(null);
  const [lista, setLista] = useState(false);
  const [texto, setTexto] = useState('');
  const [puedeIzq, setPuedeIzq] = useState(false);
  const [puedeDer, setPuedeDer] = useState(false);

  // Reserva el espacio de la barra al pie del contenido mientras haya un proyecto abierto
  useEffect(() => {
    document.documentElement.dataset.barraInf = 'si';
    return () => { delete document.documentElement.dataset.barraInf; };
  }, []);

  function medirTira() {
    const t = tira.current;
    if (!t) return;
    setPuedeIzq(t.scrollLeft > 2);
    setPuedeDer(t.scrollLeft + t.clientWidth < t.scrollWidth - 2);
  }
  useEffect(() => {
    medirTira();
    const t = tira.current;
    if (!t || typeof ResizeObserver === 'undefined') return;
    const o = new ResizeObserver(medirTira);
    o.observe(t);
    return () => o.disconnect();
  }, [enPestanas, p.modulos.length]);

  // La pestaña elegida siempre queda a la vista, aunque haya muchas
  useEffect(() => {
    if (!enPestanas || p.moduloActivo == null) return;
    const el = tira.current?.querySelector<HTMLElement>(`[data-modulo="${p.moduloActivo}"]`);
    el?.scrollIntoView({ inline: 'nearest', block: 'nearest' });
  }, [enPestanas, p.moduloActivo, p.modulos.length]);

  // Lista de todos los módulos: se cierra al pulsar fuera o con Esc
  useEffect(() => {
    if (!lista) return;
    filtro.current?.focus();
    const fuera = (e: MouseEvent) => { if (!caja.current?.contains(e.target as Node)) setLista(false); };
    const tecla = (e: globalThis.KeyboardEvent) => { if (e.key === 'Escape') setLista(false); };
    document.addEventListener('mousedown', fuera);
    document.addEventListener('keydown', tecla);
    return () => { document.removeEventListener('mousedown', fuera); document.removeEventListener('keydown', tecla); };
  }, [lista]);

  const desplazar = (dx: number) => tira.current?.scrollBy({ left: dx, behavior: 'smooth' });

  function teclasTira(e: KeyboardEvent<HTMLDivElement>) {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key) || p.modulos.length === 0) return;
    e.preventDefault();
    const i = Math.max(0, p.modulos.findIndex((m) => m.id === p.moduloActivo));
    const j = e.key === 'Home' ? 0 : e.key === 'End' ? p.modulos.length - 1
      : Math.min(p.modulos.length - 1, Math.max(0, i + (e.key === 'ArrowRight' ? 1 : -1)));
    const id = p.modulos[j].id;
    p.onModulo(id);
    requestAnimationFrame(() => tira.current?.querySelector<HTMLElement>(`[data-modulo="${id}"]`)?.focus());
  }

  const q = texto.trim().toLowerCase();
  const visibles = q ? p.modulos.filter((m) => `${m.codigo} ${m.nombre}`.toLowerCase().includes(q)) : p.modulos;
  const activo = p.modulos.find((m) => m.id === p.moduloActivo) ?? null;
  const avance = p.totalItems > 0 ? Math.round((p.itemsConPrecio / p.totalItems) * 100) : 0;
  const completo = p.totalItems > 0 && p.itemsConPrecio === p.totalItems;
  const ref = p.referencial != null && Number(p.referencial) > 0 ? Number(p.referencial) : null;
  const difRef = ref != null ? ((Number(p.total) - ref) / ref) * 100 : null;

  return (
    <footer ref={caja} className="barra-inf" aria-label="Barra del proyecto">
      <div className="bi-izq">
        <div className="bi-vista" role="group" aria-label="Cómo ver los módulos">
          <button type="button" aria-pressed={!enPestanas} title="Todos los módulos, uno bajo otro" onClick={() => p.onVista('lista')}>
            <IconoC forma="lista" tam={15} /><span>Lista</span>
          </button>
          <button type="button" aria-pressed={enPestanas} title="Un módulo a la vez, elegido con pestañas" onClick={() => p.onVista('pestanas')}>
            <IconoC forma="pestanas" tam={15} /><span>Pestañas</span>
          </button>
        </div>
        {!enPestanas && (
          <>
        <button type="button" className="bi-btn" title="Contraer todo: cierra los módulos y los detalles abiertos" aria-label="Contraer todo"
                disabled={!p.contraerHabilitado} onClick={p.onContraer}><IconoC forma="plegar" tam={16} /></button>
        <button type="button" className="bi-btn" title={p.expandirAyuda} aria-label="Expandir todo"
                disabled={!p.expandirHabilitado} onClick={p.onExpandir}><IconoC forma="desplegar" tam={16} /></button>
          </>
        )}
        <button type="button" className={lista ? 'bi-btn bi-ir activo' : 'bi-btn bi-ir'} aria-expanded={lista} aria-haspopup="dialog"
                title="Ir a un módulo (útil cuando son muchos)" onClick={() => setLista((v) => !v)}>
          <IconoC forma="modulo" tam={16} /><span>{enPestanas ? p.modulos.length : 'Ir a módulo'}</span><IconoC forma="arriba" tam={13} />
        </button>
      </div>

      {enPestanas ? (
        <div className="bi-tabs">
          <button type="button" className="bi-flecha" aria-label="Pestañas anteriores" disabled={!puedeIzq} onClick={() => desplazar(-260)}><IconoC forma="izq" tam={15} /></button>
          <div ref={tira} className="bi-tira" role="tablist" aria-label="Módulos del presupuesto" onScroll={medirTira} onKeyDown={teclasTira}>
            {p.modulos.length === 0 && <span className="bi-vacio">Este proyecto aún no tiene módulos</span>}
            {p.modulos.map((m) => {
              const estado = estadoModulo(m);
              const sel = m.id === p.moduloActivo;
              return (
                <button key={m.id} type="button" role="tab" data-modulo={m.id} aria-selected={sel} tabIndex={sel ? 0 : -1}
                        className={['bi-tab', sel && 'activa', p.modulos.length > 0 && m.coincidencias === 0 && 'sin'].filter(Boolean).join(' ')}
                        title={`${m.codigo ? `${m.codigo} ` : ''}${m.nombre}\n${m.conPrecio} de ${m.items} ítems con precio (${TEXTO_ESTADO[estado]})\nBs ${bs(m.total)}`}
                        onClick={() => p.onModulo(m.id)}>
                  <span className={`bi-punto ${estado}`} aria-hidden="true" />
                  {m.codigo && <span className="bi-tab-cod">{m.codigo}</span>}
                  <span className="bi-tab-nom">{m.nombre}</span>
                  {m.coincidencias != null && <span className="bi-cuenta" aria-label={`${m.coincidencias} coincidencias`}>{m.coincidencias}</span>}
                </button>
              );
            })}
          </div>
          <button type="button" className="bi-flecha" aria-label="Pestañas siguientes" disabled={!puedeDer} onClick={() => desplazar(260)}><IconoC forma="der" tam={15} /></button>
          <button type="button" className="bi-flecha bi-mas" aria-label="Nuevo módulo" title="Nuevo módulo" onClick={p.onNuevoModulo}><IconoC forma="mas" tam={15} /></button>
        </div>
      ) : (
        <div className="bi-tabs bi-hueco">
          <button type="button" className="bi-nuevo" onClick={p.onNuevoModulo}><IconoC forma="mas" tam={14} /><span>Nuevo módulo</span></button>
        </div>
      )}

      <div className="bi-der">
        {!enPestanas && p.siguientePaso && (
          <button type="button" className="bi-paso" title={`${p.siguientePaso.titulo}: ${p.siguientePaso.detalle}`} onClick={p.siguientePaso.ir}>
            <span className="bi-etq">Siguiente</span><strong>{p.siguientePaso.titulo}</strong>
          </button>
        )}
        {!enPestanas && (<>
        <span className="bi-dato bi-conteo" title="Módulos e ítems del proyecto">
          <strong>{p.modulos.length}</strong> {p.modulos.length === 1 ? 'módulo' : 'módulos'}
          <i className="bi-sep" aria-hidden="true" />
          <strong>{p.totalItems}</strong> {p.totalItems === 1 ? 'ítem' : 'ítems'}
        </span>
        <span className="bi-dato bi-avance" title={`${p.itemsConPrecio} de ${p.totalItems} ítems ya tienen precio`}>
          <span className={completo ? 'bi-barra completo' : 'bi-barra'} role="img" aria-label={`${avance} % con precio`}><i style={{ width: `${avance}%` }} /></span>
          <strong>{avance}%</strong> con precio
        </span>
        </>)}
        {!enPestanas && p.avisos > 0 && p.onAvisos && (
          <button type="button" className={p.hayError ? 'bi-aviso error' : 'bi-aviso'} title="Ver los avisos del proyecto" onClick={p.onAvisos}>
            <IconoC forma="aviso" tam={14} /><strong>{p.avisos}</strong> {p.avisos === 1 ? 'aviso' : 'avisos'}
          </button>
        )}
        {!p.esPlantilla && ref != null && difRef != null && (
          <span className="bi-dato bi-ref" title={`Precio referencial: Bs ${fmt.format(ref)}`}>
            Referencial <strong className={difRef > 0 ? 'sobre' : undefined}>{pct.format(difRef)}%</strong>
          </span>
        )}
        {enPestanas && activo && (
          <span className="bi-dato bi-modulo" title={`Total del módulo ${activo.nombre}`}>
            Módulo <strong>Bs {bs(activo.total)}</strong>
          </span>
        )}
        <span className="bi-total" title="Total del proyecto">
          <span className="bi-etq">Total</span><strong>Bs {bs(p.total)}</strong>
        </span>
      </div>

      {lista && (
        <div className="bi-menu" role="dialog" aria-label="Todos los módulos">
          {p.modulos.length > 8 && (
            <input ref={filtro} type="search" value={texto} onChange={(e) => setTexto(e.target.value)} placeholder="Buscar módulo" aria-label="Buscar módulo" />
          )}
          <ul>
            {visibles.map((m) => {
              const estado = estadoModulo(m);
              return (
                <li key={m.id}>
                  <button type="button" className={m.id === p.moduloActivo && enPestanas ? 'activa' : undefined}
                          onClick={() => { p.onModulo(m.id); setLista(false); setTexto(''); }}>
                    <span className={`bi-punto ${estado}`} aria-hidden="true" />
                    <span className="bi-menu-nom">{m.codigo && <b>{m.codigo} </b>}{m.nombre}</span>
                    <span className="bi-menu-det">{m.conPrecio}/{m.items}</span>
                    <span className="bi-menu-tot">Bs {bs(m.total)}</span>
                  </button>
                </li>
              );
            })}
            {visibles.length === 0 && <li className="bi-menu-vacio">Ningún módulo coincide con «{texto}».</li>}
          </ul>
        </div>
      )}
    </footer>
  );
}
