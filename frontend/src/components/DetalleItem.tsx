import { meses } from '../fechas';
import { useEffect, useRef, useState } from 'react';
import { importe, monedaDeEntrada, simbolo } from '../moneda';
import { Monto } from './Monto';
import { api, mensajeDe, type CambioLineas } from '../api';
import type { HojaB2Out, ItemOut, LineaApuOut, ModoRecursos, ProyectoOut } from '../types';
import { BuscadorApu } from './BuscadorApu';
import { BuscadorRecurso } from './BuscadorRecurso';
import { ChipSemaforo } from './Semaforo';
import { CeldaPrecio } from './CeldaPrecio';
import { Calculadoras } from './Calculadoras';
import { HojaB2Modal } from './HojaB2Modal';
import { HacerConIa } from './ia/HacerConIa';
import './hojab2.css';
import './buscador.css';
import { confirmar } from '../avisos';

const TIPOS = { material: 'Materiales', mano_obra: 'Mano de obra', equipo: 'Equipo' } as const;
const ORIGEN: Record<string, string> = {
  pliego: 'Pliego', biblioteca: 'Mi biblioteca', ambos: 'Pliego + biblioteca', manual: 'Agregado por mí',
};
const ORIGENES_RENDIMIENTO: [string, string][] = [
  ['manual', 'Manual'], ['medido', 'Medido en obra'], ['calculado', 'Calculado'], ['similar', 'De un ítem similar'],
  ['referencial', 'Referencial'], ['biblioteca', 'Mi biblioteca'], ['pendiente', 'Pendiente'],
];
const ESTADO_APU = { completo: 'completo', incompleto: 'incompleto', vacio: 'vacío' } as const;
const DATOS: Record<string, string> = {
  dosificacion: 'Dosificación', espesor: 'Espesor', cemento_minimo: 'Cemento mínimo',
  rendimiento_declarado: 'Rendimiento declarado', espera: 'Espera obligatoria',
};

function CeldaTexto({ valor, etiqueta, onGuardar }: { valor: string; etiqueta: string; onGuardar: (v: string) => Promise<void> }) {
  const [texto, setTexto] = useState(valor);
  useEffect(() => setTexto(valor), [valor]);
  return (
    <input
      className="mini"
      value={texto}
      aria-label={etiqueta}
      onChange={(e) => setTexto(e.target.value)}
      onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }}
      onBlur={() => { if (texto.trim() !== valor) onGuardar(texto.trim()).catch(() => setTexto(valor)); }}
    />
  );
}

interface Props {
  item: ItemOut;
  modo: ModoRecursos;
  bibliotecaIds: number[];
  onActualizar: (p: ProyectoOut) => void;
  onCambioLineas: (c: CambioLineas | ProyectoOut) => void;
  /** El proyecto del ítem: con él aparece «✨ Agente IA» (vincular APU y revisar rendimientos de este ítem). Sin él (o en una plantilla) no se ofrece. */
  proyecto?: ProyectoOut;
  /** Vista de referencia en otra moneda: los precios se ven pero no se editan. */
  soloLectura?: boolean;
  /** El editor ya está dentro de la hoja B-2: no se ofrece abrirla otra vez. */
  enHoja?: boolean;
}

interface NuevaLinea { descripcion: string; unidad: string; cantidad: string; precio: string }
const VACIA: NuevaLinea = { descripcion: '', unidad: '', cantidad: '', precio: '' };
const ROTULO_AGREGAR = { material: 'material', mano_obra: 'mano de obra', equipo: 'equipo' } as const;

