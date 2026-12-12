import { useEffect, useRef, useState } from 'react';
import { api, mensajeDe } from '../api';
import type { MotivoReporte } from '../tiposComunidad';
import './comunidad.css';
import './cmx.css';

const MOTIVOS: { id: MotivoReporte; texto: string; ayuda: string }[] = [
  { id: 'spam', texto: 'Publicidad o spam', ayuda: 'Promociona algo ajeno a la obra o repite enlaces.' },
  { id: 'ofensivo', texto: 'Contenido ofensivo o acoso', ayuda: 'Insultos, amenazas o trato abusivo.' },
  { id: 'suplantacion', texto: 'Se hace pasar por otra persona', ayuda: 'Usa un alias o foto para engañar.' },
  { id: 'datos_falsos', texto: 'Precios o datos engañosos', ayuda: 'Información inventada o claramente falsa.' },
  { id: 'derechos', texto: 'Material con derechos de autor', ayuda: 'Copió contenido que no es suyo.' },
  { id: 'otro', texto: 'Otro motivo', ayuda: 'Cuéntanos qué pasó.' },
];

export interface ObjetivoReporte {
  usuarioId: number;
  /** Cómo se la nombra en el diálogo (su alias o nombre público). */
  nombre: string;
  publicacionId?: number;
  comentarioId?: number;
  /** Un tema o una respuesta del foro (en vez de una publicación o un comentario). */
  temaId?: number;
  respuestaId?: number;
  /** Qué se está reportando, para que quede claro: «su comentario», «su publicación “X”». */
  contexto?: string;
}

/** Ventana para quejarse de una persona (opcionalmente por una publicación o un comentario). La persona reportada nunca sabe quién fue. */
export function DialogoReporte({ objetivo, onCerrar }: { objetivo: ObjetivoReporte; onCerrar: () => void }) {
  const [motivo, setMotivo] = useState<MotivoReporte | ''>('');
  const [detalle, setDetalle] = useState('');
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  const [listo, setListo] = useState('');
  const primero = useRef<HTMLInputElement>(null);

  useEffect(() => {
    primero.current?.focus();
    const alTeclear = (e: KeyboardEvent) => { if (e.key === 'Escape') onCerrar(); };
    window.addEventListener('keydown', alTeclear);
    return () => window.removeEventListener('keydown', alTeclear);
  }, [onCerrar]);

  const necesitaDetalle = motivo === 'otro';
  const valido = motivo !== '' && (!necesitaDetalle || detalle.trim().length >= 10);

  async function enviar() {
    if (!motivo) return;
    setOcupado(true); setError('');
    try {
      const r = (objetivo.temaId !== undefined || objetivo.respuestaId !== undefined)
        ? await api.foroReportar({ motivo, detalle: detalle.trim() || undefined, tema_id: objetivo.temaId, respuesta_id: objetivo.respuestaId })
        : await api.comunidadReportar({ usuario_id: objetivo.usuarioId, motivo, detalle: detalle.trim() || undefined, publicacion_id: objetivo.publicacionId, comentario_id: objetivo.comentarioId });
      setListo(r.mensaje);
    } catch (e) { setError(mensajeDe(e)); } finally { setOcupado(false); }
  }

  return (
    <div className="pub-fondo" onMouseDown={(e) => { if (e.target === e.currentTarget) onCerrar(); }}>
      <div className="panel pub-panel dlg-reporte" role="dialog" aria-modal="true" aria-labelledby="t-rep">
        {listo ? (
          <>
            <h4 id="t-rep">Reporte enviado</h4>
            <p role="status">{listo}</p>
            <div className="acciones"><button type="button" className="boton primario" onClick={onCerrar} autoFocus>Cerrar</button></div>
          </>
        ) : (
          <form onSubmit={(e) => { e.preventDefault(); if (valido) void enviar(); }}>
            <h4 id="t-rep">Reportar a {objetivo.nombre}</h4>
            <p className="tenue">{objetivo.contexto ? `Sobre ${objetivo.contexto}. ` : ''}Lo revisa el equipo de RinoCost. {objetivo.nombre} no sabrá que fuiste tú.</p>
            <fieldset className="form-pub-vis">
              <legend>¿Qué pasó?</legend>
              {MOTIVOS.map((m, i) => (
                <label key={m.id} className={motivo === m.id ? 'opcion-vis activa' : 'opcion-vis'}>
                  <input ref={i === 0 ? primero : undefined} type="radio" name="motivo" checked={motivo === m.id} onChange={() => setMotivo(m.id)} />
                  <span><strong>{m.texto}</strong><small>{m.ayuda}</small></span>
                </label>
              ))}
            </fieldset>
            <label className="campo-bloque">Detalles {necesitaDetalle ? <span className="tenue">(obligatorio, mínimo 10 letras)</span> : <span className="tenue">(opcional)</span>}
              <textarea className="campo" rows={3} maxLength={1000} value={detalle} onChange={(e) => setDetalle(e.target.value)} placeholder="Ayúdanos a entender: ¿qué viste y dónde?" />
            </label>
            {error && <p className="mensaje error" role="alert">{error}</p>}
            <div className="acciones">
              <button type="submit" className="boton primario" disabled={ocupado || !valido}>{ocupado ? 'Enviando…' : 'Enviar reporte'}</button>
              <button type="button" className="boton" onClick={onCerrar}>Cancelar</button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
