import { useEffect, useRef, useState, type FormEvent } from 'react';
import { api, mensajeDe, type UsuarioActual } from '../api';
import logoClaro from '../assets/logo-claro.png';
import { enlaces } from '../ruta';
import { RecuperarClave } from './RecuperarClave';
import './acceso.css';

interface Props {
  onEntra: (u: UsuarioActual) => void; aviso?: string; modoInicial?: 'entrar' | 'crear';
  /** Dentro de la portada: solo la tarjeta de «Iniciar sesión» (sin fondo ni logo). Crear cuenta lleva a su página y recuperar la contraseña la abre `alRecuperar`. */
  incrustado?: boolean; alRecuperar?: (correo: string) => void;
}

const LARGO_CODIGO = 6;
const soloDigitos = (t: string) => t.replace(/\D/g, '').slice(0, LARGO_CODIGO);

/**
 * Inicio de sesión y creación de cuenta.
 * Crear una cuenta lleva dos pasos: (1) nombres, correo y contraseña, y (2) el código de 6 dígitos que llega a ese correo. La cuenta recién
 * existe al escribir el código bien; después la app pide el resto de los datos personales (`CompletarPerfil`).
 */
export function Acceso({ onEntra, aviso, modoInicial = 'entrar', incrustado = false, alRecuperar }: Props) {
  const [modo, setModo] = useState<'entrar' | 'crear' | 'recuperar'>(modoInicial);
  const [paso, setPaso] = useState<'cuenta' | 'codigo'>('cuenta');
  const [correo, setCorreo] = useState('');
  const [nombres, setNombres] = useState('');
  const [apellidos, setApellidos] = useState('');
  const [clave, setClave] = useState('');
  const [verClave, setVerClave] = useState(false);
  const [codigo, setCodigo] = useState('');
  const [venceMin, setVenceMin] = useState(10);
  const [espera, setEspera] = useState(0);   // segundos que faltan para poder pedir otro código
  const [info, setInfo] = useState('');
  const [error, setError] = useState('');
  const [enviando, setEnviando] = useState(false);
  const campoCodigo = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (espera <= 0) return;
    const t = setTimeout(() => setEspera((e) => e - 1), 1000);
    return () => clearTimeout(t);
  }, [espera]);

  useEffect(() => { if (paso === 'codigo') campoCodigo.current?.focus(); }, [paso]);

  function irAlCodigo(vence: number, reenviarEn: number, mensaje: string) {
    setVenceMin(Math.max(1, Math.round(vence / 60)));
    setEspera(reenviarEn);
    setInfo(mensaje);
    setCodigo('');
    setPaso('codigo');
  }

  async function enviar(e: FormEvent) {
    e.preventDefault();
    setError('');
    setInfo('');
    setEnviando(true);
    try {
      if (modo === 'entrar') {
        onEntra(await api.login(correo, clave));
      } else {
        const r = await api.solicitarRegistro({ correo: correo.trim(), nombres, apellidos, clave });
        irAlCodigo(r.vence_en_seg, r.reenviar_en_seg, '');
      }
    } catch (err) {
      setError(mensajeDe(err));
    } finally {
      setEnviando(false);
    }
  }

  async function verificar(valor: string) {
    if (enviando || valor.length !== LARGO_CODIGO) return;
    setError('');
    setInfo('');
    setEnviando(true);
    try {
      onEntra(await api.verificarRegistro(correo.trim(), valor));
    } catch (err) {
      setError(mensajeDe(err));
      setCodigo('');
      campoCodigo.current?.focus();
    } finally {
      setEnviando(false);
    }
  }

  async function reenviar() {
    setError('');
    setInfo('');
    setEnviando(true);
    try {
      const r = await api.reenviarCodigo(correo.trim());
      irAlCodigo(r.vence_en_seg, r.reenviar_en_seg, 'Te enviamos un código nuevo. El anterior ya no sirve.');
    } catch (err) {
      setError(mensajeDe(err));
    } finally {
      setEnviando(false);
    }
  }

  /** Para quien cerró la pestaña después de pedir el código: puede seguir sin volver a llenar todo. */
  function yaTengoUnCodigo() {
    if (!correo.trim()) { setError('Escribe primero el correo al que te llegó el código.'); return; }
    setError('');
    setVenceMin(10);
    setInfo('');
    setCodigo('');
    setPaso('codigo');
  }

  const cambiarModo = () => { setModo(modo === 'entrar' ? 'crear' : 'entrar'); setPaso('cuenta'); setError(''); setInfo(''); };
  if (modo === 'recuperar') return <RecuperarClave correoInicial={correo} onEntra={onEntra} alVolver={() => { setModo('entrar'); setError(''); setInfo(''); }} />;
  const enCodigo = modo === 'crear' && paso === 'codigo';

  const titulo = modo === 'entrar' ? 'Iniciar sesión' : enCodigo ? 'Revisa tu correo' : 'Crear cuenta';
  const Raiz = incrustado ? 'section' : 'main';
  const tarjeta = (
      <Raiz className={incrustado ? 'acceso-tarjeta acceso-incrustado' : 'acceso-tarjeta'} id={incrustado ? 'acceso-rapido' : undefined} aria-label={incrustado ? 'Iniciar sesión' : undefined}>
        {!incrustado && <img className="acceso-logo" src={logoClaro} alt="RinoCost: presupuesta, planifica, ahorra" width={260} />}
        {incrustado ? <h2>{titulo}</h2> : <h1>{titulo}</h1>}
        {aviso && !error && !enCodigo && <p className="acceso-aviso" role="status">{aviso}</p>}

        {enCodigo ? (
          <section className="acceso-codigo">
            <p className="acceso-explica">Te enviamos un código de {LARGO_CODIGO} dígitos a <strong>{correo.trim()}</strong>. Escríbelo aquí para crear tu cuenta; vence en {venceMin} minutos.</p>
            {info && <p className="acceso-info" role="status">{info}</p>}
            <input ref={campoCodigo} className="acceso-codigo-campo" type="text" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]*" maxLength={LARGO_CODIGO + 3}
                   placeholder="000000" value={codigo} disabled={enviando} aria-label="Código de verificación"
                   onChange={(e) => { const v = soloDigitos(e.target.value); setCodigo(v); if (v.length === LARGO_CODIGO) void verificar(v); }} />
            {error && <p className="acceso-error" role="alert">{error}</p>}
            <button type="button" className="boton primario" disabled={enviando || codigo.length !== LARGO_CODIGO} onClick={() => void verificar(codigo)}>
              {enviando ? 'Verificando…' : 'Verificar y crear cuenta'}
            </button>
            <div className="acceso-acciones-codigo">
              <button type="button" className="acceso-cambio" disabled={enviando || espera > 0} onClick={() => void reenviar()}>
                {espera > 0 ? `Reenviar código en ${espera} s` : 'Reenviar código'}
              </button>
              <button type="button" className="acceso-cambio" disabled={enviando} onClick={() => { setPaso('cuenta'); setError(''); setInfo(''); }}>Cambiar el correo</button>
            </div>
            <p className="acceso-ayuda centrado">¿No lo ves? Revisa la carpeta de spam o correo no deseado.</p>
          </section>
        ) : (
          <form onSubmit={enviar} noValidate>
            {modo === 'crear' && (
              <div className="acceso-cuadricula">
                <label>Nombres
                  <input type="text" autoComplete="given-name" value={nombres} maxLength={80} required onChange={(e) => setNombres(e.target.value)} />
                </label>
                <label>Apellidos
                  <input type="text" autoComplete="family-name" value={apellidos} maxLength={80} required onChange={(e) => setApellidos(e.target.value)} />
                </label>
              </div>
            )}
            <label>Correo
              <input type="email" autoComplete="email" inputMode="email" value={correo} maxLength={254} required onChange={(e) => setCorreo(e.target.value)} />
              {modo === 'crear' && <span className="acceso-ayuda">Te enviaremos un código para confirmar que es tuyo.</span>}
            </label>
            <label>Contraseña
              <div className="clave-fila">
                <input type={verClave ? 'text' : 'password'} autoComplete={modo === 'entrar' ? 'current-password' : 'new-password'} value={clave} maxLength={128} required
                       onChange={(e) => setClave(e.target.value)} />
                <button type="button" className="clave-ver" aria-pressed={verClave} onClick={() => setVerClave((v) => !v)}>{verClave ? 'Ocultar' : 'Mostrar'}</button>
              </div>
              {modo === 'crear' && <span className="acceso-ayuda">Al menos 8 caracteres.</span>}
            </label>
            {error && <p className="acceso-error" role="alert">{error}</p>}
            <button type="submit" className="boton primario" disabled={enviando || !correo || !clave || (modo === 'crear' && (!nombres.trim() || !apellidos.trim()))}>
              {enviando ? 'Un momento…' : modo === 'entrar' ? 'Entrar' : 'Continuar'}
            </button>
            {modo === 'crear' && <button type="button" className="acceso-cambio" onClick={yaTengoUnCodigo}>Ya tengo un código</button>}
            {modo === 'entrar' && <button type="button" className="acceso-cambio" onClick={() => { setError(''); if (alRecuperar) alRecuperar(correo); else setModo('recuperar'); }}>¿Olvidaste tu contraseña?</button>}
          </form>
        )}

        {!enCodigo && (incrustado
          ? <a className="acceso-cambio" href={enlaces.registro}>¿No tienes cuenta? Créala</a>
          : (
            <button type="button" className="acceso-cambio" onClick={cambiarModo}>
              {modo === 'entrar' ? '¿No tienes cuenta? Créala' : '¿Ya tienes cuenta? Inicia sesión'}
            </button>
          ))}
      </Raiz>
  );
  return incrustado ? tarjeta : <div className="acceso-fondo">{tarjeta}</div>;
}
