import { useCinta } from '../cintaContexto';
import { useEffect, useRef, useState } from 'react';
import { api, mensajeDe, URL_LOGO } from '../api';
import type { EmpresaIn, EmpresaOut } from '../types';
import './configuracion.css';

const VACIA: EmpresaIn = {
  nombre: '', nit: '', direccion: '', ciudad: '', telefonos: [''], correo: '', sitio_web: '', eslogan: '',
  representante: '', cargo: '', registro_profesional: '',
};
const CLAVE_ANTIGUA = 'presupuestos.empresa';  // la versión anterior guardaba 4 datos solo en este navegador

type Texto = Exclude<keyof EmpresaIn, 'telefonos'>;

function aFormulario(e: EmpresaOut): EmpresaIn {
  const { tiene_logo: _, ...resto } = e;
  return { ...resto, telefonos: e.telefonos.length ? e.telefonos : [''] };
}

/** Datos de la empresa y del profesional responsable. Se guardan en el servidor y se usan en el encabezado, el pie, la marca de agua
 *  y la firma de los formularios B-1 y B-2 (PDF y Excel), según el diseño que elijas. */
export function Configuracion({ onIrADiseno }: { onIrADiseno?: () => void }) {
  const [e, setE] = useState<EmpresaIn>(VACIA);
  const [tieneLogo, setTieneLogo] = useState(false);
  const [versionLogo, setVersionLogo] = useState(0);
  const [cargado, setCargado] = useState(false);
  const [sucio, setSucio] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const [aviso, setAviso] = useState('');
  const [error, setError] = useState('');
  const archivo = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let vivo = true;
    api.empresa().then((r) => {
      if (!vivo) return;
      setTieneLogo(r.tiene_logo);
      let datos = aFormulario(r);
      // primera vez en el servidor: se ofrecen los datos que había en este navegador (hay que pulsar Guardar)
      if (!r.nombre && !r.direccion && !r.telefonos.length) {
        try {
          const viejo = JSON.parse(localStorage.getItem(CLAVE_ANTIGUA) ?? 'null') as Record<string, string> | null;
          if (viejo && (viejo.nombre || viejo.direccion || viejo.telefono || viejo.ciudad)) {
            datos = { ...datos, nombre: viejo.nombre ?? '', direccion: viejo.direccion ?? '', ciudad: viejo.ciudad ?? '', telefonos: [viejo.telefono ?? ''] };
            setSucio(true);
            setAviso('Cargamos los datos que tenías guardados en este navegador. Revisa y pulsa «Guardar» para conservarlos.');
          }
        } catch { /* sin datos antiguos */ }
      }
      setE(datos);
      setCargado(true);
    }).catch((x) => { if (vivo) { setError(mensajeDe(x)); setCargado(true); } });
    return () => { vivo = false; };
  }, []);

  const cambiar = (campo: Texto, valor: string) => { setE((a) => ({ ...a, [campo]: valor })); setSucio(true); setAviso(''); };
  const cambiarTel = (i: number, valor: string) => { setE((a) => ({ ...a, telefonos: a.telefonos.map((t, k) => (k === i ? valor : t)) })); setSucio(true); setAviso(''); };
  const agregarTel = () => { setE((a) => (a.telefonos.length >= 8 ? a : { ...a, telefonos: [...a.telefonos, ''] })); setSucio(true); };
  const quitarTel = (i: number) => { setE((a) => ({ ...a, telefonos: a.telefonos.length > 1 ? a.telefonos.filter((_, k) => k !== i) : [''] })); setSucio(true); };

  async function guardar(ev?: React.FormEvent) {
    ev?.preventDefault();
    try {
      setError(''); setOcupado(true);
      const r = await api.guardarEmpresa(e);
      setE(aFormulario(r)); setSucio(false);
      setAviso('Guardado. Los formularios nuevos ya usan estos datos.');
    } catch (x) { setError(mensajeDe(x)); setAviso(''); } finally { setOcupado(false); }
  }

  async function subir(f: File | undefined) {
    if (!f) return;
    try {
      setError(''); setOcupado(true);
      const r = await api.subirLogo(f);
      setTieneLogo(r.tiene_logo); setVersionLogo((v) => v + 1);
      setAviso('Logo guardado.');
    } catch (x) { setError(mensajeDe(x)); setAviso(''); } finally { setOcupado(false); if (archivo.current) archivo.current.value = ''; }
  }

  async function quitarLogo() {
    try {
      setError(''); setOcupado(true);
      const r = await api.borrarLogo();
      setTieneLogo(r.tiene_logo); setAviso('Logo quitado.');
    } catch (x) { setError(mensajeDe(x)); } finally { setOcupado(false); }
  }

  useCinta('configuracion', 1, [
    { titulo: 'Datos', comandos: [
      { id: 'guardar', titulo: 'Guardar', icono: 'guardar', destacado: true, deshabilitado: ocupado || !cargado || !sucio, ayuda: 'Guardar los datos de tu empresa', onClick: () => void guardar() },
      { id: 'telefono', titulo: 'Otro teléfono', icono: 'telefono', deshabilitado: e.telefonos.length >= 8, onClick: agregarTel },
    ] },
    { titulo: 'Logo', comandos: [
      { id: 'logo', titulo: tieneLogo ? 'Cambiar logo' : 'Subir logo', icono: 'imagen', deshabilitado: ocupado, onClick: () => archivo.current?.click() },
      { id: 'quitar-logo', titulo: 'Quitar logo', icono: 'papelera', peligro: true, deshabilitado: !tieneLogo || ocupado, onClick: () => void quitarLogo() },
    ] },
    ...(onIrADiseno ? [{ titulo: 'Ir a', comandos: [{ id: 'diseno', titulo: 'Diseño de formularios', icono: 'pincel' as const, onClick: onIrADiseno }] }] : []),
  ]);

  const campo = (k: Texto, titulo: string, ayuda?: string, tipo = 'text') => (
    <label key={k}>{titulo}
      <input type={tipo} value={e[k]} onChange={(ev) => cambiar(k, ev.target.value)} disabled={!cargado} />
      {ayuda && <span className="tenue">{ayuda}</span>}
    </label>
  );

  return (
    <section aria-labelledby="t-cfg" className="config">
      <header className="cabecera">
        <div>
          <h2 id="t-cfg">Configuración</h2>
          <p className="tenue">
            Los datos de tu empresa y del profesional responsable. Se imprimen en el encabezado, el pie, la marca de agua y la firma de los
            formularios B-1 y B-2, según el diseño que elijas.
            {onIrADiseno && <> <button type="button" className="boton chico" onClick={onIrADiseno}>Ir al diseño de formularios</button></>}
          </p>
        </div>
      </header>
      {error && <p className="mensaje error" role="alert">{error}</p>}
      {aviso && <p className="mensaje" role="status">{aviso}</p>}

      <form onSubmit={(ev) => void guardar(ev)}>
        <div className="config-rejilla">
          <fieldset className="panel config-bloque">
            <legend>Empresa</legend>
            {campo('nombre', 'Nombre o razón social')}
            {campo('nit', 'NIT')}
            {campo('direccion', 'Dirección')}
            {campo('ciudad', 'Ciudad y país')}
            {campo('eslogan', 'Eslogan o frase', 'Opcional. Se puede mostrar en el encabezado o el pie.')}
          </fieldset>

          <fieldset className="panel config-bloque">
            <legend>Contacto</legend>
            <div className="config-tels">
              <span className="config-etiqueta">Teléfonos y celulares</span>
              {e.telefonos.map((t, i) => (
                <div className="config-tel" key={i}>
                  <input value={t} onChange={(ev) => cambiarTel(i, ev.target.value)} placeholder="Ej.: 2-2441122 o 70712345" aria-label={`Teléfono ${i + 1}`} disabled={!cargado} />
                  <button type="button" className="boton chico" onClick={() => quitarTel(i)} aria-label={`Quitar teléfono ${i + 1}`}>✕</button>
                </div>
              ))}
              <button type="button" className="boton chico" onClick={agregarTel} disabled={e.telefonos.length >= 8}>+ Otro teléfono</button>
            </div>
            {campo('correo', 'Correo electrónico', undefined, 'email')}
            {campo('sitio_web', 'Sitio web')}
          </fieldset>

          <fieldset className="panel config-bloque">
            <legend>Profesional responsable</legend>
            {campo('representante', 'Nombre', 'Quien firma los formularios.')}
            {campo('cargo', 'Cargo o título', 'Ej.: Gerente propietario · Ingeniero civil')}
            {campo('registro_profesional', 'Registro profesional', 'Ej.: matrícula del Colegio de Ingenieros (CIB).')}
          </fieldset>

          <fieldset className="panel config-bloque config-logo">
            <legend>Logo</legend>
            <div className="config-logo-caja">
              {tieneLogo
                ? <img src={`${URL_LOGO}?v=${versionLogo}`} alt="Logo de la empresa" />
                : <span className="tenue">Todavía no subiste un logo.</span>}
            </div>
            <p className="tenue">PNG o JPG, hasta 1 MB y 4000 px por lado. Se ve mejor con fondo transparente (PNG).</p>
            <div className="config-logo-acciones">
              <label className="boton chico config-subir">
                {tieneLogo ? 'Cambiar logo' : 'Subir logo'}
                <input ref={archivo} type="file" accept="image/png,image/jpeg" onChange={(ev) => void subir(ev.target.files?.[0])} disabled={ocupado} hidden />
              </label>
              {tieneLogo && <button type="button" className="boton chico peligro" onClick={() => void quitarLogo()} disabled={ocupado}>Quitar logo</button>}
            </div>
            <p className="tenue">El logo se guarda al elegirlo; los demás datos, al pulsar «Guardar».</p>
          </fieldset>
        </div>
        <p>
          <button type="submit" className="boton primario" disabled={ocupado || !cargado || !sucio}>{ocupado ? 'Guardando…' : 'Guardar'}</button>
          {sucio && <span className="tenue"> Hay cambios sin guardar.</span>}
        </p>
      </form>
    </section>
  );
}
