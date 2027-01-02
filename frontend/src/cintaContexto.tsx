import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';

/**
 * Cinta de opciones (la barra superior «tipo Word o Excel»).
 * Cada pantalla registra aquí sus acciones con `useCinta(...)`; mientras la pantalla está abierta,
 * la cinta las muestra como botones con ícono, agrupados. Al cerrarla, se retiran solas.
 */

/** Trazos de los íconos (rejilla de 24, línea de 1,8). */
const TRAZOS = {
  moneda: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM14.6 9.3C14.2 8.5 13.3 8 12 8c-1.5 0-2.6.8-2.6 1.9 0 2.8 5.2 1.4 5.2 4.2 0 1.1-1.1 1.9-2.6 1.9-1.3 0-2.2-.5-2.6-1.4M12 6.5V8M12 16v1.5',
  chispa: 'M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9zM19 16l.7 1.8L21.5 18.5l-1.8.7L19 21l-.7-1.8-1.8-.7 1.8-.7z',
  mas: 'M12 5v14M5 12h14',
  comunidad: 'M17 20v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2M10 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM21 20v-2a4 4 0 0 0-3-3.9M16 2.1a4 4 0 0 1 0 7.8',
  plan: 'M4 6h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1zM3 10h18M7 15h4',
  escudo: 'M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z',
  carpeta: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  libro: 'M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3zM5 17a3 3 0 0 1 3-3h11',
  calculo: 'M6 3h12a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zM8 7h8M8 12h2M14 12h2M8 16h2M14 16h2',
  pincel: 'M5 4h11a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1zM17 7h2a1 1 0 0 1 1 1v3a1 1 0 0 1-1 1h-7v3M10 15h4v6h-4z',
  engranaje: 'M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM19 12l2-1-1-3-2 .5-1.5-1.5.5-2-3-1-1 2h-2l-1-2-3 1 .5 2L6.5 8 4.5 7.5l-1 3 2 1v2l-2 1 1 3 2-.5L8 18.5l-.5 2 3 1 1-2h2l1 2 3-1-.5-2 1.5-1.5 2 .5 1-3-2-1z',
  duplicar: 'M9 9h10a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V10a1 1 0 0 1 1-1zM16 9V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3',
  plantilla: 'M5 4h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1zM4 9h16M9 9v11',
  papelera: 'M4 7h16M10 11v6M14 11v6M6 7l1 12a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1l1-12M9 7V4h6v3',
  guardar: 'M5 4h11l3 3v12a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1zM8 4v5h7V4M8 20v-6h8v6',
  deshacer: 'M9 14L4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3',
  editar: 'M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4',
  volver: 'M10 6l-6 6 6 6M4 12h16',
  ajustar: 'M12 4v16M8 8l4-4 4 4M8 16l4 4 4-4',
  lista: 'M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01',
  vinculo: 'M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1',
  precios: 'M12 3v18M16 7.5c0-1.7-1.8-3-4-3s-4 1.3-4 3 1.8 2.7 4 3.5 4 1.8 4 3.5-1.8 3-4 3-4-1.3-4-3',
  cronograma: 'M4 5h9M8 10h12M6 15h9M11 20h9',
  aviso: 'M12 4l9 16H3zM12 10v4M12 17h.01',
  modulo: 'M4 8l8-4 8 4v8l-8 4-8-4zM4 8l8 4 8-4M12 12v8',
  subir: 'M12 16V4M7 9l5-5 5 5M5 20h14',
  descargar: 'M12 4v12M7 11l5 5 5-5M5 20h14',
  tabla: 'M4 5h16v14H4zM4 10h16M4 15h16M10 5v14',
  documento: 'M6 3h8l4 4v14H6zM14 3v4h4M9 13h6M9 17h6',
  imagen: 'M4 5h16v14H4zM9 10.5a1.5 1.5 0 1 0 0-.01M20 16l-5-5-8 8',
  telefono: 'M5 4h4l2 5-2.5 1.5a11 11 0 0 0 6 6L16 14l5 2v4a1 1 0 0 1-1 1A16 16 0 0 1 4 5a1 1 0 0 1 1-1z',
  estrella: 'M12 4l2.5 5 5.5.8-4 3.9.9 5.5-4.9-2.6-4.9 2.6.9-5.5-4-3.9 5.5-.8z',
  check: 'M5 12l5 5 9-10',
  carpetaMas: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM12 10v6M9 13h6',
  plegar: 'M7 4l5 5 5-5M7 20l5-5 5 5M4 12h16',
  desplegar: 'M7 9l5-5 5 5M7 15l5 5 5-5',
  pestanas: 'M3 19V9h18v10zM3 9V6a1 1 0 0 1 1-1h5a1 1 0 0 1 1 1v3M10 9V6a1 1 0 0 1 1-1h5a1 1 0 0 1 1 1v3',
  buscar: 'M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.5 15.5L20 20',
  candado: 'M6 11h12a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-7a1 1 0 0 1 1-1zM8 11V8a4 4 0 0 1 8 0v3',
  numeracion: 'M10 6h10M10 12h10M10 18h10M4 5l1.5-1v5M4 15h2.5L4 19h3',
  izq: 'M15 6l-6 6 6 6',
  der: 'M9 6l6 6-6 6',
  arriba: 'M6 15l6-6 6 6',
} as const;

