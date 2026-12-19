import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { Acceso } from './Acceso';
import { RecuperarClave } from './RecuperarClave';
import { CampoFecha, CampoFechaHora } from './CampoFecha';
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

describe('acceso incrustado en la portada', () => {
  it('muestra solo la tarjeta de iniciar sesión, sin fondo de página completa ni logo', () => {
    const html = renderToStaticMarkup(<Acceso incrustado onEntra={() => {}} />);
    expect(html).toContain('id="acceso-rapido"');
    expect(html).toContain('Iniciar sesión');
    expect(html).toContain('Contraseña');
    expect(html).toContain('href="#/registro"');
    expect(html).not.toContain('acceso-fondo');
    expect(html).not.toContain('acceso-logo');
    expect(html).not.toContain('<h1');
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

describe('campo de fecha (cerrado)', () => {
  it('muestra la fecha como día/mes/año aunque el navegador esté en inglés', () => {
    const html = renderToStaticMarkup(<CampoFecha etiqueta="Fecha de nacimiento" valor="1990-03-15" alCambiar={() => {}} />);
    expect(html).toContain('value="15/03/1990"');
    expect(html).toContain('placeholder="dd/mm/aaaa"');
    expect(html).toContain('type="text"');
    expect(html).not.toContain('type="date"');
    expect(html).toContain('aria-label="Abrir calendario: Fecha de nacimiento"');
    expect(html).toContain('aria-expanded="false"');
    expect(html).not.toContain('role="dialog"');
    expect(html).not.toContain('role="alert"');
  });

  it('vacío: solo la guía', () => {
    const html = renderToStaticMarkup(<CampoFecha etiqueta="Fecha" valor="" alCambiar={() => {}} />);
    expect(html).toContain('value=""');
    expect(html).toContain('placeholder="dd/mm/aaaa"');
  });

  it('una fecha fuera del máximo avisa con el límite en día/mes/año', () => {
    const html = renderToStaticMarkup(<CampoFecha etiqueta="Fecha" valor="2030-01-01" max="2026-12-31" alCambiar={() => {}} />);
    expect(html).toContain('La fecha no puede ser posterior al 31/12/2026.');
    expect(html).toContain('aria-invalid="true"');
  });

  it('el aviso puede ser el propio del campo (mayoría de edad)', () => {
    const html = renderToStaticMarkup(<CampoFecha etiqueta="Fecha" valor="2015-01-01" max="2008-12-14" mensajeMax="Tienes que ser mayor de 18 años." alCambiar={() => {}} />);
    expect(html).toContain('Tienes que ser mayor de 18 años.');
  });

  it('fecha y hora: la fecha en día/mes/año y la hora en 24 horas', () => {
    const html = renderToStaticMarkup(<CampoFechaHora etiqueta="Desde" valor="2027-02-01T14:30" alCambiar={() => {}} />);
    expect(html).toContain('value="01/02/2027"');
    expect(html).toContain('value="14:30"');
    expect(html).toContain('placeholder="hh:mm"');
    expect(html).not.toContain('datetime-local');
  });
});

describe('recuperar la contraseña', () => {
  it('iniciar sesión ofrece «¿Olvidaste tu contraseña?», y crear cuenta no', () => {
    expect(renderToStaticMarkup(<Acceso onEntra={() => {}} />)).toContain('¿Olvidaste tu contraseña?');
    expect(renderToStaticMarkup(<Acceso onEntra={() => {}} modoInicial="crear" />)).not.toContain('¿Olvidaste tu contraseña?');
  });

  it('el primer paso pide solo el correo (ya escrito si venía del inicio de sesión)', () => {
    const html = renderToStaticMarkup(<RecuperarClave correoInicial="ana@ejemplo.bo" onEntra={() => {}} alVolver={() => {}} />);
    expect(html).toContain('Recuperar contraseña');
    expect(html).toContain('value="ana@ejemplo.bo"');
    expect(html).toContain('Enviar código');
    expect(html).toContain('Ya tengo un código');
    expect(html).toContain('Volver a iniciar sesión');
    expect(html).toContain('Si existe');   // jamás se afirma que la cuenta exista
    expect(html).not.toContain('Contraseña nueva');
  });
});
