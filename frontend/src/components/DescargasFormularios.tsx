import { useEffect, useRef, useState } from 'react';
import { abrirPdf, api, descargar, mensajeDe, nombreArchivo, type Formulario } from '../api';
import { useVistaMoneda } from '../moneda';
import type { ProyectoOut, RupeVerificacion } from '../types';
import { SelectorPapel, usePapelFormularios } from './SelectorPapel';
import './descargas.css';

type Formato = 'pdf' | 'xlsx';

const FORMULARIOS: { id: Formulario; titulo: string; detalle: string }[] = [
  { id: 'b1', titulo: 'Formulario B-1', detalle: 'Presupuesto por ítems y general de la obra' },
  { id: 'b2', titulo: 'Formulario B-2', detalle: 'Análisis de precios unitarios (una hoja por ítem)' },
];

/** Menú «Descargar»: cada formulario en PDF (listo para imprimir, formato del DBC) o en Excel, y el libro completo.
 *  El papel (carta, A4, oficio, doble carta) y la orientación elegidos arriba valen para todo lo que se descargue desde aquí. */
export function DescargasFormularios({ proyecto }: { proyecto: Pick<ProyectoOut, 'id' | 'nombre'> & { modalidad?: ProyectoOut['modalidad']; moneda?: string } }) {
  const [abierto, setAbierto] = useState(false);
  const [papelBase, setPapel] = usePapelFormularios();
  // Los documentos salen como se ve la app: en la moneda del proyecto o, si está en bolivianos, en la(s) que la persona eligió en «Monedas»
  // (con dos monedas, el total también va en la segunda). Aquí se puede pedir en bolivianos, p. ej. para presentar un formulario oficial.
  const vista = useVistaMoneda();
  const [enBolivianos, setEnBolivianos] = useState(false);
  const sigueLaVista = vista.principal.codigo !== 'BOB' || !!vista.secundaria;
  const papel = { ...papelBase, moneda: sigueLaVista && enBolivianos ? 'BOB' : undefined };
  const [ocupado, setOcupado] = useState<string | null>(null);
  const [error, setError] = useState('');
  const raiz = useRef<HTMLDivElement>(null);
  const [rupe, setRupe] = useState<RupeVerificacion | null>(null);
  const [forzar, setForzar] = useState(false);
  const virtual = proyecto.modalidad === 'virtual';

  async function verificarRupe() {
    try {
      setError('');
      setOcupado('rupe-verificar');
      setRupe(await api.rupeVerificacion(proyecto.id));
    } catch (e) {
      setError(mensajeDe(e));
    } finally {
      setOcupado(null);
    }
  }

  async function bajarRupe(archivo: string, nombre: string) {
    try {
      setError('');
      setOcupado(`rupe-${archivo}`);
      descargar(await api.rupeDescargar(proyecto.id, archivo, forzar), nombre);
    } catch (e) {
      setError(mensajeDe(e));
    } finally {
      setOcupado(null);
    }
  }

  useEffect(() => {
    if (!abierto) return;
    const fuera = (e: MouseEvent) => { if (!raiz.current?.contains(e.target as Node)) setAbierto(false); };
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') setAbierto(false); };
    document.addEventListener('mousedown', fuera);
    document.addEventListener('keydown', tecla);
    return () => { document.removeEventListener('mousedown', fuera); document.removeEventListener('keydown', tecla); };
  }, [abierto]);

  async function bajar(clave: string, formulario: Formulario | null, formato: Formato) {
    if (formato === 'pdf' && formulario) {  // el PDF se abre en una pestaña nueva; desde ahí se imprime o se guarda
      setError('');
      abrirPdf(api.rutaPdf(proyecto.id, formulario, papel));
      setAbierto(false);
      return;
    }
    try {
      setError('');
      setOcupado(clave);
      const base = formulario ? `formulario-${formulario.toUpperCase()}-${proyecto.nombre}` : `presupuesto-${proyecto.nombre}`;
      const blob = await api.exportar(proyecto.id, null, formulario, papel);
      descargar(blob, nombreArchivo(base, formato));
    } catch (e) {
      setError(mensajeDe(e));
    } finally {
      setOcupado(null);
    }
  }

  const boton = (clave: string, etiqueta: string, formulario: Formulario | null, formato: Formato) => (
    <button type="button" className="descarga-opcion" disabled={ocupado !== null} onClick={() => void bajar(clave, formulario, formato)}>
      {ocupado === clave ? 'Preparando…' : etiqueta}
    </button>
  );

  // La cinta de la barra superior pide abrir este menú
  useEffect(() => {
    const abrir = () => { setAbierto(true); raiz.current?.scrollIntoView({ block: 'center', behavior: 'smooth' }); };
    window.addEventListener('rinocost:descargas', abrir);
    return () => window.removeEventListener('rinocost:descargas', abrir);
  }, []);

  return (
    <div className="descargas" ref={raiz}>
      <button type="button" className="boton primario" aria-haspopup="true" aria-expanded={abierto} onClick={() => setAbierto(!abierto)}>
        Descargar ▾
      </button>
      {abierto && (
        <div className="descargas-menu" role="menu">
          <div className="descarga-grupo">
            <strong>Hoja y diseño</strong>
            <span className="tenue">Papel, orientación y diseño del PDF y del Excel</span>
            <SelectorPapel opciones={papelBase} onCambiar={setPapel} />
          </div>
          {sigueLaVista && (
            <div className="descarga-grupo">
              <strong>Moneda de los documentos</strong>
              <label className="descarga-moneda"><input type="radio" name="desc-moneda" checked={!enBolivianos} onChange={() => setEnBolivianos(false)} /> Como lo ves: {vista.principal.nombre}{vista.secundaria ? ` (y el total también en ${vista.secundaria.nombre})` : ''}</label>
              <label className="descarga-moneda"><input type="radio" name="desc-moneda" checked={enBolivianos} onChange={() => setEnBolivianos(true)} /> Solo en bolivianos <span className="tenue">(formularios oficiales)</span></label>
            </div>
          )}
          {FORMULARIOS.map((f) => (
            <div className="descarga-grupo" key={f.id}>
              <strong>{f.titulo}</strong>
              <span className="tenue">{f.detalle}</span>
              <div className="descarga-fila">
                {boton(`${f.id}-pdf`, 'Abrir PDF', f.id, 'pdf')}
                {boton(`${f.id}-xlsx`, 'Excel', f.id, 'xlsx')}
              </div>
            </div>
          ))}
          <div className="descarga-grupo">
            <strong>Mi presupuesto</strong>
            <span className="tenue">La tabla con las columnas que ves y en tu orden (no es un formulario oficial). En Excel, va dentro del libro completo.</span>
            <div className="descarga-fila">
              <button type="button" className="descarga-opcion" disabled={ocupado !== null}
                      onClick={() => { setError(''); abrirPdf(api.rutaPdfTabla(proyecto.id, papel)); setAbierto(false); }}>Abrir PDF</button>
            </div>
          </div>
          <div className="descarga-grupo">
            <strong>Libro completo</strong>
            <span className="tenue">B-1, resumen, análisis de precios y lista de recursos</span>
            <div className="descarga-fila">{boton('todo-xlsx', 'Excel completo', null, 'xlsx')}</div>
          </div>
          {virtual && (
            <div className="descarga-grupo">
              <strong>Propuesta virtual (RUPE)</strong>
              <span className="tenue">Archivos que el RUPE importa: B-3 (precios elementales) y cantidades por ítem. Primero verifica.</span>
              <div className="descarga-fila">
                <button type="button" className="descarga-opcion" disabled={ocupado !== null} onClick={() => void verificarRupe()}>
                  {ocupado === 'rupe-verificar' ? 'Verificando…' : 'Verificar para el RUPE'}
                </button>
              </div>
              {rupe && (
                <div role="status">
                  <p className={rupe.listo ? 'mensaje' : 'mensaje error'}>
                    {rupe.listo ? 'Listo para el RUPE' : `${rupe.errores} error(es) por corregir`}
                    {rupe.advertencias > 0 ? ` · ${rupe.advertencias} advertencia(s)` : ''} · {rupe.total_items} ítems · {rupe.recursos.material} materiales, {rupe.recursos.mano_obra} mano de obra, {rupe.recursos.equipo} equipo
                  </p>
                  <ul className="tenue" style={{ maxHeight: 140, overflow: 'auto', paddingLeft: 18, margin: 0 }}>
                    {rupe.problemas.filter((p) => p.nivel !== 'info').slice(0, 12).map((p, i) => (
                      <li key={i}>{p.nivel === 'error' ? '⛔ ' : '⚠ '}{p.mensaje}</li>
                    ))}
                  </ul>
                  {rupe.problemas.filter((p) => p.nivel !== 'info').length > 12 && <span className="tenue">…y más: están completos en «Control del presupuesto», hoja Revisión.</span>}
                </div>
              )}
              <div className="descarga-fila">
                {[
                  ['todo', 'Todo (ZIP)', `RUPE-${proyecto.nombre}.zip`],
                  ['b3_materiales', 'B-3 Materiales', 'B3-MATERIALES.xlsx'],
                  ['b3_mano_obra', 'B-3 Mano de obra', 'B3-MANO_DE_OBRA.xlsx'],
                  ['b3_equipo', 'B-3 Equipo', 'B3-MAQUINARIA_Y_EQUIPO.xlsx'],
                  ['cantidades', 'Cantidades', 'FORM_CANTIDADES.xlsx'],
                  ['control', 'Control', 'CONTROL_PRESUPUESTO.xlsx'],
                ].map(([clave, etiqueta, nombre]) => (
                  <button key={clave} type="button" className="descarga-opcion" disabled={ocupado !== null} onClick={() => void bajarRupe(clave, nombre)}>
                    {ocupado === `rupe-${clave}` ? 'Preparando…' : etiqueta}
                  </button>
                ))}
              </div>
              <label className="tenue"><input type="checkbox" checked={forzar} onChange={(e) => setForzar(e.target.checked)} /> Descargar aunque haya errores (solo para probar la importación)</label>
            </div>
          )}
          {error && <p className="mensaje error" role="alert">{error}</p>}
        </div>
      )}
    </div>
  );
}
