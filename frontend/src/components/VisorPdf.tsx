import { useEffect, useRef, useState } from 'react';
import type { PDFDocumentProxy } from 'pdfjs-dist';
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import './visorpdf.css';

type Ajuste = 'ancho' | 'pagina';
const PASOS = [25, 50, 75, 100, 125, 150, 200, 300];
const MARGEN = 16;   // aire alrededor de cada hoja, en px

/**
 * Visor de PDF propio (pdf.js): dibuja cada hoja COMPLETA ajustada al ancho (o a la altura) del recuadro, sin depender del visor del navegador.
 * El visor integrado de Chrome/Edge calcula mal el ajuste cuando la página tiene zoom (la app se ve al 85 %) y corta la hoja por la derecha.
 * Al actualizarse el PDF (cada cambio de color o letra) se conserva el punto donde se estaba leyendo.
 */
export function VisorPdf({ blob, nombre = 'vista-previa.pdf', ajusteInicial = 'ancho' }: { blob: Blob | null; nombre?: string; ajusteInicial?: Ajuste }) {
  const caja = useRef<HTMLDivElement>(null);
  const hojas = useRef<HTMLDivElement>(null);
  const doc = useRef<PDFDocumentProxy | null>(null);
  const [docListo, setDocListo] = useState(0);        // cambia cada vez que se carga un PDF nuevo
  const [paginas, setPaginas] = useState(0);
  const [ajuste, setAjuste] = useState<Ajuste>(ajusteInicial);
  const [zoom, setZoom] = useState(100);              // % sobre el ajuste elegido
  const [ancho, setAncho] = useState(0);
  const [alto, setAlto] = useState(0);
  const [error, setError] = useState('');
  const [dibujando, setDibujando] = useState(false);

  // 1) cargar el PDF
  useEffect(() => {
    if (!blob) return;
    let cancelado = false;
    (async () => {
      try {
        const pdfjs = await import('pdfjs-dist');
        pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;
        const datos = new Uint8Array(await blob.arrayBuffer());
        const nuevo = await pdfjs.getDocument({ data: datos }).promise;
        if (cancelado) { void nuevo.destroy(); return; }
        const anterior = doc.current;
        doc.current = nuevo;
        void anterior?.destroy();
        setPaginas(nuevo.numPages);
        setError('');
        setDocListo((n) => n + 1);
      } catch (e) {
        if (!cancelado) setError(e instanceof Error ? e.message : 'No se pudo leer el PDF.');
      }
    })();
    return () => { cancelado = true; };
  }, [blob]);
  useEffect(() => () => { void doc.current?.destroy(); doc.current = null; }, []);

  // 2) medir el recuadro (con una pequeña espera para no redibujar en cada píxel al cambiar el tamaño de la ventana)
  useEffect(() => {
    const el = caja.current;
    if (!el) return;
    let reloj = 0;
    const medir = () => { setAncho(el.clientWidth); setAlto(el.clientHeight); };
    medir();
    const ro = new ResizeObserver(() => { window.clearTimeout(reloj); reloj = window.setTimeout(medir, 150); });
    ro.observe(el);
    return () => { ro.disconnect(); window.clearTimeout(reloj); };
  }, []);

  // 3) dibujar todas las hojas; se arman aparte y se cambian de una vez, para que no parpadee ni salte la lectura
  useEffect(() => {
    const d = doc.current, destino = hojas.current, marco = caja.current;
    if (!d || !destino || !marco || ancho <= 0) return;
    let cancelado = false;
    const tareas: { cancel: () => void }[] = [];
    (async () => {
      setDibujando(true);
      try {
        const nitidez = Math.min(2.5, Math.max(1, window.devicePixelRatio || 1));
        const nuevas = document.createDocumentFragment();
        for (let n = 1; n <= d.numPages; n++) {
          const pagina = await d.getPage(n);
          if (cancelado) return;
          const base = pagina.getViewport({ scale: 1 });
          const libreAncho = Math.max(80, ancho - 2 * MARGEN);
          const libreAlto = Math.max(80, alto - 2 * MARGEN);
          const ajustado = ajuste === 'ancho' ? libreAncho / base.width : Math.min(libreAncho / base.width, libreAlto / base.height);
          const escala = ajustado * (zoom / 100);
          const vista = pagina.getViewport({ scale: escala * nitidez });
          const lienzo = document.createElement('canvas');
          lienzo.width = Math.floor(vista.width);
          lienzo.height = Math.floor(vista.height);
          lienzo.style.width = `${Math.floor(base.width * escala)}px`;
          lienzo.style.height = `${Math.floor(base.height * escala)}px`;
          lienzo.setAttribute('role', 'img');
          lienzo.setAttribute('aria-label', `Hoja ${n} de ${d.numPages}`);
          const contexto = lienzo.getContext('2d');
          if (!contexto) throw new Error('El navegador no permite dibujar el PDF.');
          const tarea = pagina.render({ canvasContext: contexto, viewport: vista });
          tareas.push(tarea);
          await tarea.promise;
          const hoja = document.createElement('div');
          hoja.className = 'visor-hoja';
          hoja.appendChild(lienzo);
          nuevas.appendChild(hoja);
        }
        if (cancelado) return;
        const antes = marco.scrollHeight > marco.clientHeight ? marco.scrollTop / (marco.scrollHeight - marco.clientHeight) : 0;
        destino.replaceChildren(nuevas);
        marco.scrollTop = antes * Math.max(0, marco.scrollHeight - marco.clientHeight);
        setError('');
      } catch (e) {
        if (!cancelado && !(e instanceof Error && e.name === 'RenderingCancelledException')) setError(e instanceof Error ? e.message : 'No se pudo dibujar el PDF.');
      } finally {
        if (!cancelado) setDibujando(false);
      }
    })();
    return () => { cancelado = true; tareas.forEach((t) => t.cancel()); };
  }, [docListo, ancho, alto, ajuste, zoom]);

  const masZoom = () => setZoom((z) => PASOS.find((p) => p > z) ?? z);
  const menosZoom = () => setZoom((z) => [...PASOS].reverse().find((p) => p < z) ?? z);
  const abrir = () => { if (!blob) return; const u = URL.createObjectURL(blob); window.open(u, '_blank'); window.setTimeout(() => URL.revokeObjectURL(u), 5 * 60 * 1000); };
  const descargar = () => {
    if (!blob) return;
    const u = URL.createObjectURL(blob), a = document.createElement('a');
    a.href = u; a.download = nombre; a.click();
    window.setTimeout(() => URL.revokeObjectURL(u), 10_000);
  };

  return (
    <div className="visor-pdf">
      <div className="visor-barra" role="toolbar" aria-label="Controles de la vista previa">
        <div className="visor-grupo" role="group" aria-label="Ajuste">
          <button type="button" className={ajuste === 'ancho' && zoom === 100 ? 'boton chico activo' : 'boton chico'} aria-pressed={ajuste === 'ancho'} onClick={() => { setAjuste('ancho'); setZoom(100); }}>Ancho</button>
          <button type="button" className={ajuste === 'pagina' && zoom === 100 ? 'boton chico activo' : 'boton chico'} aria-pressed={ajuste === 'pagina'} onClick={() => { setAjuste('pagina'); setZoom(100); }}>Hoja entera</button>
        </div>
        <div className="visor-grupo" role="group" aria-label="Acercar o alejar">
          <button type="button" className="boton chico" onClick={menosZoom} disabled={zoom <= PASOS[0]!} aria-label="Alejar">−</button>
          <output className="visor-zoom" aria-live="polite">{zoom}%</output>
          <button type="button" className="boton chico" onClick={masZoom} disabled={zoom >= PASOS[PASOS.length - 1]!} aria-label="Acercar">＋</button>
        </div>
        {paginas > 0 && <span className="visor-paginas">{paginas === 1 ? '1 hoja' : `${paginas} hojas`}</span>}
        <span className="visor-espacio" />
        <button type="button" className="boton chico" onClick={abrir} disabled={!blob}>Abrir en otra pestaña</button>
        <button type="button" className="boton chico" onClick={descargar} disabled={!blob}>Descargar PDF</button>
      </div>
      <div className="visor-marco" ref={caja} tabIndex={0} aria-label="Vista previa del formulario (se desplaza con el mouse o las flechas)">
        <div className="visor-hojas" ref={hojas} />
        {dibujando && paginas === 0 && <p className="tenue visor-msg" role="status">Dibujando…</p>}
        {error && <p className="mensaje error visor-msg" role="alert">{error}</p>}
      </div>
    </div>
  );
}
