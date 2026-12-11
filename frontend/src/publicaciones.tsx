import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { api } from './api';
import type { PublicacionTarjeta, TipoPublicacion } from './tiposComunidad';

interface Ctx { mias: PublicacionTarjeta[]; recargar: () => Promise<void> }
const Contexto = createContext<Ctx>({ mias: [], recargar: async () => undefined });

/** Lo que la persona ya publicó (con sesión): sirve para marcar «Publicada» en sus bibliotecas, plantillas y proyectos. */
export function ProveedorPublicaciones({ children }: { children: ReactNode }) {
  const [mias, setMias] = useState<PublicacionTarjeta[]>([]);
  const recargar = useCallback(async () => { setMias(await api.comunidadMias()); }, []);
  useEffect(() => { recargar().catch(() => undefined); }, [recargar]);
  return <Contexto.Provider value={{ mias, recargar }}>{children}</Contexto.Provider>;
}

export const usePublicaciones = () => useContext(Contexto);

export const publicacionDe = (mias: PublicacionTarjeta[], tipo: TipoPublicacion, objetoId: number) =>
  mias.find((p) => p.tipo === tipo && p.objeto_id === objetoId);
