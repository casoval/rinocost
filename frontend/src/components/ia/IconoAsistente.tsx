/** Íconos del asistente de IA: un destello grande con uno pequeño (el «brillo» de la IA), enviar y cerrar. Usan el color del texto que los rodea. */
const base = { viewBox: '0 0 24 24', fill: 'none', 'aria-hidden': true, focusable: false } as const;

export function IconoAsistente({ tam = 20 }: { tam?: number }) {
  return (
    <svg {...base} width={tam} height={tam}>
      <path fill="currentColor" d="M10 5.5C10.6 11 13 13.4 18.5 14C13 14.6 10.6 17 10 22.5C9.4 17 7 14.6 1.5 14C7 13.4 9.4 11 10 5.5Z" />
      <path fill="currentColor" d="M19 1.5C19.2 3.3 20.2 4.3 22 4.5C20.2 4.7 19.2 5.7 19 7.5C18.8 5.7 17.8 4.7 16 4.5C17.8 4.3 18.8 3.3 19 1.5Z" />
    </svg>
  );
}

export function IconoEnviar({ tam = 18 }: { tam?: number }) {
  return (
    <svg {...base} width={tam} height={tam} stroke="currentColor" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 19V5M5.5 11.5L12 5l6.5 6.5" />
    </svg>
  );
}

export function IconoCerrar({ tam = 18 }: { tam?: number }) {
  return (
    <svg {...base} width={tam} height={tam} stroke="currentColor" strokeWidth={2.2} strokeLinecap="round">
      <path d="M6 6l12 12M18 6L6 18" />
    </svg>
  );
}
