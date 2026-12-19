import { useState } from 'react';
import { type UsuarioActual } from '../api';
import { enlaces, useRuta } from '../ruta';
import logoClaro from '../assets/logo-claro.png';
import logoOscuro from '../assets/logo-oscuro.png';
import { Acceso } from './Acceso';
import { ComunidadShell } from './ComunidadShell';
import { Portada } from './Portada';
import { RecuperarClave } from './RecuperarClave';
import './portada.css';

interface Props { onEntra: (u: UsuarioActual) => void; aviso?: string }

/** Lo que ve quien no ha iniciado sesión: la portada, la comunidad (para mirar) y el acceso. */
export function SitioPublico({ onEntra, aviso }: Props) {
  const ruta = useRuta();
  const [recuperando, setRecuperando] = useState<string | null>(null);   // correo con el que se abrió «¿Olvidaste tu contraseña?» desde la portada

  if (ruta.pantalla === 'entrar' || ruta.pantalla === 'registro' || ruta.pantalla === 'mias' || ruta.pantalla === 'miperfil') {   // «mias» y «miperfil» piden cuenta: tras entrar, la app abre esa misma dirección
    return (
      <>
        <a className="sp-volver" href={enlaces.inicio}>← Volver al inicio</a>
        <Acceso key={ruta.pantalla} onEntra={onEntra} aviso={aviso} modoInicial={ruta.pantalla === 'registro' ? 'crear' : 'entrar'} />
      </>
    );
  }
  if (ruta.pantalla !== 'inicio') return <ComunidadShell />;
  if (recuperando !== null) return <RecuperarClave correoInicial={recuperando} onEntra={onEntra} alVolver={() => setRecuperando(null)} />;   // la comunidad es un sitio aparte, con su propia cabecera
  return (
    <div className="sitio-publico">
      <a className="sp-saltar" href="#contenido-publico" onClick={(e) => { e.preventDefault(); document.getElementById('contenido-publico')?.focus(); }}>Saltar al contenido</a>
      <header className="sp-cab">
        <div className="sp-cab-in">
          <a className="sp-marca" href={enlaces.inicio} aria-label="RinoCost, inicio">
            <img className="sp-logo-claro" src={logoClaro} width={180} height={44} alt="RinoCost" />
            <img className="sp-logo-oscuro" src={logoOscuro} width={180} height={42} alt="" />
          </a>
          <nav className="sp-nav" aria-label="Principal">
            <a href={enlaces.inicio} aria-current="page">Inicio</a>
            <a href={enlaces.comunidad}>Comunidad</a>
          </nav>
          <div className="sp-acceso">
            <a className="boton" href="#acceso-rapido" onClick={(e) => { e.preventDefault(); document.querySelector<HTMLInputElement>('#acceso-rapido input')?.focus(); }}>Entrar</a>
            <a className="boton primario" href={enlaces.registro}>Crear cuenta</a>
          </div>
        </div>
      </header>
      <main id="contenido-publico" tabIndex={-1}><Portada onEntra={onEntra} aviso={aviso} alRecuperar={setRecuperando} /></main>
      <footer className="sp-pie"><div className="pt-contenedor">© {new Date().getFullYear()} RinoCost · Presupuesta, planifica, ahorra.</div></footer>
    </div>
  );
}
