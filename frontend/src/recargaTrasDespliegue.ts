/**
 * Recarga la página sola cuando, tras un despliegue, falla la descarga de una pantalla.
 *
 * Cada despliegue reemplaza los archivos con hash de /assets/. Quien tenía la app abierta sigue con el index viejo, que apunta a trozos
 * que ya no existen: al abrir una pantalla que aún no había cargado, el navegador recibe un 404. Sin esto, React deja la página en
 * blanco; con esto, se recarga una vez y entra a la versión nueva.
 *
 * Protección contra bucles: no recarga si ya lo hizo hace menos de un minuto (si el archivo falta de verdad, se muestra el error).
 */
const CLAVE = 'rinocost-recarga-por-despliegue';
const ESPERA_MS = 60_000;
const MENSAJES = /Failed to fetch dynamically imported module|error loading dynamically imported module|Importing a module script failed|Unable to preload CSS/i;

export function esErrorDeCarga(error: unknown): boolean {
  const texto = error instanceof Error ? `${error.name} ${error.message}` : String(error ?? '');
  return MENSAJES.test(texto);
}

/** ¿Toca recargar? `ultima` es la hora (ms) de la última recarga automática, o null si no hubo ninguna en esta pestaña. */
export function debeRecargar(ahora: number, ultima: number | null): boolean {
  return ultima === null || !Number.isFinite(ultima) || ahora - ultima > ESPERA_MS;
}

function recargarUnaVez(): boolean {
  try {
    const guardada = sessionStorage.getItem(CLAVE);
    if (!debeRecargar(Date.now(), guardada === null ? null : Number(guardada))) return false;
    sessionStorage.setItem(CLAVE, String(Date.now()));
  } catch {
    return false;  // sin sessionStorage no se puede evitar un bucle: mejor mostrar el error que recargar sin fin
  }
  window.location.reload();
  return true;
}

/** Para `lazy(() => import(...).catch(alFallarCarga))`: si es un fallo de descarga y se recarga, la promesa no se resuelve (la página se va). */
export function alFallarCarga(error: unknown): Promise<never> {
  if (esErrorDeCarga(error) && recargarUnaVez()) return new Promise<never>(() => {});
  return Promise.reject(error);
}

/** Vite avisa con este evento cuando falla la precarga de un trozo (o de su CSS). */
export function instalarRecargaTrasDespliegue(): void {
  window.addEventListener('vite:preloadError', (e) => {
    if (recargarUnaVez()) e.preventDefault();
  });
}
