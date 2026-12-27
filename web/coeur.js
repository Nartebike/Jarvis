'use strict';
// Le cœur holographique : une sphère de particules (WebGL) et les anneaux qui l'entourent (dessin 2D).
// jarvis.js lui donne à chaque image l'état, le spectre du son en cours et les rappels du jour.
const Coeur = (() => {
  const gl2d = document.getElementById('viseur').getContext('2d'), toileGL = document.getElementById('coeur');
  const gl = toileGL.getContext('webgl', {alpha: true, premultipliedAlpha: true, antialias: true});
  const TAU = Math.PI * 2, melange = (a, b, k) => a + (b - a) * k;
  // teinte, éclat, vitesse, agitation propre à chaque état
  const ETATS = {
    muet: {c: [.27, .62, .82], eclat: .72, vit: .35, base: .02},
    veille: {c: [.3, .78, 1], eclat: 1, vit: .7, base: .06},
    ecoute: {c: [.6, .95, 1], eclat: 1.35, vit: 1, base: .12},
    pense: {c: [1, .66, .24], eclat: 1.25, vit: 3.4, base: .3},
    parle: {c: [.34, .84, 1], eclat: 1.45, vit: 1.3, base: .12},
  };
  const v = {c: [.1, .3, .4], eclat: 0, vit: .3, base: 0, force: 0, phase: 0, ne: 0};
  const barres = new Float32Array(64);
  let prog, lieux, nuage, traits, nbPoints = 0, nbTraits = 0, avant = 0;

  const SOMMET = `attribute vec4 p; uniform float t,force,ne,taille,ligne; uniform vec2 centre,rayon; varying float lum;
    float bruit(vec3 q){return sin(q.x*2.3+sin(q.y*3.1+t*1.1)*1.2)*cos(q.z*2.7+sin(q.x*2.1-t*.8)*1.1)+.45*sin(q.y*6.3-t*1.7+q.z*4.);}
    vec3 tourner(vec3 q,float a){float c=cos(a),s=sin(a);return vec3(c*q.x+s*q.z,q.y,c*q.z-s*q.x);}
    void main(){
      vec3 q=p.xyz; float w=p.w,r,n=bruit(q),g; vec3 o;
      if(w<.62){r=1.+n*(.035+force*.26);o=tourner(q*r,t*.22);g=.75+.5*n*force;}
      else if(w<.9){r=.5+n*(.06+force*.3);o=tourner(q*r,-t*.5);g=1.25;}
      else{float e=fract(w*917.);o=tourner(normalize(vec3(q.x,0.,q.z))*(1.2+e*.16+n*.02),t*(.3+e*.25));o.y=(fract(w*317.)-.5)*.03;g=.9;}
      o*=mix(1.6+3.*fract(w*571.),1.,ne);
      float c=cos(.42),s=sin(.42); o=vec3(o.x,c*o.y-s*o.z,s*o.y+c*o.z);
      float k=1./(1.-o.z*.24);
      gl_Position=vec4(centre+o.xy*k*rayon,0.,1.);
      gl_PointSize=taille*k*(.7+fract(w*733.)*.9);
      lum=g*mix(.16,1.,clamp((o.z+1.)*.5,0.,1.))*ne*mix(1.,.3,ligne);
    }`;
  const FRAGMENT = `precision highp float; uniform vec3 couleur; uniform float eclat,force,ligne; varying float lum;
    void main(){float a=ligne>.5?1.:smoothstep(.5,.05,length(gl_PointCoord-.5));
      float i=a*lum*eclat; gl_FragColor=vec4(mix(couleur,vec3(1.),clamp(lum*.35+force*.25-.15,0.,.7))*i,i);}`;

  function preparer() {
    if (!gl) return;
    prog = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, SOMMET], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
      const s = gl.createShader(type); gl.shaderSource(s, source); gl.compileShader(s); gl.attachShader(prog, s);
    }
    gl.bindAttribLocation(prog, 0, 'p'); gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) { console.error(gl.getProgramInfoLog(prog)); prog = null; return; }
    lieux = Object.fromEntries(['t', 'force', 'ne', 'taille', 'ligne', 'centre', 'rayon', 'couleur', 'eclat'].map(n => [n, gl.getUniformLocation(prog, n)]));
    const sphere = (n, i) => { const y = 1 - 2 * (i + .5) / n, r = Math.sqrt(1 - y * y), a = i * 2.399963; return [Math.cos(a) * r, y, Math.sin(a) * r]; };
    nbPoints = innerWidth < 760 ? 3500 : 7500;
    const P = new Float32Array(nbPoints * 4);
    for (let i = 0; i < nbPoints; i++) P.set([...sphere(nbPoints, i), Math.random()], i * 4);
    // Réseau : chaque nœud est relié à ses deux plus proches voisins.
    const N = 520, S = Array.from({length: N}, (_, i) => sphere(N, i)), T = [];
    S.forEach((a, i) => {
      const proches = S.map((b, j) => [(a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2, j]).filter(x => x[1] !== i).sort((x, y) => x[0] - y[0]).slice(0, 3);
      for (const [, j] of proches) if (j > i || Math.random() < .3) T.push(...a, .1, ...S[j], .1);
    });
    nbTraits = T.length / 4;
    nuage = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, nuage); gl.bufferData(gl.ARRAY_BUFFER, P, gl.STATIC_DRAW);
    traits = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, traits); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(T), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
  }
  preparer();
  toileGL.addEventListener('webglcontextlost', e => { e.preventDefault(); prog = null; });
  toileGL.addEventListener('webglcontextrestored', preparer);

  function sphere3D(x, y, R, L, H, d) {
    if (toileGL.width !== L || toileGL.height !== H) { toileGL.width = L; toileGL.height = H; }
    gl.viewport(0, 0, L, H); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.useProgram(prog);
    gl.uniform1f(lieux.t, v.phase); gl.uniform1f(lieux.force, v.force); gl.uniform1f(lieux.ne, v.ne);
    gl.uniform2f(lieux.centre, x * 2 * d / L - 1, 1 - y * 2 * d / H); gl.uniform2f(lieux.rayon, R * 2 * d / L, R * 2 * d / H);
    gl.uniform3fv(lieux.couleur, v.c); gl.uniform1f(lieux.taille, Math.max(1.6, R / 62) * d);
    for (const [tampon, mode, n, ligne] of [[traits, gl.LINES, nbTraits, 1], [nuage, gl.POINTS, nbPoints, 0]]) {
      gl.bindBuffer(gl.ARRAY_BUFFER, tampon); gl.vertexAttribPointer(0, 4, gl.FLOAT, false, 0, 0);
      gl.uniform1f(lieux.ligne, ligne); gl.uniform1f(lieux.eclat, v.eclat * (ligne ? .8 : .62)); gl.drawArrays(mode, 0, n);
    }
  }

  function anneaux(x, y, R, m) {
    const c = gl2d, [r, g, b] = v.c.map(k => Math.round(k * 255)), teinte = a => `rgba(${r},${g},${b},${a})`, e = Math.min(1, v.eclat);
    const arc = (ray, a, l, ep, al, coul) => { c.beginPath(); c.lineWidth = ep; c.strokeStyle = coul || teinte(al); c.arc(x, y, ray, a, a + l * v.ne); c.stroke(); };
    const trait = (a, r1, r2, ep, coul) => { c.beginPath(); c.lineWidth = ep; c.strokeStyle = coul; c.moveTo(x + Math.cos(a) * r1, y + Math.sin(a) * r1); c.lineTo(x + Math.cos(a) * r2, y + Math.sin(a) * r2); c.stroke(); };
    // Lueur centrale : elle gonfle avec la voix.
    const lueur = c.createRadialGradient(x, y, 0, x, y, R * (.55 + v.force * .5));
    lueur.addColorStop(0, `rgba(${r + 60},${g + 40},${b + 40},${Math.min(.95, (.3 + v.force * .8) * e) * v.ne})`); lueur.addColorStop(.35, teinte((.16 + v.force * .35) * e * v.ne)); lueur.addColorStop(1, teinte(0));
    c.fillStyle = lueur; c.beginPath(); c.arc(x, y, R * 1.1, 0, TAU); c.fill();
    // Spectre du son en cours : la voix de Jarvis ou celle de l'utilisateur.
    const n = barres.length;
    for (let i = 0; i < n * 2; i++) {
      const h = barres[i < n ? i : n * 2 - 1 - i], a = Math.PI / 2 + (i + .5) / (n * 2) * TAU;
      trait(a, R * 1.36, R * (1.375 + h * .24 * v.ne), Math.max(1.5, R / 90), teinte(.28 + h * .7));
    }
    // Segments mobiles : ils se resserrent quand Jarvis écoute.
    const p = v.phase, serre = m.etat === 'ecoute' ? .97 : 1;
    arc(R * 1.3 * serre, p * .5, 1.9, 3, .75 * e); arc(R * 1.3 * serre, p * .5 + 2.5, .7, 3, .4 * e); arc(R * 1.3 * serre, p * .5 + 3.7, 1.5, 3, .55 * e);
    arc(R * 1.7 * serre, -p * .28, 1.2, 6, .3 * e); arc(R * 1.7 * serre, -p * .28 + 1.35, .35, 6, .7 * e); arc(R * 1.7 * serre, -p * .28 + 3.4, 1.7, 2, .5 * e);
    // Cadran de 24 heures : les heures passées sont allumées, les rappels du jour sont en ambre.
    const angle = h => h / 24 * TAU - Math.PI / 2, ici = m.date.getHours() + m.date.getMinutes() / 60, B = R * 1.84;
    for (let i = 0; i < 96 * v.ne; i++) trait(angle(i / 4), B - (i % 4 ? 4 : i % 24 ? 8 : 14), B, i % 4 ? 1 : 1.6, teinte(i / 4 <= ici ? .85 : .25));
    c.fillStyle = teinte(.9 * v.ne); c.font = `${Math.max(11, R / 14)}px Bahnschrift, sans-serif`; c.textAlign = 'center'; c.textBaseline = 'middle';
    for (const h of [0, 6, 12, 18]) c.fillText(h + ' h', x + Math.cos(angle(h)) * (B + 18), y + Math.sin(angle(h)) * (B + 13));
    trait(angle(ici), B - 20, B + 6, 3, `rgba(235,250,255,${v.ne})`);
    for (const q of m.rappels) {
      if (q - m.date > 864e5 || q < m.date) continue;
      const a = angle(q.getHours() + q.getMinutes() / 60), rr = B - 2;
      c.fillStyle = '#ffb454'; c.beginPath(); c.arc(x + Math.cos(a) * rr, y + Math.sin(a) * rr, 4.5, 0, TAU); c.fill();
    }
    // Fils qui relient le cadran aux informations.
    const fil = (a, bx, by, al) => {
      const ax = x + Math.cos(a) * (B + 5), ay = y + Math.sin(a) * (B + 5), sens = Math.sign(bx - ax) || 1, coude = bx - sens * Math.min(Math.abs(bx - ax), 26 + Math.abs(by - ay) * .1);
      if ((bx - ax) * Math.cos(a) < 12) return;
      c.strokeStyle = teinte(al * v.ne); c.lineWidth = 1; c.beginPath(); c.moveTo(ax, ay); c.lineTo(coude, by); c.lineTo(bx, by); c.stroke();
      c.fillStyle = teinte(Math.min(1, al * 2) * v.ne); c.beginPath(); c.arc(ax, ay, 2.5, 0, TAU); c.arc(bx, by, 2.5, 0, TAU); c.fill();
    };
    m.fils.forEach(([bx, by], i) => { const cote = bx < x ? Math.PI : 0; fil(cote + (cote ? -1 : 1) * Math.max(-.6, Math.min(.6, (by - y) / B * .7)), bx, by, .45); });
    if (!prog) for (let k = 0; k < 3; k++) { // sans carte 3D : trois ondes suffisent
      c.beginPath(); c.lineWidth = k ? 1 : 2; c.strokeStyle = teinte([.9, .5, .25][k]);
      for (let i = 0; i <= 180; i++) { const a = i / 180 * TAU, o = Math.sin(a * 5 + p * (2 + k)) * Math.sin(a * 2 - p * 1.3 + k), q = R * (.85 + o * (.04 + v.force * .2)); c.lineTo(x + Math.cos(a) * q, y + Math.sin(a) * q); }
      c.closePath(); c.stroke();
    }
  }

  // m : {etat, spectre (Float32Array de 64 valeurs entre 0 et 1), rappels, date, fils, x, y, taille, calme}
  return function dessiner(t, m) {
    const dt = Math.min(.1, (t - avant) / 1000 || .016); avant = t;
    const e = ETATS[m.etat], k = m.calme ? 1 : 1 - Math.exp(-dt * 5);
    v.c = v.c.map((x, i) => melange(x, e.c[i], k)); for (const n of ['eclat', 'vit', 'base']) v[n] = melange(v[n], e[n], k);
    v.ne = m.calme ? 1 : Math.min(1, v.ne + dt / 1.5);
    let somme = 0; for (let i = 0; i < barres.length; i++) { const x = m.calme ? 0 : m.spectre[i]; barres[i] = melange(barres[i], x, x > barres[i] ? .6 : .18); somme += barres[i]; }
    const souffle = m.calme ? 0 : .02 * Math.sin(t / 900);
    v.force = melange(v.force, m.calme ? .06 : Math.min(1, v.base + souffle + somme / barres.length * 1.5), m.calme ? 1 : 1 - Math.exp(-dt * 12));
    if (!m.calme) v.phase += dt * v.vit;
    const d = Math.min(devicePixelRatio || 1, 2), L = Math.round(innerWidth * d), H = Math.round(innerHeight * d), T = gl2d.canvas;
    if (T.width !== L || T.height !== H) { T.width = L; T.height = H; }
    gl2d.setTransform(d, 0, 0, d, 0, 0); gl2d.clearRect(0, 0, innerWidth, innerHeight);
    const R = m.taille / 4.05;
    if (prog) sphere3D(m.x, m.y, R, L, H, d);
    anneaux(m.x, m.y, R, m);
    return v;
  };
})();
