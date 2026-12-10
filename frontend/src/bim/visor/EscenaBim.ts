/**
 * Escena 3D del visor de modelos IFC (three.js).
 *
 * Cómo está hecha, y por qué:
 *  - El modelo se dibuja en pocos BLOQUES grandes de triángulos (los que entrega el Worker), no un objeto por elemento: con decenas
 *    de miles de elementos, un objeto por cada uno haría el visor inutilizable.
 *  - Cada elemento ocupa un rango de vértices. Pintar un elemento = escribir el color en ese rango. Ocultarlo = dejar de dibujar su rango
 *    de índices (no se toca la geometría).
 *  - Saber qué hay bajo el puntero: se dibuja la escena con un color único por elemento en un buffer de 1×1 píxel y se lee ese píxel.
 *    Es exacto y no depende de cuántos triángulos haya.
 *  - Se dibuja SOLO cuando algo cambia (cámara, colores, tamaño), no 60 veces por segundo.
 */
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { COLOR_SELECCION, type RGB } from './colores';
import { colorAIndice, compactarIndices, indiceAColor, MAX_ELEMENTOS_VISOR, type RangoIndices } from './indices';
import type { Bloque } from './mensajes';

export interface ElementoVisor {
  /** Posición global del elemento en el visor (también su identificador de color para la selección). */
  indice: number;
  gid: string;
  clase: string;
  nombre: string | null;
  tipo: string | null;
  nivel: string | null;
  materiales: string[];
  bloque: number;
  vStart: number;
  vCount: number;
  iStart: number;
  iCount: number;
  visible: boolean;
}

interface BloqueEscena {
  malla: THREE.Mesh;
  geom: THREE.BufferGeometry;
  colores: Uint8Array; // los que se dibujan
  originales: Uint8Array; // los que trae el IFC
  indicesOriginales: Uint32Array;
  indiceAttr: THREE.BufferAttribute; // el que se dibuja (solo con los elementos visibles al principio)
  elementos: ElementoVisor[];
  rangos: RangoIndices[];
}

export type Vista = 'iso' | 'planta' | 'frente';
export type Pintor = (e: ElementoVisor) => RGB | null; // null = el color original del IFC

export interface CajaPantalla {
  x0: number; y0: number; x1: number; y1: number; // coordenadas de la ventana (clientX / clientY)
}

function colorCss(el: HTMLElement, variable: string, respaldo: string): THREE.Color {
  const valor = getComputedStyle(el).getPropertyValue(variable).trim();
  try { return new THREE.Color(valor || respaldo); } catch { return new THREE.Color(respaldo); }
}

