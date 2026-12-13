import { useState } from 'react';
import type { CountryCode } from 'libphonenumber-js/max';
import { nombrePais } from '../paises';
import { analizarTelefono, paisDelPrefijo } from '../telefono';
import { SelectorPais } from './SelectorPais';

interface Props {
  pais: CountryCode;
  numero: string;
  alCambiar: (pais: CountryCode, numero: string) => void;
  /** Mensaje de error que viene de fuera (por ejemplo, del servidor); se muestra en vez del de este campo. */
  error?: string;
  id?: string;
}

/** Celular con selector de país (bandera y prefijo). Al pegar un número con «+» la bandera cambia sola, y al salir del campo se ordena el formato. */
export function CampoTelefono({ pais, numero, alCambiar, error, id }: Props) {
  const [tocado, setTocado] = useState(false);
  const idCampo = id ?? 'telefono';
  const invalido = tocado && numero.trim() !== '' && analizarTelefono(numero, pais) === null;
  const mensaje = error || (invalido ? `Revisa el número: no parece válido para ${nombrePais(pais)}.` : '');

  function escribir(texto: string) {
    const detectado = paisDelPrefijo(texto);
    alCambiar(detectado ?? pais, texto);
  }

  function alSalir() {
    setTocado(true);
    const t = analizarTelefono(numero, pais);
    if (t) alCambiar(t.pais, t.nacional);   // «+34 612345678» queda como «612 34 56 78» con la bandera de España
  }

  return (
    <div className="campo-telefono">
      <div className="telefono-fila">
        <SelectorPais modo="prefijo" etiqueta="País del celular" valor={pais} alElegir={(c) => alCambiar(c, numero)} />
        <input id={idCampo} type="tel" inputMode="tel" autoComplete="tel-national" value={numero} maxLength={30} placeholder="Número de celular"
               aria-label="Número de celular" aria-invalid={mensaje ? true : undefined} aria-describedby={mensaje ? `${idCampo}-error` : undefined}
               onChange={(e) => escribir(e.target.value)} onBlur={alSalir} />
      </div>
      {mensaje && <span id={`${idCampo}-error`} className="acceso-error chico" role="alert">{mensaje}</span>}
    </div>
  );
}
