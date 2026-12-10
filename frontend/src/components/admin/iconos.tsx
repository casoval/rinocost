const TRAZOS = {
  personas: 'M16 19v-1.5a3.5 3.5 0 0 0-3.5-3.5h-5A3.5 3.5 0 0 0 4 17.5V19M10 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM20 19v-1.5a3.5 3.5 0 0 0-2.5-3.35M15.5 4.2a3.5 3.5 0 0 1 0 6.6',
  activas: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8 12.5l3 3 5-6',
  nuevas: 'M12 5v14M5 12h14',
  reloj: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2',
  recibo: 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6',
  dinero: 'M12 3v18M16 7.5c0-1.7-1.8-3-4-3s-4 1.3-4 3 1.8 2.7 4 3.5 4 1.8 4 3.5-1.8 3-4 3-4-1.3-4-3',
  aviso: 'M12 4l9 16H3zM12 10v4M12 17h.01',
  descargar: 'M12 4v12M7 11l5 5 5-5M5 20h14',
} as const;
export type IconoAdm = keyof typeof TRAZOS;

export function IconoAdmin({ forma, tam = 18 }: { forma: IconoAdm; tam?: number }) {
  return (
    <svg viewBox="0 0 24 24" width={tam} height={tam} fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={TRAZOS[forma]} />
    </svg>
  );
}
