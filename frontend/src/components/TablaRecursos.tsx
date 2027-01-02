import { Fragment, useState, type ReactNode } from 'react';
import type { CambioRecursos } from '../api';
import type { RecursoProyectoOut as Recurso } from '../types';
import { confirmar } from '../avisos';
import { gruposParecidos } from '../recursosParecidos';
import { Ventana } from './Ventana';
import './tabla-recursos.css';

const TIPOS = { material: 'Materiales', mano_obra: 'Mano de obra', equipo: 'Equipo' } as const;
const RIESGO_TIPO = 'Pasa a otra sección del análisis de precios y se le aplican otros porcentajes, así que pueden cambiar los precios unitarios, el total del proyecto y el cronograma.';
const nombreTipo = (t: string) => TIPOS[t as keyof typeof TIPOS] ?? t;

interface Props {
  recursos: Recurso[];
  abiertos: Set<string>;
  onAlternar: (clave: string) => void;
  ocupado: boolean;
  tituloPrecio: string;
  tituloDePrecio: (r: Recurso) => string | undefined;
  onCambiar: (c: CambioRecursos) => Promise<boolean>;
  precio: (r: Recurso) => ReactNode;
  detalle: (r: Recurso) => ReactNode;
}

/** Celda de texto: se guarda con Enter o al salir; Esc deshace. */
function Texto({ valor, etiqueta, onGuardar }: { valor: string; etiqueta: string; onGuardar: (v: string) => Promise<boolean> }) {
  return (
    <input key={valor} className="celda-recurso" defaultValue={valor} aria-label={etiqueta} title={valor}
           onKeyDown={(e) => {
             if (e.key === 'Escape') e.currentTarget.value = valor;
             if (e.key === 'Enter' || e.key === 'Escape') e.currentTarget.blur();
           }}
           onBlur={(e) => {
             const campo = e.currentTarget, nuevo = campo.value.trim();
             if (nuevo === valor || !nuevo) campo.value = valor;
             else void onGuardar(nuevo).then((bien) => { if (!bien) campo.value = valor; });
           }} />
  );
}

