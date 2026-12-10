import { useEffect, useMemo, useRef, useState } from 'react';
import { api, mensajeDe } from '../api';
import { ESTADOS, conSigno, filtroVacio, numero, porcentaje, sinCriterios } from '../bim/estados';
import { nombreCantidad } from '../bim/nombresCantidad';
import type { FiltroBim, ItemComparacionBim, ModeloBimOut, OpcionBim, OpcionesBim, PrevisualizacionBim, VinculoBimOut } from '../types';
import { Ventana } from './Ventana';

export interface InicialVinculo {
  itemId?: number;
  modeloId?: number;
  filtro?: FiltroBim;
  /** Si viene, se está EDITANDO este vínculo. */
  vinculo?: VinculoBimOut & { item_id: number };
}

interface Props {
  proyectoId: number;
  modelos: ModeloBimOut[]; // solo los listos
  items: ItemComparacionBim[];
  inicial: InicialVinculo;
  onGuardado: () => void;
  onCerrar: () => void;
}

const clave = (conjunto: string | null, nombre: string) => `${conjunto ?? ''}|${nombre}`;
const CONTAR = '__elementos__';

/** Lista de casillas con buscador, para elegir una o varias clases, tipos, niveles o materiales. */
function ListaFiltro({ titulo, opciones, elegidos, onCambio, etiquetaVacio }: {
  titulo: string; opciones: OpcionBim[]; elegidos: string[]; onCambio: (v: string[]) => void; etiquetaVacio: string;
}) {
  const [q, setQ] = useState('');
  const visibles = useMemo(() => {
    const t = q.trim().toLowerCase();
    return t ? opciones.filter((o) => (o.valor || etiquetaVacio).toLowerCase().includes(t)) : opciones;
  }, [opciones, q, etiquetaVacio]);
  const alternar = (v: string) => onCambio(elegidos.includes(v) ? elegidos.filter((x) => x !== v) : [...elegidos, v]);
  return (
    <fieldset className="bim-lista-filtro">
      <legend>{titulo}{elegidos.length > 0 && <span className="chip req">{elegidos.length}</span>}</legend>
      {opciones.length > 8 && <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar…" aria-label={`Buscar en ${titulo}`} />}
      <div className="bim-lista-caja" role="group" aria-label={titulo}>
        {opciones.length === 0 ? <span className="tenue">El modelo no tiene.</span> : visibles.map((o) => (
          <label key={o.valor || '∅'} className="casilla">
            <input type="checkbox" checked={elegidos.includes(o.valor)} onChange={() => alternar(o.valor)} />
            <span>{o.valor || etiquetaVacio} <small className="tenue">({o.elementos})</small></span>
          </label>
        ))}
      </div>
      {elegidos.length > 0 && <button type="button" className="boton chico" onClick={() => onCambio([])}>Quitar selección</button>}
    </fieldset>
  );
}

export function VincularBim({ proyectoId, modelos, items, inicial, onGuardado, onCerrar }: Props) {
  const editando = inicial.vinculo;
  const [itemId, setItemId] = useState<number | ''>(inicial.itemId ?? editando?.item_id ?? '');
  const [modeloId, setModeloId] = useState<number>(inicial.modeloId ?? editando?.modelo_id ?? modelos[0]?.id ?? 0);
  const [filtro, setFiltro] = useState<FiltroBim>(inicial.filtro ?? editando?.filtro ?? filtroVacio());
  const [cantidadClave, setCantidadClave] = useState<string>(editando ? clave(editando.conjunto, editando.nombre) : '');
  const [factorTexto, setFactorTexto] = useState(editando ? String(editando.factor).replace('.', ',') : '1');
  const [nota, setNota] = useState(editando?.nota ?? '');
  const [opciones, setOpciones] = useState<OpcionesBim | null>(null);
  const [prev, setPrev] = useState<PrevisualizacionBim | null>(null);
  const [error, setError] = useState('');
  const [guardando, setGuardando] = useState(false);
  const peticion = useRef(0);

  const item = items.find((i) => i.item_id === itemId) ?? null;
  const factor = Number(factorTexto.replace(',', '.'));
  const factorValido = Number.isFinite(factor) && factor > 0;
  const hayCriterios = !sinCriterios(filtro);

  useEffect(() => {
    setOpciones(null);
    api.opcionesBim(proyectoId, modeloId).then(setOpciones).catch((e) => setError(mensajeDe(e)));
  }, [proyectoId, modeloId]);

  // Vista previa en vivo: cada cambio recalcula (con una pausa corta) lo que daría este vínculo, sin guardar nada.
  const seleccion = cantidadClave ? cantidadClave.split('|') : null;
  useEffect(() => {
    if (!hayCriterios || !factorValido) { setPrev(null); return; }
    const n = ++peticion.current;
    const t = setTimeout(() => {
      api.previsualizarVinculoBim(proyectoId, {
        modelo_id: modeloId, filtro, conjunto: seleccion && seleccion[0] ? seleccion[0] : null, nombre: seleccion ? seleccion.slice(1).join('|') : null,
        factor, item_id: itemId === '' ? null : itemId,
      }).then((p) => { if (n === peticion.current) { setPrev(p); setError(''); } })
        .catch((e) => { if (n === peticion.current) setError(mensajeDe(e)); });
    }, 300);
    return () => clearTimeout(t);
  }, [proyectoId, modeloId, filtro, cantidadClave, factor, factorValido, hayCriterios, itemId]); // eslint-disable-line react-hooks/exhaustive-deps

  // Si todavía no se eligió qué cantidad sumar, se propone la primera que se puede comparar y que traen todos los elementos.
  useEffect(() => {
    if (!prev || cantidadClave) return;
    const ok = prev.cantidades.filter((c) => c.compatible !== false);
    const mejor = ok.find((c) => c.en_elementos === prev.elementos && c.nombre !== CONTAR) ?? ok.find((c) => c.nombre !== CONTAR) ?? ok[0];
    if (mejor) setCantidadClave(clave(mejor.conjunto, mejor.nombre));
  }, [prev, cantidadClave]);

  const puedeGuardar = itemId !== '' && hayCriterios && factorValido && !!seleccion && !guardando;

  async function guardar() {
    if (itemId === '' || !seleccion) return;
    setGuardando(true);
    setError('');
    const cuerpo = {
      item_id: itemId, modelo_id: modeloId, filtro, conjunto: seleccion[0] || null, nombre: seleccion.slice(1).join('|'), factor, nota: nota.trim() || null,
    };
    try {
      if (editando) await api.editarVinculoBim(proyectoId, editando.id, cuerpo);
      else await api.crearVinculoBim(proyectoId, cuerpo);
      onGuardado();
    } catch (e) {
      setError(mensajeDe(e));
      setGuardando(false);
    }
  }

  const poner = (campo: keyof FiltroBim) => (v: string[]) => setFiltro((f) => ({ ...f, [campo]: v }));
  const est = prev?.comparacion ? ESTADOS[prev.comparacion.estado] : null;

  const pie = (
    <>
      <span className="tenue">{!hayCriterios ? 'Elige al menos un criterio.' : itemId === '' ? 'Elige el ítem.' : !seleccion ? 'Elige qué cantidad sumar.' : ''}</span>
      <div className="acciones">
        <button type="button" className="boton" onClick={onCerrar}>Cancelar</button>
        <button type="button" className="boton primario" disabled={!puedeGuardar} onClick={() => void guardar()}>{guardando ? 'Guardando…' : editando ? 'Guardar cambios' : 'Guardar vínculo'}</button>
      </div>
    </>
  );

  return (
    <Ventana titulo={editando ? 'Editar vínculo con el modelo' : 'Vincular elementos del modelo a un ítem'} navegar={false} clase="ancha" pie={pie} onCerrar={onCerrar}>
      <div className="bim-vincular">
        <section>
          <h4>1. ¿A qué ítem?</h4>
          {inicial.itemId !== undefined || editando ? (
            <p><span className="tenue">Ítem N.º {item?.numero}</span> · <strong>{item?.descripcion ?? '…'}</strong> <span className="tenue">({item?.unidad})</span></p>
          ) : (
            <select value={itemId} onChange={(e) => { setItemId(e.target.value ? Number(e.target.value) : ''); setCantidadClave(''); }} aria-label="Ítem">
              <option value="">Elige un ítem…</option>
              {items.map((i) => <option key={i.item_id} value={i.item_id}>{i.numero}. {i.descripcion} ({i.unidad})</option>)}
            </select>
          )}
          {modelos.length > 1 && (
            <label className="campo-linea">Modelo
              <select value={modeloId} disabled={!!editando} onChange={(e) => { setModeloId(Number(e.target.value)); setFiltro(filtroVacio()); setCantidadClave(''); }}>
                {modelos.map((m) => <option key={m.id} value={m.id}>{m.archivo}</option>)}
              </select>
            </label>
          )}

          <h4>2. ¿Qué elementos del modelo?</h4>
          <p className="tenue bim-nota">Se suman los elementos que cumplan <b>todos</b> los grupos que elijas (dentro de un grupo vale cualquiera).</p>
          {filtro.global_ids.length > 0 && (
            <p className="mensaje" role="status">
              {filtro.global_ids.length} {filtro.global_ids.length === 1 ? 'elemento elegido' : 'elementos elegidos'} en el visor.{' '}
              <button type="button" className="boton chico" onClick={() => poner('global_ids')([])}>Quitar</button>
            </p>
          )}
          {opciones === null ? <p className="tenue">Cargando opciones…</p> : (
            <div className="bim-filtros-grid">
              <ListaFiltro titulo="Clase" opciones={opciones.clases} elegidos={filtro.clases} onCambio={poner('clases')} etiquetaVacio="(ninguna)" />
              <ListaFiltro titulo="Nivel" opciones={opciones.niveles} elegidos={filtro.niveles} onCambio={poner('niveles')} etiquetaVacio="(sin nivel)" />
              <ListaFiltro titulo="Tipo" opciones={opciones.tipos} elegidos={filtro.tipos} onCambio={poner('tipos')} etiquetaVacio="(sin tipo)" />
              <ListaFiltro titulo="Material" opciones={opciones.materiales} elegidos={filtro.materiales} onCambio={poner('materiales')} etiquetaVacio="(sin material)" />
            </div>
          )}
        </section>

        <section>
          <h4>3. ¿Qué cantidad sumar?</h4>
          {!hayCriterios ? <p className="tenue">Elige primero los elementos.</p> : prev === null ? <p className="tenue">Calculando…</p> : prev.cantidades.length === 0 ? (
            <p className="tenue">Ningún elemento cumple estos criterios.</p>
          ) : (
            <div className="bim-cantidades" role="radiogroup" aria-label="Cantidad a sumar">
              {prev.cantidades.map((c) => {
                const k = clave(c.conjunto, c.nombre);
                const sirve = c.compatible !== false;
                return (
                  <label key={k} className={`casilla bim-cantidad${sirve ? '' : ' no-sirve'}`} title={c.conjunto ? `${c.conjunto} · ${c.nombre}` : 'Cuenta los elementos'}>
                    <input type="radio" name="cantidad" checked={cantidadClave === k} disabled={!sirve} onChange={() => setCantidadClave(k)} />
                    <span>
                      {c.nombre === CONTAR ? 'Contar elementos' : nombreCantidad(c.nombre)}{' '}
                      <b>{numero(c.total)} {c.unidad === 'u' ? '' : c.unidad}</b>
                      <small className="tenue"> · en {c.en_elementos} de {prev.elementos}</small>
                      {!sirve && <small className="bim-parcial"> · no se puede comparar con «{item?.unidad}»</small>}
                    </span>
                  </label>
                );
              })}
            </div>
          )}
          <div className="bim-fila-campos">
            <label>Factor
              <input type="text" inputMode="decimal" value={factorTexto} onChange={(e) => setFactorTexto(e.target.value)} aria-invalid={!factorValido} style={{ width: '6em' }} />
            </label>
            <span className="tenue bim-nota">Multiplica lo que suma (por ejemplo 2 si el revoque va por las dos caras). Normalmente 1.</span>
          </div>
          {!factorValido && <p className="mensaje error" role="alert">El factor debe ser un número mayor que cero.</p>}
          <label className="campo-linea">Nota (opcional)
            <input type="text" value={nota} maxLength={300} onChange={(e) => setNota(e.target.value)} placeholder="Por qué se vinculó así" style={{ width: '100%' }} />
          </label>

          <h4>Resultado</h4>
          <div className="bim-resultado" aria-live="polite" data-testid="resultado-vinculo">
            {!prev ? <p className="tenue">Elige los elementos y la cantidad para ver el resultado.</p> : (
              <>
                <p>Elementos que cumplen: <b>{prev.elementos}</b></p>
                {prev.resultado && (
                  <>
                    <p>Cantidad del modelo: <b>{prev.resultado.cantidad === null ? 'no se pudo calcular' : `${numero(prev.resultado.cantidad)} ${item?.unidad ?? ''}`}</b></p>
                    {prev.resultado.aviso && <p className="mensaje bim-grande">{prev.resultado.aviso}</p>}
                  </>
                )}
                {prev.comparacion && prev.resultado?.cantidad !== null && (
                  <p>
                    B-1: <b>{numero(prev.comparacion.cantidad_b1)} {prev.comparacion.unidad}</b>
                    {prev.comparacion.diferencia !== null && <> · Diferencia: <b>{conSigno(prev.comparacion.diferencia)}</b> ({porcentaje(prev.comparacion.porcentaje)})</>}
                    {est && <span className={`chip ${est.chip}`} title={est.ayuda}>{est.titulo}</span>}
                  </p>
                )}
                {prev.comparacion?.bloqueado && <p className="tenue bim-nota">Este ítem viene del B-1: el modelo solo se compara, su cantidad no se modifica.</p>}
              </>
            )}
          </div>
          {error && <p className="mensaje error" role="alert">{error}</p>}
        </section>
      </div>
    </Ventana>
  );
}
