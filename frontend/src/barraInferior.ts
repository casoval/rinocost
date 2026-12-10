import { useEffect, useState } from 'react';

/** ¿Se muestra la barra inferior del proyecto? Se elige en «Apariencia y menú» y se recuerda entre sesiones. */
const CLAVE = 'rinocost.barraInferior';
const EVENTO = 'rinocost:barra-inferior';

export function leerBarraInferior(): boolean {
  try { return localStorage.getItem(CLAVE) !== 'no'; } catch { return true; } // predeterminado: visible
}

export function useBarraInferior(): [boolean, (v: boolean) => void] {
  const [visible, setVisible] = useState<boolean>(leerBarraInferior);
  // El recuadro de apariencia y la pantalla del proyecto son componentes distintos: se avisan por evento
  useEffect(() => {
    const alCambiar = () => setVisible(leerBarraInferior());
    window.addEventListener(EVENTO, alCambiar);
    return () => window.removeEventListener(EVENTO, alCambiar);
  }, []);
  const elegir = (v: boolean) => {
    try { localStorage.setItem(CLAVE, v ? 'si' : 'no'); } catch { /* sin almacenamiento: vale solo para esta sesión */ }
    setVisible(v);
    window.dispatchEvent(new Event(EVENTO));
  };
  return [visible, elegir];
}
