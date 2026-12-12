import type { ComandoCinta } from './cintaContexto';

/**
 * Acciones de archivo, en un solo lugar para que el menú «Archivo» de la página y la cinta de la barra superior
 * muestren lo mismo y no se repitan:
 *  - archivos RINO (.rino): Abrir, Guardar, Guardar como…
 *  - archivos PRESCOM (.ddp): Importar PRESCOM, Exportar a PRESCOM
 */
export type AccionArchivo = 'abrir' | 'guardar' | 'guardarComo' | 'importar' | 'exportar';

export const EVENTO_ARCHIVO = 'rinocost:archivo';
export const pedirArchivo = (accion: AccionArchivo) => window.dispatchEvent(new CustomEvent<AccionArchivo>(EVENTO_ARCHIVO, { detail: accion }));

export const GRUPOS_ARCHIVO: { titulo: string; acciones: { id: AccionArchivo; titulo: string; ayuda: string; atajo?: string; icono: ComandoCinta['icono']; conProyecto: boolean }[] }[] = [
  { titulo: 'Archivo RINO', acciones: [
    { id: 'abrir', titulo: 'Abrir…', ayuda: 'Abrir un archivo .rino', atajo: 'Ctrl+O', icono: 'carpeta', conProyecto: false },
    { id: 'guardar', titulo: 'Guardar', ayuda: 'Guardar el proyecto en su archivo .rino', atajo: 'Ctrl+S', icono: 'guardar', conProyecto: true },
    { id: 'guardarComo', titulo: 'Guardar como…', ayuda: 'Guardar una copia con otro nombre o en otro lugar', atajo: 'Ctrl+Mayús+S', icono: 'duplicar', conProyecto: true },
  ] },
  { titulo: 'PRESCOM', acciones: [
    { id: 'importar', titulo: 'Importar PRESCOM…', ayuda: 'Traer un proyecto desde un archivo .ddp de PRESCOM', icono: 'subir', conProyecto: false },
    { id: 'exportar', titulo: 'Exportar a PRESCOM', ayuda: 'Generar el archivo .ddp de PRESCOM de este proyecto', icono: 'descargar', conProyecto: true },
  ] },
];

/** Los mismos comandos, como grupos de la cinta. Los que necesitan un proyecto abierto solo aparecen si lo hay. */
export function gruposCintaArchivo(hayProyecto: boolean) {
  return GRUPOS_ARCHIVO.map((g) => ({
    titulo: g.titulo,
    comandos: g.acciones.filter((a) => hayProyecto || !a.conProyecto).map<ComandoCinta>((a) => ({
      id: a.id, titulo: a.titulo.replace('…', ''), icono: a.icono, ayuda: `${a.ayuda}${a.atajo ? ` (${a.atajo})` : ''}`,
      destacado: a.id === 'guardar', onClick: () => pedirArchivo(a.id),
    })),
  })).filter((g) => g.comandos.length > 0);
}
