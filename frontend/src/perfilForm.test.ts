import { describe, expect, it } from 'vitest';
import type { PerfilPersonal } from './api';
import { datosIniciales, fechaMaximaDeNacimiento, pasoDelError } from './perfilForm';

const vacio: PerfilPersonal = {
  nombres: '', apellidos: '', pais: null, ciudad: null, telefono: null, telefono_pais: null, fecha_nacimiento: null, profesion: null, profesion_otro: null,
  como_supo: null, como_supo_detalle: null, empresa: null, acepta_novedades: false, acepto_terminos: false, completo: false, faltan: [],
};

describe('fecha máxima de nacimiento', () => {
  it('es hoy menos la edad mínima, en hora local', () => {
    expect(fechaMaximaDeNacimiento(18, new Date(2026, 11, 13))).toBe('2008-12-13');
    expect(fechaMaximaDeNacimiento(18, new Date(2026, 0, 5))).toBe('2008-01-05');
    expect(fechaMaximaDeNacimiento(21, new Date(2026, 5, 30))).toBe('2005-06-30');
  });

  it('quien cumple los 18 hoy puede registrarse y quien los cumple mañana no', () => {
    const max = fechaMaximaDeNacimiento(18, new Date(2026, 11, 13));
    expect('2008-12-13' <= max).toBe(true);
    expect('2008-12-14' <= max).toBe(false);
  });
});

describe('datos iniciales del formulario', () => {
  it('una cuenta nueva parte con Bolivia y sus nombres', () => {
    const d = datosIniciales({ ...vacio, nombres: 'Ana', apellidos: 'Quispe' });
    expect(d).toMatchObject({ nombres: 'Ana', apellidos: 'Quispe', pais: 'BO', telefonoPais: 'BO', telefono: '', terminos: false });
  });

  it('un perfil guardado vuelve a mostrar el celular como se escribe en su país', () => {
    const d = datosIniciales({ ...vacio, nombres: 'Ana', apellidos: 'Quispe', pais: 'BO', telefono: '+34612345678', telefono_pais: 'ES', fecha_nacimiento: '1990-04-02',
                               profesion: 'otro', profesion_otro: 'Topógrafo', como_supo: 'facebook', acepto_terminos: true, acepta_novedades: true });
    expect(d.pais).toBe('BO');
    expect(d.telefonoPais).toBe('ES');
    expect(d.telefono.replace(/\D/g, '')).toBe('612345678');
    expect(d).toMatchObject({ nacimiento: '1990-04-02', profesion: 'otro', profesionOtro: 'Topógrafo', comoSupo: 'facebook', terminos: true, novedades: true });
  });

  it('un código de país desconocido no rompe el formulario', () => {
    const d = datosIniciales({ ...vacio, pais: 'ZZ', telefono_pais: 'QQ' });
    expect(d.pais).toBe('BO');
    expect(d.telefonoPais).toBe('BO');
  });
});

describe('a qué paso vuelve un error del servidor', () => {
  it('los datos personales están en el paso 1', () => {
    for (const m of ['El número de celular no es válido para el país elegido.', 'Revisa tus nombres: solo letras.', 'Escribe tus apellidos.', 'Escribe tu fecha de nacimiento.',
                     'Tienes que ser mayor de 18 años para crear una cuenta.', 'Elige tu país de residencia.']) expect(pasoDelError(m)).toBe(1);
  });

  it('profesión, cómo supo y términos, en el paso 2', () => {
    for (const m of ['Elige tu profesión.', 'Cuéntanos cuál es tu profesión.', 'Cuéntanos cómo supiste de la aplicación.', 'Para continuar tienes que aceptar los términos de uso y la política de privacidad.'])
      expect(pasoDelError(m)).toBe(2);
  });
});
