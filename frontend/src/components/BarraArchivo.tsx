import { useEffect, useRef, useState } from 'react';
import { EVENTO_ARCHIVO, GRUPOS_ARCHIVO, type AccionArchivo } from '../archivo';
import { EVENTO_SESION_VENCIDA } from '../api';
import { rastrear } from '../actividad';

type Props = { proyecto: { id: number; nombre: string } | null; onAbierto: (id: number) => void;
  onMensaje: (texto: string, error: boolean) => void };

// El «Guardar» reescribe el mismo archivo (Chrome y Edge); en otros navegadores se descarga.
const destinos = new Map<number, any>();

async function pedirSinRastro(ruta: string, init?: RequestInit) {
  const r = await fetch('/api/archivos' + ruta, init);
  if (r.status === 401) window.dispatchEvent(new Event(EVENTO_SESION_VENCIDA)); // la sesión venció: vuelve a la pantalla de acceso
  if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? `Error ${r.status}`);
  return r;
}
const pedir = (ruta: string, init?: RequestInit) => rastrear(`/archivos${ruta}`, init?.method ?? 'GET', pedirSinRastro(ruta, init));

export default function BarraArchivo({ proyecto, onAbierto, onMensaje }: Props) {
  const entradaRino = useRef<HTMLInputElement>(null);
  const entradaDdp = useRef<HTMLInputElement>(null);
  const caja = useRef<HTMLDivElement>(null);
  const [abierto, setAbierto] = useState(false);
  const fallo = (e: unknown) => {
    if ((e as Error).name !== 'AbortError') onMensaje((e as Error).message, true);
  };

  async function guardar(tipo: 'rino' | 'ddp', como = false) {
    if (!proyecto) return;
    try {
      const { id } = proyecto;
      const nombre = `${proyecto.nombre.replace(/[\\/:*?"<>|]/g, '').slice(0, 80) || 'proyecto'}.${tipo}`;
      const elegir = (window as any).showSaveFilePicker;
      let destino = tipo === 'rino' && !como ? destinos.get(id) : undefined;
      // el cuadro se abre antes de pedir los datos: el navegador exige que siga al clic
      if (!destino && elegir) destino = await elegir({ suggestedName: nombre });
      const r = await pedir(`/${id}/${tipo}`);
      const datos = await r.blob();
      if (destino) {
        const w = await destino.createWritable();
        await w.write(datos);
        await w.close();
        if (tipo === 'rino') destinos.set(id, destino);
      } else {
        const a = document.createElement('a');
        a.href = URL.createObjectURL(datos);
        a.download = nombre;
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 1000);
      }
      const avisos = decodeURIComponent(r.headers.get('X-Avisos') ?? '');
      onMensaje(`Archivo guardado.${avisos ? ' Revisa: ' + avisos : ''}`, false);
    } catch (e) {
      fallo(e);
    }
  }

  async function abrir(archivo: File) {
    try {
      const form = new FormData();
      form.append('archivo', archivo);
      const { id, informe } = await (await pedir('/abrir', { method: 'POST', body: form })).json();
      onAbierto(id);
      // Un .DDP de PRESCOM trae la comprobación de precios: se muestra después de abrir (que limpia el mensaje anterior).
      if (informe?.mensaje) onMensaje(informe.mensaje, !informe.coincide);
    } catch (e) {
      fallo(e);
    }
  }

  const hacer = (a: AccionArchivo) => {
    setAbierto(false);
    if (a === 'abrir') entradaRino.current?.click();
    else if (a === 'importar') entradaDdp.current?.click();
    else if (a === 'guardar') void guardar('rino');
    else if (a === 'guardarComo') void guardar('rino', true);
    else if (a === 'exportar') void guardar('ddp');
  };
  const hacerRef = useRef(hacer);
  hacerRef.current = hacer;

  // La cinta de la barra superior y los atajos usan las mismas acciones que el menú
  useEffect(() => {
    const pedida = (e: Event) => hacerRef.current((e as CustomEvent<AccionArchivo>).detail);
    const tecla = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey)) return;
      const k = e.key.toLowerCase();
      if (k === 's') { e.preventDefault(); hacerRef.current(e.shiftKey ? 'guardarComo' : 'guardar'); }
      if (k === 'o') { e.preventDefault(); hacerRef.current('abrir'); }
    };
    window.addEventListener(EVENTO_ARCHIVO, pedida);
    window.addEventListener('keydown', tecla);
    return () => { window.removeEventListener(EVENTO_ARCHIVO, pedida); window.removeEventListener('keydown', tecla); };
  }, []);

  // El menú se cierra al pulsar fuera o con Escape
  useEffect(() => {
    if (!abierto) return;
    const fuera = (e: MouseEvent) => { if (!caja.current?.contains(e.target as Node)) setAbierto(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setAbierto(false); };
    document.addEventListener('mousedown', fuera);
    document.addEventListener('keydown', esc);
    return () => { document.removeEventListener('mousedown', fuera); document.removeEventListener('keydown', esc); };
  }, [abierto]);

  const alElegir = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    e.target.value = '';
    if (f) void abrir(f);
  };

  return (
    <div className="barra-archivo" ref={caja}>
      <button type="button" className="boton menu-archivo-btn" aria-haspopup="menu" aria-expanded={abierto} onClick={() => setAbierto((a) => !a)}>
        Archivo <span aria-hidden="true">▾</span>
      </button>
      {abierto && (
        <div className="menu-archivo" role="menu" aria-label="Archivo">
          {GRUPOS_ARCHIVO.map((g) => {
            const acciones = g.acciones.filter((a) => proyecto || !a.conProyecto);
            return (
              <div key={g.titulo} className="menu-archivo-grupo" role="group" aria-label={g.titulo}>
                <span className="menu-archivo-titulo">{g.titulo}</span>
                {acciones.map((a) => (
                  <button key={a.id} type="button" role="menuitem" className="menu-archivo-item" title={a.ayuda} onClick={() => hacer(a.id)}>
                    <span>{a.titulo}</span>{a.atajo && <kbd>{a.atajo}</kbd>}
                  </button>
                ))}
              </div>
            );
          })}
        </div>
      )}
      <input ref={entradaRino} type="file" accept=".rino" hidden onChange={alElegir} />
      <input ref={entradaDdp} type="file" accept=".ddp" hidden onChange={alElegir} />
    </div>
  );
}
