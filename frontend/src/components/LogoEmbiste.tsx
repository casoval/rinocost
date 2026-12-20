import { useEffect, useRef, useState } from 'react';
import logoClaro from '../assets/logo-claro.png';
import logoOscuro from '../assets/logo-oscuro.png';
import logoAnimado from '../assets/logo-embiste.webp';
import './logoEmbiste.css';

/**
 * Logo de la portada con una entrada animada (el rino embiste), pensada para no molestar ni pesar:
 *  · solo se anima UNA vez por sesión del navegador; después queda el logo quieto;
 *  · no se anima con «reducir movimiento», con ahorro de datos / conexión 2G, ni en la vista oscura
 *    (la animación está dibujada para fondo claro);
 *  · la imagen (≈70 KB) y el código de la animación se bajan solo si hace falta; si tardan más de 2,5 s se muestra el logo
 *    normal y no se anima;
 *  · un clic, un toque o una tecla la cortan y dejan el logo final.
 */
const CLAVE = 'rinocost.logo.embiste';
const ESPERA_MAX_MS = 2500;
type Estado = 'esperando' | 'animando' | 'fin' | 'estatico';

function puedeAnimar(): boolean {
  if (typeof window === 'undefined' || matchMedia('(prefers-reduced-motion: reduce)').matches) return false;
  if (document.documentElement.getAttribute('data-tema') === 'oscuro') return false;
  const c = (navigator as Navigator & { connection?: { saveData?: boolean; effectiveType?: string } }).connection;
  if (c?.saveData || c?.effectiveType === 'slow-2g' || c?.effectiveType === '2g') return false;
  try { if (sessionStorage.getItem(CLAVE)) return false; } catch { /* sin almacenamiento: se anima igual */ }
  return true;
}

export function LogoEmbiste() {
  const [estado, setEstado] = useState<Estado>(() => (puedeAnimar() ? 'esperando' : 'estatico'));
  const lienzo = useRef<HTMLCanvasElement>(null);

  const debeAnimar = useRef(estado === 'esperando');   // se decide una sola vez, al montar

  useEffect(() => {
    if (!debeAnimar.current) return;
    let vivo = true;
    let limpiar = () => {};
    const img = new Image();
    img.src = logoAnimado;
    const listo = Promise.all([img.decode(), import('../logoEmbiste')]).then((r) => r[1], () => null);
    const plazo = new Promise<null>((ok) => setTimeout(() => ok(null), ESPERA_MAX_MS));
    void Promise.race([listo, plazo]).then((modulo) => {
      if (!vivo) return;
      const canvas = lienzo.current;
      if (!modulo || !canvas || document.hidden) { setEstado('estatico'); return; }
      const motor = modulo.rinoNatural(canvas, img, () => { if (vivo) setEstado('fin'); });
      const eventos = ['pointerdown', 'keydown'] as const;
      const corta = () => motor.saltar();
      eventos.forEach((ev) => window.addEventListener(ev, corta, { once: true }));
      limpiar = () => { motor.stop(); eventos.forEach((ev) => window.removeEventListener(ev, corta)); };
      try { sessionStorage.setItem(CLAVE, '1'); } catch { /* nada */ }
      setEstado('animando');
      motor.play();
    });
    return () => { vivo = false; limpiar(); };
  }, []);

  return (
    <div className="le-caja" data-estado={estado}>
      <img className="le-est le-est-claro" src={logoClaro} alt="RinoCost: presupuesta, planifica, ahorra" />
      <img className="le-est le-est-oscuro" src={logoOscuro} alt="RinoCost: presupuesta, planifica, ahorra" />
      <canvas ref={lienzo} className="le-canvas" aria-hidden="true" />
    </div>
  );
}
