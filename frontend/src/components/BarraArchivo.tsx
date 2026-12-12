import { useEffect, useRef } from 'react';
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
  const entrada = useRef<HTMLInputElement>(null);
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

  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey)) return;
      const k = e.key.toLowerCase();
      if (k === 's') { e.preventDefault(); void guardar('rino', e.shiftKey); }
      if (k === 'o') { e.preventDefault(); entrada.current?.click(); }
    };
    window.addEventListener('keydown', tecla);
    return () => window.removeEventListener('keydown', tecla);
  });

  return (
    <div className="barra-archivo" role="toolbar" aria-label="Archivo">
      <button type="button" className="boton" onClick={() => entrada.current?.click()} title="Ctrl+O">Abrir (.rino o PRESCOM)</button>
      {proyecto && (<>
        <button type="button" className="boton" onClick={() => void guardar('rino')} title="Ctrl+S">Guardar</button>
        <button type="button" className="boton" onClick={() => void guardar('rino', true)}>Guardar como…</button>
        <button type="button" className="boton" onClick={() => void guardar('ddp')}>Exportar a PRESCOM</button>
      </>)}
      <input ref={entrada} type="file" accept=".rino,.ddp" hidden
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void abrir(f); }} />
    </div>
  );
}
