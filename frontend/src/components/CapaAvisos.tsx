import { useEffect, useRef, useState, type FormEvent } from 'react';
import { cerrarAviso, resolverDialogo, useAvisos, type Aviso, type Dialogo } from '../avisos';
import './avisos.css';

type ConPopover = HTMLElement & { showPopover?: () => void; hidePopover?: () => void };

/** Pone el elemento en la «capa superior» del navegador: así se ve ENCIMA de cualquier ventana (<dialog>) que esté abierta.
 *  (Sin esto, un aviso con position:fixed quedaría tapado por la ventana modal.) Si el navegador no lo admite, el CSS ya lo deja visible. */
export function subirACapaSuperior(el: HTMLElement | null): void {
  const e = el as ConPopover | null;
  if (!e?.showPopover) return;
  try {
    if (e.matches(':popover-open')) e.hidePopover?.();
    e.showPopover();
  } catch { /* ya estaba abierto, o el navegador no lo admite */ }
}
export function bajarDeCapaSuperior(el: HTMLElement | null): void {
  const e = el as ConPopover | null;
  try { if (e?.hidePopover && e.matches(':popover-open')) e.hidePopover(); } catch { /* nada que cerrar */ }
}

const Icono = ({ tipo }: { tipo: 'ok' | 'error' | 'info' | 'aviso' | 'pregunta' | 'lapiz' }) => (
  <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
    {tipo === 'ok' && <path d="M5 12.5l4.2 4.2L19 7" />}
    {tipo === 'error' && <><circle cx="12" cy="12" r="9" /><path d="M12 7.5v5.5M12 16.4v.1" /></>}
    {tipo === 'info' && <><circle cx="12" cy="12" r="9" /><path d="M12 11v5.5M12 7.6v.1" /></>}
    {tipo === 'aviso' && <><path d="M12 3.8l9 15.7H3z" /><path d="M12 10v4.4M12 17.2v.1" /></>}
    {tipo === 'pregunta' && <><circle cx="12" cy="12" r="9" /><path d="M9.6 9.6a2.5 2.5 0 114 2c-.9.6-1.6 1.1-1.6 2.2M12 17v.1" /></>}
    {tipo === 'lapiz' && <path d="M4 20l1-4.2L16.4 4.4a1.8 1.8 0 012.6 0l.6.6a1.8 1.8 0 010 2.6L8.2 19 4 20zM14.5 6.3l3.2 3.2" />}
  </svg>
);

function Tostada({ a }: { a: Aviso }) {
  const [pausa, setPausa] = useState(false);
  const resta = useRef(a.duracion);
  useEffect(() => {
    if (a.duracion === 0 || pausa) return;
    const inicio = Date.now();
    const t = window.setTimeout(() => cerrarAviso(a.id), Math.max(resta.current, 400));
    return () => { window.clearTimeout(t); resta.current -= Date.now() - inicio; };
  }, [pausa, a.id, a.duracion]);
  return (
    <div className={`av-tostada ${a.tipo}${pausa ? ' en-pausa' : ''}`} role={a.tipo === 'error' ? 'alert' : 'status'}
      onMouseEnter={() => setPausa(true)} onMouseLeave={() => setPausa(false)} onFocus={() => setPausa(true)} onBlur={() => setPausa(false)}
      style={{ ['--av-dur' as string]: `${a.duracion}ms` }}>
      <span className="av-icono"><Icono tipo={a.tipo} /></span>
      <div className="av-texto">
        {a.titulo && <strong>{a.titulo}</strong>}
        <span>{a.texto}</span>
      </div>
      <button type="button" className="av-cerrar" aria-label="Cerrar el aviso" onClick={() => cerrarAviso(a.id)}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
      </button>
      {a.duracion > 0 && <i className="av-tiempo" aria-hidden="true" />}
    </div>
  );
}

function Cuadro({ d }: { d: Exclude<Dialogo, { clase: 'informe' }> }) {
  const ref = useRef<HTMLDialogElement>(null);
  const botonCancelar = useRef<HTMLButtonElement>(null);
  const botonAceptar = useRef<HTMLButtonElement>(null);
  const campo = useRef<HTMLInputElement & HTMLTextAreaElement>(null);
  const [texto, setTexto] = useState(d.clase === 'texto' ? d.valor ?? '' : '');
  const cancelar = () => resolverDialogo(d.id, d.clase === 'confirmar' ? false : null);

  useEffect(() => {
    const previo = document.activeElement as HTMLElement | null;
    const el = ref.current;
    if (el && !el.open) el.showModal();
    // El foco va a lo más seguro: «Cancelar» si lo que se pide destruye algo; el campo si se pide un texto; «Aceptar» en lo demás.
    if (d.clase === 'texto') { campo.current?.focus(); campo.current?.select(); }
    else if (d.peligro) botonCancelar.current?.focus();
    else botonAceptar.current?.focus();
    return () => { if (previo?.isConnected) previo.focus({ preventScroll: true }); };
  }, [d]);

  function enviar(e?: FormEvent) {
    e?.preventDefault();
    if (d.clase === 'confirmar') { resolverDialogo(d.id, true); return; }
    const limpio = texto.trim();
    if (!limpio && !d.opcional) return;
    resolverDialogo(d.id, limpio);
  }

  const peligro = d.clase === 'confirmar' && d.peligro;
  const titulo = d.titulo ?? (d.clase === 'confirmar' ? (peligro ? 'Confirma esta acción' : 'Antes de seguir') : '');
  const idT = `av-t-${d.id}`; const idM = `av-m-${d.id}`;
  const falta = d.clase === 'texto' && !d.opcional && !texto.trim();

  return (
    <dialog ref={ref} className={peligro ? 'av-dialogo peligro' : 'av-dialogo'} aria-labelledby={idT} aria-describedby={d.mensaje ? idM : undefined}
      onCancel={(e) => { e.preventDefault(); cancelar(); }}
      onClick={(e) => { if (e.target === ref.current) cancelar(); }}>
      <form onSubmit={enviar} className="av-forma">
        <div className="av-cabeza">
          <span className={peligro ? 'av-badge peligro' : 'av-badge'}><Icono tipo={peligro ? 'aviso' : d.clase === 'texto' ? 'lapiz' : 'pregunta'} /></span>
          <h2 id={idT}>{titulo}</h2>
        </div>
        {d.mensaje && <p className="av-mensaje" id={idM}>{d.mensaje}</p>}
        {d.clase === 'texto' && (
          <label className="av-campo">
            {d.etiqueta && <span>{d.etiqueta}</span>}
            {d.multilinea
              ? <textarea ref={campo} rows={3} value={texto} placeholder={d.ejemplo} onChange={(e) => setTexto(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) enviar(); }} />
              : <input ref={campo} type="text" value={texto} placeholder={d.ejemplo} onChange={(e) => setTexto(e.target.value)} autoComplete="off" enterKeyHint="done" />}
          </label>
        )}
        <div className="av-botones">
          <button type="button" ref={botonCancelar} className="boton" onClick={cancelar}>{d.clase === 'confirmar' ? d.cancelar ?? 'Cancelar' : 'Cancelar'}</button>
          <button type="submit" ref={botonAceptar} className={peligro ? 'boton primario peligro-fuerte' : 'boton primario'} disabled={falta}>
            {d.aceptar ?? (peligro ? 'Sí, continuar' : 'Aceptar')}
          </button>
        </div>
      </form>
    </dialog>
  );
}

