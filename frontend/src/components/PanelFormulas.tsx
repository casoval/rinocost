import { useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import {
  agregarCargoFinal, agregarPaso, alternarBase, baseTexto, nombreEditable, renombrarPaso, avisoRango, borrarPaso, bs, copia, directoDe, disponibles, etiquetaVista, formulaTexto, mapaLetras, moverPaso,
  moverSeccion, borrarSeccion, nombreCorto, problemasPaso, totalDe, usosDePaso, usosDeSeccion,
} from '../modeloCalculo';
import type { ModeloCostos, ProbarModeloOut, SeccionModelo } from '../types';
import { confirmar } from '../avisos';

const PLURAL: Record<string, string> = { material: 'materiales', mano_obra: 'mano de obra', equipo: 'equipo' };
const TIPO_TXT: Record<string, string> = { material: 'Suma tus materiales', mano_obra: 'Suma tu mano de obra', equipo: 'Suma tu equipo' };

interface Props {
  modelo: ModeloCostos;
  /** Si falta, la tabla es de solo lectura. */
  onCambiar?: (m: ModeloCostos) => void;
  /** Modo simple: solo nombre, porcentaje y sobre qué se calcula, sin letras ni fórmulas. */
  simple?: boolean;
}

export function PanelFormulas({ modelo, onCambiar, simple = false }: Props) {
  return simple ? <TablaSimple modelo={modelo} onCambiar={onCambiar} /> : <PanelExperto modelo={modelo} onCambiar={onCambiar} />;
}

/** La lista de fórmulas de un modelo: una letra por concepto, su porcentaje, sobre qué se calcula y cuánto da con costos de ejemplo. */
function PanelExperto({ modelo, onCambiar }: Omit<Props, 'simple'>) {
  const editable = !!onCambiar;
  const [ej, setEj] = useState({ mat: '100', mo: '50', eq: '10' });
  const [res, setRes] = useState<ProbarModeloOut | null>(null);
  const [abierto, setAbierto] = useState<string | null>(null);   // paso cuya fórmula se está eligiendo
  const mapa = useMemo(() => mapaLetras(modelo), [modelo]);
  const cambiar = (m: ModeloCostos) => onCambiar?.(m);
  const editar = (fn: (m: ModeloCostos) => void) => { const x = copia(modelo); fn(x); cambiar(x); };

  // El cálculo lo hace el servidor (una sola fuente de verdad). Se pide con una pausa corta mientras se escribe.
  const firma = JSON.stringify(modelo) + '|' + ej.mat + '|' + ej.mo + '|' + ej.eq;
  useEffect(() => {
    let vigente = true;
    const t = window.setTimeout(() => {
      api.probarModelo(modelo, ej.mat || '0', ej.mo || '0', ej.eq || '0').then((r) => { if (vigente) setRes(r); }).catch(() => { if (vigente) setRes(null); });
    }, 200);
    return () => { vigente = false; window.clearTimeout(t); };
  }, [firma]);   // eslint-disable-line react-hooks/exhaustive-deps

  const ok = res && res.problemas.length === 0 ? res : null;
  const vDirecto = (s: SeccionModelo) => (ok && s.tipo_recurso ? ok.directos?.[s.tipo_recurso] : undefined);
  const vPaso = (codigo: string) => ok?.lineas?.find((l) => l.codigo === codigo)?.valor;
  const vTotal = (s: SeccionModelo) => ok?.secciones?.[s.codigo];
  const importe = (v: string | undefined) => (v === undefined ? '—' : bs(v));
  const columnas = editable ? 6 : 5;
  const totalesLetras = modelo.secciones.map((s) => mapa.get(s.codigo)?.letra).filter(Boolean).join(' + ');

  const campoEj = (clave: 'mat' | 'mo' | 'eq', texto: string, tipo: string) => (
    <label className={`ej-campo t-${tipo}`}>{texto}
      <input inputMode="decimal" aria-label={`Costo de ejemplo de ${texto.toLowerCase()}`} value={ej[clave]}
        onChange={(e) => setEj((p) => ({ ...p, [clave]: e.target.value.replace(',', '.') }))} />
    </label>
  );

  return (
    <div className="formulas-caja">
      <div className="ej-barra" role="group" aria-label="Costos de ejemplo">
        <span className="ej-titulo"><strong>Probar con costos de ejemplo</strong> <span className="tenue">(montos por unidad de ítem, en la moneda que quieras: las fórmulas son porcentajes; no se guardan)</span></span>
        {campoEj('mat', 'Materiales', 'material')}{campoEj('mo', 'Mano de obra', 'mano_obra')}{campoEj('eq', 'Equipo', 'equipo')}
      </div>

      <div className="tabla-caja">
        <table className="formulas" aria-label="Lista de fórmulas">
          <thead>
            <tr>
              <th className="c-letra">Letra</th><th>Concepto</th><th className="num">%</th><th>Se calcula sobre</th><th className="num">Ejemplo</th>
              {editable && <th className="c-acc">Acciones</th>}
            </tr>
          </thead>
          {modelo.secciones.map((s, si) => {
            const conPasos = s.pasos.length > 0;
            const unica = !!s.tipo_recurso && !conPasos;          // sección que solo suma recursos: una sola fila
            const letraD = mapa.get(directoDe(s))?.letra;
            const letraT = mapa.get(s.codigo)?.letra;
            const clase = `seccion ${s.tipo_recurso ? `t-${s.tipo_recurso}` : 't-otro'}${s.activo ? '' : ' apagada'}`;
            const sumandos = [s.tipo_recurso ? letraD : null, ...s.pasos.map((p) => mapa.get(p.codigo)?.letra)].filter(Boolean).join(' + ');
            return (
              <tbody key={s.codigo} className={clase}>
                <tr className="fila-seccion">
                  <td colSpan={columnas}>
                    <div className="sec-cab">
                      {editable ? (
                        <input className="sec-titulo" aria-label={`Nombre de la sección ${s.titulo}`} value={s.titulo}
                          onChange={(e) => editar((x) => { x.secciones[si].titulo = e.target.value.toUpperCase(); })} />
                      ) : <strong className="sec-titulo-txt">{s.titulo}</strong>}
                      {s.tipo_recurso && <span className="sec-tipo">{TIPO_TXT[s.tipo_recurso]}</span>}
                      {!s.activo && <span className="sec-tipo apag">No incluida</span>}
                      {editable && (
                        <span className="sec-acc">
                          <label className="casilla-inline"><input type="checkbox" checked={s.activo} aria-label={`Incluir la sección ${s.titulo}`}
                            onChange={(e) => editar((x) => { x.secciones[si].activo = e.target.checked; })} /> Incluir</label>
                          <button type="button" className="icono" aria-label={`Subir la sección ${s.titulo}`} title="Subir la sección" disabled={si === 0} onClick={() => cambiar(moverSeccion(modelo, si, -1))}>▲</button>
                          <button type="button" className="icono" aria-label={`Bajar la sección ${s.titulo}`} title="Bajar la sección" disabled={si === modelo.secciones.length - 1} onClick={() => cambiar(moverSeccion(modelo, si, 1))}>▼</button>
                          <button type="button" className="icono peligro" aria-label={`Borrar la sección ${s.titulo}`} title="Borrar la sección entera" onClick={async () => {
                            const n = usosDeSeccion(modelo, si);
                            if (await confirmar({ titulo: 'Borrar la sección', mensaje: `¿Borrar la sección «${s.titulo}» con sus ${s.pasos.length} concepto(s)?${n ? ` ${n} fórmula(s) de otras secciones la usan y se quedarán sin ella.` : ''}`, peligro: true, aceptar: 'Borrar' })) cambiar(borrarSeccion(modelo, si));
                          }}>🗑</button>
                        </span>
                      )}
                    </div>
                  </td>
                </tr>

                {conPasos && s.tipo_recurso && (
                  <tr className="fila-directo">
                    <td className="c-letra"><span className="letra">{letraD}</span></td>
                    <td>Subtotal de {PLURAL[s.tipo_recurso]} <span className="tenue">(suma de lo que usa cada ítem)</span></td>
                    <td className="num" /><td className="tenue">los recursos de tus ítems</td>
                    <td className="num importe">{importe(vDirecto(s))}</td>{editable && <td />}
                  </tr>
                )}

                {unica && (
                  <tr className="fila-total">
                    <td className="c-letra"><span className="letra total">{letraD}</span></td>
                    <td>{editable
                      ? <input className="campo ancho" aria-label={`Nombre del total de ${s.titulo}`} value={s.etiqueta_total ?? ''} placeholder={totalDe(s)}
                          onChange={(e) => editar((x) => { x.secciones[si].etiqueta_total = e.target.value.toUpperCase(); })} />
                      : <strong>{totalDe(s)}</strong>}</td>
                    <td className="num" /><td className="tenue">{TIPO_TXT[s.tipo_recurso!].toLowerCase()} de los ítems</td>
                    <td className="num importe"><strong>{importe(vTotal(s))}</strong></td>{editable && <td />}
                  </tr>
                )}

                {s.pasos.map((p, pi) => {
                  const letra = mapa.get(p.codigo)?.letra;
                  const problemas = editable ? problemasPaso(modelo, si, pi, mapa) : [];
                  const rango = editable ? avisoRango(p) : '';
                  return (
                    <PasoFila key={p.codigo} {...{ modelo, mapa, si, pi, letra, problemas, rango, editable, abierto: abierto === p.codigo }}
                      valor={importe(p.activo ? vPaso(p.codigo) : undefined)}
                      onAbrir={() => setAbierto((a) => (a === p.codigo ? null : p.codigo))}
                      onEditar={editar} onCambiar={cambiar} />
                  );
                })}

                {conPasos && (
                  <tr className="fila-total">
                    <td className="c-letra"><span className="letra total">{letraT}</span></td>
                    <td>{editable
                      ? <input className="campo ancho" aria-label={`Nombre del total de ${s.titulo}`} value={s.etiqueta_total ?? ''} placeholder={totalDe(s)}
                          onChange={(e) => editar((x) => { x.secciones[si].etiqueta_total = e.target.value.toUpperCase(); })} />
                      : <strong>{totalDe(s)}</strong>}</td>
                    <td className="num" /><td className="tenue">{sumandos}</td>
                    <td className="num importe"><strong>{importe(vTotal(s))}</strong></td>{editable && <td />}
                  </tr>
                )}

                {editable && (
                  <tr className="fila-agregar">
                    <td colSpan={columnas}>
                      <button type="button" className="boton chico" aria-label={`Agregar un concepto a ${s.titulo}`} onClick={() => { cambiar(agregarPaso(modelo, si)); }}>+ Agregar concepto a esta sección</button>
                    </td>
                  </tr>
                )}
              </tbody>
            );
          })}
          <tfoot>
            <tr className="fila-precio">
              <td className="c-letra" />
              <td><strong>PRECIO UNITARIO</strong></td><td className="num" />
              <td className="tenue">{totalesLetras ? `suma de ${totalesLetras}` : ''}</td>
              <td className="num importe"><strong>{ok ? bs(ok.precio) : '—'}</strong></td>{editable && <td />}
            </tr>
          </tfoot>
        </table>
      </div>

      {res && res.problemas.length > 0 && (
        <div className="aviso-rango" role="status">
          <strong>No se puede calcular todavía:</strong>
          <ul>{res.problemas.map((t) => <li key={t}>{t}</li>)}</ul>
        </div>
      )}
    </div>
  );
}

function PasoFila({ modelo, mapa, si, pi, letra, problemas, rango, editable, abierto, valor, onAbrir, onEditar, onCambiar }: {
  modelo: ModeloCostos; mapa: ReturnType<typeof mapaLetras>; si: number; pi: number; letra?: string; problemas: string[]; rango: string;
  editable: boolean; abierto: boolean; valor: string; onAbrir: () => void;
  onEditar: (fn: (m: ModeloCostos) => void) => void; onCambiar: (m: ModeloCostos) => void;
}) {
  const s = modelo.secciones[si]; const p = s.pasos[pi];
  const formula = formulaTexto(p.base, mapa);
  const dispo = abierto ? disponibles(modelo, si, pi, mapa) : [];
  const L = letra ?? p.codigo;
  return (
    <>
      <tr className={`fila-paso${p.activo ? '' : ' apagada'}${problemas.length ? ' con-problema' : ''}`}>
        <td className="c-letra"><span className="letra">{letra}</span></td>
        <td>
          {editable ? (
            <>
              <input className="campo ancho" aria-label={`Nombre de ${L}`} value={p.etiqueta}
                onChange={(e) => onEditar((x) => { x.secciones[si].pasos[pi].etiqueta = e.target.value; })} />
              {p.ayuda && <div className="tenue">{p.ayuda}</div>}
              {rango && <div className="aviso-rango" role="status">{rango}</div>}
              {problemas.map((t) => <div key={t} className="error-fila" role="alert">⚠ {t}</div>)}
            </>
          ) : (
            <>{etiquetaVista(p)}{!p.activo && <span className="tenue"> (no incluido)</span>}{p.ayuda && <div className="tenue">{p.ayuda}</div>}</>
          )}
        </td>
        <td className="num">
          {editable
            ? <input className="pct" inputMode="decimal" aria-label={`Porcentaje de ${L}`} value={p.porcentaje}
                onChange={(e) => onEditar((x) => { x.secciones[si].pasos[pi].porcentaje = e.target.value.replace(',', '.'); })} />
            : <span>{Number(p.porcentaje).toLocaleString('es-BO')}</span>}
        </td>
        <td>
          <span className="formula" title={p.base.map((r) => `${mapa.get(r)?.letra ?? r} = ${mapa.get(r)?.nombre ?? r}`).join('\n')}>{formula || <em className="tenue">sin fórmula</em>}</span>
          {editable && <button type="button" className="boton chico" aria-expanded={abierto} aria-label={`Elegir la fórmula de ${L}`} onClick={onAbrir}>{abierto ? 'Listo' : 'Cambiar'}</button>}
        </td>
        <td className="num importe">{valor}</td>
        {editable && (
          <td className="c-acc">
            <label className="casilla-inline" title="Incluir este concepto en el cálculo"><input type="checkbox" checked={p.activo} aria-label={`Incluir ${L}`}
              onChange={(e) => onEditar((x) => { x.secciones[si].pasos[pi].activo = e.target.checked; })} /></label>
            <button type="button" className="icono" aria-label={`Subir ${L}`} title="Subir" disabled={pi === 0} onClick={() => onCambiar(moverPaso(modelo, si, pi, -1))}>▲</button>
            <button type="button" className="icono" aria-label={`Bajar ${L}`} title="Bajar" disabled={pi === s.pasos.length - 1} onClick={() => onCambiar(moverPaso(modelo, si, pi, 1))}>▼</button>
            <button type="button" className="icono peligro" aria-label={`Borrar ${L}`} title="Borrar el concepto" onClick={async () => {
              const n = usosDePaso(modelo, p.codigo);
              if (await confirmar({ titulo: 'Borrar el concepto', mensaje: `¿Borrar «${nombreCorto(p)}»?${n ? ` ${n} fórmula(s) lo usan: se les quitará.` : ''}`, peligro: true, aceptar: 'Borrar' })) onCambiar(borrarPaso(modelo, si, pi));
            }}>🗑</button>
          </td>
        )}
      </tr>
      {abierto && (
        <tr className="fila-picker">
          <td colSpan={6}>
            <fieldset>
              <legend>«{nombreCorto(p)}» se calcula sobre la suma de:</legend>
              {dispo.length === 0 && <span className="tenue">Todavía no hay nada antes de este concepto.</span>}
              {dispo.map((r) => (
                <label key={r.letra} className="opcion-base">
                  <input type="checkbox" checked={p.base.some((b) => mapa.get(b)?.letra === r.letra)}
                    onChange={() => onEditar((x) => { x.secciones[si].pasos[pi].base = alternarBase(x.secciones[si].pasos[pi].base, r, mapa); })} />
                  <span className="letra">{r.letra}</span> {r.nombre}
                </label>
              ))}
              <span className="tenue nota-fila">Solo se pueden elegir los conceptos que están antes: así no hay cálculos que se persigan entre sí.</span>
            </fieldset>
          </td>
        </tr>
      )}
    </>
  );
}

/** Modo simple: una lista corta de conceptos (nombre, %, sobre qué se calcula). Sin letras, sin fórmulas, sin costos de ejemplo. */
function TablaSimple({ modelo, onCambiar }: Omit<Props, 'simple'>) {
  const editable = !!onCambiar;
  const mapa = useMemo(() => mapaLetras(modelo), [modelo]);
  const editar = (fn: (m: ModeloCostos) => void) => { const x = copia(modelo); fn(x); onCambiar?.(x); };
  const hayCargos = modelo.secciones.some((s) => !s.tipo_recurso);
  const sinConceptos = modelo.secciones.every((s) => s.pasos.length === 0);
  const cols = editable ? 4 : 3;
  return (
    <div className="formulas-caja simple">
      <div className="tabla-caja">
        <table className="formulas simple" aria-label="Lista de conceptos">
          <thead>
            <tr><th>Concepto</th><th className="num">%</th><th>Se calcula sobre</th>{editable && <th className="c-acc">Acciones</th>}</tr>
          </thead>
          {modelo.secciones.map((s, si) => (
            <tbody key={s.codigo} className={`seccion ${s.tipo_recurso ? `t-${s.tipo_recurso}` : 't-otro'}${s.activo ? '' : ' apagada'}`}>
              <tr className="fila-seccion">
                <td colSpan={cols}>
                  <div className="sec-cab">
                    <strong className="sec-titulo-txt">{s.titulo}</strong>
                    {s.tipo_recurso && <span className="sec-tipo">{TIPO_TXT[s.tipo_recurso]}</span>}
                    {!s.activo && <span className="sec-tipo apag">No incluida</span>}
                  </div>
                </td>
              </tr>
              {s.pasos.length === 0 && s.tipo_recurso && (
                <tr className="fila-nota"><td colSpan={cols} className="tenue">Se suma sola con lo que usa cada ítem; aquí no hay nada que cambiar.</td></tr>
              )}
              {s.pasos.map((p, pi) => {
                const problemas = editable ? problemasPaso(modelo, si, pi, mapa) : [];
                const rango = editable ? avisoRango(p) : '';
                const nombre = nombreEditable(p) || 'concepto';
                return (
                  <tr key={p.codigo} className={`fila-paso${p.activo ? '' : ' apagada'}${problemas.length ? ' con-problema' : ''}`}>
                    <td>
                      {editable ? (
                        <>
                          <input className="campo ancho" aria-label={`Nombre del concepto ${nombre}`} value={nombreEditable(p)}
                            onChange={(e) => editar((x) => { const q = x.secciones[si].pasos[pi]; q.etiqueta = renombrarPaso(q, e.target.value.toUpperCase()); })} />
                          {rango && <div className="aviso-rango" role="status">{rango}</div>}
                          {problemas.map((t) => <div key={t} className="error-fila" role="alert">⚠ {t}</div>)}
                        </>
                      ) : <><strong>{nombre}</strong>{!p.activo && <span className="tenue"> (no incluido)</span>}{p.ayuda && <div className="tenue">{p.ayuda}</div>}</>}
                    </td>
                    <td className="num">
                      {editable
                        ? <label className="pct-caja"><input className="pct" inputMode="decimal" aria-label={`Porcentaje de ${nombre}`} value={p.porcentaje}
                            onChange={(e) => editar((x) => { x.secciones[si].pasos[pi].porcentaje = e.target.value.replace(',', '.'); })} /> %</label>
                        : <strong>{Number(p.porcentaje).toLocaleString('es-BO')} %</strong>}
                    </td>
                    <td className="sobre">{baseTexto(modelo, si, p, mapa)}</td>
                    {editable && (
                      <td className="c-acc">
                        <label className="casilla-inline" title="Incluir este concepto en el cálculo"><input type="checkbox" checked={p.activo} aria-label={`Incluir ${nombre}`}
                          onChange={(e) => editar((x) => { x.secciones[si].pasos[pi].activo = e.target.checked; })} /></label>
                        <button type="button" className="icono" aria-label={`Subir ${nombre}`} title="Subir" disabled={pi === 0} onClick={() => onCambiar?.(moverPaso(modelo, si, pi, -1))}>▲</button>
                        <button type="button" className="icono" aria-label={`Bajar ${nombre}`} title="Bajar" disabled={pi === s.pasos.length - 1} onClick={() => onCambiar?.(moverPaso(modelo, si, pi, 1))}>▼</button>
                        <button type="button" className="icono peligro" aria-label={`Borrar ${nombre}`} title="Borrar el concepto" onClick={async () => {
                          const n = usosDePaso(modelo, p.codigo);
                          if (await confirmar({ titulo: 'Borrar el concepto', mensaje: `¿Borrar «${nombre}»?${n ? ` ${n} concepto(s) se calculan sobre él y lo perderán.` : ''}`, peligro: true, aceptar: 'Borrar' })) onCambiar?.(borrarPaso(modelo, si, pi));
                        }}>🗑</button>
                      </td>
                    )}
                  </tr>
                );
              })}
              {editable && (
                <tr className="fila-agregar"><td colSpan={cols}>
                  <button type="button" className="boton chico" aria-label={`Agregar un concepto a ${s.titulo}`} onClick={() => onCambiar?.(agregarPaso(modelo, si))}>+ Agregar concepto a esta sección</button>
                </td></tr>
              )}
            </tbody>
          ))}
          <tfoot>
            <tr className="fila-precio"><td><strong>PRECIO UNITARIO</strong></td><td className="num" /><td className="tenue">la suma de todo lo anterior</td>{editable && <td />}</tr>
          </tfoot>
        </table>
      </div>
      {editable && !hayCargos && (
        <p><button type="button" className="boton" onClick={() => onCambiar?.(agregarCargoFinal(modelo))}>+ Agregar otro cargo (sobre todo lo anterior)</button></p>
      )}
      {editable && sinConceptos && <p className="tenue">Este modelo todavía solo suma el costo directo. Agrega cargos como «Gastos generales 10 %» o «Utilidad 10 %».</p>}
    </div>
  );
}
