import { useEffect, useState } from 'react';
import { api } from '../api';
import type { DatosPliegoOut, ItemOut, OpcionesCalculoOut, OpcionesExtraOut, ProyectoOut } from '../types';
import { CuerpoAcero } from './CalculadoraAcero';
import { Capas } from './calc/Capas';
import { Cobertura } from './calc/Cobertura';
import { Cuadrilla } from './calc/Cuadrilla';
import { Encofrado } from './calc/Encofrado';
import { Estructuras } from './calc/Estructuras';
import { Mezclas } from './calc/Mezclas';
import { Piezas } from './calc/Piezas';
import { Razon } from './calc/Razon';
import { Tierras } from './calc/Tierras';
import './hojab2.css';
import './calculadora.css';

type Calc = 'acero' | 'mezclas' | 'encofrado' | 'cobertura' | 'piezas' | 'capas' | 'estructuras' | 'tierras' | 'cuadrilla' | 'razon';
const GRUPOS: { nombre: string; tabs: [Calc, string][] }[] = [
  { nombre: 'Hormigón y morteros', tabs: [['mezclas', 'Mezclas'], ['acero', 'Acero'], ['encofrado', 'Encofrado']] },
  { nombre: 'Acabados', tabs: [['cobertura', 'Pintura y cobertura'], ['piezas', 'Piezas y muros'], ['capas', 'Adhesivos y capas']] },
  { nombre: 'Estructuras', tabs: [['estructuras', 'Metal y madera']] },
  { nombre: 'Obra y equipos', tabs: [['tierras', 'Tierras y equipos'], ['cuadrilla', 'Cuadrilla']] },
  { nombre: 'General', tabs: [['razon', 'Razón entre recursos']] },
];

/** Elige la calculadora que parece corresponder al ítem; la persona puede cambiarla. */
export function sugerida(d: string): Calc {
  if (/acero|fierro|armadura|barra/i.test(d)) return 'acero';
  if (/encofrado|molde|cimbra/i.test(d)) return 'encofrado';
  if (/pintura|barniz|laca|esmalte|impermeabil|sellador/i.test(d)) return 'cobertura';
  if (/adhesivo|pegamento|yeso|estuco|premezclado/i.test(d)) return 'capas';
  if (/excavaci|relleno|compactaci|transporte|acarreo|retiro|botado|escombro|movimiento de tierra|nivelaci/i.test(d)) return 'tierras';
  if (/estructura met[aá]lica|perfil|plancha|tubo|baranda|reja|portón|porton|madera|cercha|entablado|cuart[oó]n|tabl[oó]n|mader/i.test(d)) return 'estructuras';
  if (/cer[aá]mic|porcelanato|baldosa|azulejo|ladrillo|bloque|muro|cielo|placa|calamina|teja|cubierta/i.test(d)) return 'piezas';
  return 'mezclas';
}

/** Calculadoras de rendimientos. TODAS son opcionales: proponen cantidades y muestran cómo las calcularon; nada cambia en el APU hasta «Aplicar». */
export function Calculadoras({ item, onActualizar, onCerrar }: { item: ItemOut; onActualizar: (p: ProyectoOut) => void; onCerrar: () => void }) {
  const [activa, setActiva] = useState<Calc>(() => sugerida(item.descripcion));
  const [opciones, setOpciones] = useState<OpcionesCalculoOut | null>(null);
  const [extra, setExtra] = useState<OpcionesExtraOut | null>(null);
  const [pliego, setPliego] = useState<DatosPliegoOut | null>(null);

  useEffect(() => {
    let vivo = true;
    api.opcionesCalculo().then((o) => vivo && setOpciones(o)).catch(() => undefined);
    api.opcionesExtra().then((o) => vivo && setExtra(o)).catch(() => undefined);
    if (item.datos_tecnicos.length > 0) api.interpretarDatos(item.datos_tecnicos).then((d) => vivo && setPliego(d)).catch(() => undefined);
    return () => { vivo = false; };
  }, [item.id, item.datos_tecnicos]);
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') onCerrar(); };
    document.addEventListener('keydown', tecla);
    const antes = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.removeEventListener('keydown', tecla); document.body.style.overflow = antes; };
  }, [onCerrar]);

  return (
    <div className="b2-fondo" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget) onCerrar(); }}>
      <div className="b2-ventana" role="dialog" aria-modal="true" aria-label="Calculadoras de rendimientos">
        <header className="b2-barra">
          <div className="b2-titulo">
            <span className="b2-etiqueta">Calculadoras de rendimientos · opcionales</span>
            <strong title={item.descripcion}>{item.numero}. {item.descripcion} <span className="tenue">({item.unidad})</span></strong>
          </div>
          <div className="b2-acciones"><button type="button" className="boton" onClick={onCerrar}>Cerrar ✕</button></div>
        </header>
        <div className="b2-cuerpo">
          <p className="tenue calc-intro">Proponen una cantidad y muestran cómo la calcularon. Nada cambia en el APU hasta que pulses «Aplicar».{pliego && ' Lo que dice el pliego de este ítem aparece ya cargado, con su página.'} Para armar un ítem completo, aplica una calculadora tras otra (por ejemplo, mezcla + encofrado + acero + cuadrilla).</p>
          <div className="calc-grupos" role="tablist">
            {GRUPOS.map((g) => (
              <div key={g.nombre} className="calc-grupo">
                <span className="calc-grupo-nombre">{g.nombre}</span>
                <div className="calc-tabs">
                  {g.tabs.map(([k, t]) => <button key={k} type="button" role="tab" aria-selected={activa === k} className={activa === k ? 'activa' : ''} onClick={() => setActiva(k)}>{t}</button>)}
                </div>
              </div>
            ))}
          </div>
          {activa === 'acero' && <CuerpoAcero item={item} onActualizar={onActualizar} />}
          {activa === 'mezclas' && <Mezclas item={item} onActualizar={onActualizar} pliego={pliego} opciones={opciones} />}
          {activa === 'encofrado' && <Encofrado item={item} onActualizar={onActualizar} extra={extra} />}
          {activa === 'cobertura' && <Cobertura item={item} onActualizar={onActualizar} pliego={pliego} opciones={opciones} />}
          {activa === 'piezas' && <Piezas item={item} onActualizar={onActualizar} pliego={pliego} opciones={opciones} />}
          {activa === 'capas' && <Capas item={item} onActualizar={onActualizar} pliego={pliego} extra={extra} />}
          {activa === 'estructuras' && <Estructuras item={item} onActualizar={onActualizar} extra={extra} />}
          {activa === 'tierras' && <Tierras item={item} onActualizar={onActualizar} extra={extra} />}
          {activa === 'cuadrilla' && <Cuadrilla item={item} onActualizar={onActualizar} pliego={pliego} />}
          {activa === 'razon' && <Razon item={item} onActualizar={onActualizar} />}
        </div>
      </div>
    </div>
  );
}
