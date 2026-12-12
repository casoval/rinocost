import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { Creditos } from './Creditos';
import { Privacidad } from './Privacidad';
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
});
