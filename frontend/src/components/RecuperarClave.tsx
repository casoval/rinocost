import { useEffect, useRef, useState, type FormEvent } from 'react';
import { api, mensajeDe, type UsuarioActual } from '../api';
import logoClaro from '../assets/logo-claro.png';
import './acceso.css';

interface Props { correoInicial: string; onEntra: (u: UsuarioActual) => void; alVolver: () => void }

const LARGO_CODIGO = 6;
const soloDigitos = (t: string) => t.replace(/\D/g, '').slice(0, LARGO_CODIGO);

/**
 * «¿Olvidaste tu contraseña?». Dos pasos: (1) el correo de la cuenta y (2) el código de 6 dígitos que llega a ese correo más la contraseña nueva.
 * Al terminar queda la sesión abierta. Se dice siempre «si ese correo tiene una cuenta…»: el servidor responde igual exista o no, para que esta
 * pantalla no sirva para averiguar qué correos están registrados.
 */
export function RecuperarClave({ correoInicial, onEntra, alVolver }: Props) {
  const [paso, setPaso] = useState<'correo' | 'codigo'>('correo');
  const [correo, setCorreo] = useState(correoInicial);
  const [codigo, setCodigo] = useState('');
  const [clave, setClave] = useState('');
  const [verClave, setVerClave] = useState(false);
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

  async function pedirCodigo(mensaje: string) {
    setError('');
    setInfo('');
    setEnviando(true);
    try {
      const r = await api.solicitarRecuperacion(correo.trim());
      setVenceMin(Math.max(1, Math.round(r.vence_en_seg / 60)));
      setEspera(r.reenviar_en_seg);
      setInfo(mensaje);
      setCodigo('');
      setPaso('codigo');
    } catch (err) {
      setError(mensajeDe(err));
    } finally {
      setEnviando(false);
    }
  }

  async function cambiar(e: FormEvent) {
    e.preventDefault();
    if (enviando) return;
    setError('');
    setInfo('');
    setEnviando(true);
    try {
      onEntra(await api.restablecerClave(correo.trim(), codigo, clave));
    } catch (err) {
      setError(mensajeDe(err));
    } finally {
      setEnviando(false);
    }
  }

  /** Para quien ya pidió el código (o cerró la pestaña) y no quiere pedir otro. */
  function yaTengoUnCodigo() {
    if (!correo.trim()) { setError('Escribe primero el correo de tu cuenta.'); return; }
    setError('');
    setInfo('');
    setVenceMin(10);
    setCodigo('');
    setPaso('codigo');
  }

  return (
    <div className="acceso-fondo">
      <main className="acceso-tarjeta">
        <img className="acceso-logo" src={logoClaro} alt="RinoCost: presupuesta, planifica, ahorra" width={260} />
        <h1>{paso === 'correo' ? 'Recuperar contraseña' : 'Elige una contraseña nueva'}</h1>

        {paso === 'correo' ? (
          <form onSubmit={(e) => { e.preventDefault(); if (!enviando) void pedirCodigo(''); }} noValidate>
            <p className="acceso-explica">Escribe el correo de tu cuenta. Si existe, te enviaremos un código de {LARGO_CODIGO} dígitos para elegir una contraseña nueva.</p>
            <label>Correo
              <input type="email" autoComplete="email" inputMode="email" value={correo} maxLength={254} required autoFocus onChange={(e) => { setCorreo(e.target.value); setError(''); }} />
            </label>
            {error && <p className="acceso-error" role="alert">{error}</p>}
            <button type="submit" className="boton primario" disabled={enviando || !correo.trim()}>{enviando ? 'Enviando…' : 'Enviar código'}</button>
            <button type="button" className="acceso-cambio" onClick={yaTengoUnCodigo}>Ya tengo un código</button>
          </form>
        ) : (
          <form onSubmit={cambiar} noValidate>
            <p className="acceso-explica">Si <strong>{correo.trim()}</strong> tiene una cuenta, le enviamos un código de {LARGO_CODIGO} dígitos; vence en {venceMin} minutos.</p>
            {info && <p className="acceso-info" role="status">{info}</p>}
            <label>Código del correo
              <input ref={campoCodigo} className="acceso-codigo-campo" type="text" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]*" maxLength={LARGO_CODIGO + 3}
                     placeholder="000000" value={codigo} disabled={enviando} onChange={(e) => { setCodigo(soloDigitos(e.target.value)); setError(''); }} />
            </label>
            <label>Contraseña nueva
              <div className="clave-fila">
                <input type={verClave ? 'text' : 'password'} autoComplete="new-password" value={clave} maxLength={128} disabled={enviando} onChange={(e) => { setClave(e.target.value); setError(''); }} />
                <button type="button" className="clave-ver" aria-pressed={verClave} onClick={() => setVerClave((v) => !v)}>{verClave ? 'Ocultar' : 'Mostrar'}</button>
              </div>
              <span className="acceso-ayuda">Al menos 8 caracteres. Se cerrarán las sesiones que tengas abiertas en otros dispositivos.</span>
            </label>
            {error && <p className="acceso-error" role="alert">{error}</p>}
            <button type="submit" className="boton primario" disabled={enviando || codigo.length !== LARGO_CODIGO || !clave}>{enviando ? 'Guardando…' : 'Cambiar contraseña y entrar'}</button>
            <div className="acceso-acciones-codigo">
              <button type="button" className="acceso-cambio" disabled={enviando || espera > 0} onClick={() => void pedirCodigo('Si esa cuenta existe, te enviamos un código nuevo. El anterior ya no sirve.')}>
                {espera > 0 ? `Reenviar código en ${espera} s` : 'Reenviar código'}
              </button>
              <button type="button" className="acceso-cambio" disabled={enviando} onClick={() => { setPaso('correo'); setError(''); setInfo(''); }}>Cambiar el correo</button>
            </div>
            <p className="acceso-ayuda centrado">¿No lo ves? Revisa la carpeta de spam o correo no deseado.</p>
          </form>
        )}

        <button type="button" className="acceso-cambio" onClick={alVolver}>Volver a iniciar sesión</button>
      </main>
    </div>
  );
}
