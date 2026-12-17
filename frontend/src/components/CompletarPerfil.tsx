import { useEffect, useState, type FormEvent } from 'react';
import { api, mensajeDe, type OpcionesRegistro, type UsuarioActual } from '../api';
import { analizarTelefono } from '../telefono';
import { datosIniciales, fechaMaximaDeNacimiento, FECHA_MINIMA, pasoDelError, type Datos } from '../perfilForm';
import logoClaro from '../assets/logo-claro.png';
import { CampoFecha } from './CampoFecha';
import { CampoTelefono } from './CampoTelefono';
import { SelectorPais } from './SelectorPais';
import './acceso.css';

interface Props { usuario: UsuarioActual; alTerminar: (u: UsuarioActual) => void; alSalir: () => void }

/**
 * Datos personales que se piden una vez: nombres, nacimiento, país, celular, profesión, cómo supo de la aplicación y aceptar los términos.
 * Se muestra tras crear la cuenta y también a las cuentas anteriores que todavía no los tienen. Los límites reales los pone el servidor.
 */
export function CompletarPerfil({ usuario, alTerminar, alSalir }: Props) {
  const [opciones, setOpciones] = useState<OpcionesRegistro | null>(null);
  const [d, setD] = useState<Datos | null>(null);
  const [paso, setPaso] = useState<1 | 2>(1);
  const [error, setError] = useState('');
  const [errorCarga, setErrorCarga] = useState('');
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    let vivo = true;
    Promise.all([api.opcionesRegistro(), api.perfil()])
      .then(([o, p]) => { if (vivo) { setOpciones(o); setD(datosIniciales(p)); } })
      .catch((x) => { if (vivo) setErrorCarga(mensajeDe(x)); });
    return () => { vivo = false; };
  }, []);

  useEffect(() => { document.getElementById(paso === 1 ? 'perfil-nombres' : 'perfil-profesion')?.focus(); }, [paso, d === null]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (errorCarga) {
    return (
      <div className="acceso-fondo">
        <main className="acceso-tarjeta">
          <p className="acceso-error" role="alert">{errorCarga}</p>
          <button type="button" className="boton" onClick={() => window.location.reload()}>Reintentar</button>
          <button type="button" className="acceso-cambio" onClick={alSalir}>Cerrar sesión</button>
        </main>
      </div>
    );
  }
  if (!d || !opciones) return <div className="acceso-fondo" role="status" aria-live="polite"><p className="acceso-cargando">Cargando…</p></div>;

  const cambiar = (c: Partial<Datos>) => setD({ ...d, ...c });
  const maxNacimiento = fechaMaximaDeNacimiento(opciones.edad_minima);

  /** El primer problema del paso (o '' si está bien). El servidor vuelve a revisar todo. */
  function problema(n: 1 | 2): string {
    if (!d || !opciones) return '';
    if (n === 1) {
      if (!d.nombres.trim()) return 'Escribe tus nombres.';
      if (!d.apellidos.trim()) return 'Escribe tus apellidos.';
      if (!d.nacimiento) return 'Escribe tu fecha de nacimiento.';
      if (d.nacimiento < FECHA_MINIMA) return 'La fecha de nacimiento no es válida.';
      if (d.nacimiento > maxNacimiento) return `Tienes que ser mayor de ${opciones.edad_minima} años para crear una cuenta.`;
      if (!d.pais) return 'Elige tu país de residencia.';
      if (!analizarTelefono(d.telefono, d.telefonoPais)) return 'El número de celular no es válido para el país elegido.';
      return '';
    }
    if (!d.profesion) return 'Elige tu profesión.';
    if (d.profesion === 'otro' && !d.profesionOtro.trim()) return 'Cuéntanos cuál es tu profesión.';
    if (!d.comoSupo) return 'Cuéntanos cómo supiste de la aplicación.';
    if (d.comoSupo === 'otro' && !d.comoSupoDetalle.trim()) return 'Cuéntanos por qué medio supiste de la aplicación.';
    if (!d.terminos) return 'Para continuar tienes que aceptar los términos de uso y la política de privacidad.';
    return '';
  }

  async function enviar(e: FormEvent) {
    e.preventDefault();
    if (!d) return;
    const falla = problema(paso);
    if (falla) { setError(falla); return; }
    if (paso === 1) { setError(''); setPaso(2); return; }
    const falla1 = problema(1);
    if (falla1) { setError(falla1); setPaso(1); return; }
    const tel = analizarTelefono(d.telefono, d.telefonoPais)!;
    setError('');
    setEnviando(true);
    try {
      alTerminar(await api.guardarPerfil({
        nombres: d.nombres, apellidos: d.apellidos, pais: d.pais, ciudad: d.ciudad, telefono: tel.e164, telefono_pais: tel.pais, fecha_nacimiento: d.nacimiento,
        profesion: d.profesion, profesion_otro: d.profesionOtro, como_supo: d.comoSupo, como_supo_detalle: d.comoSupoDetalle, empresa: d.empresa,
        acepta_novedades: d.novedades, acepto_terminos: d.terminos,
      }));
    } catch (x) {
      const m = mensajeDe(x);
      setError(m);
      setPaso(pasoDelError(m));
    } finally {
      setEnviando(false);
    }
  }

  const nuevo = !usuario.perfil_completo && usuario.correo_verificado;   // acaba de verificar el correo (o es una cuenta antigua)
  const esOtroMedio = d.comoSupo === 'otro';

  return (
    <div className="acceso-fondo">
      <main className="acceso-tarjeta ancha">
        <img className="acceso-logo" src={logoClaro} alt="RinoCost: presupuesta, planifica, ahorra" width={220} />
        <h1>{nuevo ? 'Casi listo: cuéntanos de ti' : 'Completa tu perfil'}</h1>
        <p className="acceso-explica">Hola, {usuario.nombre.split(' ')[0]}. Solo te lo pedimos una vez. Tus datos no se muestran a otras personas.</p>
        <div className="perfil-progreso" role="group" aria-label={`Paso ${paso} de 2`}>
          <span>Paso {paso} de 2 · {paso === 1 ? 'Sobre ti' : 'Tu trabajo'}</span>
          <div className="perfil-barra" aria-hidden="true"><i style={{ width: paso === 1 ? '50%' : '100%' }} /></div>
        </div>

        <form onSubmit={enviar} noValidate>
          {paso === 1 ? (
            <>
              <div className="acceso-cuadricula">
                <label>Nombres
                  <input id="perfil-nombres" type="text" autoComplete="given-name" value={d.nombres} maxLength={80} onChange={(e) => cambiar({ nombres: e.target.value })} />
                </label>
                <label>Apellidos
                  <input type="text" autoComplete="family-name" value={d.apellidos} maxLength={80} onChange={(e) => cambiar({ apellidos: e.target.value })} />
                </label>
              </div>
              <div className="acceso-campo">
                <span className="acceso-campo-titulo">Fecha de nacimiento</span>
                <CampoFecha etiqueta="Fecha de nacimiento" valor={d.nacimiento} alCambiar={(v) => cambiar({ nacimiento: v })} min={FECHA_MINIMA} max={maxNacimiento}
                            vistaInicial={maxNacimiento} mensajeMax={`Tienes que ser mayor de ${opciones.edad_minima} años.`} />
                <span className="acceso-ayuda">Escríbela como día/mes/año o elígela en el calendario. Debes ser mayor de {opciones.edad_minima} años.</span>
              </div>
              <div className="acceso-cuadricula">
                <div className="acceso-campo">
                  <span className="acceso-campo-titulo">País de residencia</span>
                  <SelectorPais modo="nombre" etiqueta="País de residencia" valor={d.pais}
                                alElegir={(c) => cambiar({ pais: c, ...(d.telefono.trim() ? {} : { telefonoPais: c }) })} />
                </div>
                <label>
                  <span className="acceso-campo-titulo">Ciudad <span className="acceso-opcional">(opcional)</span></span>
                  <input type="text" autoComplete="address-level2" value={d.ciudad} maxLength={120} onChange={(e) => cambiar({ ciudad: e.target.value })} />
                </label>
              </div>
              <div className="acceso-campo">
                <span className="acceso-campo-titulo">Celular</span>
                <CampoTelefono pais={d.telefonoPais} numero={d.telefono} alCambiar={(pais, telefono) => cambiar({ telefonoPais: pais, telefono })} />
              </div>
            </>
          ) : (
            <>
              <label>Profesión u ocupación
                <select id="perfil-profesion" value={d.profesion} onChange={(e) => cambiar({ profesion: e.target.value })}>
                  <option value="">Elige una…</option>
                  {opciones.profesiones.map((o) => <option key={o.codigo} value={o.codigo}>{o.texto}</option>)}
                </select>
              </label>
              {d.profesion === 'otro' && (
                <label>¿Cuál es?
                  <input type="text" value={d.profesionOtro} maxLength={80} onChange={(e) => cambiar({ profesionOtro: e.target.value })} />
                </label>
              )}
              <label>
                <span className="acceso-campo-titulo">Empresa o institución <span className="acceso-opcional">(opcional)</span></span>
                <input type="text" autoComplete="organization" value={d.empresa} maxLength={120} onChange={(e) => cambiar({ empresa: e.target.value })} />
              </label>
              <label>¿Cómo supiste de RinoCost?
                <select value={d.comoSupo} onChange={(e) => cambiar({ comoSupo: e.target.value })}>
                  <option value="">Elige una…</option>
                  {opciones.como_supo.map((o) => <option key={o.codigo} value={o.codigo}>{o.texto}</option>)}
                </select>
              </label>
              {(esOtroMedio || d.comoSupo === 'recomendacion') && (
                <label>
                  <span className="acceso-campo-titulo">{esOtroMedio ? '¿Por qué medio?' : <>¿Quién te lo recomendó? <span className="acceso-opcional">(opcional)</span></>}</span>
                  <input type="text" value={d.comoSupoDetalle} maxLength={120} onChange={(e) => cambiar({ comoSupoDetalle: e.target.value })} />
                </label>
              )}
              <label className="acceso-casilla">
                <input type="checkbox" checked={d.novedades} onChange={(e) => cambiar({ novedades: e.target.checked })} />
                <span>Quiero recibir novedades y consejos de RinoCost por correo.</span>
              </label>
              <label className="acceso-casilla">
                <input type="checkbox" checked={d.terminos} onChange={(e) => cambiar({ terminos: e.target.checked })} />
                <span>Acepto los términos de uso y la política de privacidad.</span>
              </label>
            </>
          )}

          {error && <p className="acceso-error" role="alert">{error}</p>}
          <div className="perfil-botones">
            {paso === 2 && <button type="button" className="boton" disabled={enviando} onClick={() => { setError(''); setPaso(1); }}>Atrás</button>}
            <button type="submit" className="boton primario" disabled={enviando}>{enviando ? 'Guardando…' : paso === 1 ? 'Siguiente: tu trabajo' : 'Guardar y entrar'}</button>
          </div>
        </form>
        <button type="button" className="acceso-cambio" onClick={alSalir}>Cerrar sesión</button>
      </main>
    </div>
  );
}
