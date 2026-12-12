import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { Creditos } from './Creditos';
import { Privacidad } from './Privacidad';
import { formularioDeSugerencia } from '../Cronograma';
import { HacerConIa, TAREAS, TODAS_LAS_TAREAS, textoParaItem } from './HacerConIa';
import { PropuestaTarjeta } from './PropuestaTarjeta';
import type { PropuestaIa } from '../../tiposIa';
import { TextoAsistente } from './TextoAsistente';

describe('pantallas de IA (dibujado básico)', () => {
  it('el texto del asistente escapa el HTML', () => {
    const html = renderToStaticMarkup(<TextoAsistente texto={'Hola <b>x</b> **ok**\n- uno\n- dos'} />);
    expect(html).not.toContain('<b>');
    expect(html).toContain('&lt;b&gt;');
    expect(html).toContain('<strong>ok</strong>');
    expect(html).toContain('<ul>');
  });

  it('la bienvenida pide aceptar y no deja activar sin marcar la casilla', () => {
    const html = renderToStaticMarkup(
      <Privacidad inicial consentimiento={{ aceptado: false, nivel_acceso: 0, proyectos_excluidos: [], permite_propuestas: false }} onGuardado={() => {}}
                  proyectos={[{ id: 1, nombre: 'Escuela Rural' } as never]} />);
    expect(html).toContain('Antes de empezar');
    expect(html).toContain('Aceptar y activar el asistente');
    expect(html).toMatch(/<button[^>]*disabled[^>]*>Aceptar y activar/);  // sin aceptar, el botón está apagado
    expect(html).toContain('Escuela Rural');
    expect(html).not.toContain('Desactivar el asistente');  // aún no hay nada que desactivar
  });

  it('con la IA ya aceptada ofrece desactivarla', () => {
    const html = renderToStaticMarkup(
      <Privacidad consentimiento={{ aceptado: true, nivel_acceso: 2, proyectos_excluidos: [], permite_propuestas: false }} onGuardado={() => {}} proyectos={[]} />);
    expect(html).toContain('Desactivar el asistente');
  });

  it('créditos muestra el saldo', () => {
    const html = renderToStaticMarkup(<Creditos saldo={{ saldo: 12.5, ia_disponible: true, niveles: ['rapido'] }} version={0} />);
    expect(html).toContain('12,50');
    expect(html).toContain('Movimientos');
  });

  const propuesta = (estado: PropuestaIa['estado'], extra: Partial<PropuestaIa> = {}): PropuestaIa => ({
    id: 1, proyecto_id: 1, sesion_id: null, agente: 'presupuesto', titulo: 'Obra gruesa <b>x</b>', estado, resultado: null, creada_en: '2026-12-11T10:00:00Z', resuelta_en: null,
    vista_previa: { total_estimado: '1247.40', aviso: 'Aviso de prueba', lineas: [
      { op: 'crear_modulo', texto: 'Módulo nuevo: Obra gruesa' },
      { op: 'agregar_desde_biblioteca', texto: 'Muro de ladrillo', modulo: 'Obra gruesa', unidad: 'm2', cantidad: '10', precio_unitario: '124.74', total: '1247.40' },
      { op: 'agregar_item', texto: 'Limpieza general', modulo: 'Obra gruesa', unidad: 'glb', cantidad: '1' },
    ] }, ...extra,
  });
  const dibujar = (p: PropuestaIa) => renderToStaticMarkup(<PropuestaTarjeta propuesta={p} ocupado={false} onAplicar={() => {}} onRechazar={() => {}} onDeshacer={() => {}} />);

  it('una propuesta pendiente muestra el detalle, avisa que no cambia nada y ofrece aplicar o rechazar', () => {
    const html = dibujar(propuesta('pendiente'));
    expect(html).toContain('Aplicar al presupuesto');
    expect(html).toContain('Rechazar');
    expect(html).toContain('Hasta que la apliques, no cambia nada.');
    expect(html).toContain('Muro de ladrillo');
    expect(html).toContain('1.247,40');  // formato boliviano
    expect(html).toContain('1 sin precio');
    expect(html).not.toContain('Deshacer');
  });

  it('el título de la propuesta (que escribe la IA) se escapa: nunca es HTML', () => {
    const html = dibujar(propuesta('pendiente'));
    expect(html).not.toContain('<b>x</b>');
    expect(html).toContain('&lt;b&gt;x&lt;/b&gt;');
  });

  it('una propuesta aplicada ofrece deshacer y ya no aplicar', () => {
    const html = dibujar(propuesta('aplicada'));
    expect(html).toContain('Deshacer');
    expect(html).not.toContain('Aplicar al presupuesto');
  });

  it('al deshacer avisa de lo que se conservó', () => {
    const html = dibujar(propuesta('deshecha', { resultado: { revertidos: 1, conservados: ['Ítem 2: lo modificaste después, se conserva tu versión.'] } }));
    expect(html).toContain('Se deshicieron 1 cambios');
    expect(html).toContain('lo modificaste después');
  });

  it('una propuesta rechazada no ofrece ninguna acción', () => {
    const html = dibujar(propuesta('rechazada'));
    expect(html).not.toContain('Aplicar al presupuesto');
    expect(html).not.toContain('Deshacer');
  });

  it('la privacidad ofrece permitir propuestas', () => {
    const html = renderToStaticMarkup(
      <Privacidad consentimiento={{ aceptado: true, nivel_acceso: 1, proyectos_excluidos: [], permite_propuestas: true }} onGuardado={() => {}} proyectos={[]} />);
    expect(html).toContain('Permitir que la IA proponga cambios');
    expect(html).toContain('Nada se aplica sin que yo lo apruebe');
  });

  it('una propuesta de APU y rendimientos muestra antes y después, el efecto en el precio y el cambio en el total', () => {
    const p: PropuestaIa = {
      id: 2, proyecto_id: 1, sesion_id: null, agente: 'apu', titulo: 'Ajuste de rendimientos', estado: 'pendiente', resultado: null, creada_en: '2026-12-11T10:00:00Z', resuelta_en: null,
      vista_previa: { total_estimado: null, cambio_total: '249.48', aviso: 'Aviso', lineas: [
        { op: 'vincular_apu', texto: 'Ítem 3: Muro de ladrillo visto', unidad: 'm2', cantidad: '10', precio_unitario: '124.74', total: '1247.40', nota: 'Muro de ladrillo. Se copia el APU.' },
        { op: 'editar_rendimiento', texto: 'Ítem 1: Muro — Ladrillo', unidad: 'pza', cambios: { cantidad: { antes: '50', despues: '60' }, 'precio del ítem': { antes: '124.74', despues: '149.69' } }, precio_unitario: '149.69', total: '1496.88' },
      ] },
    };
    const html = dibujar(p);
    expect(html).toContain('1 APU por vincular');
    expect(html).toContain('1 rendimiento');
    expect(html).toContain('Vincular APU de tu biblioteca');
    expect(html).toContain('Ajuste de rendimiento');
    expect(html).toContain('50 → <strong>60</strong>');
    expect(html).toContain('124,74 → <strong>149,69</strong>');  // el precio del ítem, en formato boliviano
    expect(html).toContain('Cambio en el total del presupuesto');
    expect(html).toContain('+249,48');
    expect(html).not.toContain('Total de lo que trae precio');  // aquí no hay ítems nuevos con precio
    expect(html).toContain('Aplicar al presupuesto');
  });

  it('«Hacer con IA»: en el proyecto es un botón general y en un ítem es «Con IA» (solo el botón, el panel no se abre solo)', () => {
    const proyecto = { id: 1, nombre: 'Escuela Rural' } as never;
    const general = renderToStaticMarkup(<HacerConIa proyecto={proyecto} onActualizar={() => {}} />);
    expect(general).toContain('✨ Hacer con IA');
    expect(general).not.toContain('role="dialog"');
    const deItem = renderToStaticMarkup(<HacerConIa proyecto={proyecto} onActualizar={() => {}} tarea="apu" item={{ id: 9, numero: 3, descripcion: 'Muro' }} />);
    expect(deItem).toContain('✨ Con IA');
    expect(deItem).not.toContain('role="dialog"');
  });

  it('el texto de partida desde un ítem lleva su id y su número, y las dos tareas tienen su propio texto', () => {
    const t = textoParaItem({ id: 345, numero: 12, descripcion: 'Muro de ladrillo' });
    expect(t).toContain('item_id 345');
    expect(t).toContain('ítem 12');
    expect(Object.keys(TAREAS).sort()).toEqual(['apu', 'bim', 'calculo', 'cronograma', 'especificaciones', 'materiales', 'presupuesto']);
    expect(TAREAS.apu.ayuda).toContain('No fija precios');
  });

  it('una propuesta de precios y de borradores se resume y se muestra con su antes y después', () => {
    const p: PropuestaIa = {
      id: 3, proyecto_id: 1, sesion_id: null, agente: 'materiales', titulo: 'Precios', estado: 'pendiente', resultado: null, creada_en: '2026-12-12T10:00:00Z', resuelta_en: null,
      vista_previa: { total_estimado: null, cambio_total: '-12.50', aviso: 'Aviso', lineas: [
        { op: 'fijar_precio_recurso', texto: 'Cemento (material)', unidad: 'kg', cambios: { precio: { antes: '1', despues: '1,5' } }, nota: 'Precio de «Cemento» en tu biblioteca. Se aplica en 3 líneas de 2 ítems.' },
        { op: 'redactar_especificacion', texto: 'Ítem 4: Contrapiso', cambios: { 'título': { antes: null, despues: 'Contrapiso de cemento' } }, nota: 'Borrador redactado por la IA, sin cifras ni normas.' },
      ] },
    };
    const html = dibujar(p);
    expect(html).toContain('1 precio');
    expect(html).toContain('1 borrador');
    expect(html).toContain('Precio desde tu biblioteca');
    expect(html).toContain('Borrador de especificación');
    expect(html).toContain('precio: 1 → <strong>1,5</strong>');
    expect(html).toContain('-12,50');
    expect(html).toContain('Aplicar al presupuesto');  // mezcla de precios y borradores
  });

  it('si la propuesta son solo borradores, el botón lo dice', () => {
    const p: PropuestaIa = {
      id: 4, proyecto_id: 1, sesion_id: null, agente: 'especificaciones', titulo: 'Borradores', estado: 'pendiente', resultado: null, creada_en: '2026-12-12T10:00:00Z', resuelta_en: null,
      vista_previa: { total_estimado: null, aviso: '', lineas: [{ op: 'redactar_especificacion', texto: 'Ítem 4: Contrapiso', cambios: { 'título': { antes: null, despues: 'Contrapiso' } } }] },
    };
    expect(dibujar(p)).toContain('Aplicar los borradores');
  });

  it('las siete tareas existen y solo el cronograma no propone cambios (calcula y sugiere)', () => {
    expect([...TODAS_LAS_TAREAS].sort()).toEqual(['apu', 'bim', 'calculo', 'cronograma', 'especificaciones', 'materiales', 'presupuesto']);
    expect(TODAS_LAS_TAREAS.filter((t) => !TAREAS[t].propone)).toEqual(['cronograma']);
    expect(TAREAS.materiales.ayuda).toContain('no lo escribe');
    expect(textoParaItem({ id: 7, numero: 4, descripcion: 'Contrapiso' }, 'especificaciones')).toContain('item_id 7');
    expect(textoParaItem({ id: 7, numero: 4, descripcion: 'Contrapiso' }, 'especificaciones')).toContain('borrador de especificación');
  });

  it('una sugerencia de cronograma llena solo los campos que mandó la IA', () => {
    expect(formularioDeSugerencia({ objetivo: 'cumplir_plazo', plazo_maximo: 90, tipo_plazo: 'calendario', personas_por_defecto: 4, trabaja_sabados: true, calendario: 'habiles', fecha_inicio: null })).toEqual({
      objetivo: 'cumplir_plazo', plazo: '90', personasDef: '4', diasLab: [0, 1, 2, 3, 4, 5], calendario: 'habiles', inicio: '',
    });
    expect(formularioDeSugerencia({ calendario: 'corridos', trabaja_sabados: false })).toEqual({ calendario: 'corridos' });  // corridos: no hay días laborales que tocar
    expect(formularioDeSugerencia({})).toEqual({});
  });

  it('una propuesta de cambio de modelo muestra el modelo y el total antes y después', () => {
    const p: PropuestaIa = {
      id: 5, proyecto_id: 1, sesion_id: null, agente: 'calculo', titulo: 'Cambio de modelo', estado: 'pendiente', resultado: null, creada_en: '2026-12-12T10:00:00Z', resuelta_en: null,
      vista_previa: { total_estimado: null, cambio_total: '-247.40', aviso: 'Aviso', lineas: [
        { op: 'aplicar_modelo_calculo', texto: 'Modelo de cálculo: Costo directo', cambios: { modelo: { antes: 'B-2 Bolivia', despues: 'Costo directo' }, 'total del presupuesto': { antes: '1247,4', despues: '1000' } }, nota: 'Cambia el precio de 1 ítem con APU.' },
      ] },
    };
    const html = dibujar(p);
    expect(html).toContain('cambio de modelo de cálculo');
    expect(html).toContain('Cambio de modelo de cálculo');
    expect(html).toContain('modelo: B-2 Bolivia → <strong>Costo directo</strong>');
    expect(html).toContain('-247,40');
    expect(html).toContain('Aplicar el modelo');
  });

  it('una propuesta de vínculos BIM dice que la cantidad del presupuesto no cambia y el botón lo nombra', () => {
    const p: PropuestaIa = {
      id: 6, proyecto_id: 1, sesion_id: null, agente: 'bim', titulo: 'Vínculos', estado: 'pendiente', resultado: null, creada_en: '2026-12-12T10:00:00Z', resuelta_en: null,
      vista_previa: { total_estimado: null, aviso: '', lineas: [
        { op: 'crear_vinculo_bim', texto: 'Ítem 1: Muro de ladrillo', unidad: 'm2', cantidad: '60', cambios: { 'cantidad según el modelo': { antes: null, despues: '60' } }, nota: 'El modelo coincide con el B-1. La cantidad del presupuesto NO se cambia: solo se compara.' },
        { op: 'crear_vinculo_bim', texto: 'Ítem 2: Losa', unidad: 'm3', cantidad: '9', cambios: { 'cantidad según el modelo': { antes: null, despues: '9,6' } }, nota: 'El modelo difiere poco del B-1.' },
      ] },
    };
    const html = dibujar(p);
    expect(html).toContain('2 vínculos BIM');
    expect(html).toContain('Vínculo con el modelo BIM');
    expect(html).toContain('NO se cambia');
    expect(html).toContain('Aplicar los vínculos');
  });
});
