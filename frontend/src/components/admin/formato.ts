// Formato de montos y fechas para las pantallas de plan y administración (hora de Bolivia).
const ZONA = 'America/La_Paz';

export const bs = (n: number) => `Bs ${n.toLocaleString('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export function fecha(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleDateString('es-BO', { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: ZONA });
}

export function fechaHora(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleString('es-BO', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: ZONA });
}

export const limite = (n: number | null) => (n === null ? 'Sin límite' : String(n));

export function diasHasta(iso: string | null): number | null {
  if (!iso) return null;
  return Math.ceil((new Date(iso).getTime() - Date.now()) / 86_400_000);
}

export const MESES_TEXTO: Record<number, string> = { 1: '1 mes', 3: '3 meses', 6: '6 meses', 12: '1 año' };
export const textoMeses = (m: number) => MESES_TEXTO[m] ?? `${m} meses`;
