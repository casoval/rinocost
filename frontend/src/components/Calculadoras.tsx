import { useEffect, useState } from 'react';
import { api } from '../api';
import type { DatosPliegoOut, ItemOut, OpcionesCalculoOut, ProyectoOut } from '../types';
import { CuerpoAcero } from './CalculadoraAcero';
import { Cobertura } from './calc/Cobertura';
import { Cuadrilla } from './calc/Cuadrilla';
import { Mezclas } from './calc/Mezclas';
import { Piezas } from './calc/Piezas';
import { Razon } from './calc/Razon';
import './hojab2.css';
import './calculadora.css';

type Calc = 'acero' | 'mezclas' | 'cobertura' | 'piezas' | 'razon' | 'cuadrilla';
const PESTANAS: [Calc, string][] = [['acero', 'Acero'], ['mezclas', 'Mezclas'], ['cobertura', 'Pintura y cobertura'], ['piezas', 'Piezas y muros'], ['razon', 'Razón entre recursos'], ['cuadrilla', 'Cuadrilla']];

/** Elige la calculadora que parece corresponder al ítem; la persona puede cambiarla. */
function sugerida(d: string): Calc {
  if (/acero|fierro|armadura|barra/i.test(d)) return 'acero';
  if (/pintura|barniz|laca|esmalte|impermeabil|sellador/i.test(d)) return 'cobertura';
  if (/cer[aá]mic|porcelanato|baldosa|azulejo|ladrillo|bloque|muro|cielo|placa|calamina|teja|cubierta/i.test(d)) return 'piezas';
  if (/hormig|concreto|mortero|contrapiso|carpeta|revoque|enlucido|cimiento|zapata|losa|viga|columna|sobrecimiento/i.test(d)) return 'mezclas';
  return 'mezclas';
}

/** Calculadoras de rendimientos. TODAS son opcionales: proponen cantidades y muestran cómo las calcularon; nada cambia en el APU hasta «Aplicar». */
export function Calculadoras({ item, onActualizar, onCerrar }: { item: ItemOut; onActualizar: (p: ProyectoOut) => void; onCerrar: () => void }) {
  const [activa, setActiva] = useState<Calc>(() => sugerida(item.descripcion));
  const [opciones, setOpciones] = useState<OpcionesCalculoOut | null>(null);
  const [pliego, setPliego] = useState<DatosPliegoOut | null>(null);

  useEffect(() => {
    let vivo = true;
    api.opcionesCalculo().then((o) => vivo && setOpciones(o)).catch(() => undefined);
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
          <p className="tenue calc-intro">Proponen una cantidad y muestran cómo la calcularon. Nada cambia en el APU hasta que pulses «Aplicar».{pliego && ' Lo que dice el pliego de este ítem aparece ya cargado, con su página.'}</p>
          <div className="calc-tabs" role="tablist">
            {PESTANAS.map(([k, t]) => <button key={k} type="button" role="tab" aria-selected={activa === k} className={activa === k ? 'activa' : ''} onClick={() => setActiva(k)}>{t}</button>)}
          </div>
          {activa === 'acero' && <CuerpoAcero item={item} onActualizar={onActualizar} />}
          {activa === 'mezclas' && <Mezclas item={item} onActualizar={onActualizar} pliego={pliego} opciones={opciones} />}
          {activa === 'cobertura' && <Cobertura item={item} onActualizar={onActualizar} pliego={pliego} opciones={opciones} />}
          {activa === 'piezas' && <Piezas item={item} onActualizar={onActualizar} pliego={pliego} opciones={opciones} />}
          {activa === 'razon' && <Razon item={item} onActualizar={onActualizar} />}
          {activa === 'cuadrilla' && <Cuadrilla item={item} onActualizar={onActualizar} pliego={pliego} />}
        </div>
      </div>
    </div>
  );
}
