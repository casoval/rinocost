import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { Acceso } from './Acceso';
import { CampoTelefono } from './CampoTelefono';
import { SelectorPais } from './SelectorPais';

describe('selector de países (cerrado)', () => {
  it('con prefijo muestra la bandera local y «+591»', () => {
    const html = renderToStaticMarkup(<SelectorPais modo="prefijo" etiqueta="País del celular" valor="BO" alElegir={() => {}} />);
    expect(html).toContain('src="/banderas/bo.webp"');
    expect(html).toContain('+591');
    expect(html).toContain('aria-expanded="false"');
    expect(html).toContain('aria-haspopup="listbox"');
    expect(html).toContain('País del celular: Bolivia +591');   // el nombre accesible dice el país, no solo la bandera
    expect(html).not.toContain('role="listbox"');
  });

  it('con nombre muestra el país en español', () => {
    const html = renderToStaticMarkup(<SelectorPais modo="nombre" etiqueta="País de residencia" valor="ES" alElegir={() => {}} />);
    expect(html).toContain('España');
    expect(html).toContain('/banderas/es.webp');
  });

  it('sin valor muestra el texto de ayuda y ninguna bandera', () => {
    const html = renderToStaticMarkup(<SelectorPais modo="nombre" etiqueta="País" valor="" placeholder="Elige tu país" alElegir={() => {}} />);
    expect(html).toContain('Elige tu país');
    expect(html).not.toContain('<img');
  });
});

describe('campo de celular', () => {
  it('trae el selector del prefijo y el número', () => {
    const html = renderToStaticMarkup(<CampoTelefono pais="BO" numero="712 34567" alCambiar={() => {}} />);
    expect(html).toContain('+591');
    expect(html).toContain('type="tel"');
    expect(html).toContain('value="712 34567"');
    expect(html).not.toContain('role="alert"');
  });

  it('muestra el error que llega de fuera', () => {
    const html = renderToStaticMarkup(<CampoTelefono pais="BO" numero="1" alCambiar={() => {}} error="El número no es válido." />);
    expect(html).toContain('El número no es válido.');
    expect(html).toContain('aria-invalid="true"');
  });
});

describe('pantalla de acceso', () => {
  it('iniciar sesión pide solo correo y contraseña', () => {
    const html = renderToStaticMarkup(<Acceso onEntra={() => {}} />);
    expect(html).toContain('Iniciar sesión');
    expect(html).not.toContain('Apellidos');
    expect(html).not.toContain('Ya tengo un código');
  });

  it('crear cuenta pide nombres, apellidos, correo y contraseña y avisa del código', () => {
    const html = renderToStaticMarkup(<Acceso onEntra={() => {}} modoInicial="crear" />);
    expect(html).toContain('Crear cuenta');
    expect(html).toContain('Nombres');
    expect(html).toContain('Apellidos');
    expect(html).toContain('Te enviaremos un código para confirmar que es tuyo.');
    expect(html).toContain('Al menos 8 caracteres.');
    expect(html).toContain('Continuar');
    expect(html).toContain('Ya tengo un código');
    expect(html).toContain('type="password"');
  });
});