export function TablaRecursos({ recursos, abiertos, onAlternar, ocupado, tituloPrecio, tituloDePrecio, onCambiar, precio, detalle }: Props) {
  const [texto, setTexto] = useState('');
  const [soloSinPrecio, setSoloSinPrecio] = useState(false);
  const [porNombre, setPorNombre] = useState(false);
  const [marcas, setMarcas] = useState<Set<string>>(new Set());
  const [unir, setUnir] = useState<Recurso[] | null>(null);
  const [unidad, setUnidad] = useState('');
  const marcados = recursos.filter((r) => marcas.has(r.clave));
  const claves = marcados.map((r) => r.clave);
  const parecidos = gruposParecidos(recursos);

  const aplicar = async (c: CambioRecursos) => {
    const bien = await onCambiar(c);
    if (bien) setMarcas(new Set());
    return bien;
  };
  const marcar = (lista: string[], si: boolean) => setMarcas((m) => {
    const n = new Set(m);
    lista.forEach((c) => (si ? n.add(c) : n.delete(c)));
    return n;
  });
  const quitar = async () => {
    const nombres = marcados.map((r) => `«${r.nombre}»`).join(', ');
    if (await confirmar(`¿Quitar ${nombres} de todos los ítems? Los precios unitarios cambiarán y no se puede deshacer.`)) {
      await aplicar({ claves, quitar: true });
    }
  };

  const mover = async (tipo: string) => {
    const cambian = marcados.filter((r) => r.tipo !== tipo);
    if (cambian.length === 0) return;
    const lista = cambian.map((r) => `«${r.nombre}» (${nombreTipo(r.tipo)}, ${r.usos} ${r.usos === 1 ? 'ítem' : 'ítems'})`).join(', ');
    if (await confirmar(`¿Mover a «${nombreTipo(tipo)}»: ${lista}? ${RIESGO_TIPO}`)) await aplicar({ claves, tipo });
  };

  const q = texto.trim().toLowerCase();
  const visibles = recursos.filter((r) => r.nombre.toLowerCase().includes(q) && (!soloSinPrecio || r.estado !== 'completo'));

  return (
    <>
      <div className="recursos-barra">
        <input type="search" value={texto} onChange={(e) => setTexto(e.target.value)} placeholder="Buscar recurso" aria-label="Buscar recurso" />
        <label><input type="checkbox" checked={soloSinPrecio} onChange={(e) => setSoloSinPrecio(e.target.checked)} /> Solo sin precio completo</label>
        <label><input type="checkbox" checked={porNombre} onChange={(e) => setPorNombre(e.target.checked)} /> Ordenar por nombre</label>
      </div>

      {parecidos.length > 0 && (
        <details className="recursos-parecidos">
          <summary>Nombres parecidos ({parecidos.length})</summary>
          {parecidos.map((g) => (
            <p key={g[0].clave}>
              {g.map((r) => `${r.nombre} (${r.unidad || 'sin unidad'})`).join(' / ')}
              <button type="button" className="boton chico" onClick={() => setMarcas(new Set(g.map((r) => r.clave)))}>Marcar</button>
              <button type="button" className="boton chico" onClick={() => setUnir(g)}>Unificar…</button>
            </p>
          ))}
        </details>
      )}

      {marcados.length > 0 && (
        <div className="recursos-seleccion" role="toolbar" aria-label="Acciones con los recursos marcados">
          <strong>{marcados.length} {marcados.length === 1 ? 'marcado' : 'marcados'}</strong>
          <button type="button" className="boton primario" disabled={ocupado || marcados.length < 2} onClick={() => setUnir(marcados)}>Unificar…</button>
          <span>
            <input value={unidad} onChange={(e) => setUnidad(e.target.value)} placeholder="Nueva unidad" aria-label="Nueva unidad para los marcados" maxLength={20} />
            <button type="button" className="boton" disabled={ocupado || !unidad.trim()} onClick={() => void aplicar({ claves, unidad: unidad.trim() })}>Cambiar unidad</button>
          </span>
          <select value="" disabled={ocupado} aria-label="Cambiar el tipo de los marcados" onChange={(e) => void mover(e.target.value)}>
            <option value="" disabled>Mover a…</option>
            {Object.entries(TIPOS).map(([id, t]) => <option key={id} value={id}>{t}</option>)}
          </select>
          <button type="button" className="boton peligro" disabled={ocupado} onClick={() => void quitar()}>Quitar de los ítems</button>
          <button type="button" className="enlace" onClick={() => setMarcas(new Set())}>Desmarcar</button>
        </div>
      )}

      {unir && <Unificar recursos={unir} ocupado={ocupado} onCerrar={() => setUnir(null)}
                         onAceptar={(c) => void aplicar(c).then((bien) => { if (bien) setUnir(null); })} />}

      {Object.entries(TIPOS).map(([tipo, titulo]) => {
        const grupo = visibles.filter((r) => r.tipo === tipo);
        if (porNombre) grupo.sort((a, b) => a.nombre.localeCompare(b.nombre, 'es'));
        if (grupo.length === 0) return null;
        return (
          <div key={tipo} className="grupo-recursos">
            <h4>{titulo} <span className="tenue">({grupo.length})</span></h4>
            <div className="tabla-caja">
              <table className="tabla-apu">
                <thead>
                  <tr>
                    <th><input type="checkbox" aria-label={`Marcar todos: ${titulo}`} checked={grupo.every((r) => marcas.has(r.clave))}
                               onChange={(e) => marcar(grupo.map((r) => r.clave), e.target.checked)} /></th>
                    <th>Recurso</th><th>Unidad</th><th>Usado en</th><th className="num">{tituloPrecio}</th>
                  </tr>
                </thead>
                <tbody>
                  {grupo.map((r) => (
                    <Fragment key={r.clave}>
                      <tr className={r.estado === 'completo' ? '' : 'pendiente'}>
                        <td><input type="checkbox" aria-label={`Marcar ${r.nombre}`} checked={marcas.has(r.clave)} onChange={(e) => marcar([r.clave], e.target.checked)} /></td>
                        <td className="col-nombre"><Texto valor={r.nombre} etiqueta={`Nombre de ${r.nombre}`} onGuardar={(nombre) => onCambiar({ claves: [r.clave], nombre })} /></td>
                        <td className="col-unidad"><Texto valor={r.unidad} etiqueta={`Unidad de ${r.nombre}`} onGuardar={(u) => onCambiar({ claves: [r.clave], unidad: u })} /></td>
                        <td>
                          <button type="button" className="enlace" aria-expanded={abiertos.has(r.clave)} onClick={() => onAlternar(r.clave)}>
                            {abiertos.has(r.clave) ? '▾' : '▸'} {r.usos} {r.usos === 1 ? 'ítem' : 'ítems'}
                          </button>
                        </td>
                        <td className="num" title={tituloDePrecio(r)}>
                          {precio(r)}
                          {r.estado === 'varios' && <div className="tenue">precios distintos o incompletos</div>}
                        </td>
                      </tr>
                      {abiertos.has(r.clave) && detalle(r)}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        );
      })}
    </>
  );
}

function Unificar({ recursos, ocupado, onCerrar, onAceptar }: { recursos: Recurso[]; ocupado: boolean; onCerrar: () => void; onAceptar: (c: CambioRecursos) => void }) {
  const base = [...recursos].sort((a, b) => b.usos - a.usos)[0];
  const [nombre, setNombre] = useState(base.nombre);
  const [unidad, setUnidad] = useState(base.unidad);
  const [tipo, setTipo] = useState<string>(base.tipo);
  const [precioDe, setPrecioDe] = useState(base.precio != null ? base.clave : '');
  const [factores, setFactores] = useState<Record<string, string>>({});
  const [acepta, setAcepta] = useState(false);
  const cambianTipo = recursos.filter((r) => r.tipo !== tipo);
  const distintas = recursos.filter((r) => r.unidad.trim().toLowerCase() !== unidad.trim().toLowerCase());
  return (
    <Ventana titulo={`Unificar ${recursos.length} recursos`} navegar={false} onCerrar={onCerrar}>
      <div className="unificar">
        <label>Nombre que queda
          <input list="nombres-unificar" value={nombre} onChange={(e) => setNombre(e.target.value)} maxLength={300} />
          <datalist id="nombres-unificar">{recursos.map((r) => <option key={r.clave} value={r.nombre} />)}</datalist>
        </label>
        <label>Unidad<input value={unidad} onChange={(e) => setUnidad(e.target.value)} maxLength={20} /></label>
        <label>Tipo
          <select value={tipo} onChange={(e) => { setTipo(e.target.value); setAcepta(false); }}>
            {Object.entries(TIPOS).map(([id, t]) => <option key={id} value={id}>{t}</option>)}
          </select>
        </label>
        <label>Precio que queda
          <select value={precioDe} onChange={(e) => setPrecioDe(e.target.value)}>
            <option value="">Dejar cada precio como está</option>
            {recursos.filter((r) => r.precio != null).map((r) => <option key={r.clave} value={r.clave}>{r.precio!.replace('.', ',')} de {r.nombre} ({r.unidad})</option>)}
          </select>
        </label>
        {distintas.length > 0 && (
          <fieldset>
            <legend>Unidades distintas: ¿cuántas «{unidad}» hay en una unidad anterior?</legend>
            {distintas.map((r) => (
              <label key={r.clave}>1 {r.unidad || '(sin unidad)'} de {r.nombre} =
                <input inputMode="decimal" placeholder="1" value={factores[r.clave] ?? ''} onChange={(e) => setFactores({ ...factores, [r.clave]: e.target.value })} />
                {unidad}
              </label>
            ))}
            <p className="tenue">Si lo dejas vacío, las cantidades no se convierten.</p>
          </fieldset>
        )}
        {cambianTipo.length > 0 && (
          <div className="mensaje error" role="alert">
            <p>Cambia de tipo a «{nombreTipo(tipo)}»: {cambianTipo.map((r) => `${r.nombre} (${nombreTipo(r.tipo)})`).join(', ')}. {RIESGO_TIPO}</p>
            <label><input type="checkbox" checked={acepta} onChange={(e) => setAcepta(e.target.checked)} /> Entiendo y quiero cambiar el tipo</label>
          </div>
        )}
        <p>
          <button type="button" className="boton primario" disabled={ocupado || !nombre.trim() || (cambianTipo.length > 0 && !acepta)}
                  onClick={() => onAceptar({
                    claves: recursos.map((r) => r.clave), nombre: nombre.trim(), unidad: unidad.trim(), tipo, precio_de: precioDe || undefined,
                    factores: Object.fromEntries(distintas.filter((r) => factores[r.clave]?.trim()).map((r) => [r.clave, factores[r.clave]])),
                  })}>Unificar</button>{' '}
          <button type="button" className="boton" onClick={onCerrar}>Cancelar</button>
        </p>
      </div>
    </Ventana>
  );
}