export type IconoCinta = keyof typeof TRAZOS;

export function IconoC({ forma, tam = 22 }: { forma: IconoCinta; tam?: number }) {
  return (
    <svg className="cinta-ico" viewBox="0 0 24 24" width={tam} height={tam} fill="none" stroke="currentColor" strokeWidth="1.8"
         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={TRAZOS[forma]} />
    </svg>
  );
}

export interface ComandoCinta {
  id: string;
  titulo: string;
  ayuda?: string;
  icono: IconoCinta;
  /** Resaltado como «elegido» (una sección o vista que está abierta). */
  activo?: boolean;
  deshabilitado?: boolean;
  peligro?: boolean;
  /** La acción principal del grupo: se dibuja con más fuerza. */
  destacado?: boolean;
  /** Número pequeño sobre el ícono (avisos, pendientes…). */
  insignia?: number;
  onClick: () => void;
}

export interface GrupoCinta {
  titulo: string;
  comandos: ComandoCinta[];
}

interface Entrada { orden: number; firma: string; leer: () => GrupoCinta[] }
interface Valor { entradas: Record<string, Entrada>; registrar: (clave: string, e: Entrada | null) => void }

const Contexto = createContext<Valor>({ entradas: {}, registrar: () => undefined });

export function CintaProvider({ children }: { children: ReactNode }) {
  const [entradas, setEntradas] = useState<Record<string, Entrada>>({});
  const registrar = useCallback((clave: string, e: Entrada | null) => {
    setEntradas((prev) => {
      if (!e) {
        if (!(clave in prev)) return prev;
        const { [clave]: _quitada, ...resto } = prev;
        return resto;
      }
      const antes = prev[clave];
      if (antes && antes.firma === e.firma && antes.orden === e.orden) { antes.leer = e.leer; return prev; }
      return { ...prev, [clave]: e };
    });
  }, []);
  const valor = useMemo(() => ({ entradas, registrar }), [entradas, registrar]);
  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>;
}

/**
 * Registra las acciones de una pantalla en la cinta (se retiran al cerrarla).
 * `orden` decide qué grupos van primero. Solo se vuelve a dibujar la cinta cuando cambia lo visible
 * (títulos, estado, íconos); al pulsar siempre se usa la versión más reciente de la acción.
 */
export function useCinta(clave: string, orden: number, grupos: GrupoCinta[]) {
  const { registrar } = useContext(Contexto);
  const ultimo = useRef(grupos);
  ultimo.current = grupos;
  const firma = JSON.stringify(grupos.map((g) => [g.titulo, g.comandos.map((c) => [c.id, c.titulo, c.icono, c.ayuda, !!c.activo, !!c.deshabilitado, !!c.peligro, !!c.destacado, c.insignia ?? 0])]));
  useEffect(() => {
    registrar(clave, { orden, firma, leer: () => ultimo.current });
    return () => registrar(clave, null);
  }, [clave, orden, firma, registrar]);
}

/** Lo que la cinta muestra: los grupos de todas las pantallas abiertas, y cómo ejecutar uno. */
export function useGruposCinta() {
  const { entradas } = useContext(Contexto);
  const ordenadas = Object.entries(entradas).sort((a, b) => a[1].orden - b[1].orden || a[0].localeCompare(b[0]));
  const grupos = ordenadas.flatMap(([clave, e]) => e.leer().filter((g) => g.comandos.length > 0).map((g) => ({ ...g, clave })));
  const ejecutar = (clave: string, id: string) => {
    entradas[clave]?.leer().flatMap((g) => g.comandos).find((c) => c.id === id)?.onClick();
  };
  return { grupos, ejecutar };
}
