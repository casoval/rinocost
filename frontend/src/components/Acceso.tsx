import { useState, type FormEvent } from 'react';
import { api, mensajeDe, type UsuarioActual } from '../api';
import logoClaro from '../assets/logo-claro.png';
import './acceso.css';

interface Props { onEntra: (u: UsuarioActual) => void; aviso?: string; modoInicial?: 'entrar' | 'crear' }

/** Inicio de sesión y creación de cuenta. */
export function Acceso({ onEntra, aviso, modoInicial = 'entrar' }: Props) {
  const [modo, setModo] = useState<'entrar' | 'crear'>(modoInicial);
  const [correo, setCorreo] = useState('');
  const [nombre, setNombre] = useState('');
  const [clave, setClave] = useState('');
  const [error, setError] = useState('');
  const [enviando, setEnviando] = useState(false);

  async function enviar(e: FormEvent) {
    e.preventDefault();
    setError('');
    setEnviando(true);
    try {
      onEntra(modo === 'entrar' ? await api.login(correo, clave) : await api.registro(correo, nombre, clave));
    } catch (err) {
      setError(mensajeDe(err));
    } finally {
      setEnviando(false);
    }
  }

  const cambiarModo = () => { setModo(modo === 'entrar' ? 'crear' : 'entrar'); setError(''); };

  return (
    <div className="acceso-fondo">
      <main className="acceso-tarjeta">
        <img className="acceso-logo" src={logoClaro} alt="RinoCost: presupuesta, planifica, ahorra" width={260} />
        <h1>{modo === 'entrar' ? 'Iniciar sesión' : 'Crear cuenta'}</h1>
        {aviso && !error && <p className="acceso-aviso" role="status">{aviso}</p>}
        <form onSubmit={enviar} noValidate>
          {modo === 'crear' && (
            <label>Nombre
              <input type="text" autoComplete="name" value={nombre} maxLength={120} required onChange={(e) => setNombre(e.target.value)} />
            </label>
          )}
          <label>Correo
            <input type="email" autoComplete="email" value={correo} maxLength={254} required onChange={(e) => setCorreo(e.target.value)} />
          </label>
          <label>Contraseña
            <input type="password" autoComplete={modo === 'entrar' ? 'current-password' : 'new-password'} value={clave} maxLength={128} required
                   onChange={(e) => setClave(e.target.value)} />
            {modo === 'crear' && <span className="acceso-ayuda">Al menos 8 caracteres.</span>}
          </label>
          {error && <p className="acceso-error" role="alert">{error}</p>}
          <button type="submit" className="boton primario" disabled={enviando || !correo || !clave || (modo === 'crear' && !nombre)}>
            {enviando ? 'Un momento…' : modo === 'entrar' ? 'Entrar' : 'Crear cuenta'}
          </button>
        </form>
        <button type="button" className="acceso-cambio" onClick={cambiarModo}>
          {modo === 'entrar' ? '¿No tienes cuenta? Créala' : '¿Ya tienes cuenta? Inicia sesión'}
        </button>
      </main>
    </div>
  );
}