/** Alta rápida dentro de una categoría: el tipo ya está fijado, así que no hay selector que confundir. */
function AgregarRecurso({ tipo, ocupado, onAgregar }: { tipo: LineaApuOut['tipo']; ocupado: boolean; onAgregar: (d: NuevaLinea) => Promise<void> }) {
  const [abierto, setAbierto] = useState(false);
  const [d, setD] = useState<NuevaLinea>(VACIA);
  const nombre = useRef<HTMLInputElement>(null);

  if (!abierto) {
    return (
      <div className="cat-agregar">
        <button type="button" className="enlace" onClick={() => setAbierto(true)}>+ Escribir {ROTULO_AGREGAR[tipo]} propio</button>
      </div>
    );
  }
  const enviar = () => {
    if (!d.descripcion.trim()) return;
    onAgregar(d).then(() => { setD(VACIA); nombre.current?.focus(); }).catch(() => undefined);
  };
  const tecla = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') { e.preventDefault(); enviar(); }
    if (e.key === 'Escape') setAbierto(false);
  };
  return (
    <div className="cat-agregar abierto" onKeyDown={tecla}>
      <input ref={nombre} autoFocus className="mini ancho" placeholder={`Nombre del ${ROTULO_AGREGAR[tipo]}`} aria-label={`Nombre del ${ROTULO_AGREGAR[tipo]}`}
             value={d.descripcion} onChange={(e) => setD({ ...d, descripcion: e.target.value })} />
      <input className="mini corto" placeholder="Unidad" aria-label="Unidad" value={d.unidad} onChange={(e) => setD({ ...d, unidad: e.target.value })} />
      <input className="mini corto" placeholder="Cantidad" aria-label="Cantidad por unidad del ítem" inputMode="decimal" value={d.cantidad}
             onChange={(e) => setD({ ...d, cantidad: e.target.value })} />
      <input className="mini corto" placeholder="Precio" aria-label="Precio" inputMode="decimal" value={d.precio} onChange={(e) => setD({ ...d, precio: e.target.value })} />
      <button type="button" className="boton primario" disabled={ocupado || !d.descripcion.trim()} onClick={enviar}>Agregar</button>
      <button type="button" className="boton" onClick={() => { setAbierto(false); setD(VACIA); }}>Listo</button>
    </div>
  );
}

