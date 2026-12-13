// Audio de la llamada (adaptado de Medic Bolivia): el micrófono sale como PCM de 16 kHz y la voz llega como PCM de 24 kHz.

const MICRO = `
class Micro extends AudioWorkletProcessor {
  constructor() { super(); this.paso = sampleRate / 16000; this.acum = 0; this.n = 0; this.pos = 0; this.buf = new Int16Array(1600); this.i = 0 }
  process(entradas) {
    const canal = entradas[0] && entradas[0][0]
    if (!canal) return true
    // Baja de la frecuencia del equipo a 16 kHz promediando (Firefox no permite pedirle 16 kHz al micrófono).
    for (let k = 0; k < canal.length; k++) {
      this.acum += canal[k]; this.n++; this.pos++
      if (this.pos >= this.paso) {
        this.pos -= this.paso
        const s = Math.max(-1, Math.min(1, this.acum / this.n)); this.acum = 0; this.n = 0
        this.buf[this.i++] = s < 0 ? s * 32768 : s * 32767
        if (this.i === this.buf.length) { this.port.postMessage(this.buf.buffer.slice(0)); this.i = 0 }  // 100 ms
      }
    }
    return true
  }
}
registerProcessor('rc-micro', Micro)
`;

// Una sola cola continua: así la voz no se entrecorta entre fragmentos.
const PARLANTE = `
class Parlante extends AudioWorkletProcessor {
  constructor() { super(); this.cola = []; this.desde = 0; this.port.onmessage = (e) => { if (e.data) this.cola.push(e.data); else { this.cola = []; this.desde = 0 } } }
  process(_e, salidas) {
    const out = salidas[0][0]
    let i = 0
    while (i < out.length && this.cola.length) {
      const trozo = this.cola[0]
      const toma = Math.min(trozo.length - this.desde, out.length - i)
      out.set(trozo.subarray(this.desde, this.desde + toma), i)
      i += toma; this.desde += toma
      if (this.desde >= trozo.length) { this.cola.shift(); this.desde = 0 }
    }
    return true
  }
}
registerProcessor('rc-parlante', Parlante)
`;

async function cargar(ctx: AudioContext, codigo: string) {
  const url = URL.createObjectURL(new Blob([codigo], { type: 'application/javascript' }));
  try { await ctx.audioWorklet.addModule(url); } finally { URL.revokeObjectURL(url); }
}

export interface Audio24 { reproducir: (pcm: ArrayBuffer) => void; callar: () => void; silenciar: (si: boolean) => void; cerrar: () => void }

/** Abre micrófono y parlante. Debe llamarse desde un clic (los navegadores solo dejan sonar así). */
export async function abrirAudio(alHablar: (pcm: ArrayBuffer) => void): Promise<Audio24> {
  const salida = new AudioContext({ sampleRate: 24000 });
  const entrada = new AudioContext();
  // La voz sale por un <audio> real: así la cancelación de eco del navegador la reconoce y el micrófono no la vuelve a captar.
  const destino = salida.createMediaStreamDestination();
  const parlanteEl = new Audio();
  parlanteEl.srcObject = destino.stream;
  void parlanteEl.play().catch(() => { document.addEventListener('pointerdown', () => void parlanteEl.play(), { once: true }); });
  let micro: MediaStream | null = null;
  const cerrar = () => {
    micro?.getTracks().forEach((t) => t.stop());
    parlanteEl.pause(); parlanteEl.srcObject = null;
    void salida.close().catch(() => {}); void entrada.close().catch(() => {});
  };
  try {
    micro = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    await Promise.all([cargar(entrada, MICRO), cargar(salida, PARLANTE)]);
    await Promise.all([entrada.resume(), salida.resume()]);
  } catch (e) { cerrar(); throw e; }
  const parlante = new AudioWorkletNode(salida, 'rc-parlante', { outputChannelCount: [1] });
  parlante.connect(destino);
  const captura = new AudioWorkletNode(entrada, 'rc-micro');
  captura.port.onmessage = (e: MessageEvent<ArrayBuffer>) => alHablar(e.data);
  const mudo = entrada.createGain(); mudo.gain.value = 0;
  entrada.createMediaStreamSource(micro).connect(captura);
  captura.connect(mudo).connect(entrada.destination);  // el nodo solo procesa si está conectado a una salida
  return {
    reproducir: (pcm) => {
      const enteros = new Int16Array(pcm);
      const f = Float32Array.from(enteros, (v) => v / 32768);
      parlante.port.postMessage(f, [f.buffer]);
    },
    callar: () => parlante.port.postMessage(null),
    silenciar: (si) => micro?.getAudioTracks().forEach((t) => { t.enabled = !si; }),
    cerrar,
  };
}
