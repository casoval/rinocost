import { useState } from 'react';
import { CampoFecha } from './CampoFecha';
import type { TipoPublicacion, Visibilidad } from '../tiposComunidad';
import { SelectorCompartir } from './SelectorCompartir';

export interface ValoresPublicacion {
  titulo: string;
  descripcion: string;
  visibilidad: Visibilidad;
  comentarios_habilitados: boolean;
  /** Correos de las personas con acceso (solo cuando la visibilidad es «usuarios»). */
  correos: string[];
  /** De qué ciudad son los precios (vacío: se propone la de la región o la del perfil), su moneda (3 letras) y a qué fecha están al día («AAAA-MM-DD»). */
  precios_ciudad: string;
  precios_moneda: string;
  precios_fecha: string;
  /** Ítems que se comparten (null o ausente = todo). */
  item_ids?: number[] | null;
}

export const hoyISO = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };

interface Props {
  tipo: TipoPublicacion;
  objetoId: number;
  inicial: ValoresPublicacion;
  textoBoton: string;
  ocupado: boolean;
  onGuardar: (v: ValoresPublicacion) => void;
  onCancelar?: () => void;
}

const OPCIONES: { id: Visibilidad; titulo: string; ayuda: string }[] = [
  { id: 'publica', titulo: 'Pública', ayuda: 'Cualquiera puede verla y llevarla a su cuenta, incluso sin registrarse para mirar.' },
  { id: 'usuarios', titulo: 'Solo personas elegidas', ayuda: 'Solo las cuentas que indiques por correo pueden verla y llevarla.' },
  { id: 'privada', titulo: 'Privada', ayuda: 'Solo tú la ves. Queda guardada para publicarla cuando quieras.' },
];

export const separarCorreos = (texto: string) => [...new Set(texto.split(/[\s,;]+/).map((c) => c.trim().toLowerCase()).filter(Boolean))];

/** Qué se publica y quién lo ve. Sirve para publicar por primera vez y para cambiar una publicación. */
export function FormularioPublicacion({ tipo, objetoId, inicial, textoBoton, ocupado, onGuardar, onCancelar }: Props) {
  const [v, setV] = useState({ ...inicial, correosTexto: inicial.correos.join('\n') });
  const cambiar = <K extends keyof typeof v>(k: K, valor: (typeof v)[K]) => setV((x) => ({ ...x, [k]: valor }));
  const valido = v.titulo.trim().length > 0 && v.item_ids?.length !== 0 && (v.precios_moneda === '' || /^[A-Z]{3}$/.test(v.precios_moneda));

  return (
    <form className="form-pub" onSubmit={(e) => { e.preventDefault(); if (valido) onGuardar({ ...v, correos: v.visibilidad === 'usuarios' ? separarCorreos(v.correosTexto) : [] }); }}>
      <label className="campo-bloque">Título
        <input className="campo" value={v.titulo} maxLength={200} onChange={(e) => cambiar('titulo', e.target.value)} placeholder="Ej.: Obra gruesa y acabados, La Paz 2026" />
      </label>
      <label className="campo-bloque">Descripción <span className="tenue">(opcional: qué incluye, de dónde salen los datos, para qué sirve)</span>
        <textarea className="campo" rows={3} value={v.descripcion} maxLength={2000} onChange={(e) => cambiar('descripcion', e.target.value)} />
      </label>
      <SelectorCompartir tipo={tipo} objetoId={objetoId} valor={v.item_ids ?? null} onCambio={(ids) => cambiar('item_ids', ids)} />
      <fieldset className="form-pub-precios">
        <legend>Sobre los precios</legend>
        <p className="tenue">Ayuda a quien la lleve a saber si le sirve: los precios cambian según la ciudad y el momento.</p>
        <div className="fila-precios">
          <label className="campo-bloque">Ciudad de los precios
            <input className="campo" value={v.precios_ciudad} maxLength={120} onChange={(e) => cambiar('precios_ciudad', e.target.value)} placeholder="Ej.: La Paz" />
          </label>
          <label className="campo-bloque">Moneda
            <input className="campo" list="monedas-com" value={v.precios_moneda} maxLength={3} onChange={(e) => cambiar('precios_moneda', e.target.value.toUpperCase())} placeholder="BOB" />
            <datalist id="monedas-com"><option value="BOB" /><option value="USD" /><option value="EUR" /></datalist>
          </label>
          <label className="campo-bloque">Precios al día
            <CampoFecha className="campo" etiqueta="Precios al día" valor={v.precios_fecha} max={hoyISO()} alCambiar={(x) => cambiar('precios_fecha', x)} />
          </label>
        </div>
        <button type="button" className="enlace" onClick={() => cambiar('precios_fecha', hoyISO())}>Marcar como actualizados hoy</button>
      </fieldset>
      <fieldset className="form-pub-vis">
        <legend>¿Quién puede verla?</legend>
        {OPCIONES.map((o) => (
          <label key={o.id} className={v.visibilidad === o.id ? 'opcion-vis activa' : 'opcion-vis'}>
            <input type="radio" name="visibilidad" checked={v.visibilidad === o.id} onChange={() => cambiar('visibilidad', o.id)} />
            <span><strong>{o.titulo}</strong><small>{o.ayuda}</small></span>
          </label>
        ))}
      </fieldset>
      {v.visibilidad === 'usuarios' && (
        <label className="campo-bloque">Correos de las personas <span className="tenue">(uno por línea o separados por coma)</span>
          <textarea className="campo" rows={3} value={v.correosTexto} onChange={(e) => cambiar('correosTexto', e.target.value)} placeholder="ana@ejemplo.bo, beto@ejemplo.bo" />
        </label>
      )}
      <label className="check-linea">
        <input type="checkbox" checked={v.comentarios_habilitados} onChange={(e) => cambiar('comentarios_habilitados', e.target.checked)} />
        <span>Permitir comentarios<small>Si lo desactivas, nadie ve ni escribe comentarios (los ya escritos se conservan).</small></span>
      </label>
      <div className="acciones">
        <button type="submit" className="boton primario" disabled={ocupado || !valido}>{ocupado ? 'Un momento…' : textoBoton}</button>
        {onCancelar && <button type="button" className="boton" onClick={onCancelar}>Cancelar</button>}
      </div>
    </form>
  );
}
