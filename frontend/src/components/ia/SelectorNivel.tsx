import type { NivelElegido, NivelModelo } from '../../tiposIa';
import { AUTOMATICO, NIVELES } from './formatoIa';

interface Props {
  valor: NivelElegido;
  /** Los niveles que el administrador tiene encendidos. */
  niveles: NivelModelo[];
  onCambio: (nivel: NivelElegido) => void;
  disabled?: boolean;
}

/**
 * Cómo se elige el nivel de la IA. Automático: la IA decide según la tarea (para quien empieza). Manual: la persona elige
 * Rápido, Medio o Experto (para quien ya sabe cuál quiere). Nunca muestra el nombre del modelo.
 */
export function SelectorNivel({ valor, niveles, onCambio, disabled }: Props) {
  const ayuda = valor === 'auto' ? AUTOMATICO.ayuda : NIVELES[valor].ayuda;
  return (
    <label>Nivel
      <select value={valor} disabled={disabled} onChange={(e) => onCambio(e.target.value as NivelElegido)} title={ayuda}>
        {niveles.length === 0 ? <option value={valor}>No disponible</option> : (
          <>
            <option value="auto">{AUTOMATICO.texto} (recomendado)</option>
            <optgroup label="Manual">{niveles.map((n) => <option key={n} value={n}>{NIVELES[n].texto}</option>)}</optgroup>
          </>
        )}
      </select>
    </label>
  );
}
