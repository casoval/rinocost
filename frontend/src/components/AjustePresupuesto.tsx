import './ajuste.css';
import { useEffect, useMemo, useRef, useState } from 'react';
import { api, mensajeDe } from '../api';
import type { AjusteIn, AjusteOut, PalancaAjuste, PalancaAjusteOut, ProyectoOut, RecursoCambioAjuste, TipoRecurso } from '../types';
import { Ventana } from './Ventana';

const fmt = new Intl.NumberFormat('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const bs = (v: string | null | undefined) => (v == null || v === '' ? '—' : fmt.format(Number(v)));
const conSigno = (v: string) => `${Number(v) > 0 ? '+' : ''}${fmt.format(Number(v))}`;
const claseDif = (v: string) => (Number(v) < 0 ? 'baja' : Number(v) > 0 ? 'sube' : '');
const etiquetaPaso = (e: string) => e.split('=')[0].trim().toLowerCase().replace(/^./, (c) => c.toUpperCase()).replace(/\b(iva|it)\b/gi, (m) => m.toUpperCase());
const soloNumero = (t: string) => /^-?\d*[.,]?\d*$/.test(t);
const tieneNumero = (t: string) => t.trim() !== '' && t.trim() !== '-' && !Number.isNaN(Number(t.replace(',', '.')));

type ModoMeta = 'probar' | 'bajar_pct' | 'subir_pct' | 'bajar_monto' | 'subir_monto' | 'menor_que' | 'subir_hasta' | 'referencial';
const METAS: { id: ModoMeta; grupo: string; texto: string; unidad: string; que: string; ejemplo: string }[] = [
  { id: 'bajar_pct', grupo: 'Bajar el presupuesto', texto: 'Bajar un porcentaje', unidad: '%',
    que: 'El total baja ese porcentaje respecto al total actual.', ejemplo: 'Escribes 5: un presupuesto de Bs 100.000 pasa a Bs 95.000.' },
  { id: 'bajar_monto', grupo: 'Bajar el presupuesto', texto: 'Bajar un monto fijo', unidad: 'Bs',
    que: 'Le resta al total una cantidad en bolivianos.', ejemplo: 'Escribes 12000: de Bs 100.000 pasa a Bs 88.000.' },
  { id: 'menor_que', grupo: 'Bajar el presupuesto', texto: 'Dejar el total menor que…', unidad: 'Bs',
    que: 'Tú pones el tope y el programa baja lo justo para quedar igual o por debajo. Úsalo cuando el cliente te da un monto máximo.',
    ejemplo: 'Escribes 95000: el total queda en 95.000 o menos.' },
  { id: 'referencial', grupo: 'Bajar el presupuesto', texto: 'Quedar bajo el precio referencial', unidad: '% debajo',
    que: 'Usa como tope el precio referencial que escribiste arriba. El valor es cuánto por debajo de él quieres quedar.',
    ejemplo: '0 = justo en el referencial; 2 = un 2 % por debajo. Ojo: por debajo del 85 % piden garantía adicional.' },
  { id: 'subir_pct', grupo: 'Subir el presupuesto', texto: 'Subir un porcentaje', unidad: '%',
    que: 'El total sube ese porcentaje. Sirve si encontraste partidas subestimadas o el cliente tiene más fondos.', ejemplo: 'Escribes 8: de Bs 100.000 pasa a Bs 108.000.' },
  { id: 'subir_monto', grupo: 'Subir el presupuesto', texto: 'Subir un monto fijo', unidad: 'Bs',
    que: 'Le suma al total una cantidad en bolivianos.', ejemplo: 'Escribes 5000: de Bs 100.000 pasa a Bs 105.000.' },
  { id: 'subir_hasta', grupo: 'Subir el presupuesto', texto: 'Subir el total hasta…', unidad: 'Bs',
    que: 'Tú pones el número y el programa sube lo justo para quedar igual o por encima.', ejemplo: 'Escribes 110000: el total queda en 110.000 o más.' },
  { id: 'probar', grupo: 'Sin meta', texto: 'Solo probar, sin meta', unidad: '',
    que: 'No hay objetivo. Tú escribes cada cambio en el paso 2 y ves qué pasa con el total.', ejemplo: 'Útil para explorar antes de decidir una meta.' },
];
const TRADUCCION: Record<ModoMeta, { tipo: AjusteIn['meta']['tipo']; direccion: 'bajar' | 'subir' }> = {
  probar: { tipo: 'ninguna', direccion: 'bajar' }, bajar_pct: { tipo: 'porcentaje', direccion: 'bajar' }, subir_pct: { tipo: 'porcentaje', direccion: 'subir' },
  bajar_monto: { tipo: 'monto', direccion: 'bajar' }, subir_monto: { tipo: 'monto', direccion: 'subir' }, menor_que: { tipo: 'total', direccion: 'bajar' },
  subir_hasta: { tipo: 'total', direccion: 'subir' }, referencial: { tipo: 'referencial', direccion: 'bajar' },
};

const GRUPOS_FIJOS: { titulo: string; ayuda: string; filas: { clave: string; texto: string; ayuda: string }[] }[] = [
  {
    titulo: 'Precios de los recursos', ayuda: 'Negociar con proveedores, cambiar de marca, cotizar de nuevo.',
    filas: [
      { clave: 'precio:material', texto: 'Materiales', ayuda: 'Cambia el precio de todos los materiales.' },
      { clave: 'precio:mano_obra', texto: 'Mano de obra', ayuda: 'Cambia el precio de la hora o del jornal.' },
      { clave: 'precio:equipo', texto: 'Equipo y maquinaria', ayuda: 'Cambia el precio de alquiler o uso de equipo.' },
      { clave: 'precio:directo', texto: 'Ítems con precio escrito a mano', ayuda: 'Los ítems sin análisis de precios (precio directo).' },
    ],
  },
  {
    titulo: 'Rendimientos y consumos', ayuda: 'Menos cantidad por unidad = más rendimiento (menos horas, menos desperdicio).',
    filas: [
      { clave: 'rend:mano_obra', texto: 'Mano de obra (horas por unidad)', ayuda: 'Bajar un 20 % equivale a rendir un 25 % más.' },
      { clave: 'rend:material', texto: 'Materiales (consumo por unidad)', ayuda: 'Menos desperdicio o dosificaciones más ajustadas.' },
      { clave: 'rend:equipo', texto: 'Equipo (horas por unidad)', ayuda: 'Menos horas de máquina por unidad.' },
    ],
  },
];

interface Estado {
  modoMeta: ModoMeta;
  valorMeta: string;
  palancas: Record<string, { activa: boolean; texto: string }>; // texto: % de cambio (o porcentaje nuevo en «modelo:»); vacío = libre
  puntuales: Record<string, { precio: string; cantidad_pct: string }>;
  excluidos: number[];
}
const ESTADO_VACIO: Estado = { modoMeta: 'probar', valorMeta: '', palancas: {}, puntuales: {}, excluidos: [] };

interface Variante { id: number; nombre: string; estado: Estado; total: string; despues_pct: string | null }

interface Props {
  proyecto: ProyectoOut;
  onCerrar: () => void;
  onActualizar: (p: ProyectoOut) => void;
  onAplicado: (p: ProyectoOut, aviso: string) => void;
}

export function AjustePresupuesto({ proyecto, onCerrar, onActualizar, onAplicado }: Props) {
  const [estado, setEstado] = useState<Estado>(() => ({ ...ESTADO_VACIO, modoMeta: proyecto.precio_referencial ? 'referencial' : 'probar' }));
  const [referencial, setReferencial] = useState(proyecto.precio_referencial ?? '');
  const [copiaPrevia, setCopiaPrevia] = useState(true);
  const [resultado, setResultado] = useState<AjusteOut | null>(null);
  const [calculando, setCalculando] = useState(false);
  const [error, setError] = useState('');
  const [aplicando, setAplicando] = useState(false);
  const [vista, setVista] = useState<'items' | 'modulos' | 'recursos' | 'conceptos'>('items');
  const [soloCambian, setSoloCambian] = useState(true);
  const [variantes, setVariantes] = useState<Variante[]>([]);
  const [alcanceAbierto, setAlcanceAbierto] = useState(false);
  const contador = useRef(0);

  const pasosModelo = useMemo(
    () => (proyecto.modelo_costos?.secciones ?? []).filter((s) => s.activo).flatMap((s) => s.pasos.filter((p) => p.activo)),
    [proyecto.modelo_costos],
  );
  const itemsConPrecio = useMemo(
    () => proyecto.modulos.map((m) => ({ ...m, items: m.items.filter((i) => i.precio_unitario != null && i.cantidad != null) })).filter((m) => m.items.length > 0),
    [proyecto.modulos],
  );
  const hayDirectos = itemsConPrecio.some((m) => m.items.some((i) => i.apu == null));

  // ---- El pedido a la API sale del estado de la pantalla ----
  const pedido: AjusteIn = useMemo(() => {
    const palancas: Record<string, PalancaAjuste> = {};
    for (const [clave, p] of Object.entries(estado.palancas)) {
      if (!p.activa) continue;
      const t = p.texto.trim();
      if (!tieneNumero(t)) palancas[clave] = { activa: true };
      else if (clave.startsWith('modelo:')) palancas[clave] = { activa: true, valor: t };
      else palancas[clave] = { activa: true, pct: t };
    }
    const m = TRADUCCION[estado.modoMeta];
    const conValor = estado.modoMeta === 'referencial' || tieneNumero(estado.valorMeta);
    return {
      meta: m.tipo === 'ninguna' || !conValor ? { tipo: 'ninguna', direccion: 'bajar', valor: '' } : { tipo: m.tipo, direccion: m.direccion, valor: estado.valorMeta },
      palancas,
      recursos: Object.entries(estado.puntuales).map(([clave, r]) => ({
        clave, precio: tieneNumero(r.precio) ? r.precio : undefined, cantidad_pct: tieneNumero(r.cantidad_pct) ? r.cantidad_pct : undefined,
      })).filter((r) => r.precio !== undefined || r.cantidad_pct !== undefined),
      items_excluidos: estado.excluidos,
      precio_referencial: tieneNumero(referencial) ? referencial : null,
      copia_previa: copiaPrevia,
    };
  }, [estado, referencial, copiaPrevia]);

  // ---- Cálculo en tiempo real (espera un instante a que termines de escribir; ignora respuestas viejas) ----
  useEffect(() => {
    const mio = ++contador.current;
    setCalculando(true);
    const espera = window.setTimeout(async () => {
      try {
        const r = await api.simularAjuste(proyecto.id, pedido);
        if (mio !== contador.current) return;
        setResultado(r);
        setError('');
      } catch (e) {
        if (mio !== contador.current) return;
        setError(mensajeDe(e));
      } finally {
        if (mio === contador.current) setCalculando(false);
      }
    }, 300);
    return () => window.clearTimeout(espera);
  }, [pedido, proyecto.id]);

  // ---- Cambios de estado ----
  const palanca = (clave: string) => estado.palancas[clave] ?? { activa: false, texto: '' };
  const ponerPalanca = (clave: string, cambios: Partial<{ activa: boolean; texto: string }>) =>
    setEstado((e) => ({ ...e, palancas: { ...e.palancas, [clave]: { ...(e.palancas[clave] ?? { activa: false, texto: '' }), ...cambios } } }));
  const salidaDe = (clave: string): PalancaAjusteOut | undefined => resultado?.palancas.find((p) => p.clave === clave);

  async function guardarReferencial() {
    const nuevo = referencial.trim();
    if ((proyecto.precio_referencial ?? '') === nuevo.replace(',', '.') || (nuevo !== '' && !tieneNumero(nuevo))) return;
    try {
      onActualizar(await api.editarDatos(proyecto.id, { precio_referencial: nuevo }));
    } catch (e) {
      setError(mensajeDe(e));
    }
  }

  function guardarVariante() {
    if (!resultado) return;
    const n = variantes.length + 1;
    const nombre = window.prompt('Nombre de esta variante:', `Variante ${n}`)?.trim();
    if (!nombre) return;
    setVariantes((v) => [...v, { id: Date.now(), nombre, estado: JSON.parse(JSON.stringify(estado)) as Estado, total: resultado.total_despues, despues_pct: resultado.referencial?.despues_pct ?? null }]);
  }

  async function aplicar() {
    if (!resultado) return;
    const ok = window.confirm(
      `Se guardará en el proyecto: el total pasa de Bs ${bs(resultado.total_antes)} a Bs ${bs(resultado.total_despues)} (${conSigno(resultado.diferencia)}).\n` +
      `${resultado.lineas_cambiadas} líneas de análisis cambian.${resultado.precios_divididos.length ? `\n\nOJO: ${resultado.precios_divididos.map((d) => `«${d.nombre}» quedará con ${d.precios.length} precios (${d.precios.map(bs).join(' y ')})`).join('; ')}, porque dejaste ítems fuera del cambio.` : ''}${copiaPrevia ? '\nAntes se guardará una copia del proyecto tal como está.' : '\nNo se guardará copia: no habrá cómo volver atrás.'}\n\n¿Aplicar?`,
    );
    if (!ok) return;
    setAplicando(true);
    try {
      const r = await api.aplicarAjuste(proyecto.id, pedido);
      onAplicado(r.proyecto, `Ajuste aplicado: ${r.items_cambiados} ítems y ${r.lineas_cambiadas} líneas cambiaron.${r.copia_nombre ? ` Copia guardada: «${r.copia_nombre}».` : ''}`);
    } catch (e) {
      setError(mensajeDe(e));
      setAplicando(false);
    }
  }

  const hayCambios = Object.values(estado.palancas).some((p) => p.activa) || Object.keys(estado.puntuales).length > 0;
  const imposible = resultado?.meta.alcanzada === false && resultado.meta.pct_libre == null && Object.values(pedido.palancas).some((p) => p.pct == null && p.valor == null);
  const puedeAplicar = !!resultado && hayCambios && Number(resultado.diferencia) !== 0 && !imposible && !calculando && !aplicando;

  const filasItems = useMemo(() => {
    const todas = resultado?.items ?? [];
    const f = soloCambian ? todas.filter((i) => i.cambia) : todas;
    return [...f].sort((a, b) => Math.abs(Number(b.diferencia)) - Math.abs(Number(a.diferencia)));
  }, [resultado, soloCambian]);

  return (
    <Ventana titulo="Ajustar presupuesto" posicion={proyecto.nombre} navegar={false} clase="ancha ajuste-ventana" onCerrar={onCerrar}
      pie={
        <>
          <label className="ajuste-copia">
            <input type="checkbox" checked={copiaPrevia} onChange={(e) => setCopiaPrevia(e.target.checked)} />
            Guardar antes una copia del proyecto (recomendado)
          </label>
          <div className="acciones">
            <button type="button" className="boton" onClick={() => setEstado({ ...ESTADO_VACIO, modoMeta: estado.modoMeta })}>Quitar todos los cambios</button>
            <button type="button" className="boton primario" disabled={!puedeAplicar} onClick={() => void aplicar()}
                    title={puedeAplicar ? 'Guardar esta variante en el proyecto' : 'Elige qué cambiar y que el resultado sea alcanzable'}>
              {aplicando ? 'Aplicando…' : 'Aplicar al proyecto'}
            </button>
          </div>
        </>
      }>
      <div className="ajuste">
        {/* ============ Columna izquierda: qué quieres lograr y qué cambiar ============ */}
        <div className="ajuste-izq">
          <section className="ajuste-bloque">
            <h3>1. ¿Qué quieres lograr?</h3>
            <label className="ajuste-campo">
              <span>Precio referencial (el tope)</span>
              <span className="ajuste-input">
                <input inputMode="decimal" placeholder="Ej.: 250000" value={referencial}
                       onChange={(e) => soloNumero(e.target.value) && setReferencial(e.target.value)} onBlur={() => void guardarReferencial()} />
                <i>Bs</i>
              </span>
            </label>
            <fieldset className="ajuste-metas">
              <legend>Meta</legend>
              {['Bajar el presupuesto', 'Subir el presupuesto', 'Sin meta'].map((g) => (
                <div key={g} className="ajuste-metas-grupo">
                  <span className="ajuste-metas-titulo">{g}</span>
                  {METAS.filter((m) => m.grupo === g).map((m) => {
                    const activa = estado.modoMeta === m.id;
                    return (
                      <label key={m.id} className={`ajuste-meta-opcion${activa ? ' activa' : ''}`}>
                        <input type="radio" name="meta-ajuste" checked={activa} onChange={() => setEstado((st) => ({ ...st, modoMeta: m.id }))} />
                        <span className="ajuste-meta-texto">
                          <b>{m.texto}</b>
                          <span className="tenue">{m.que}</span>
                          <span className="ajuste-meta-ejemplo">{m.ejemplo}</span>
                          {activa && m.id !== 'probar' && (
                            <span className="ajuste-input" onClick={(e) => e.preventDefault()}>
                              <input inputMode="decimal" aria-label={`${m.texto}: valor`} placeholder={m.id === 'referencial' ? '0' : 'Escribe el valor'} value={estado.valorMeta}
                                     onChange={(e) => soloNumero(e.target.value) && setEstado((st) => ({ ...st, valorMeta: e.target.value }))} />
                              <i>{m.unidad}</i>
                            </span>
                          )}
                          {activa && resultado?.meta.objetivo && <span className="ajuste-objetivo">Objetivo: dejar el total {TRADUCCION[m.id].direccion === 'bajar' ? 'en Bs ' : 'en Bs '}{bs(resultado.meta.objetivo)}{TRADUCCION[m.id].direccion === 'bajar' ? ' o menos' : ' o más'}</span>}
                        </span>
                      </label>
                    );
                  })}
                </div>
              ))}
            </fieldset>
          </section>

          <section className="ajuste-bloque">
            <h3>2. ¿Qué vas a variar?</h3>
            <p className="tenue">
              Marca lo que quieras mover. Si dejas el % vacío, el programa calcula el que hace falta para llegar a la meta (el mismo para todas las que dejes vacías);
              si escribes uno, queda fijo.
            </p>

            {GRUPOS_FIJOS.map((g) => (
              <div key={g.titulo} className="ajuste-grupo">
                <h4>{g.titulo}</h4>
                <p className="tenue">{g.ayuda}</p>
                {g.filas.filter((f) => f.clave !== 'precio:directo' || hayDirectos).map((f) => (
                  <FilaPalanca key={f.clave} texto={f.texto} ayuda={f.ayuda} unidad="% de cambio" estado={palanca(f.clave)} salida={salidaDe(f.clave)}
                               onCambiar={(c) => ponerPalanca(f.clave, c)} />
                ))}
              </div>
            ))}

            {pasosModelo.length > 0 ? (
              <div className="ajuste-grupo">
                <h4>Porcentajes del cálculo (indirectos)</h4>
                <p className="tenue">Gastos generales, utilidad, impuestos… Escribe el porcentaje nuevo, o déjalo vacío para que el programa lo calcule.</p>
                {pasosModelo.map((p) => (
                  <FilaPalanca key={p.codigo} texto={etiquetaPaso(p.etiqueta)}
                               ayuda={`Ahora: ${fmt.format(Number(p.porcentaje))} %${p.minimo !== undefined && p.maximo !== undefined ? ` · rango de referencia ${fmt.format(Number(p.minimo))}–${fmt.format(Number(p.maximo))} %` : ''}`}
                               unidad="nuevo %" estado={palanca(`modelo:${p.codigo}`)} salida={salidaDe(`modelo:${p.codigo}`)} modelo
                               onCambiar={(c) => ponerPalanca(`modelo:${p.codigo}`, c)} />
                ))}
              </div>
            ) : (
              <p className="ajuste-aviso">Este proyecto no tiene modelo de cálculo, así que no hay gastos generales ni utilidad que variar. Puedes elegir uno en la pestaña «Cálculo».</p>
            )}

            <div className="ajuste-grupo">
              <h4>Un recurso en particular</h4>
              <p className="tenue">Por ejemplo solo el cemento o solo el albañil. Lo puntual manda sobre lo general de su tipo.</p>
              <SelectorRecursos recursos={resultado?.recursos_disponibles ?? []} elegidos={Object.keys(estado.puntuales)} cargando={!resultado}
                                onElegir={(clave) => setEstado((st) => ({ ...st, puntuales: { ...st.puntuales, [clave]: { precio: '', cantidad_pct: '' } } }))} />
              {Object.entries(estado.puntuales).map(([clave, v]) => {
                const rec = proyecto.recursos.find((r) => r.clave === clave);
                const salida = resultado?.recursos.find((r) => r.clave === clave);
                return (
                  <div key={clave} className="ajuste-puntual">
                    {resultado?.precios_divididos.filter((d) => d.clave === clave).map((d) => <AvisoDividido key={d.clave} d={d} corto />)}
                    <div className="ajuste-puntual-cab">
                      <strong>{rec?.nombre ?? clave}</strong>
                      <span className="tenue">{rec?.precio ? `precio actual Bs ${bs(rec.precio)}` : 'precios distintos'}</span>
                      <button type="button" className="enlace" onClick={() => setEstado((s) => { const p = { ...s.puntuales }; delete p[clave]; return { ...s, puntuales: p }; })}>Quitar</button>
                    </div>
                    <div className="ajuste-puntual-campos">
                      <label><span>Precio nuevo (Bs)</span>
                        <input inputMode="decimal" value={v.precio} onChange={(e) => soloNumero(e.target.value) && setEstado((s) => ({ ...s, puntuales: { ...s.puntuales, [clave]: { ...v, precio: e.target.value } } }))} /></label>
                      <label><span>Cantidad, % de cambio</span>
                        <input inputMode="decimal" value={v.cantidad_pct} onChange={(e) => soloNumero(e.target.value) && setEstado((s) => ({ ...s, puntuales: { ...s.puntuales, [clave]: { ...v, cantidad_pct: e.target.value } } }))} /></label>
                      {salida && <span className={`ajuste-efecto ${claseDif(salida.efecto)}`} title={`En ${salida.lineas} líneas`}>{conSigno(salida.efecto)} Bs</span>}
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="ajuste-grupo">
              <button type="button" className="ajuste-desplegar" aria-expanded={alcanceAbierto} onClick={() => setAlcanceAbierto((v) => !v)}>
                {alcanceAbierto ? '▾' : '▸'} Qué ítems tocar {estado.excluidos.length > 0 && <span className="insignia">{estado.excluidos.length} fuera</span>}{(resultado?.precios_divididos.length ?? 0) > 0 && <span className="insignia error" title="Hay recursos que quedarían con varios precios">⚠ {resultado?.precios_divididos.length} con varios precios</span>}
              </button>
              {alcanceAbierto && (
                <div className="ajuste-alcance">
                  <p className="tenue">Los ítems que desmarques no cambian (por ejemplo los que ya negociaste o que no se pueden tocar).</p>
                  {itemsConPrecio.map((m) => {
                    const ids = m.items.map((i) => i.id);
                    const fuera = ids.filter((i) => estado.excluidos.includes(i)).length;
                    return (
                      <details key={m.id}>
                        <summary>
                          <input type="checkbox" checked={fuera === 0} ref={(el) => { if (el) el.indeterminate = fuera > 0 && fuera < ids.length; }}
                                 aria-label={`Módulo ${m.nombre}`}
                                 onClick={(e) => e.stopPropagation()}
                                 onChange={(e) => setEstado((s) => ({ ...s, excluidos: e.target.checked ? s.excluidos.filter((x) => !ids.includes(x)) : [...new Set([...s.excluidos, ...ids])] }))} />
                          {m.codigo} {m.nombre}
                        </summary>
                        <ul>
                          {m.items.map((i) => (
                            <li key={i.id}>
                              <label>
                                <input type="checkbox" checked={!estado.excluidos.includes(i.id)}
                                       onChange={(e) => setEstado((s) => ({ ...s, excluidos: e.target.checked ? s.excluidos.filter((x) => x !== i.id) : [...s.excluidos, i.id] }))} />
                                {i.numero}. {i.descripcion}
                              </label>
                            </li>
                          ))}
                        </ul>
                      </details>
                    );
                  })}
                </div>
              )}
            </div>
          </section>
        </div>

        {/* ============ Columna derecha: el resultado, antes y después ============ */}
        <div className="ajuste-der" aria-live="polite">
          {error && <p className="mensaje error" role="alert">{error}</p>}
          {!resultado && !error && <p className="tenue">Calculando…</p>}
          {resultado && (
            <>
              <section className={`ajuste-resumen${calculando ? ' calculando' : ''}`}>
                <div className="ajuste-cifras">
                  <div><span className="tenue">Antes</span><strong>Bs {bs(resultado.total_antes)}</strong></div>
                  <div className="flecha" aria-hidden="true">→</div>
                  <div><span className="tenue">Después</span><strong>Bs {bs(resultado.total_despues)}</strong></div>
                  <div className={`dif ${claseDif(resultado.diferencia)}`}>
                    <span className="tenue">Diferencia</span>
                    <strong>{conSigno(resultado.diferencia)}</strong>
                    {resultado.diferencia_pct && <span>{conSigno(resultado.diferencia_pct)} %</span>}
                  </div>
                </div>

                {resultado.meta.mensaje && (
                  <p className={`ajuste-meta ${resultado.meta.alcanzada === false ? 'mal' : resultado.meta.alcanzada ? 'bien' : ''}`}>
                    {resultado.meta.mensaje}
                    {resultado.meta.pct_libre != null && Number(resultado.meta.pct_libre) !== 0 && (
                      <> Las palancas sin % fijo quedan en <b>{conSigno(resultado.meta.pct_libre)} %</b>.</>
                    )}
                  </p>
                )}

                {resultado.referencial && <BarraReferencial r={resultado.referencial} />}
                {resultado.precios_divididos.map((d) => <AvisoDividido key={d.clave} d={d} />)}
                {resultado.avisos.map((a) => <p key={a} className="ajuste-aviso">{a}</p>)}
              </section>

              {resultado.palancas.length + resultado.recursos.length > 0 && (
                <section className="ajuste-bloque">
                  <h3>Qué aporta cada cosa</h3>
                  <p className="tenue">Cada una por separado; juntas se multiplican, por eso la suma puede no coincidir con la diferencia total.</p>
                  <table className="tabla-ajuste">
                    <thead><tr><th>Qué cambia</th><th>Cambio</th><th className="num">Ítems</th><th className="num">Efecto (Bs)</th></tr></thead>
                    <tbody>
                      {resultado.palancas.map((p) => (
                        <tr key={p.clave}>
                          <td>{p.etiqueta}{!p.libre ? '' : <span className="etiqueta-auto">calculado</span>}
                            {p.aviso && <div className="ajuste-aviso chico">{p.aviso}</div>}
                          </td>
                          <td>{p.antes != null && p.despues != null ? `${fmt.format(Number(p.antes))} % → ${fmt.format(Number(p.despues))} %` : p.pct != null ? `${conSigno(p.pct)} %` : '—'}
                            {p.rendimiento_equivalente && <div className="tenue">rinde {fmt.format(Number(p.rendimiento_equivalente))} % más</div>}</td>
                          <td className="num">{p.items_afectados}</td>
                          <td className={`num ${claseDif(p.efecto)}`}>{conSigno(p.efecto)}</td>
                        </tr>
                      ))}
                      {resultado.recursos.map((r) => (
                        <tr key={r.clave}><td>Solo «{r.nombre}»</td><td>puntual</td><td className="num">{r.lineas}</td><td className={`num ${claseDif(r.efecto)}`}>{conSigno(r.efecto)}</td></tr>
                      ))}
                    </tbody>
                  </table>
                </section>
              )}

              <section className="ajuste-bloque">
                <div className="ajuste-vistas" role="tablist">
                  {([['items', 'Por ítem'], ['modulos', 'Por módulo'], ['recursos', 'Por recurso'], ['conceptos', 'Por concepto']] as const).map(([id, t]) => (
                    <button key={id} type="button" role="tab" aria-selected={vista === id} className={vista === id ? 'pestana activa' : 'pestana'} onClick={() => setVista(id)}>{t}</button>
                  ))}
                  {(vista === 'items' || vista === 'recursos') && (
                    <label className="ajuste-solo"><input type="checkbox" checked={soloCambian} onChange={(e) => setSoloCambian(e.target.checked)} /> Solo los que cambian ({vista === 'recursos' ? resultado.recursos_cambio.filter((r) => r.cambia).length : resultado.items.filter((i) => i.cambia).length})</label>
                  )}
                </div>
                <div className="tabla-caja ajuste-tabla">
                  {vista === 'items' && (
                    <table className="tabla-ajuste">
                      <thead><tr><th>Ítem</th><th className="num">Precio antes</th><th className="num">Precio después</th><th className="num">Total antes</th><th className="num">Total después</th><th className="num">Dif.</th></tr></thead>
                      <tbody>
                        {filasItems.length === 0 && <tr><td colSpan={6} className="tenue">Ningún ítem cambia todavía. Marca algo a la izquierda.</td></tr>}
                        {filasItems.map((i) => (
                          <tr key={i.id} className={i.cambia ? 'cambia' : ''}>
                            <td><b>{i.numero}.</b> {i.descripcion} <span className="tenue">({fmt.format(Number(i.cantidad))} {i.unidad})</span></td>
                            <td className="num">{bs(i.precio_antes)}</td><td className="num">{bs(i.precio_despues)}</td>
                            <td className="num">{bs(i.total_antes)}</td><td className="num">{bs(i.total_despues)}</td>
                            <td className={`num ${claseDif(i.diferencia)}`}>{conSigno(i.diferencia)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                  {vista === 'modulos' && (
                    <table className="tabla-ajuste">
                      <thead><tr><th>Módulo</th><th className="num">Antes</th><th className="num">Después</th><th className="num">Diferencia</th></tr></thead>
                      <tbody>{resultado.modulos.map((m) => (
                        <tr key={m.id}><td>{m.codigo} {m.nombre}</td><td className="num">{bs(m.antes)}</td><td className="num">{bs(m.despues)}</td><td className={`num ${claseDif(m.diferencia)}`}>{conSigno(m.diferencia)}</td></tr>
                      ))}</tbody>
                    </table>
                  )}
                  {vista === 'recursos' && <TablaRecursos filas={resultado.recursos_cambio} soloCambian={soloCambian} />}
                  {vista === 'conceptos' && (
                    <table className="tabla-ajuste">
                      <thead><tr><th>Concepto (todo el proyecto)</th><th className="num">Antes</th><th className="num">Después</th><th className="num">Diferencia</th></tr></thead>
                      <tbody>{resultado.conceptos.map((c) => (
                        <tr key={c.codigo} className={Number(c.diferencia) !== 0 ? 'cambia' : ''}><td>{c.etiqueta.replace(/\s*=.*$/, '')}</td><td className="num">{bs(c.antes)}</td><td className="num">{bs(c.despues)}</td><td className={`num ${claseDif(c.diferencia)}`}>{conSigno(c.diferencia)}</td></tr>
                      ))}</tbody>
                    </table>
                  )}
                </div>
              </section>

              <section className="ajuste-bloque">
                <h3>Variantes para comparar</h3>
                <p className="tenue">Guarda la combinación actual, prueba otra, y compáralas. Solo viven mientras esta ventana está abierta.</p>
                <button type="button" className="boton" onClick={guardarVariante}>＋ Guardar esta combinación</button>
                {variantes.length > 0 && (
                  <table className="tabla-ajuste variantes">
                    <thead><tr><th>Variante</th><th className="num">Total</th>{resultado.referencial && <th className="num">% del referencial</th>}<th /></tr></thead>
                    <tbody>{variantes.map((v) => (
                      <tr key={v.id}>
                        <td>{v.nombre}</td><td className="num">{bs(v.total)}</td>
                        {resultado.referencial && <td className="num">{v.despues_pct ? `${fmt.format(Number(v.despues_pct))} %` : '—'}</td>}
                        <td className="num">
                          <button type="button" className="enlace" onClick={() => setEstado(JSON.parse(JSON.stringify(v.estado)) as Estado)}>Cargar</button>{' '}
                          <button type="button" className="enlace quitar-fila" onClick={() => setVariantes((x) => x.filter((y) => y.id !== v.id))}>Borrar</button>
                        </td>
                      </tr>
                    ))}</tbody>
                  </table>
                )}
              </section>
            </>
          )}
        </div>
      </div>
    </Ventana>
  );
}

// ---------------------------------------------------------------------------------------------------------

function FilaPalanca({ texto, ayuda, unidad, estado, salida, onCambiar, modelo }: {
  texto: string; ayuda: string; unidad: string; estado: { activa: boolean; texto: string }; salida?: PalancaAjusteOut;
  modelo?: boolean; onCambiar: (c: Partial<{ activa: boolean; texto: string }>) => void;
}) {
  const libre = estado.activa && !tieneNumero(estado.texto);
  return (
    <div className={`ajuste-fila${estado.activa ? ' activa' : ''}`}>
      <label className="ajuste-fila-marca">
        <input type="checkbox" checked={estado.activa} onChange={(e) => onCambiar({ activa: e.target.checked })} />
        <span><b>{texto}</b><span className="tenue">{ayuda}</span></span>
      </label>
      {estado.activa && (
        <div className="ajuste-fila-valor">
          <span className="ajuste-input chico">
            <input inputMode="decimal" aria-label={`${texto}: ${unidad}`} placeholder="auto" value={estado.texto}
                   onChange={(e) => soloNumero(e.target.value) && onCambiar({ texto: e.target.value })} />
            <i>{unidad}</i>
          </span>
          {salida && (
            <span className="ajuste-resultado">
              {libre && salida.pct != null && !modelo && <span className="etiqueta-auto">{conSigno(salida.pct)} %</span>}
              {libre && modelo && salida.antes != null && salida.despues != null && <span className="etiqueta-auto">{fmt.format(Number(salida.antes))} → {fmt.format(Number(salida.despues))} %</span>}
              <span className={`ajuste-efecto ${claseDif(salida.efecto)}`}>{conSigno(salida.efecto)} Bs</span>
            </span>
          )}
          {salida?.aviso && <span className="ajuste-aviso chico">{salida.aviso}</span>}
        </div>
      )}
    </div>
  );
}

/** Regla del precio referencial: 85 % (garantía adicional por debajo) y 100 % (tope). Marca dónde estás antes y después. */
function BarraReferencial({ r }: { r: NonNullable<AjusteOut['referencial']> }) {
  const MIN = 70, MAX = 120;
  const pos = (p: string) => `${Math.min(100, Math.max(0, ((Number(p) - MIN) / (MAX - MIN)) * 100))}%`;
  const antes = Number(r.antes_pct), despues = Number(r.despues_pct);
  return (
    <div className="ajuste-ref">
      <div className="ajuste-ref-texto">
        <span>Precio referencial: <b>Bs {bs(r.precio_referencial)}</b></span>
        <span className={r.excede_despues ? 'mal' : 'bien'}>
          Después: {fmt.format(despues)} % del referencial{r.excede_despues ? ' · EXCEDE el tope' : ''}
        </span>
      </div>
      <div className="ajuste-barra" role="img" aria-label={`Antes ${fmt.format(antes)} % del referencial, después ${fmt.format(despues)} %`}>
        <div className="zona ok" style={{ left: pos('85'), width: `calc(${pos('100')} - ${pos('85')})` }} />
        <div className="zona exceso" style={{ left: pos('100'), right: 0 }} />
        <div className="marca" style={{ left: pos('85') }}><i>85 %</i></div>
        <div className="marca" style={{ left: pos('100') }}><i>100 %</i></div>
        <div className="punto antes" style={{ left: pos(r.antes_pct) }} title={`Antes: ${fmt.format(antes)} %`} />
        <div className="punto despues" style={{ left: pos(r.despues_pct) }} title={`Después: ${fmt.format(despues)} %`} />
      </div>
      <p className="tenue ajuste-ref-pie">
        <span className="leyenda antes" /> antes {fmt.format(antes)} % · <span className="leyenda despues" /> después {fmt.format(despues)} % · {r.estado_despues}
        {Number(r.garantia_adicional) > 0 && <> · garantía adicional aprox. Bs {bs(r.garantia_adicional)}</>}
      </p>
      {r.avisos.map((a) => <p key={a} className="tenue">{a}</p>)}
    </div>
  );
}

// ---------------------------------------------------------------------------------------------------------

const NOMBRE_TIPO: Record<TipoRecurso, string> = { material: 'Materiales', mano_obra: 'Mano de obra', equipo: 'Equipo y maquinaria' };
const sinTildes = (t: string) => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

/** Aviso: un recurso quedaría con varios precios porque algunos ítems no entran en el cambio. */
function AvisoDividido({ d, corto = false }: { d: AjusteOut['precios_divididos'][number]; corto?: boolean }) {
  const fuera = d.numeros_fuera.length > 6 ? `${d.numeros_fuera.slice(0, 6).join(', ')}…` : d.numeros_fuera.join(', ');
  return (
    <p className="ajuste-aviso dividido" role="alert">
      <b>⚠ «{d.nombre}» quedará con {d.precios.length} precios distintos ({d.precios.map((p) => `Bs ${bs(p)}`).join(' y ')}).</b>{' '}
      Cambia en {d.items_cambian} {d.items_cambian === 1 ? 'ítem' : 'ítems'} y se queda como estaba en {d.items_fuera} que dejaste fuera (n.º {fuera}).
      {!corto && ' Si no quieres dos precios del mismo recurso, vuelve a marcar esos ítems en «Qué ítems tocar».'}
    </p>
  );
}

/** Lista COMPLETA de recursos (sin tener que buscar), con buscador y filtro por tipo. Los que más pesan en el precio final van primero. */
function SelectorRecursos({ recursos, elegidos, cargando, onElegir }: {
  recursos: AjusteOut['recursos_disponibles']; elegidos: string[]; cargando: boolean; onElegir: (clave: string) => void;
}) {
  const [tipo, setTipo] = useState<'todos' | TipoRecurso>('todos');
  const [q, setQ] = useState('');
  const [abierta, setAbierta] = useState(true);
  const libres = recursos.filter((r) => !elegidos.includes(r.clave));
  const cuenta = (t: 'todos' | TipoRecurso) => libres.filter((r) => t === 'todos' || r.tipo === t).length;
  const texto = sinTildes(q.trim());
  const filas = libres.filter((r) => (tipo === 'todos' || r.tipo === tipo) && (!texto || sinTildes(r.nombre).includes(texto)));
  const mayor = Math.max(1, ...recursos.map((r) => Number(r.peso)));
  return (
    <div className="ajuste-selector">
      <button type="button" className="ajuste-desplegar" aria-expanded={abierta} onClick={() => setAbierta((v) => !v)}>
        {abierta ? '▾' : '▸'} Lista de recursos ({libres.length})
      </button>
      {abierta && (
        <>
          <div className="ajuste-chips" role="group" aria-label="Tipo de recurso">
            {(['todos', 'material', 'mano_obra', 'equipo'] as const).map((t) => (
              <button key={t} type="button" className={`ajuste-chip${tipo === t ? ' activo' : ''}`} aria-pressed={tipo === t} onClick={() => setTipo(t)}>
                {t === 'todos' ? 'Todos' : NOMBRE_TIPO[t]} <span>{cuenta(t)}</span>
              </button>
            ))}
          </div>
          <input type="search" className="ajuste-buscar" placeholder="Filtrar por nombre (opcional)…" value={q} onChange={(e) => setQ(e.target.value)} />
          <p className="tenue ajuste-orden">Ordenados por lo que pesan en el precio final (con indirectos): los de arriba son los que más mueven el total.</p>
          {cargando && <p className="tenue">Calculando…</p>}
          {!cargando && filas.length === 0 && <p className="tenue">{libres.length === 0 ? 'Ya elegiste todos los recursos.' : 'Ningún recurso coincide.'}</p>}
          <ul className="ajuste-lista-rec">
            {filas.map((r) => (
              <li key={r.clave}>
                <button type="button" onClick={() => onElegir(r.clave)} title="Agregar para cambiarlo por separado">
                  <span className="rec-nombre"><b>{r.nombre}</b><span className="tenue">{NOMBRE_TIPO[r.tipo]} · {r.precio ? `Bs ${bs(r.precio)}${r.unidad ? ` / ${r.unidad}` : ''}` : 'varios precios'} · en {r.usos} {r.usos === 1 ? 'ítem' : 'ítems'}</span></span>
                  <span className="rec-peso">
                    <b>{fmt.format(Number(r.peso_pct))} %</b>
                    <span className="tenue" title="Lo que se movería el total por cada 10 % de cambio en este recurso">cada 10 % ≈ Bs {fmt.format(Number(r.peso) / 10)}</span>
                    <i style={{ width: `${Math.max(2, (Number(r.peso) / mayor) * 100)}%` }} />
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

/** Recursos antes y después, en bloques por tipo con su subtotal. Es costo directo: sin cargas, gastos generales ni utilidad. */
function TablaRecursos({ filas, soloCambian }: { filas: RecursoCambioAjuste[]; soloCambian: boolean }) {
  const visibles = soloCambian ? filas.filter((r) => r.cambia) : filas;
  if (visibles.length === 0) return <p className="tenue ajuste-vacio">Ningún recurso cambia todavía. Marca algo a la izquierda.</p>;
  return (
    <table className="tabla-ajuste">
      <thead>
        <tr><th>Recurso</th><th className="num">Cantidad total</th><th className="num">Precio medio antes</th><th className="num">Precio medio después</th>
          <th className="num">Importe antes</th><th className="num">Importe después</th><th className="num">Dif.</th></tr>
      </thead>
      {(['material', 'mano_obra', 'equipo'] as const).map((t) => {
        const del = visibles.filter((r) => r.tipo === t);
        if (del.length === 0) return null;
        const suma = (campo: 'importe_antes' | 'importe_despues' | 'diferencia') => del.reduce((a, r) => a + Number(r[campo]), 0);
        const dif = suma('diferencia');
        return (
          <tbody key={t}>
            <tr className="grupo-tipo">
              <td colSpan={4}>{NOMBRE_TIPO[t]} <span className="tenue">({del.length})</span></td>
              <td className="num">{fmt.format(suma('importe_antes'))}</td><td className="num">{fmt.format(suma('importe_despues'))}</td>
              <td className={`num ${claseDif(String(dif))}`}>{conSigno(String(dif))}</td>
            </tr>
            {del.map((r) => (
              <tr key={r.clave} className={r.cambia ? 'cambia' : ''}>
                <td>{r.nombre}{r.unidad && <span className="tenue"> ({r.unidad})</span>}</td>
                <td className="num">{r.cantidad_antes === r.cantidad_despues ? fmt.format(Number(r.cantidad_antes)) : `${fmt.format(Number(r.cantidad_antes))} → ${fmt.format(Number(r.cantidad_despues))}`}</td>
                <td className="num">{bs(r.precio_antes)}</td><td className="num">{bs(r.precio_despues)}</td>
                <td className="num">{bs(r.importe_antes)}</td><td className="num">{bs(r.importe_despues)}</td>
                <td className={`num ${claseDif(r.diferencia)}`}>{conSigno(r.diferencia)}</td>
              </tr>
            ))}
          </tbody>
        );
      })}
    </table>
  );
}
