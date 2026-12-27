// Entre le micro et la reconnaissance : une porte qui laisse passer votre voix, pas celle de Jarvis revenue par le casque ou les haut-parleurs.
// Elle reçoit deux sons : le micro (entrée 0) et ce que Jarvis est en train de jouer (entrée 1). En l'écoutant parler, elle apprend avec quel
// retard et quelle force sa voix revient, donc quel volume le micro doit capter à chaque instant. S'il y en a nettement plus, c'est vous.
// Quand il se tait, elle est toujours ouverte : aucun de vos mots n'est perdu.
const PAS = 120; // blocs de mémoire : un écho jusqu'à 0,6 s de retard (casque sans fil)
const puissance = x => { let s = 0; if (x) for (const v of x) s += v * v; return x ? s / x.length : 0; };
class Porte extends AudioWorkletProcessor {
  constructor() {
    super();
    this.bloc = 128 / sampleRate;                                      // quelques millisecondes
    this.lui = new Float64Array(PAS); this.poids = new Float64Array(PAS); // son volume récent, et ce qui en revient selon le retard
    this.j = 0; this.parle = 0; this.appris = 0; this.n = 0; this.l = 0; this.bruit = 4e-6;
    this.suite = 0; this.ouverte = 0; this.cumul = 0; this.gain = 1; this.voix = this.sur = this.windows = false;
    this.file = new Float32Array(Math.round(sampleRate * .28 / 128) * 128); this.i = 0; // 280 ms de recul : le début du mot passe aussi
    this.port.onmessage = e => { this.windows = e.data; };             // les voix de Windows ne passent pas par ici : la page prévient quand elles parlent
  }
  process([micro, lui], [sortie]) {
    const m = micro[0], s = sortie[0], w = this.poids, x = this.lui;
    this.n += (puissance(m) - this.n) * .2; this.l += ((this.windows ? .01 : puissance(lui[0])) - this.l) * .2;
    this.j = (this.j + PAS - 1) % PAS; x[this.j] = this.l;             // x[j] est le plus récent
    this.parle = this.l > 2e-6 ? PAS : this.parle - 1;
    const parle = this.parle > 0, n = this.n;
    let attendu = 0, xx = 1e-12;
    if (parle) for (let k = 0; k < PAS; k++) { const v = x[(this.j + k) % PAS]; attendu += w[k] * v; xx += v * v; }
    else this.bruit += (n - this.bruit) * (n < this.bruit ? .05 : .0004);
    let voix = n > Math.max(attendu * 3 + this.bruit * 8, 1.6e-5);
    if (parle && xx > 1e-7) {
      if (this.appris < 1.5) { this.appris += this.bloc; voix = false; } // la première fois qu'il parle : on mesure l'écho
      const pas = (this.appris < 1.5 ? .5 : voix ? .004 : .15) * (n - this.bruit - attendu) / xx;
      for (let k = 0; k < PAS; k++) { const i = (this.j + k) % PAS; w[k] = Math.max(0, w[k] + pas * x[i]); }
    }
    this.suite = voix ? this.suite + this.bloc : Math.max(0, this.suite - this.bloc * 1.5);
    if (this.suite > (parle ? .04 : .02)) this.ouverte = parle ? .9 : .2; else this.ouverte -= this.bloc;
    const la = this.ouverte > 0;
    this.cumul = la ? this.cumul + (voix ? this.bloc : 0) : 0;         // elle s'ouvre au moindre doute ; pour qu'il baisse la voix, il faut en être sûr
    const sur = la && (!parle || this.cumul > .15);
    if (la !== this.voix || sur !== this.sur) { this.voix = la; this.sur = sur; this.port.postMessage({voix: la, sur}); }
    const but = !parle || la ? 1 : 0;
    for (let k = 0; k < s.length; k++) {
      this.gain += (but - this.gain) * .02;
      s[k] = this.file[this.i] * this.gain; this.file[this.i] = m ? m[k] : 0; this.i = (this.i + 1) % this.file.length;
    }
    return true;
  }
}
registerProcessor('porte', Porte);