export function DetalleItem({ item, modo, bibliotecaIds, onActualizar, onCambioLineas, proyecto, soloLectura = false, enHoja = false }: Props) {
  const [buscando, setBuscando] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  const [aplicarPrecio, setAplicarPrecio] = useState(true);
  const [hoja, setHoja] = useState<HojaB2Out | null>(null);
  const [verHoja, setVerHoja] = useState(false);
  const [recursoCalc, setRecursoCalc] = useState<LineaApuOut | null>(null);
  const [verAcero, setVerAcero] = useState(false);

  // Subtotales e importes vienen del servidor (mismo motor que el PDF y el Excel); se piden otra vez cuando cambia el APU.
  const firma = JSON.stringify(item.apu?.lineas.map((l) => [l.id, l.cantidad, l.precio_unitario]) ?? null);
  useEffect(() => {
    let vivo = true;
    if (!item.apu) { setHoja(null); return; }
    api.hojaB2(item.id).then((h) => vivo && setHoja(h)).catch(() => vivo && setHoja(null));
    return () => { vivo = false; };
  }, [item.id, firma]);

  async function ejecutar(accion: () => Promise<void>) {
    try {
      setError('');
      setOcupado(true);
      await accion();
    } catch (e) {
      setError(mensajeDe(e));
    } finally {
      setOcupado(false);
    }
  }

  // Para las celdas: si falla, avisa arriba y relanza para que la celda vuelva a su valor anterior.
  /** Editar o restablecer una línea: el servidor devuelve solo lo que cambió. */
  async function guardarLinea(accion: () => Promise<CambioLineas | ProyectoOut>) {
    try {
      setError('');
      onCambioLineas(await accion());
    } catch (e) {
      setError(mensajeDe(e));
      throw e;
    }
  }

  const soloPliego = () =>
    ejecutar(async () => onActualizar(await api.vincular(item.id, { apu_id: null, modo: 'pliego', recordar: false })));
  const quitar = async (l: LineaApuOut) => {
    if (l.requerido_por_pliego && !(await confirmar({ titulo: 'Lo pide el pliego', mensaje: `El pliego pide «${l.descripcion}». ¿Quitarlo de este APU de todos modos?`, peligro: true, aceptar: 'Quitar igual' }))) return;
    void ejecutar(async () => onActualizar(await api.eliminarLinea(l.id)));
  };
  const agregarDe = (tipo: LineaApuOut['tipo'], d: NuevaLinea) =>
    ejecutar(async () => {
      onActualizar(await api.agregarLinea(item.id, {
        tipo, descripcion: d.descripcion, unidad: d.unidad,
        cantidad: d.cantidad.trim() || null, precio_unitario: d.precio.trim() || null, moneda: monedaDeEntrada(),
      }));
    });

  const pend = item.apu?.pendientes ?? 0;

  return (
    <div className="detalle-caja">
      {error && <p className="mensaje error columna-completa" role="alert">{error}</p>}

      <div className="columna-completa">
        <div className="apu-resumen">
          <h4>
            APU del ítem
            {item.apu && <span className={`chip ${item.apu.estado}`}> {ESTADO_APU[item.apu.estado]}</span>}
          </h4>
          {proyecto && !proyecto.es_plantilla && (
            <HacerConIa proyecto={proyecto} onActualizar={onActualizar} tarea="apu" item={{ id: item.id, numero: item.numero, descripcion: item.descripcion }} />
          )}
          {item.apu && (
            <span className="apu-precio">
              {item.apu.precio != null ? <>Precio unitario <strong>{importe(item.apu.precio)}</strong> por {item.unidad}</> : <span className="tenue">Precio pendiente</span>}
              {' '}
              {!enHoja && <button type="button" className="boton" onClick={() => setVerHoja(true)}>Ver hoja B-2</button>}
              {' '}
              <button type="button" className="boton" title="Calculadoras opcionales: acero, mezclas, pintura, piezas y muros, razón entre recursos y cuadrilla" onClick={() => { setRecursoCalc(null); setVerAcero(true); }}>Calculadoras</button>
            </span>
          )}
        </div>

        <div className="cats">
          {(['material', 'mano_obra', 'equipo'] as const).map((tipo) => {
            const lineas = (item.apu?.lineas ?? []).filter((l) => l.tipo === tipo);
            const costo = new Map((hoja?.secciones.find((x) => x.tipo_recurso === tipo)?.lineas ?? []).map((x) => [x.id, x.costo]));
            return (
              <section key={tipo} className={`cat ${tipo}`} aria-label={TIPOS[tipo]}>
                <div className="cat-cab">
                  <h5>{TIPOS[tipo]} <span className="tenue">({lineas.length})</span></h5>
                  <span className="cat-sub" title="Suma de cantidad × precio de esta categoría">
                    Subtotal {importe(hoja?.subtotal_por_tipo[tipo] ?? null)}
                  </span>
                </div>
                {lineas.some((l) => l.semaforo && l.semaforo !== 'verde') && (
                  <p className="tenue nota">
                    Los colores dicen cuánto confiar en cada dato del método automático: <em>amarillo</em> suposición (nombre o APU
                    parecido), <em>naranja</em> estimación (mediana de tus APU, con rango), <em>rojo</em> sin respaldo (valor general:
                    revísalo). Al escribir tú una cantidad o un precio, la marca desaparece.
                  </p>
                )}
                {lineas.length === 0 ? (
                  <p className="tenue cat-vacia">Sin recursos de este tipo.</p>
                ) : (
                  <div className="tabla-caja">
                    <table className="tabla-apu">
                      <thead>
                        <tr>
                          <th>Recurso</th>
                          <th>Unidad</th>
                          <th className="num" title="Consumo o rendimiento por cada unidad del ítem. Ejemplos: kg de cemento por m²; horas-hombre por m².">Cantidad</th>
                          <th className="num">Precio ({simbolo()})</th>
                          <th className="num">Importe ({simbolo()})</th>
                          <th>Origen del rendimiento</th>
                          <th><span className="solo-lector">Quitar</span></th>
                        </tr>
                      </thead>
                      <tbody>
                        {lineas.map((l) => (
                        <tr key={l.id} className={l.estado === 'pendiente' ? 'pendiente' : ''} title={l.fuente ?? undefined}>
                          <td>
                            {l.descripcion}
                            {l.requerido_por_pliego && <span className="chip req"> pliego</span>}
                            <ChipSemaforo valor={l.confianza ? l.semaforo : null} titulo={l.fuente ?? undefined} />
                            <div className="tenue origen-dato">{ORIGEN[l.origen_dato] ?? l.origen_dato}</div>
                            <div style={{ display: 'flex', gap: 4, marginTop: 4 }}>
                              <button type="button" className="boton chico" title={`Calculadora para ${l.descripcion}`} onClick={() => { setRecursoCalc(l); setVerAcero(true); }}>Calcular</button>
                              {proyecto && !proyecto.es_plantilla && (
                                <HacerConIa proyecto={proyecto} onActualizar={onActualizar} tarea="apu" tareas={['apu']} etiqueta="✨ IA"
                                            item={{ id: item.id, numero: item.numero, descripcion: item.descripcion }}
                                            textoInicial={`Calcula el rendimiento (cantidad por ${item.unidad}) del recurso «${l.descripcion}» (${l.unidad}) en el ítem ${item.numero} «${item.descripcion.slice(0, 120)}» (item_id ${item.id}). Cantidad actual: ${l.cantidad ?? 'sin dato'}. Muestra la fórmula y los supuestos, y pregúntame los datos que te falten.`} />
                              )}
                            </div>
                            {l.confianza && l.confianza !== 'exacta' && l.fuente && (
                              <div className="tenue origen-dato">{l.fuente}</div>
                            )}
                            {l.estimacion?.cantidad && (
                              <div className="tenue estimacion-nota">Cantidad estimada: {l.estimacion.cantidad.nota}</div>
                            )}
                            {l.estimacion?.precio && (
                              <div className="tenue estimacion-nota">Precio estimado: {l.estimacion.precio.nota}</div>
                            )}
                          </td>
                          <td>
                            <CeldaTexto valor={l.unidad} etiqueta={`Unidad de ${l.descripcion}`}
                                        onGuardar={(v) => guardarLinea(() => api.editarLineaParcial(l.id, { unidad: v })).then(() => undefined)} />
                          </td>
                          <td className="num" title={l.origen_cantidad ? `Cantidad — ${l.origen_cantidad}` : undefined}>
                            <CeldaPrecio valor={l.cantidad} grupo={`cant-${item.id}`} ancho={96}
                                         etiqueta={`Cantidad de ${l.descripcion} por unidad del ítem`}
                                         onGuardar={(v) => guardarLinea(() => api.editarLineaParcial(l.id, { cantidad: v })).then(() => undefined)}
                                         valorBase={l.cantidad_base}
                                         onRestablecer={() => guardarLinea(() => api.restablecerLineaParcial(l.id, ['cantidad'])).then(() => undefined)} />
                          </td>
                          <td className="num" title={l.origen_precio ? `Precio — ${l.origen_precio}` : undefined}>
                            <CeldaPrecio valor={l.precio_unitario} convertir soloLectura={soloLectura} grupo={`prec-${item.id}`} ancho={96}
                                         etiqueta={`Precio de ${l.descripcion}`}
                                         onGuardar={(v) => guardarLinea(() => api.editarLineaParcial(l.id, { precio_unitario: v, moneda: monedaDeEntrada(), aplicar_precio_a_recurso: aplicarPrecio })).then(() => undefined)}
                                         valorBase={l.precio_base}
                                         onRestablecer={() => guardarLinea(() => api.restablecerLineaParcial(l.id, ['precio_unitario'], aplicarPrecio)).then(() => undefined)} />
                            {l.fecha_precio && (
                              <small className="tenue" style={{ display: 'block' }} title="Fecha del precio">
                                {meses(l.fecha_precio) >= 6 ? `⚠ hace ${meses(l.fecha_precio)} meses` : l.fecha_precio.split('-').reverse().join('/')}
                              </small>
                            )}
                          </td>
                          <td className="num" title="Cantidad × precio de esta línea, sin indirectos."><Monto v={costo.get(l.id) ?? null} /></td>
                          <td>
                            <select
                              className="mini"
                              value={l.origen_rendimiento}
                              aria-label={`Origen del rendimiento de ${l.descripcion}`}
                              onChange={(e) => void guardarLinea(() => api.editarLineaParcial(l.id, { origen_rendimiento: e.target.value })).catch(() => undefined)}
                            >
                              {ORIGENES_RENDIMIENTO.map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
                              {!ORIGENES_RENDIMIENTO.some(([valor]) => valor === l.origen_rendimiento) && (
                                <option value={l.origen_rendimiento}>{l.origen_rendimiento}</option>
                              )}
                            </select>
                          </td>
                          <td>
                            <button type="button" className="quitar" aria-label={`Quitar ${l.descripcion} del APU`} disabled={ocupado} onClick={() => quitar(l)}>×</button>
                          </td>
                        </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                <div className="cat-agregar-fila">
                  <BuscadorRecurso tipo={tipo} item={item} bibliotecaIds={bibliotecaIds} ocupado={ocupado} version={firma}
                                   onActualizar={onActualizar} onError={setError} />
                  <AgregarRecurso tipo={tipo} ocupado={ocupado} onAgregar={(d) => agregarDe(tipo, d)} />
                </div>
              </section>
            );
          })}
        </div>
        {item.apu ? (
          <>
            <label className="casilla">
              <input type="checkbox" checked={aplicarPrecio} onChange={(e) => setAplicarPrecio(e.target.checked)} />
              Al cambiar un precio, aplicarlo a todas las líneas de ese mismo recurso en el proyecto
            </label>
            <p className="tenue pie-detalle">
              {pend > 0
                ? `${pend === 1 ? 'Falta 1 línea' : `Faltan ${pend} líneas`} por completar: el ítem no tiene precio hasta que el APU esté completo.`
                : item.apu.lineas.length > 0 ? 'El precio del ítem sale de este APU.' : 'El APU no tiene líneas.'}{' '}
              Si cambias una cantidad, su origen pasa a «Manual»; elige otro si corresponde.{' '}
              {item.vinculo_confianza && !item.vinculo_confirmado && `Vinculado automáticamente (confianza ${item.vinculo_confianza}): revísalo.`}
            </p>
          </>
        ) : (
          <p className="tenue">Este ítem todavía no tiene APU. Búscalo en tus bibliotecas, usa los recursos del pliego o busca y agrega recursos en cada categoría.</p>
        )}

        <div className="acciones">
          <button type="button" className="boton" aria-expanded={buscando} disabled={ocupado || bibliotecaIds.length === 0} onClick={() => setBuscando(!buscando)}>
            {item.apu ? 'Buscar un ítem parecido para completar o cambiar' : 'Buscar un ítem parecido en mis bibliotecas'}
          </button>
          {item.requisitos.length > 0 && (
            <button type="button" className="boton" disabled={ocupado} onClick={() => void soloPliego()}>
              Usar solo los recursos del pliego
            </button>
          )}
        </div>
        {bibliotecaIds.length === 0 && <p className="tenue">Importa una biblioteca (Excel) para buscar APU.</p>}

        {buscando && (
          <BuscadorApu item={item} modo={modo} bibliotecaIds={bibliotecaIds} ocupado={ocupado} version={firma}
                       onActualizar={onActualizar} onError={setError} onCerrar={() => setBuscando(false)} />
        )}
      </div>

      {(item.requisitos.length > 0 || item.sin_materiales || item.datos_tecnicos.length > 0 || item.caracteristicas.length > 0) && (
        <details className="columna-completa pliego-caja">
          <summary>Lo que dice el pliego ({item.requisitos.length} {item.requisitos.length === 1 ? 'recurso' : 'recursos'})</summary>
          <div className="pliego-grupos">
      {(['material', 'mano_obra', 'equipo'] as const).map((tipo) => {
        const lista = item.requisitos.filter((r) => r.tipo === tipo);
        if (lista.length === 0) return null;
        return (
          <div key={tipo}>
            <h4>Pliego: {TIPOS[tipo].toLowerCase()}</h4>
            <ul>
              {lista.map((r) => (
                <li key={r.id} title={r.fragmento}>
                  {r.nombre}{r.unidad ? ` (${r.unidad})` : ''}{r.detalle ? ` — ${r.detalle}` : ''}{' '}
                  <span className="tenue">p. {r.pagina}</span>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
      {item.sin_materiales && <p className="tenue">La especificación indica que no requiere materiales.</p>}
      {item.datos_tecnicos.length > 0 && (
        <div>
          <h4>Datos técnicos</h4>
          <ul>
            {item.datos_tecnicos.map((d, i) => (
              <li key={i} title={d.fragmento}>
                {DATOS[d.tipo] ?? d.tipo}: <strong>{d.valor}</strong> <span className="tenue">p. {d.pagina}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {item.caracteristicas.length > 0 && (
        <div>
          <h4>Características mínimas</h4>
          <ul>{item.caracteristicas.map((c, i) => <li key={i}>{c}</li>)}</ul>
        </div>
      )}
          </div>
        </details>
      )}
      {verHoja && (
        <HojaB2Modal itemId={item.id} onCerrar={() => setVerHoja(false)} version={JSON.stringify(item)}
                     editor={<DetalleItem item={item} modo={modo} bibliotecaIds={bibliotecaIds} onActualizar={onActualizar} onCambioLineas={onCambioLineas} proyecto={proyecto} soloLectura={soloLectura} enHoja />} />
      )}
      {verAcero && <Calculadoras item={item} recurso={recursoCalc} onActualizar={onActualizar} onCerrar={() => setVerAcero(false)} />}
    </div>
  );
}
