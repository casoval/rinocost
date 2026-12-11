import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { Creditos } from './Creditos';
import { Privacidad } from './Privacidad';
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
      <Privacidad inicial consentimiento={{ aceptado: false, nivel_acceso: 0, proyectos_excluidos: [] }} onGuardado={() => {}}
                  proyectos={[{ id: 1, nombre: 'Escuela Rural' } as never]} />);
    expect(html).toContain('Antes de empezar');
    expect(html).toContain('Aceptar y activar el asistente');
    expect(html).toMatch(/<button[^>]*disabled[^>]*>Aceptar y activar/);  // sin aceptar, el botón está apagado
    expect(html).toContain('Escuela Rural');
    expect(html).not.toContain('Desactivar el asistente');  // aún no hay nada que desactivar
  });

  it('con la IA ya aceptada ofrece desactivarla', () => {
    const html = renderToStaticMarkup(
      <Privacidad consentimiento={{ aceptado: true, nivel_acceso: 2, proyectos_excluidos: [] }} onGuardado={() => {}} proyectos={[]} />);
    expect(html).toContain('Desactivar el asistente');
  });

  it('créditos muestra el saldo', () => {
    const html = renderToStaticMarkup(<Creditos saldo={{ saldo: 12.5, ia_disponible: true, niveles: ['rapido'] }} version={0} />);
    expect(html).toContain('12,50');
    expect(html).toContain('Movimientos');
  });
});