const textoDelInforme = (d: Extract<Dialogo, { clase: 'informe' }>) =>
  [d.titulo, d.resumen, '', ...d.lineas.map((l, i) => `${i + 1}. ${l}`)].filter((x) => x !== undefined).join('\n');

/** Lista larga completa: se desplaza, y se puede copiar o descargar como .txt. */
function CuadroInforme({ d }: { d: Extract<Dialogo, { clase: 'informe' }> }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [copiado, setCopiado] = useState(false);
  const cerrar = () => resolverDialogo(d.id, null);
  useEffect(() => {
    const previo = document.activeElement as HTMLElement | null;
    const el = ref.current;
    if (el && !el.open) el.showModal();
    return () => { if (previo?.isConnected) previo.focus({ preventScroll: true }); };
  }, [d]);

  async function copiar() {
    const texto = textoDelInforme(d);
    try { await navigator.clipboard.writeText(texto); }
    catch {  // sin permiso del portapapeles: se selecciona el texto para copiarlo a mano
      const r = document.createRange(); const nodo = ref.current?.querySelector('.av-lista'); if (nodo) { r.selectNodeContents(nodo); const sel = window.getSelection(); sel?.removeAllRanges(); sel?.addRange(r); }
      return;
    }
    setCopiado(true); window.setTimeout(() => setCopiado(false), 2500);
  }
  function descargar() {
    const url = URL.createObjectURL(new Blob(['\ufeff' + textoDelInforme(d)], { type: 'text/plain;charset=utf-8' }));
    const a = document.createElement('a'); a.href = url; a.download = `${d.archivo ?? 'informe'}.txt`; a.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  const idT = `av-t-${d.id}`;
  return (
    <dialog ref={ref} className="av-dialogo av-informe" aria-labelledby={idT}
      onCancel={(e) => { e.preventDefault(); cerrar(); }} onClick={(e) => { if (e.target === ref.current) cerrar(); }}>
      <div className="av-forma">
        <div className="av-cabeza"><span className="av-badge"><Icono tipo="aviso" /></span><h2 id={idT}>{d.titulo}</h2></div>
        {d.resumen && <p className="av-mensaje">{d.resumen}</p>}
        <ol className="av-lista" tabIndex={0} aria-label={`${d.lineas.length} líneas`}>
          {d.lineas.map((l, i) => <li key={i}>{l}</li>)}
        </ol>
        <div className="av-botones">
          <button type="button" className="boton" onClick={() => void copiar()}>{copiado ? 'Copiado ✓' : 'Copiar todo'}</button>
          <button type="button" className="boton" onClick={descargar}>Descargar .txt</button>
          <button type="button" className="boton primario" onClick={cerrar} autoFocus>Cerrar</button>
        </div>
      </div>
    </dialog>
  );
}

/** Se monta una sola vez (en main.tsx) y dibuja todos los mensajes de la app: avisos y cuadros de diálogo. */
export function CapaAvisos() {
  const { avisos, dialogos } = useAvisos();
  const region = useRef<HTMLDivElement>(null);
  const hay = avisos.length > 0;
  const dialogoId = dialogos[0]?.id;

  // Los avisos se vuelven a subir a la capa superior cada vez que llega uno nuevo o se abre un cuadro: quedan siempre por encima.
  useEffect(() => {
    if (hay) subirACapaSuperior(region.current); else bajarDeCapaSuperior(region.current);
  }, [hay, avisos.length, dialogoId]);

  return (
    <>
      <div ref={region} className="av-region" {...({ popover: 'manual' } as object)} role="region" aria-label="Avisos">
        {avisos.map((a) => <Tostada key={a.id} a={a} />)}
      </div>
      {dialogos[0] && (dialogos[0].clase === 'informe'
        ? <CuadroInforme key={dialogos[0].id} d={dialogos[0]} />
        : <Cuadro key={dialogos[0].id} d={dialogos[0]} />)}
    </>
  );
}
