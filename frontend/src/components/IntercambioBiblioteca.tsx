import { useEffect, useRef, useState } from 'react';
import { CampoFecha } from './CampoFecha';
import { api, mensajeDe, urlExportarBiblioteca } from '../api';
import type { ApuOtraOut } from '../types';
import { hoy } from '../fechas';
import { mostrarInforme } from '../avisos';

const bs = (t: string | null) => (t == null ? 'sin costo' : `Bs ${Number(t).toLocaleString('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);

interface Props {
  bid: number;
  nombre: string;
  onCambio: () => void;                       // se agregó algo: recargar la biblioteca
  onMensaje: (texto: string, error?: boolean) => void;
  onCerrar: () => void;
}

/** Llevar y traer: ítems de otras bibliotecas, un Excel completo, o esta biblioteca hacia afuera. */
export function IntercambioBiblioteca({ bid, nombre, onCambio, onMensaje, onCerrar }: Props) {
  const [q, setQ] = useState('');
  const [resultados, setResultados] = useState<ApuOtraOut[]>([]);
  const [elegidos, setElegidos] = useState<number[]>([]);
  const [ocupado, setOcupado] = useState(false);
  const [buscado, setBuscado] = useState(false);
  const archivo = useRef<HTMLInputElement>(null);
  const [fecha, setFecha] = useState(hoy);

  useEffect(() => {
    if (q.trim().length < 2) { setResultados([]); setBuscado(false); return; }
    let vigente = true;
    const t = window.setTimeout(() => {
      api.edApusDeOtras(bid, q.trim()).then((r) => { if (vigente) { setResultados(r); setBuscado(true); } }).catch((e) => onMensaje(mensajeDe(e), true));
    }, 250);
    return () => { vigente = false; window.clearTimeout(t); };
  }, [q, bid]);

  const alternar = (id: number) => setElegidos((e) => (e.includes(id) ? e.filter((x) => x !== id) : [...e, id]));

  function resumen(agregados: number, omitidos: string[], que: string) {
    const aviso = omitidos.length ? ` ${omitidos.length} omitido(s): se abre la lista completa.` : '';
    if (omitidos.length) void mostrarInforme({ titulo: `Lo que no se trajo a «${nombre}»`, resumen: `${agregados} ${que} traído(s); ${omitidos.length} omitido(s) o con aviso.`, lineas: omitidos, archivo: 'omitidos-importacion' });
    onMensaje(`${agregados} ${que} traído(s) a «${nombre}».${aviso}`, agregados === 0 && omitidos.length > 0);
  }

  async function traerElegidos() {
    setOcupado(true);
    try {
      const r = await api.edCopiarItems(bid, elegidos);
      resumen(r.agregados, r.omitidos, 'ítem(s)');
      setElegidos([]); setQ(''); onCambio();
    } catch (e) { onMensaje(mensajeDe(e), true); } finally { setOcupado(false); }
  }

  async function traerExcel(f: File) {
    setOcupado(true);
    try {
      onMensaje(`Leyendo ${f.name}…`);
      const r = await api.edFusionarExcel(bid, f, fecha);
      const sueltos = r.recursos_agregados ?? 0;
      resumen(r.agregados, r.omitidos, sueltos ? `ítem(s) y ${sueltos} recurso(s) sin ítem` : 'ítem(s)');
      onCambio();
    } catch (e) { onMensaje(mensajeDe(e), true); } finally { setOcupado(false); }
  }

  return (
    <section className="intercambio panel" aria-label="Traer y llevar">
      <header className="intercambio-cab">
        <h3>Traer y llevar</h3>
        <button type="button" className="boton chico" onClick={onCerrar}>Cerrar ✕</button>
      </header>
      <div className="intercambio-rejilla">
        <div className="intercambio-col">
          <h4><span className="flecha-in" aria-hidden="true">⬇</span> Traer a esta biblioteca</h4>

          <div className="intercambio-bloque">
            <strong>Ítems de tus otras bibliotecas</strong>
            <span className="tenue">Se copian con sus materiales, mano de obra y equipo. Los que ya tienes (mismo nombre y unidad) no se tocan.</span>
            <input className="campo" aria-label="Buscar ítems en otras bibliotecas" placeholder="Escribe al menos 2 letras: «muro», «contrapiso»…" value={q} onChange={(e) => setQ(e.target.value)} />
            {buscado && resultados.length === 0 && <p className="tenue">No hay ítems con ese nombre en tus otras bibliotecas.</p>}
            {resultados.length > 0 && (
              <ul className="lista-traer">
                {resultados.map((r) => (
                  <li key={r.id}>
                    <label className={elegidos.includes(r.id) ? 'fila-traer elegida' : 'fila-traer'}>
                      <input type="checkbox" checked={elegidos.includes(r.id)} onChange={() => alternar(r.id)} />
                      <span>
                        <strong>{r.nombre}</strong>
                        <span className="tenue">{r.unidad || 'sin unidad'} · {r.lineas} líneas · {bs(r.costo)} · de «{r.biblioteca_nombre}»</span>
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            )}
            <button type="button" className="boton primario" disabled={elegidos.length === 0 || ocupado} onClick={() => void traerElegidos()}>
              {elegidos.length === 0 ? 'Elige ítems para traer' : `Traer ${elegidos.length} ítem${elegidos.length === 1 ? '' : 's'}`}
            </button>
          </div>

          <div className="intercambio-bloque">
            <strong>Desde un Excel</strong>
            <span className="tenue">Suma los ítems de un Excel a esta biblioteca (sin crear otra). Sirve para traer lo que exportaste de otra base.</span>
            <label className="tenue">
              Fecha para precios sin cotización{' '}
              <CampoFecha className="campo" etiqueta="Fecha para precios sin cotización" valor={fecha} alCambiar={setFecha} />
            </label>
            <button type="button" className="boton" disabled={ocupado} onClick={() => archivo.current?.click()}>Elegir archivo Excel…</button>
            <input ref={archivo} type="file" accept=".xlsx,.xlsm" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void traerExcel(f); e.target.value = ''; }} />
          </div>

          <p className="tenue">Para traer de a uno, usa el <strong>buscador 🔎</strong> de cada pestaña (ítems, materiales, mano de obra y equipo): busca en todas las bibliotecas o en una.</p>
        </div>

        <div className="intercambio-col">
          <h4><span className="flecha-out" aria-hidden="true">⬆</span> Llevar a otra base</h4>
          <div className="intercambio-bloque">
            <strong>Toda esta biblioteca</strong>
            <span className="tenue">Descarga un Excel con todos sus ítems. Para usarlo en otra base: «Importar desde Excel» (biblioteca nueva) o «Desde un Excel» (sumarlo a una existente).</span>
            <a className="boton primario" href={urlExportarBiblioteca(bid)} download>Exportar a Excel</a>
          </div>
          <p className="tenue">
            Para copiar <strong>un solo ítem</strong> a otra biblioteca, ábrelo y usa «Copiar a…». Para llevar <strong>recursos sueltos</strong>,
            márcalos en su pestaña y usa «Llevar a…».
          </p>
        </div>
      </div>
    </section>
  );
}