export class EscenaBim {
  readonly elementos: ElementoVisor[] = [];
  private bloques: BloqueEscena[] = [];
  private renderer: THREE.WebGLRenderer;
  private scene = new THREE.Scene();
  private camera = new THREE.PerspectiveCamera(45, 1, 0.1, 1000);
  private controles: OrbitControls;
  private materialMalla = new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide });
  private materialPick: THREE.ShaderMaterial;
  private objetivoPick = new THREE.WebGLRenderTarget(1, 1, { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthBuffer: true });
  private rejilla: THREE.GridHelper | null = null;
  private caja = new THREE.Box3();
  private cajas = new Map<number, THREE.Box3>();
  private seleccion = new Set<number>();
  private pintor: Pintor = () => null;
  private pendiente = 0;
  private observador: ResizeObserver;
  private alCambiarSeleccion: (indices: number[]) => void = () => undefined;
  private muerta = false;
  private bajada: { x: number; y: number } | null = null;

  constructor(private contenedor: HTMLElement) {
    // Los colores del IFC se muestran tal cual (sin conversiones de color): lo que dice el archivo es lo que se ve.
    THREE.ColorManagement.enabled = false;
    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    const lienzo = this.renderer.domElement;
    lienzo.style.cssText = 'display:block;width:100%;height:100%;touch-action:none;';
    lienzo.setAttribute('data-testid', 'lienzo-3d');
    contenedor.appendChild(lienzo);

    // Desde three r155 las luces usan unidades físicas: hace falta ~π veces la intensidad «de antes» para que los colores se vean como son.
    this.scene.add(new THREE.AmbientLight(0xffffff, 1.7));
    const luz = new THREE.DirectionalLight(0xffffff, 2.2);
    luz.position.set(0.4, 0.8, 0.6);
    this.camera.add(luz); // la luz acompaña a la cámara: se ve igual de bien al girar
    this.scene.add(this.camera);

    this.materialPick = new THREE.ShaderMaterial({
      vertexShader: 'attribute vec3 idColor; varying vec3 vId; void main() { vId = idColor; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: 'varying vec3 vId; void main() { gl_FragColor = vec4(vId, 1.0); }',
      side: THREE.DoubleSide,
    });

    this.controles = new OrbitControls(this.camera, lienzo);
    this.controles.screenSpacePanning = true;
    this.controles.addEventListener('change', () => this.solicitar());

    lienzo.addEventListener('pointerdown', this.alBajar);
    lienzo.addEventListener('pointerup', this.alSubir);
    this.observador = new ResizeObserver(() => this.redimensionar());
    this.observador.observe(contenedor);
    this.actualizarTema();
    this.redimensionar();
  }

  /** Vuelve a leer los colores del tema (claro / oscuro). */
  actualizarTema(): void {
    this.scene.background = colorCss(this.contenedor, '--papel', '#eef2f5');
    if (this.rejilla) { this.scene.remove(this.rejilla); this.rejilla.geometry.dispose(); this.rejilla = null; this.ponerRejilla(); }
    this.solicitar();
  }

  get seleccionados(): number[] { return [...this.seleccion]; }
  alSeleccionar(cb: (indices: number[]) => void): void { this.alCambiarSeleccion = cb; }

  // --- Geometría -------------------------------------------------------------------------------------------------------------

  agregarBloque(b: Bloque): void {
    if (this.muerta) return;
    if (this.elementos.length + b.elementos.length > MAX_ELEMENTOS_VISOR) throw new Error('El modelo tiene demasiados elementos para el visor.');
    const numeroBloque = this.bloques.length;
    const geom = new THREE.BufferGeometry();
    geom.setAttribute('position', new THREE.BufferAttribute(b.posiciones, 3));
    geom.setAttribute('normal', new THREE.BufferAttribute(b.normales, 3));
    const originales = b.colores.slice();
    geom.setAttribute('color', new THREE.BufferAttribute(b.colores, 3, true));
    const ids = new Uint8Array(b.posiciones.length);
    const nuevos: ElementoVisor[] = [];
    for (const e of b.elementos) {
      const indice = this.elementos.length + nuevos.length;
      const [r, g, bl] = indiceAColor(indice);
      for (let v = e.vStart; v < e.vStart + e.vCount; v++) { ids[v * 3] = r; ids[v * 3 + 1] = g; ids[v * 3 + 2] = bl; }
      nuevos.push({ ...e, indice, bloque: numeroBloque, visible: true });
    }
    geom.setAttribute('idColor', new THREE.BufferAttribute(ids, 3, true));
    const indiceAttr = new THREE.BufferAttribute(b.indices.slice(), 1);
    geom.setIndex(indiceAttr);
    geom.computeBoundingBox();
    geom.computeBoundingSphere();
    if (geom.boundingBox) this.caja.union(geom.boundingBox);
    const malla = new THREE.Mesh(geom, this.materialMalla);
    this.scene.add(malla);
    this.bloques.push({ malla, geom, colores: b.colores, originales, indicesOriginales: b.indices, indiceAttr, elementos: nuevos, rangos: nuevos.map((e) => ({ iStart: e.iStart, iCount: e.iCount })) });
    this.elementos.push(...nuevos);
    this.pintarElementos(nuevos); // un bloque que llega con un modo de color activo ya sale pintado
    this.solicitar();
  }

  /** Coloca la cámara para ver todo el modelo (o la parte que se indica). */
  encuadrar(vista: Vista = 'iso', indices?: number[]): void {
    const caja = indices?.length ? this.cajaDe(indices) : this.caja.clone();
    if (caja.isEmpty()) return;
    const centro = caja.getCenter(new THREE.Vector3());
    // Se ajusta a la ESFERA que contiene el modelo (visto en diagonal ocupa más que su lado mayor) y al campo de visión más angosto
    // (en un lienzo alto, el límite es el horizontal).
    const radio = Math.max(caja.getBoundingSphere(new THREE.Sphere()).radius, 0.25);
    const vfov = THREE.MathUtils.degToRad(this.camera.fov);
    const hfov = 2 * Math.atan(Math.tan(vfov / 2) * this.camera.aspect);
    const distancia = (radio / Math.sin(Math.min(vfov, hfov) / 2)) * 1.08;
    const dir = vista === 'planta' ? new THREE.Vector3(0, 1, 0.0001) : vista === 'frente' ? new THREE.Vector3(0, 0.12, 1) : new THREE.Vector3(1, 0.8, 1);
    this.camera.position.copy(centro).add(dir.normalize().multiplyScalar(distancia));
    this.camera.near = Math.max(distancia / 2000, 0.01);
    this.camera.far = distancia * 60;
    this.camera.updateProjectionMatrix();
    this.controles.target.copy(centro);
    this.controles.maxDistance = distancia * 20;
    this.controles.update();
    this.ponerRejilla();
    this.solicitar();
  }

  private ponerRejilla(): void {
    if (this.caja.isEmpty()) return;
    if (this.rejilla) { this.scene.remove(this.rejilla); this.rejilla.geometry.dispose(); }
    const tam = this.caja.getSize(new THREE.Vector3());
    const lado = Math.max(tam.x, tam.z, 1) * 1.8;
    const linea = colorCss(this.contenedor, '--linea', '#cfd6dc');
    this.rejilla = new THREE.GridHelper(lado, 24, linea, linea);
    const c = this.caja.getCenter(new THREE.Vector3());
    this.rejilla.position.set(c.x, this.caja.min.y - 0.01, c.z);
    this.scene.add(this.rejilla);
  }

  // --- Color, visibilidad y selección -----------------------------------------------------------------------------------------

  /** Pinta todos los elementos con `pintor` (null = el color original del IFC). La selección siempre se ve encima. */
  pintar(pintor: Pintor): void {
    this.pintor = pintor;
    this.pintarElementos(this.elementos);
    this.solicitar();
  }

  private pintarElementos(lista: ElementoVisor[]): void {
    const tocados = new Set<number>();
    for (const e of lista) {
      const b = this.bloques[e.bloque];
      const c = this.seleccion.has(e.indice) ? COLOR_SELECCION : this.pintor(e);
      const ini = e.vStart * 3;
      if (c === null) b.colores.set(b.originales.subarray(ini, ini + e.vCount * 3), ini);
      else for (let v = 0; v < e.vCount; v++) { const o = ini + v * 3; b.colores[o] = c[0]; b.colores[o + 1] = c[1]; b.colores[o + 2] = c[2]; }
      tocados.add(e.bloque);
    }
    for (const k of tocados) (this.bloques[k].geom.getAttribute('color') as THREE.BufferAttribute).needsUpdate = true;
  }

  /** Deja visibles solo los elementos para los que `pred` da true. */
  mostrarSolo(pred: (e: ElementoVisor) => boolean): void {
    for (const b of this.bloques) {
      const visibles = b.elementos.map((e) => (e.visible = pred(e)));
      const n = compactarIndices(b.indicesOriginales, b.indiceAttr.array as Uint32Array, b.rangos, visibles);
      b.geom.setDrawRange(0, n);
      b.indiceAttr.needsUpdate = true;
    }
    const ocultos = [...this.seleccion].filter((i) => !this.elementos[i].visible); // lo que se oculta deja de estar seleccionado
    if (ocultos.length) this.seleccionar(this.seleccionados.filter((i) => this.elementos[i].visible));
    this.solicitar();
  }

  seleccionar(indices: number[]): void {
    const antes = this.seleccion;
    this.seleccion = new Set(indices);
    const cambiados = new Set([...antes, ...this.seleccion].filter((i) => antes.has(i) !== this.seleccion.has(i)));
    this.pintarElementos([...cambiados].map((i) => this.elementos[i]));
    this.alCambiarSeleccion(this.seleccionados);
    this.solicitar();
  }

  // --- Qué hay bajo el puntero ------------------------------------------------------------------------------------------------

  /** Índice del elemento visible que está en esa posición de la ventana (clientX, clientY), o null si no hay ninguno. */
  elegirEn(clientX: number, clientY: number): number | null {
    if (this.muerta || !this.elementos.length) return null;
    const lienzo = this.renderer.domElement;
    const rect = lienzo.getBoundingClientRect();
    const x = clientX - rect.left, y = clientY - rect.top;
    if (x < 0 || y < 0 || x >= rect.width || y >= rect.height) return null;
    const r = this.renderer;
    const fondo = this.scene.background;
    const rejillaVisible = this.rejilla?.visible ?? false;
    const colorLimpieza = r.getClearColor(new THREE.Color());
    const alfaLimpieza = r.getClearAlpha();
    this.camera.setViewOffset(rect.width, rect.height, Math.floor(x), Math.floor(y), 1, 1); // dibuja solo ese píxel
    this.scene.background = null;
    if (this.rejilla) this.rejilla.visible = false;
    for (const b of this.bloques) b.malla.material = this.materialPick;
    r.setRenderTarget(this.objetivoPick);
    r.setClearColor(0x000000, 1);
    r.clear();
    r.render(this.scene, this.camera);
    const px = new Uint8Array(4);
    r.readRenderTargetPixels(this.objetivoPick, 0, 0, 1, 1, px);
    r.setRenderTarget(null);
    r.setClearColor(colorLimpieza, alfaLimpieza);
    for (const b of this.bloques) b.malla.material = this.materialMalla;
    if (this.rejilla) this.rejilla.visible = rejillaVisible;
    this.scene.background = fondo;
    this.camera.clearViewOffset();
    const i = colorAIndice(px[0], px[1], px[2]);
    return i >= 0 && i < this.elementos.length ? i : null;
  }

  private alBajar = (ev: PointerEvent): void => { this.bajada = ev.button === 0 ? { x: ev.clientX, y: ev.clientY } : null; };
  private alSubir = (ev: PointerEvent): void => {
    const b = this.bajada;
    this.bajada = null;
    if (!b || Math.hypot(ev.clientX - b.x, ev.clientY - b.y) > 5) return; // arrastrar es mover la cámara, no tocar
    const i = this.elegirEn(ev.clientX, ev.clientY);
    const suma = ev.ctrlKey || ev.metaKey || ev.shiftKey;
    if (i === null) { if (!suma) this.seleccionar([]); return; }
    if (!suma) this.seleccionar([i]);
    else this.seleccionar(this.seleccion.has(i) ? this.seleccionados.filter((x) => x !== i) : [...this.seleccionados, i]);
  };

  // --- Geometría de un elemento -----------------------------------------------------------------------------------------------

  private cajaDe(indices: number[]): THREE.Box3 {
    const total = new THREE.Box3();
    for (const i of indices) {
      let c = this.cajas.get(i);
      if (!c) {
        const e = this.elementos[i];
        const p = this.bloques[e.bloque].geom.getAttribute('position') as THREE.BufferAttribute;
        c = new THREE.Box3();
        const v = new THREE.Vector3();
        for (let k = e.vStart; k < e.vStart + e.vCount; k++) c.expandByPoint(v.fromBufferAttribute(p, k));
        this.cajas.set(i, c);
      }
      total.union(c);
    }
    return total;
  }

  /** Rectángulo (en coordenadas de la ventana) que ocupa un elemento en pantalla; sirve para tocarlo desde una prueba. */
  proyectarCaja(indice: number): CajaPantalla | null {
    const caja = this.cajaDe([indice]);
    if (caja.isEmpty()) return null;
    this.camera.updateMatrixWorld();
    const rect = this.renderer.domElement.getBoundingClientRect();
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const x of [caja.min.x, caja.max.x]) for (const y of [caja.min.y, caja.max.y]) for (const z of [caja.min.z, caja.max.z]) {
      const p = new THREE.Vector3(x, y, z).project(this.camera);
      const px = rect.left + ((p.x + 1) / 2) * rect.width, py = rect.top + ((1 - p.y) / 2) * rect.height;
      x0 = Math.min(x0, px); x1 = Math.max(x1, px); y0 = Math.min(y0, py); y1 = Math.max(y1, py);
    }
    return { x0, y0, x1, y1 };
  }

  // --- Dibujo -----------------------------------------------------------------------------------------------------------------

  redimensionar(): void {
    if (this.muerta) return;
    const w = Math.max(this.contenedor.clientWidth, 1), h = Math.max(this.contenedor.clientHeight, 1);
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.solicitar();
  }

  /** Pide un dibujo; varios pedidos seguidos se juntan en uno. */
  solicitar(): void {
    if (this.pendiente || this.muerta) return;
    this.pendiente = requestAnimationFrame(() => {
      this.pendiente = 0;
      if (!this.muerta) this.renderer.render(this.scene, this.camera);
    });
  }

  dispose(): void {
    this.muerta = true;
    cancelAnimationFrame(this.pendiente);
    this.observador.disconnect();
    const lienzo = this.renderer.domElement;
    lienzo.removeEventListener('pointerdown', this.alBajar);
    lienzo.removeEventListener('pointerup', this.alSubir);
    this.controles.dispose();
    for (const b of this.bloques) b.geom.dispose();
    this.materialMalla.dispose();
    this.materialPick.dispose();
    this.objetivoPick.dispose();
    this.rejilla?.geometry.dispose();
    this.renderer.dispose();
    this.renderer.forceContextLoss();
    lienzo.remove();
  }
}
