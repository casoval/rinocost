interface Props {
  titulo: string; // lo que dice al pasar el mouse y a los lectores de pantalla, p. ej. «Volver al valor por defecto: 0,25»
  onClick: () => void;
  disabled?: boolean;
}

/** Flecha circular «volver al valor por defecto»: aparece junto a un valor que la persona cambió y que antes venía de la
 *  biblioteca, del pliego, del método automático o del modelo base. */
export function BotonRestablecer({ titulo, onClick, disabled }: Props) {
  return (
    <button type="button" className="restablecer" title={titulo} aria-label={titulo} disabled={disabled} onClick={onClick}>
      <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2.2"
           strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
        <path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
        <path d="M3 3v5h5" />
      </svg>
    </button>
  );
}
