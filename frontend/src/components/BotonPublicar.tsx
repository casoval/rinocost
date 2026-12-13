import { useEffect, useState } from 'react';
import { api, mensajeDe } from '../api';
import { enlaces } from '../ruta';
import { publicacionDe, usePublicaciones } from '../publicaciones';
import type { TipoPublicacion } from '../tiposComunidad';
import { FormularioPublicacion, hoyISO } from './FormularioPublicacion';
import './comunidad.css';

interface Props {
  tipo: TipoPublicacion;
  objetoId: number;
  tituloInicial: string;
  descripcionInicial?: string | null;
  onMensaje: (texto: string, error?: boolean) => void;
  /** Versión de enlace, para filas de tabla. */
  chico?: boolean;
}

const VIS: Record<string, string> = { publica: 'Pública', usuarios: 'Compartida', privada: 'Privada' };

/** «Publicar en la comunidad» para una biblioteca, plantilla o proyecto propios; si ya está publicada, lleva a su publicación. */
export function BotonPublicar({ tipo, objetoId, tituloInicial, descripcionInicial, onMensaje, chico }: Props) {
  const { mias, recargar } = usePublicaciones();
  const [abierto, setAbierto] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const publicada = publicacionDe(mias, tipo, objetoId);
  useEffect(() => {   // Escape cierra la ventana
    if (!abierto) return;
    const alTeclear = (e: KeyboardEvent) => { if (e.key === 'Escape') setAbierto(false); };
    window.addEventListener('keydown', alTeclear);
    return () => window.removeEventListener('keydown', alTeclear);
  }, [abierto]);

  if (publicada) {
    return (
      <span className="pub-estado">
        <a className={chico ? 'enlace' : 'boton'} href={enlaces.publicacion(publicada.id)} title="Ver, editar quién la ve, o quitarla de la comunidad">
          {chico ? 'Publicado' : 'Publicada'} · {publicada.estado === 'retirada' ? 'Retirada' : VIS[publicada.visibilidad]}
        </a>
      </span>
    );
  }
  return (
    <>
      <button type="button" className={chico ? 'enlace' : 'boton'} aria-expanded={abierto} onClick={() => setAbierto((a) => !a)}>{chico ? 'Publicar' : 'Publicar en la comunidad'}</button>
      {abierto && (
        <div className="pub-fondo" onMouseDown={(e) => { if (e.target === e.currentTarget) setAbierto(false); }}>
        <div className="panel pub-panel" role="dialog" aria-modal="true" aria-label={`Publicar «${tituloInicial}»`}>
          <h4>Publicar «{tituloInicial}»</h4>
          <p className="tenue">Se publica una ficha con lo que tienes ahora. Quien la lleve a su cuenta recibe una <strong>copia</strong>: no podrá cambiar la tuya.</p>
          <FormularioPublicacion
            tipo={tipo} objetoId={objetoId}
            inicial={{ titulo: tituloInicial, descripcion: descripcionInicial ?? '', visibilidad: 'publica', comentarios_habilitados: true, correos: [], precios_ciudad: '', precios_moneda: 'BOB', precios_fecha: hoyISO() }}
            textoBoton="Publicar" ocupado={ocupado} onCancelar={() => setAbierto(false)}
            onGuardar={async (v) => {
              setOcupado(true);
              try {
                const p = await api.comunidadPublicar({ tipo, objeto_id: objetoId, titulo: v.titulo.trim(), descripcion: v.descripcion.trim() || undefined,
                  visibilidad: v.visibilidad, comentarios_habilitados: v.comentarios_habilitados, correos: v.correos,
                  precios_ciudad: v.precios_ciudad.trim() || undefined, precios_moneda: v.precios_moneda || undefined, precios_fecha: v.precios_fecha || undefined, item_ids: v.item_ids ?? undefined });
                await recargar();
                setAbierto(false);
                onMensaje(`«${p.titulo}» ya está publicada. Puedes verla y administrarla en Comunidad → Mis publicaciones.`);
              } catch (e) {
                onMensaje(mensajeDe(e), true);
              } finally {
                setOcupado(false);
              }
            }} />
        </div>
        </div>
      )}
    </>
  );
}
