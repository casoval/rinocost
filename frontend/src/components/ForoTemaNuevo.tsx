import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import { enlaces, recordarDestino } from '../ruta';
import { useUsuarioOpcional } from '../sesion';
import type { CategoriaForo, ResumenForo } from '../tiposComunidad';
import './foro.css';

export const MAX_TITULO = 160;
export const MAX_TEXTO = 5000;

export interface DatosTema { categoria: CategoriaForo | ''; titulo: string; texto: string }

/** Formulario de un tema: sirve para abrir uno nuevo y para editar el propio. */
export function FormTema({ inicial, categorias, etiqueta, onGuardar, onCancelar }: {
  inicial: DatosTema; categorias: ResumenForo['categorias']; etiqueta: string;
  onGuardar: (d: DatosTema & { categoria: CategoriaForo }) => Promise<void>; onCancelar?: () => void;
}) {
  const [d, setD] = useState(inicial);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  const valido = d.categoria !== '' && d.titulo.trim().length >= 8 && d.texto.trim().length >= 10;
  const cat = categorias.find((c) => c.id === d.categoria);

  async function enviar() {
    if (!valido || d.categoria === '') return;
    setOcupado(true); setError('');
    try { await onGuardar({ ...d, categoria: d.categoria }); } catch (e) { setError(mensajeDe(e)); setOcupado(false); }
  }
  return (
    <form className="foro-form" onSubmit={(e) => { e.preventDefault(); void enviar(); }}>
      <label className="campo-bloque">Categoría
        <select className="campo" value={d.categoria} onChange={(e) => setD({ ...d, categoria: e.target.value as CategoriaForo })} required>
          <option value="" disabled>Elige de qué trata…</option>
          {categorias.map((c) => <option key={c.id} value={c.id}>{c.titulo}</option>)}
        </select>
        {cat && <small className="tenue">{cat.descripcion}</small>}
      </label>
      <label className="campo-bloque">Título
        <input className="campo" type="text" maxLength={MAX_TITULO} value={d.titulo} onChange={(e) => setD({ ...d, titulo: e.target.value })}
               placeholder="Una pregunta o idea concreta, p. ej. «¿Cuántos m² de contrapiso hace una cuadrilla al día?»" required />
        <small className="tenue">{d.titulo.length}/{MAX_TITULO} · mínimo 8 letras, sin enlaces</small>
      </label>
      <label className="campo-bloque">Mensaje
        <textarea className="campo" rows={9} maxLength={MAX_TEXTO} value={d.texto} onChange={(e) => setD({ ...d, texto: e.target.value })}
                  placeholder="Cuenta el contexto: ciudad, tipo de obra, qué probaste y qué dudas te quedan. Mientras más claro, mejores respuestas." required />
        <small className="tenue">{d.texto.length}/{MAX_TEXTO} · mínimo 10 letras</small>
      </label>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      <div className="acciones">
        <button type="submit" className="boton primario" disabled={ocupado || !valido}>{ocupado ? 'Guardando…' : etiqueta}</button>
        {onCancelar && <button type="button" className="boton" onClick={onCancelar} disabled={ocupado}>Cancelar</button>}
      </div>
    </form>
  );
}

/** Pantalla para abrir un tema nuevo (pide sesión: sin ella lleva a entrar y vuelve aquí). */
export function ForoTemaNuevo() {
  const usuario = useUsuarioOpcional();
  const [resumen, setResumen] = useState<ResumenForo | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { api.foroResumen().then(setResumen).catch((e) => setError(mensajeDe(e))); }, []);
  useEffect(() => { if (!usuario) { recordarDestino(); window.location.hash = enlaces.entrar; } }, [usuario]);
  if (!usuario) return null;
  return (
    <section className="pantalla-com foro-nuevo-pantalla" aria-labelledby="t-nuevo-tema">
      <p><a className="enlace" href={enlaces.foro}>← Volver al foro</a></p>
      <div className="panel">
        <h2 id="t-nuevo-tema">Abrir un tema nuevo</h2>
        <p className="tenue">Antes de preguntar, busca en el foro: puede que ya te hayan respondido. Sé amable, concreto y no publiques datos personales.</p>
        {error && <p className="mensaje error" role="alert">{error}</p>}
        {resumen && (
          <FormTema inicial={{ categoria: '', titulo: '', texto: '' }} categorias={resumen.categorias} etiqueta="Publicar tema" onCancelar={() => { window.location.hash = enlaces.foro; }}
                    onGuardar={async (d) => { const t = await api.foroAbrirTema(d); window.location.hash = enlaces.tema(t.id); }} />
        )}
      </div>
    </section>
  );
}
