import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { urlLlamada } from '../../voz/llamada';
import { BotonVoz } from './BotonVoz';
import { PanelLlamada } from './Llamada';
import { reloj } from './formatoIa';

describe('voz', () => {
  it('la llamada usa wss en producción y manda el proyecto', () => {
    expect(urlLlamada(7, { protocol: 'https:', host: 'rinocost.casoval.com' })).toBe('wss://rinocost.casoval.com/api/ia/llamada/ws?proyecto_id=7');
    expect(urlLlamada(null, { protocol: 'http:', host: 'localhost:5173' })).toBe('ws://localhost:5173/api/ia/llamada/ws');
  });

  it('el botón de dictado y el panel se dibujan sin abrir el micrófono; no se puede llamar hasta saber el precio', () => {
    expect(renderToStaticMarkup(<BotonVoz onTexto={() => {}} />)).toContain('Dictar');
    const html = renderToStaticMarkup(<PanelLlamada proyecto={null} onSaldo={() => {}} onTermino={() => {}} onCerrar={() => {}} />);
    expect(html).toContain('Llamada con el asistente');
    expect(html).toMatch(/<button[^>]*disabled[^>]*>📞 Llamar/);
  });

  it('el reloj', () => { expect(reloj(75)).toBe('1:15'); });
});
