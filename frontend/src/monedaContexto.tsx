import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { api } from './api';
import {
  fijarVistaUsuario, LADO_BOB, vistaDePreferencia, type ActualizacionCotizaciones, type CotizacionMoneda, type MonedaDef, type PreferenciaMoneda, type Vista,
} from './moneda';

const PREF_INICIAL: PreferenciaMoneda = { moneda: 'BOB', secundaria: null, ver_ambas: false, cambios_manuales: {} };

/** El cambio (Bs por unidad) que esta persona usaría hoy: el que escribió ella, o si no el último oficial. null = no hay ninguno. */
export function cambioDe(codigo: string, pref: PreferenciaMoneda, cotizaciones: CotizacionMoneda[]): string | null {
  if (codigo === 'BOB') return '1';
  return pref.cambios_manuales[codigo] || cotizaciones.find((c) => c.moneda === codigo)?.bob_por_unidad || null;
}

interface Contexto {
  defs: MonedaDef[];
  cotizaciones: CotizacionMoneda[];
  pref: PreferenciaMoneda;
  /** La vista de la persona (fuera de los proyectos). */
  vistaUsuario: Vista;
  cargado: boolean;
  recargar: () => Promise<void>;
  actualizarCotizaciones: () => Promise<ActualizacionCotizaciones>;
  guardarPreferencia: (c: { moneda: string; secundaria: string | null; ver_ambas: boolean }) => Promise<void>;
  fijarCambioManual: (moneda: string, valor: string | null) => Promise<void>;
}

const Ctx = createContext<Contexto | null>(null);

/** Igual, pero devuelve null fuera de <ProveedorMoneda> (el sitio público de la comunidad no tiene sesión ni cotizaciones). */
export const useMonedasOpcional = (): Contexto | null => useContext(Ctx);

export function useMonedas(): Contexto {
  const c = useContext(Ctx);
  if (!c) throw new Error('useMonedas solo se usa dentro de <ProveedorMoneda>.');
  return c;
}

/** Carga las monedas, las cotizaciones y las preferencias de la persona, y fija la vista que se usa fuera de los proyectos.
 *  Si algo falla (sin conexión), la app sigue en bolivianos: nunca se inventa un cambio. */
export function ProveedorMoneda({ children }: { children: ReactNode }) {
  const [defs, setDefs] = useState<MonedaDef[]>([]);
  const [cotizaciones, setCotizaciones] = useState<CotizacionMoneda[]>([]);
  const [pref, setPref] = useState<PreferenciaMoneda>(PREF_INICIAL);
  const [cargado, setCargado] = useState(false);

  const recargar = useCallback(async () => {
    try {
      const [d, c] = await Promise.all([api.monedas(), api.cotizaciones()]);
      setDefs(d);
      setCotizaciones(c.cotizaciones);
      setPref(c.preferencia);
    } catch { /* sin conexión o sin sesión: se queda en bolivianos */ }
    setCargado(true);
  }, []);

  useEffect(() => { void recargar(); return () => fijarVistaUsuario({ principal: LADO_BOB, secundaria: null }); }, [recargar]);

  const vistaUsuario = useMemo(() => {
    const cambios: Record<string, string | null> = {};
    for (const d of defs) cambios[d.codigo] = cambioDe(d.codigo, pref, cotizaciones);
    return vistaDePreferencia(pref, defs, cambios);
  }, [defs, pref, cotizaciones]);

  useEffect(() => { fijarVistaUsuario(vistaUsuario); }, [vistaUsuario]);

  const actualizarCotizaciones = useCallback(async () => {
    const r = await api.actualizarCotizaciones();
    setCotizaciones(r.cotizaciones);
    return r;
  }, []);
  const guardarPreferencia = useCallback(async (c: { moneda: string; secundaria: string | null; ver_ambas: boolean }) => { setPref(await api.guardarPreferenciaMoneda(c)); }, []);
  const fijarCambioManual = useCallback(async (moneda: string, valor: string | null) => { setPref(await api.fijarCambioManual(moneda, valor)); }, []);

  const valor = useMemo(() => ({ defs, cotizaciones, pref, vistaUsuario, cargado, recargar, actualizarCotizaciones, guardarPreferencia, fijarCambioManual }),
    [defs, cotizaciones, pref, vistaUsuario, cargado, recargar, actualizarCotizaciones, guardarPreferencia, fijarCambioManual]);
  return <Ctx.Provider value={valor}>{children}</Ctx.Provider>;
}
