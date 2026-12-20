/**
 * Logo animado de RinoCost: el rino embiste la línea y el nombre se arma letra por letra.
 * Dibuja en un <canvas> con la imagen `logo-embiste.webp` (2064×512, fondo transparente).
 * Se carga bajo demanda (import dinámico) desde `components/LogoEmbiste.tsx`; no entra en el paquete principal.
 *
 * `img` debe llegar ya cargada. `alTerminar` se llama al acabar (o al saltar) con el logo final dibujado.
 * `velocidad` 1 = 4,25 s; el valor por defecto (1,3) la deja en unos 3,3 s.
 */

interface Caja { x:number; y:number; w:number; h:number }
interface Pose { p:number; front:number; dy:number; phi:number; psi:number; ls:number; hop:number }
export interface Motor { play: () => void; stop: () => void; saltar: () => void }

export function rinoNatural(canvas: HTMLCanvasElement, img: HTMLImageElement, alTerminar?: () => void, velocidad = 1.3): Motor {
  const IW=2064, IH=512, PX=170, PY=130, LW=IW+2*PX, LH=IH+2*PY;   // unidades lógicas = px del PNG + margen para efectos
  const ctx=canvas.getContext('2d')!, shine=document.createElement('canvas');
  let raf=0, t0=0, S=1;
  let SPARKS: { vx:number; vy:number; life:number; c:string }[]=[], DUST: { vx:number; vy:number; r:number; life:number; c:string }[]=[];

  const clamp=(v:number,a=0,b=1)=>Math.min(b,Math.max(a,v));
  const easeOutCubic=(x:number)=>1-Math.pow(1-x,3);
  const easeOutQuart=(x:number)=>1-Math.pow(1-x,4);
  const easeOutExpo=(x:number)=>x>=1?1:1-Math.pow(2,-10*x);
  const easeInOutCubic=(x:number)=>x<.5?4*x*x*x:1-Math.pow(-2*x+2,3)/2;
  const easeOutBack=(x:number)=>{const c1=1.4,c3=c1+1;return 1+c3*Math.pow(x-1,3)+c1*Math.pow(x-1,2);};

  /* Medidas del PNG original */
  const box=(x0:number,x1:number,y0:number,y1:number): Caja=>({x:x0,y:y0,w:x1-x0+1,h:y1-y0+1});
  const TITLE=[[807,957],[975,1017],[1045,1203],[1222,1394],[1409,1561],[1568,1739],[1749,1889],[1895,2033]].map(a=>box(a[0],a[1],154,341));
  const WORDS=[
    [[807,836],[843,875],[883,910],[916,945],[952,985],[994,1024],[1031,1063],[1073,1100],[1106,1135],[1139,1207]],
    [[1337,1366],[1372,1398],[1401,1441],[1448,1480],[1490,1497],[1507,1534],[1541,1548],[1556,1590],[1594,1634]],
    [[1764,1803],[1810,1842],[1851,1891],[1899,1930],[1938,1970],[1974,2013]]
  ].map(w=>w.map(a=>box(a[0],a[1],390,433)));
  const DOTS=[[1260,1280],[1688,1709]].map(a=>box(a[0],a[1],390,433));
  const ICON={x:58,y:21,w:606,h:471}, LINE={x:720,y:90,w:10,h:375};
  const STREAKS=[[110,300],[190,220],[270,340],[360,260],[440,200]];
  const OX=724, OY=190;                       // punto de contacto (frente del rino)
  const PUSH=34, CONTACT=721, REST=664;        // empuje máximo, x del frente al chocar y en reposo
  const W0=Math.pow(Math.sin(Math.PI*(OY-LINE.y)/LINE.h),.6);
  // cuánto se dobla cada punto de la línea (máximo donde golpea el rino, fija en los extremos)
  const wt=(yr:number)=>Math.exp(-Math.pow((LINE.y+yr-OY)/150,2))*Math.pow(Math.max(0,Math.sin(Math.PI*yr/LINE.h)),.6)/W0;

  /* Línea de tiempo (s) — las fases se solapan para que fluya */
  const T_TAG=[.75,1.0,1.25], T_LINE=1.45, T_CHARGE=1.95, T_HIT=2.55, HOLD=.06, T_SHINE=3.55, T_END=4.25;

  function fit(){
    const dpr=Math.min(window.devicePixelRatio||1,2), cssW=canvas.clientWidth||900;
    const cw=Math.round(Math.min(1800,Math.max(700,cssW*dpr)));
    canvas.width=cw; canvas.height=Math.round(cw*LH/LW); S=cw/LW;
    shine.width=Math.round(IW*S); shine.height=Math.round(IH*S);
    ctx.imageSmoothingQuality='high';
  }
  fit();

  function spr(s:Caja,dx:number,dy:number,a:number,sc:number){
    ctx.save(); ctx.globalAlpha=a;
    ctx.translate(s.x+s.w/2+dx, s.y+s.h/2+dy); if(sc!==1) ctx.scale(sc,sc);
    ctx.drawImage(img,s.x,s.y,s.w,s.h,-s.w/2,-s.h/2,s.w,s.h);
    ctx.restore();
  }
  // letra que sube desde abajo, recortada dentro de su propia caja
  function rise(s:Caja,p:number,dist:number,jy:number){
    if(p<=0) return;
    ctx.save();
    if(p<1){ ctx.beginPath(); ctx.rect(s.x-4,s.y-4,s.w+8,s.h+8); ctx.clip(); }
    ctx.globalAlpha=clamp(p*3);
    ctx.drawImage(img,s.x,s.y,s.w,s.h,s.x,s.y+dist+jy,s.w,s.h);
    ctx.restore();
  }
  /* Rino articulado: el cuerpo se corta en tiras verticales que siguen una "columna" curva.
     Así la cabeza se inclina más que el lomo, el cuerpo se comprime al chocar y rebota como un resorte. */
  function rhinoDraw(pz:Pose,n:number,a:number){
    const sw=ICON.w/n, cyS=256, pts:number[][]=[]; let x=0,y=0;
    for(let i=0;i<n;i++){
      const u=(i+.5)/n, th=pz.phi+pz.psi*Math.pow(u,1.5);
      pts.push([x,y,th]); x+=Math.cos(th)*sw*pz.ls; y+=Math.sin(th)*sw*pz.ls;
    }
    const shX=pz.front-x, shY=cyS+pz.dy;
    ctx.save(); ctx.globalAlpha=a;
    for(let i=0;i<n;i++){
      ctx.save();
      ctx.translate(shX+pts[i][0],shY+pts[i][1]); ctx.rotate(pts[i][2]);
      ctx.drawImage(img,ICON.x+i*sw,ICON.y,sw,ICON.h,0,ICON.y-cyS,sw*pz.ls+1.5,ICON.h);
      ctx.restore();
    }
    ctx.restore();
  }
  // Pose del rino en cada instante: galope con saltos, cabeza que baja, golpe, rebote y asentamiento
  function pose(t:number): Pose {
    const dh=t-T_HIT;
    if(t<T_HIT){
      const p=clamp((t-T_CHARGE)/(T_HIT-T_CHARGE)), g=Math.PI*3*Math.pow(p,1.35), hop=Math.abs(Math.sin(g)), sm=p*p*(3-2*p);
      return { p, front:-240+(CONTACT+240)*p*p, dy:-16*(1-.5*p)*hop, phi:-.05*hop*(1-.4*p),
               psi:.28*sm+.05*Math.sin(g+.9)*(1-p), ls:1+.03*hop*p, hop };
    }
    const front = dh<.07 ? CONTACT+PUSH*easeOutCubic(dh/.07)
                         : (CONTACT+PUSH)-(CONTACT+PUSH-REST)*easeOutQuart(clamp((dh-.07)/.75));
    const sqz=(1-Math.exp(-80*dh))*Math.exp(-6*dh)*Math.cos(15*dh);
    return { p:1, front, hop:0,
             psi:.28*Math.exp(-4.5*dh)*Math.cos(11*dh),
             phi:-.045*Math.exp(-5*dh)*Math.sin(10*dh),
             dy:9*(1-Math.exp(-60*dh))*Math.exp(-6*dh)*Math.cos(11*dh),
             ls:1-.075*sqz };
  }
  // onda suave que recorre las letras tras el impacto
  function wave(cx:number,amp:number,t:number){
    const dt=t-T_HIT-Math.abs(cx-725)/1400*.5; if(dt<=0) return 0;
    return -amp*Math.sin(dt*11)*Math.exp(-4.5*dt);
  }

  function draw(t:number){
    const dh=t-T_HIT;
    ctx.save();
    // cámara: vibración amortiguada + pequeño zoom de golpe (sin aleatoriedad)
    let cx=0, cy=0, z=1;
    if(dh>0){ const e=Math.exp(-7*dh); cx=9*e*Math.sin(dh*52); cy=6*e*Math.cos(dh*44); z=1+.018*Math.exp(-9*dh); }
    const mx=PX+IW/2, my=PY+IH/2;
    ctx.translate(mx+cx,my+cy); ctx.scale(z,z); ctx.translate(-mx,-my);
    ctx.translate(PX,PY);

    // 1) RINOCOST: cada letra sube desde su base
    TITLE.forEach((s,i)=>{
      const p=clamp((t-(.1+i*.065))/.6);
      rise(s,p,(1-easeOutExpo(p))*s.h*1.05,wave(s.x+s.w/2,14,t));
    });
    // 2) Lema: palabra por palabra
    WORDS.forEach((w,wi)=>w.forEach((s,li)=>{
      const p=clamp((t-(T_TAG[wi]+li*.02))/.45);
      rise(s,p,(1-easeOutCubic(p))*28,wave(s.x+s.w/2,7,t));
    }));
    DOTS.forEach((s,di)=>{
      const p=clamp((t-(T_TAG[di+1]-.05))/.35); if(p<=0) return;
      spr(s,0,wave(s.x,7,t),clamp(p*2),Math.max(0,easeOutBack(p)));
    });

    // 3) La línea se forja; con el golpe se dobla y vibra
    let A=0;
    if(dh>0){ A = dh<.07 ? PUSH*easeOutCubic(dh/.07) : PUSH*Math.exp(-6*(dh-.07))*Math.cos(15*(dh-.07)); }
    const lp=clamp((t-T_LINE)/.6);
    if(lp>0){
      const rows=Math.floor(LINE.h*easeInOutCubic(lp));
      for(let y=0;y<rows;y+=2){
        const hh=Math.min(2,rows-y), w=wt(y);
        ctx.drawImage(img,LINE.x,LINE.y+y,LINE.w,hh,LINE.x+A*w,LINE.y+y,LINE.w,hh+.6);
      }
      const ga = lp<1 ? 1 : clamp(1-(t-(T_LINE+.6))/.2);
      if(ga>0){
        const gy=LINE.y+rows, g=ctx.createRadialGradient(725,gy,0,725,gy,34);
        g.addColorStop(0,'rgba(255,160,50,.9)'); g.addColorStop(1,'rgba(255,122,0,0)');
        ctx.globalAlpha=ga; ctx.fillStyle=g; ctx.fillRect(690,gy-34,70,68); ctx.globalAlpha=1;
      }
      // la línea se "calienta" al recibir el golpe
      const heat=dh>0?Math.exp(-5*dh):0;
      if(heat>.02){
        ctx.beginPath();
        for(let y=0;y<=LINE.h;y+=6){ const w=wt(y), x=LINE.x+5+A*w; y?ctx.lineTo(x,LINE.y+y):ctx.moveTo(x,LINE.y); }
        ctx.lineCap='round';
        ctx.strokeStyle=`rgba(255,160,60,${.22*heat})`; ctx.lineWidth=24; ctx.stroke();
        ctx.strokeStyle=`rgba(255,122,0,${.85*heat})`; ctx.lineWidth=7; ctx.stroke();
      }
    }

    // 4) El rino embiste
    if(t>=T_CHARGE){
      const pz=pose(t), p=pz.p;
      // sombra de contacto: se achica cuando el rino salta
      const fadeS=dh<.2?1:clamp(1-(dh-.2)/.7);
      if(fadeS>0){
        const lift=clamp(-(pz.dy||0)/18);
        ctx.save(); ctx.translate(pz.front-300,508); ctx.scale(1,.07);
        const g=ctx.createRadialGradient(0,0,0,0,0,330);
        g.addColorStop(0,`rgba(10,42,85,${.22*(1-.5*lift)*fadeS})`); g.addColorStop(1,'rgba(10,42,85,0)');
        ctx.fillStyle=g; ctx.fillRect(-330,-330,660,660); ctx.restore();
      }
      if(t<T_HIT+.1){
        const fade=t<T_HIT?1:clamp(1-dh/.1);
        STREAKS.forEach(([y,len],i)=>{
          const x1=pz.front-606+(i%3)*40, x0=x1-len*(.4+.6*p), c=i%2?'255,122,0':'10,42,85';
          const g=ctx.createLinearGradient(x0,0,x1,0);
          g.addColorStop(0,`rgba(${c},0)`); g.addColorStop(1,`rgba(${c},${.4*clamp(p*3)*fade})`);
          ctx.fillStyle=g; ctx.fillRect(x0,y,x1-x0,3);
        });
      }
      if(t<T_HIT){   // estela: poses del instante anterior
        for(let i=4;i>=1;i--) rhinoDraw(pose(Math.max(T_CHARGE,t-i*.014)),30,.17*(1-i/5)*clamp(p*3));
      }
      rhinoDraw(pz,76,1);
    }

    // 5) Impacto
    if(dh>0){
      const fa=.5*Math.exp(-dh*9);
      if(fa>.01){
        const g=ctx.createRadialGradient(OX,OY,0,OX,OY,260);
        g.addColorStop(0,`rgba(255,170,60,${fa})`); g.addColorStop(1,'rgba(255,122,0,0)');
        ctx.fillStyle=g; ctx.fillRect(OX-260,OY-260,520,520);
      }
      [0,.07].forEach(dl=>{
        const d=(dh-dl)/.8; if(d>0&&d<1){
          ctx.strokeStyle=`rgba(255,122,0,${.5*Math.pow(1-d,1.5)})`; ctx.lineWidth=4*(1-d)+1;
          ctx.beginPath(); ctx.arc(OX,OY,easeOutCubic(d)*900,0,6.283); ctx.stroke();
        }
      });
      DUST.forEach(q=>{ const u=dh/q.life; if(u<1){
        ctx.fillStyle=`rgba(${q.c},${.16*(1-u)})`; ctx.beginPath();
        ctx.arc(OX+q.vx*dh,OY+q.vy*dh,20+q.r*easeOutCubic(u),0,6.283); ctx.fill(); } });
      ctx.lineCap='round';
      SPARKS.forEach(q=>{ if(dh<q.life){
        const x=OX+q.vx*dh, y=OY+q.vy*dh+420*dh*dh, lx=x-q.vx*.025, ly=y-(q.vy+840*dh)*.025, u=1-dh/q.life;
        ctx.strokeStyle=q.c; ctx.globalAlpha=u; ctx.lineWidth=2.4*u+.5;
        ctx.beginPath(); ctx.moveTo(lx,ly); ctx.lineTo(x,y); ctx.stroke(); ctx.globalAlpha=1; } });
    }
    ctx.restore();
  }

  // Brillo final que recorre el logo (solo sobre las partes pintadas)
  function drawShine(q:number){
    const sx=shine.getContext('2d')!, w=shine.width, h=shine.height;
    sx.setTransform(1,0,0,1,0,0); sx.clearRect(0,0,w,h);
    sx.globalCompositeOperation='source-over'; sx.drawImage(img,0,0,w,h);
    sx.globalCompositeOperation='source-atop';
    const xc=(-260+(IW+520)*easeInOutCubic(q))*S;
    sx.save(); sx.translate(xc,h/2); sx.rotate(.4);
    const g=sx.createLinearGradient(-80*S,0,80*S,0);
    g.addColorStop(0,'rgba(255,255,255,0)'); g.addColorStop(.5,'rgba(255,255,255,.7)'); g.addColorStop(1,'rgba(255,255,255,0)');
    sx.fillStyle=g; sx.fillRect(-80*S,-h,160*S,h*2); sx.restore();
    sx.globalCompositeOperation='source-over';
    ctx.drawImage(shine,PX,PY,IW,IH);
  }

  function finalFrame(){ ctx.setTransform(S,0,0,S,0,0); ctx.clearRect(0,0,LW,LH); ctx.drawImage(img,PX,PY,IW,IH); }

  function frame(now:number){
    if(!t0) t0=now;
    const raw=Math.max(0,(now-t0)/1000*velocidad);
    // "hit-stop": el tiempo se congela un instante en el choque
    const t = raw<T_HIT ? raw : (raw<T_HIT+HOLD ? T_HIT : raw-HOLD);
    ctx.setTransform(S,0,0,S,0,0); ctx.clearRect(0,0,LW,LH);
    if(t>=T_END){ finalFrame(); alTerminar?.(); return; }
    if(t>=T_SHINE) drawShine((t-T_SHINE)/(T_END-T_SHINE)); else draw(t);
    raf=requestAnimationFrame(frame);
  }
  function play(){
    cancelAnimationFrame(raf);
    fit();
    if(matchMedia('(prefers-reduced-motion: reduce)').matches){ finalFrame(); alTerminar?.(); return; }
    SPARKS=[]; DUST=[];
    const cols=['#ffb347','#fff1cf','#ff7a00'];
    const movil=window.innerWidth<640;   // en celulares, menos partículas: más liviano
    for(let i=0;i<(movil?12:22);i++){
      const a = Math.random()<.7 ? (Math.random()<.5?-1:1)*Math.PI/2+(Math.random()-.5)*1.6 : Math.random()*6.283;
      const sp=350+Math.random()*550;
      SPARKS.push({vx:Math.cos(a)*sp,vy:Math.sin(a)*sp,life:.35+Math.random()*.45,c:cols[i%3]});
    }
    for(let i=0;i<(movil?3:6);i++){ const a=Math.random()*6.283, sp=50+Math.random()*130;
      DUST.push({vx:Math.cos(a)*sp,vy:Math.sin(a)*sp,r:40+Math.random()*50,life:.8+Math.random()*.4,c:i%2?'255,140,40':'120,135,160'}); }
    t0=0; raf=requestAnimationFrame(frame);
  }
  function stop(){ cancelAnimationFrame(raf); }
  /** Corta la animación y deja el logo final (por ejemplo, si la persona ya empezó a usar la página). */
  function saltar(){ cancelAnimationFrame(raf); fit(); finalFrame(); alTerminar?.(); }
  return { play, stop, saltar };
}
