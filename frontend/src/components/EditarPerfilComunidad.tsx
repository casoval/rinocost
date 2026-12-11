import { useEffect, useRef, useState } from 'react';
import { api, mensajeDe } from '../api';
import { enlaces } from '../ruta';
import type { MiPerfilComunidad } from '../tiposComunidad';
import { Avatar } from './Avatar';
import { IconoPin } from './TarjetaPublicacion';
import './comunidad.css';
import './cmx.css';

/** Se dispara al guardar el perfil para que la cabecera de la comunidad actualice la foto y el nombre sin recargar. */
export const EVENTO_PERFIL = 'rinocost:perfil-comunidad';

const FORMATOS = ['image/jpeg', 'image/png', 'image/webp'];
const MAX_MB = 3;

/** Cómo me ven en la comunidad: alias, foto, ciudad y una línea sobre mí. Con vista previa de la tarjeta tal como la verán. */
export function EditarPerfilComunidad() {
  const [perfil, setPerfil] = useState<MiPerfilComunidad | null>(null);
  const [alias, setAlias] = useState('');
  const [bio, setBio] = useState('');
  const [ciudad, setCiudad] = useState('');
  const [ocupado, setOcupado] = useState(false);
  const [aviso, setAviso] = useState<{ texto: string; error?: boolean } | null>(null);
  const archivo = useRef<HTMLInputElement>(null);

  const aplicar = (p: MiPerfilComunidad) => { setPerfil(p); setAlias(p.alias ?? ''); setBio(p.bio ?? ''); setCiudad(p.ciudad ?? ''); };
  useEffect(() => { api.comunidadMiPerfil().then(aplicar).catch((e) => setAviso({ texto: mensajeDe(e), error: true })); }, []);
  const avisar = () => window.dispatchEvent(new Event(EVENTO_PERFIL));

  if (!perfil) return <section className="pantalla-com">{aviso ? <p className="mensaje error" role="alert">{aviso.texto}</p> : <p className="tenue" role="status">Cargando…</p>}</section>;

  const nombreVisible = alias.trim() || perfil.nombre_real;
  const cambios = alias.trim() !== (perfil.alias ?? '') || bio.trim() !== (perfil.bio ?? '') || ciudad.trim() !== (perfil.ciudad ?? '');

  async function guardar() {
    setOcupado(true); setAviso(null);
    try { aplicar(await api.comunidadGuardarPerfil({ alias: alias.trim(), bio: bio.trim(), ciudad: ciudad.trim() })); avisar(); setAviso({ texto: 'Perfil guardado.' }); }
    catch (e) { setAviso({ texto: mensajeDe(e), error: true }); } finally { setOcupado(false); }
  }

  async function elegirFoto(f: File | undefined) {
    if (!f) return;
    if (!FORMATOS.includes(f.type)) { setAviso({ texto: 'Usa una imagen JPG, PNG o WebP.', error: true }); return; }
    if (f.size > MAX_MB * 1024 * 1024) { setAviso({ texto: `La foto pesa demasiado: el máximo es ${MAX_MB} MB.`, error: true }); return; }
    setOcupado(true); setAviso(null);
    try { setPerfil(await api.comunidadSubirFoto(f)); avisar(); setAviso({ texto: 'Foto actualizada.' }); }
    catch (e) { setAviso({ texto: mensajeDe(e), error: true }); } finally { setOcupado(false); if (archivo.current) archivo.current.value = ''; }
  }

  async function quitarFoto() {
    setOcupado(true); setAviso(null);
    try { setPerfil(await api.comunidadQuitarFoto()); avisar(); setAviso({ texto: 'Foto quitada.' }); }
    catch (e) { setAviso({ texto: mensajeDe(e), error: true }); } finally { setOcupado(false); }
  }

  return (
    <section className="pantalla-com" aria-labelledby="t-miperfil">
      <p><a className="enlace-simple" href={enlaces.comunidad}>← Comunidad</a></p>
      <header className="cab-com"><div>
        <h2 id="t-miperfil">Mi perfil en la comunidad</h2>
        <p className="tenue">Así te presentas cuando publicas, comentas o calificas. Todo es opcional: si no eliges alias, se muestra tu nombre. Tu correo nunca se muestra.</p>
      </div></header>
      {aviso && <p className={aviso.error ? 'mensaje error' : 'mensaje'} role={aviso.error ? 'alert' : 'status'}>{aviso.texto}</p>}

      <div className="editar-perfil">
        <form className="panel form-perfil" onSubmit={(e) => { e.preventDefault(); void guardar(); }}>
          <div className="foto-fila">
            <Avatar nombre={nombreVisible} foto={perfil.foto} tamano={88} />
            <div className="foto-acciones">
              <input ref={archivo} type="file" accept={FORMATOS.join(',')} className="solo-lectores" id="in-foto" onChange={(e) => void elegirFoto(e.target.files?.[0])} />
              <label htmlFor="in-foto" className={ocupado ? 'boton deshabilitado' : 'boton'} role="button" tabIndex={0}
                     onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); archivo.current?.click(); } }}>{perfil.foto ? 'Cambiar foto' : 'Subir foto'}</label>
              {perfil.foto && <button type="button" className="boton" disabled={ocupado} onClick={() => void quitarFoto()}>Quitar foto</button>}
              <small className="tenue">JPG, PNG o WebP de hasta {MAX_MB} MB. Se recorta en cuadrado.</small>
            </div>
          </div>
          <label className="campo-bloque">Alias <span className="tenue">(cómo quieres aparecer)</span>
            <input className="campo" value={alias} maxLength={30} onChange={(e) => setAlias(e.target.value)} placeholder={perfil.nombre_real} autoComplete="off" />
            <small className="tenue">De 3 a 30 caracteres: letras, números, espacios, punto, guion o guion bajo. Es único: nadie más puede usar uno igual. Déjalo vacío para usar tu nombre.</small>
          </label>
          <label className="campo-bloque">Ciudad <span className="tenue">(dónde trabajas o de dónde son tus precios)</span>
            <input className="campo" value={ciudad} maxLength={120} onChange={(e) => setCiudad(e.target.value)} placeholder="Ej.: La Paz" />
            <small className="tenue">También se propone como ciudad de los precios cuando publicas algo nuevo.</small>
          </label>
          <label className="campo-bloque">Sobre mí <span className="tenue">(opcional)</span>
            <textarea className="campo" rows={3} maxLength={300} value={bio} onChange={(e) => setBio(e.target.value)} placeholder="Ej.: Ingeniera civil. Obras de vivienda y vías en el altiplano." />
            <small className="tenue">{bio.length}/300</small>
          </label>
          <div className="acciones">
            <button type="submit" className="boton primario" disabled={ocupado || !cambios}>{ocupado ? 'Guardando…' : 'Guardar cambios'}</button>
            {cambios && <button type="button" className="boton" disabled={ocupado} onClick={() => aplicar(perfil)}>Descartar</button>}
          </div>
        </form>

        <aside className="vista-previa" aria-label="Vista previa de tu perfil">
          <p className="tenue">Así te verán</p>
          <div className="panel previa-tarjeta">
            <Avatar nombre={nombreVisible} foto={perfil.foto} tamano={64} />
            <h3>{nombreVisible}</h3>
            {ciudad.trim() && <p className="chip-lugar"><IconoPin />{ciudad.trim()}</p>}
            <p className="previa-bio">{bio.trim() || 'Aquí va tu presentación.'}</p>
          </div>
          {!alias.trim() && <p className="tenue">Sin alias se muestra tu nombre real. Si prefieres mantenerlo privado, elige un alias.</p>}
        </aside>
      </div>
    </section>
  );
}
