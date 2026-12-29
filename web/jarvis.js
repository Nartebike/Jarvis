'use strict';
const $ = id => document.getElementById(id);
const el = (balise, props = {}, ...dedans) => { const e = Object.assign(document.createElement(balise), props); e.append(...dedans.filter(x => x != null)); return e; };
const api = async (chemin, corps) => {
  const r = await fetch('/api/' + chemin, corps === undefined ? {} :
    {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(corps)});
  const d = await r.json();
  if (!r.ok) throw new Error(d.erreur || 'Erreur inconnue.');
  return d;
};
async function* lignes(chemin, corps) { // une réponse envoyée ligne par ligne, au fur et à mesure
  const r = await fetch('/api/' + chemin, {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(corps)});
  if (!r.ok) throw new Error((await r.json()).erreur || 'Erreur inconnue.');
  const lecteur = r.body.pipeThrough(new TextDecoderStream()).getReader();
  try {
    for (let reste = ''; ;) {
      const {done, value} = await lecteur.read();
      if (done) return;
      const l = (reste + value).split('\n'); reste = l.pop();
      for (const x of l) if (x) yield JSON.parse(x);
    }
  } finally { lecteur.cancel().catch(() => {}); }
}
const garder = (k, v) => { try { localStorage.setItem(k, v); } catch {} };
const relire = k => { try { return localStorage.getItem(k); } catch { return null; } };

// ---------- état affiché
let etat = 'muet', bouge = 0, infos = {rappels: [], fournisseurs: [], modeles: {}};
const LIBELLES = {muet: 'Micro coupé', veille: 'Dites « Jarvis »', ecoute: 'Je vous écoute', pense: 'Un instant', parle: 'Dites « Jarvis » ou « arrête » pour couper'};
function passer(e) { if (e !== etat) bouge = performance.now(); etat = e; document.body.dataset.etat = e; $('statut').textContent = LIBELLES[e]; }

function ajouter(texte, classe) {
  const p = document.createElement('div');
  p.className = 'msg ' + classe; p.textContent = texte;
  $('echange').append(p); $('echange').scrollTop = $('echange').scrollHeight;
  return p;
}

function citer(pages) { // les adresses viennent du programme, pas de l'IA : elle ne peut pas en inventer
  const bonnes = pages.filter(p => /^https?:\/\//.test(p.url)); if (!bonnes.length) return;
  $('echange').append(el('div', {className: 'sources'}, 'Sources : ', ...bonnes.map(p => el('a', {href: p.url, target: '_blank', rel: 'noreferrer', textContent: p.site, title: p.titre}))));
  $('echange').scrollTop = $('echange').scrollHeight;
}
let projetVu = 0;
async function montrerConversation() { // une conversation par projet
  const messages = await api('conversation');
  $('echange').replaceChildren();
  for (const m of messages) { ajouter(m.content + (m.photos ? `\n(${m.photos.join(', ')})` : ''), m.role === 'user' ? 'vous' : 'jarvis'); if (m.sources) citer(m.sources); }
}
const suivreProjet = () => { if (!demande && projetVu !== (infos.projet?.id || 0)) { projetVu = infos.projet?.id || 0; return montrerConversation().catch(() => {}); } };

// ---------- voix de Jarvis : le moteur naturel de ce PC, sinon les voix de Windows
let voix = [], naturel = false, finParole = 0, tour = 0;
let son = null, volume, effet, sortie, retenue, sources = new Set(), abandon = null, reveiller = null;
function chargerVoix() {
  voix = speechSynthesis.getVoices().filter(v => v.lang.toLowerCase().startsWith('fr'));
  const pref = /henri|r[ée]my|thierry|claude|paul|thomas|antoine/i;
  const note = v => (pref.test(v.name) ? 4 : 0) + (/natural/i.test(v.name) ? 2 : 0) + (v.lang === 'fr-FR' ? 1 : 0);
  voix.sort((a, b) => note(b) - note(a));
  const choisie = relire('voix');
  $('voix').replaceChildren(...voix.map(v => new Option(v.name.replace(/^Microsoft /, ''), v.name, false, v.name === choisie)));
  if (!voix.length) $('voix').append(new Option('Aucune voix française installée', ''));
}
if ('speechSynthesis' in window) { chargerVoix(); speechSynthesis.onvoiceschanged = chargerVoix; }

const attendre = ms => new Promise(f => setTimeout(f, ms));
function preparerSon() { // volume → voix nette + léger écho métallique (si l'effet est coché) → limiteur → haut-parleurs
  son = new AudioContext({sampleRate: 24000, latencyHint: 'playback'}); // plus de réserve : la voix ne craque pas quand le PC travaille
  volume = son.createGain(); effet = son.createGain(); sortie = son.createAnalyser();
  const grave = son.createBiquadFilter(), clair = son.createBiquadFilter(), piece = son.createConvolver(), limite = son.createDynamicsCompressor();
  grave.type = 'highpass'; grave.frequency.value = 170; clair.type = 'peaking'; clair.frequency.value = 2600; clair.Q.value = .9; clair.gain.value = 5;
  const rep = son.createBuffer(1, 6000, 24000), d = rep.getChannelData(0); // un quart de seconde de résonance
  for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * Math.exp(-i / 1100) * (.5 + .5 * Math.sin(i * .19));
  piece.buffer = rep; effet.gain.value = $('effet').checked ? .55 : 0;
  limite.threshold.value = -8; limite.knee.value = 8; limite.ratio.value = 12; limite.attack.value = .003; limite.release.value = .12;
  sortie.fftSize = 1024; sortie.smoothingTimeConstant = .6;
  volume.connect(limite); volume.connect(grave).connect(clair).connect(piece).connect(effet).connect(limite);
  const fin = son.createGain(); fin.gain.value = .8; // marge : jamais de saturation
  retenue = son.createGain(); // baisse quand vous parlez en même temps que lui
  limite.connect(fin).connect(retenue).connect(sortie).connect(son.destination);
}
// Joue la voix à mesure qu'elle est calculée, à la suite de ce qui est déjà prévu (l.suite). Renvoie false si elle n'est pas disponible.
async function lireNaturel(texte, l) {
  if (!son) preparerSon();
  if (son.state !== 'running') await Promise.race([son.resume(), attendre(500)]);
  if (son.state !== 'running') return false; // le navigateur attend un premier clic sur la page
  const arret = abandon = new AbortController();
  let reste = new Uint8Array(0), entendu = false;
  try {
    const r = await fetch('/api/parler', {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify({texte, voix: l.voix}), signal: arret.signal});
    if (!r.ok) return false;
    volume.gain.value = +r.headers.get('x-gain') || 1;
    for (const lecteur = r.body.getReader(); ;) {
      const {done, value} = await lecteur.read();
      if (l.tour !== tour) return true;
      if (done) break;
      const o = new Uint8Array(reste.length + value.length); o.set(reste); o.set(value, reste.length);
      const n = o.length >> 1; reste = o.slice(n * 2); if (!n) continue;
      const vue = new DataView(o.buffer), b = son.createBuffer(1, n, 24000), x = b.getChannelData(0);
      for (let i = 0; i < n; i++) x[i] = vue.getInt16(i * 2, true) / 32768;
      if (l.suite < son.currentTime + .02) l.suite = son.currentTime + (entendu ? .25 : .1); // premier son, ou calcul en retard
      const s = son.createBufferSource(); s.buffer = b; s.connect(volume); s.start(l.suite); l.suite += n / 24000;
      sources.add(s); s.onended = () => sources.delete(s);
      entendu = true; if (etat !== 'parle') passer('parle');
    }
  } catch { if (l.tour !== tour) return true; }
  return entendu;
}
const pourLire = t => t.replace(/```[\s\S]*?```/g, ' Le code est à l’écran. ').replace(/https?:\/\/\S+/g, 'le lien à l’écran').replace(/[*_#`>]/g, '');
function lireWindows(texte, moi) {
  return new Promise(fini => {
    if (!('speechSynthesis' in window) || !voix.length) return fini();
    passer('parle'); porte?.port.postMessage(true);
    // Phrase par phrase : les longues lectures se coupent sinon.
    const phrases = pourLire(texte).match(/[^.!?…\n]+[.!?…]*/g)?.map(s => s.trim()).filter(Boolean) || [];
    const v = voix.find(x => x.name === $('voix').value) || voix[0];
    let garde;
    const suite = () => {
      clearTimeout(garde);
      const s = moi === tour && phrases.shift();
      if (!s) { porte?.port.postMessage(false); return fini(); }
      const u = new SpeechSynthesisUtterance(s);
      u.voice = v; u.lang = v.lang; u.rate = 1.05;
      let passe = false;
      const une = () => { if (!passe) { passe = true; suite(); } };
      u.onend = u.onerror = une;
      garde = setTimeout(une, 5000 + s.length * 150); // si le navigateur oublie de prévenir
      speechSynthesis.speak(u);
    };
    suite();
  });
}
// Une lecture est une file : on y ajoute des phrases, Jarvis les dit à la suite et prépare la prochaine pendant qu'il parle.
function nouvelleLecture(laquelle) {
  couper();
  const file = [], l = {tour, suite: 0, voix: laquelle}, dit = {mots: [], fin: Infinity, texte: ''};
  dits = [...dits.slice(-3), dit];
  let clos = false, commence = false;
  const dormir = () => new Promise(f => reveiller = f), actif = () => l.tour === tour;
  const finSon = async () => { while (actif() && son && l.suite + .05 > son.currentTime) await Promise.race([attendre((l.suite - son.currentTime) * 1000 + 80), dormir()]); };
  l.ajouter = t => { file.push(t); reveiller?.(); };
  l.finir = () => { clos = true; reveiller?.(); return l.fin; }; // promesse : true si tout a été dit
  l.fin = (async () => {
    while (actif()) {
      if (!file.length) { if (clos) break; await dormir(); continue; }
      const t = file.splice(0).join('');
      if (!/[\p{L}\p{N}]/u.test(pourLire(t))) continue;
      for (let k = 0; !commence && k < 25 && voixLa && actif(); k++) await attendre(100); // il ne commence pas à parler par-dessus vous
      if (!actif()) break;
      commence = true; dit.texte = pourLire(t).trim();
      dit.mots.push(...enMots(pourLire(t)));
      if (!(naturel && await lireNaturel(t, l)) && actif()) { await finSon(); if (actif()) await lireWindows(t, l.tour); }
    }
    if (actif()) await finSon();
    if (actif()) await attendre(((son?.outputLatency || 0) * 1000) + 120); // le casque joue encore un court instant
    if (!actif()) return false;
    dit.fin = Date.now(); finParole = Date.now();
    return true;
  })();
  return l;
}
function couper() {
  for (const d of dits) d.fin = Math.min(d.fin, Date.now());
  tour++; finParole = Date.now(); abandon?.abort(); abandon = null;
  for (const s of sources) try { s.stop(); } catch {}
  sources.clear(); reveiller?.(); reveiller = null;
  if ('speechSynthesis' in window) speechSynthesis.cancel();
}

// ---------- demandes
let demande = null, arretFini = Promise.resolve();
// Une seule fenêtre parle et écoute : deux Jarvis ouverts s'entendraient et se répondraient.
let retrait = false; const canal = new BroadcastChannel('jarvis');
const prendreLaMain = () => { retrait = false; canal.postMessage('pris'); };
canal.onmessage = () => {
  retrait = true; if (micro) couperMicro(); couper(); passer('muet');
  $('statut').textContent = 'Jarvis est ouvert dans une autre fenêtre';
};
async function envoyer(texte, parVoix) {
  if (retrait) prendreLaMain();
  if (demande) arreter(); // une nouvelle demande remplace celle en cours
  const d = demande = {}, l = nouvelleLecture();
  orale = null; const mienne = parVoix ? {texte, quand: Date.now(), agi: false} : null;
  const vous = ajouter(texte, 'vous'); joindrePhotos(); passer('pense');
  if (mienne) { mienne.bulle = vous; mienne.agi = vous !== $('echange').lastElementChild; orale = mienne; } // des photos jointes : la demande ne se reprend pas
  await arretFini;
  if (demande !== d) return;
  let bulle = null;
  try {
    for await (const x of lignes('demander', {texte})) {
      if (demande !== d) return; // « stop »
      if (x.erreur) throw new Error(x.erreur);
      if (mienne && (x.travail || x.image)) mienne.agi = true;
      if (x.travail) { $('statut').textContent = x.travail; continue; }
      if (x.image) { montrerImage(x.image); bulle = null; continue; }
      if (x.fin?.sources) citer(x.fin.sources);
      if (!x.phrase) continue;
      if (!bulle && !x.phrase.trim()) continue;
      bulle ??= ajouter('', 'jarvis'); bulle.textContent += x.phrase; $('echange').scrollTop = $('echange').scrollHeight;
      l.ajouter(x.phrase);
    }
  } catch (e) {
    if (demande !== d) return;
    const m = e instanceof TypeError ? 'Jarvis ne répond plus. Relancez-le.' : e.message;
    ajouter(m, 'erreur'); l.ajouter(' ' + m);
  }
  demande = null; suivreProjet();
  reposer(await l.finir());
}
// « Stop » : la voix, la réflexion et la question posée s'arrêtent ensemble.
function arreter(reprise = false) {
  couper(); oublier(); ensuite = ''; clearTimeout(baisse); retenue?.gain.setTargetAtTime(1, son.currentTime, .05);
  if (demande) { demande = null; arretFini = api('stop', {reprise}).catch(() => {}); }
  passer(micro ? 'veille' : 'muet');
  setTimeout(verifierRappels, 1500);
}
const reposer = fini => {
  if (!fini) return;
  if (ensuite) { const t = ensuite; ensuite = ''; return envoyer(t, true); } // ce que vous avez dit pendant qu'il travaillait
  if (etat === 'parle' || etat === 'pense') { if (!micro) passer('muet'); else { viderOreille(); if (libre || dits.at(-1)?.texte.endsWith('?')) ecouter(); else passer('veille'); } }
  verifierRappels();
};
async function dire(texte, laquelle) {
  const l = nouvelleLecture(laquelle); passer('pense');
  l.ajouter(texte); reposer(await l.finir());
}
$('saisie').onsubmit = e => { e.preventDefault(); const t = $('texte').value.trim() || (aEnvoyer().length ? 'Que penses-tu de ' + (aEnvoyer().length > 1 ? 'ces photos ?' : 'cette photo ?') : ''); if (t) { $('texte').value = ''; envoyer(t); } };
$('stop').onclick = () => { arreter(); $('texte').focus(); };

// ---------- confirmations
let confirmation = null;
function montrerConfirmation(c) {
  if (c && confirmation?.id !== c.id) { confirmation = c; $('question').textContent = c.question; $('toujours').hidden = !c.application; if (!$('confirmation').open) $('confirmation').showModal(); }
  if (!c && confirmation) { confirmation = null; $('confirmation').close(); }
}
function trancher(ok, toujours = false) { const c = confirmation; if (!c) return; confirmation = null; $('confirmation').close(); api('trancher', {id: c.id, ok, toujours}).catch(() => {}); }
$('oui').onclick = () => trancher(true); $('toujours').onclick = () => trancher(true, true); $('non').onclick = () => trancher(false);
$('confirmation').oncancel = e => { e.preventDefault(); trancher(false); };

// ---------- panneaux
const PANNEAUX = ['atelier', 'memoire', 'permissions', 'reglages'];
for (const n of PANNEAUX) $('b-' + n).onclick = () => {
  for (const m of PANNEAUX) { const o = m === n && $(m).hidden; $(m).hidden = !o; $('b-' + m).setAttribute('aria-expanded', o); }
  if (n === 'reglages' && !$(n).hidden) remplirReglages();
  if (n === 'atelier' && !$(n).hidden) { $('info-atelier').textContent = ''; missionVue = ''; remplirAtelier(); }
  if (n === 'memoire' && !$(n).hidden) { avis(''); remplirMemoire(); }
  if (n === 'permissions' && !$(n).hidden) { $('info-permissions').textContent = ''; remplirPermissions(); connaitreApplis(); }
  suivreReglages();
};
async function suivreReglages() { // la barre s'affiche seule si le micro est déjà autorisé
  if ($('reglages').hidden) return regarderMicro(false);
  let ok = false;
  try { ok = (await navigator.permissions.query({name: 'microphone'})).state === 'granted'; } catch {}
  if (ok && !$('reglages').hidden) regarderMicro(true); else { $('tester').hidden = !!flux; listerMicros(); }
}
document.addEventListener('keydown', e => { // Échap ferme le panneau ouvert, sinon arrête Jarvis
  if (e.key !== 'Escape' || $('confirmation').open) return;
  const ouverts = PANNEAUX.filter(m => !$(m).hidden);
  for (const m of ouverts) { $(m).hidden = true; $('b-' + m).setAttribute('aria-expanded', false); }
  if (ouverts.length) suivreReglages(); else if (etat === 'pense' || etat === 'parle') arreter();
});

function liste(ul, elements, texte, action, libelle, vide) {
  ul.replaceChildren(...(elements.length ? elements.map(x => {
    const li = document.createElement('li'), s = document.createElement('span'), b = document.createElement('button');
    s.textContent = texte(x); b.textContent = libelle; b.onclick = async () => { await api(action, {id: x.id}); rafraichir(); };
    li.append(s, b); return li;
  }) : [Object.assign(document.createElement('li'), {textContent: vide})]));
}
const quand = iso => new Date(iso).toLocaleString('fr-FR', {weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'});
let empreinte = '';
async function rafraichir() { montrerEtat(await api('etat')); }
function montrerEtat(nouvel) {
  if (infos.code && nouvel.code !== infos.code) return location.reload(); // Jarvis a été mis à jour : une fenêtre restée sur l'ancien code se comporterait mal
  infos = nouvel; montrerAcces();
  montrerConfirmation(infos.confirmation); montrerPhotos(); montrerAtelier();
  const f = infos.fournisseurs.find(x => x.id === infos.fournisseur);
  $('cerveau').textContent = (f ? `${f.nom} · ${infos.modeles[f.id]}` : 'Aucun cerveau relié') + (infos.projet ? ` · Projet ${infos.projet.nom}` : '');
  $('conso').textContent = `Aujourd’hui : ${infos.tokens.toLocaleString('fr-FR')} tokens`;
  if (!$('permissions').hidden) remplirPermissions();
  if (!$('memoire').hidden && infos.memoire !== memoireVue) remplirMemoire();
  suivreProjet();
  const e = JSON.stringify([infos.projet, infos.rappels]);
  if (e !== empreinte) {
    empreinte = e;
    $('prochains').replaceChildren(...(infos.rappels.length ? [...infos.rappels].sort((a, b) => a.quand < b.quand ? -1 : 1).slice(0, 3).map(x => {
      const li = document.createElement('li'), t = document.createElement('time'), q = new Date(x.quand);
      t.textContent = q.toLocaleString('fr-FR', q.toDateString() === new Date().toDateString() ? {hour: '2-digit', minute: '2-digit'} : {weekday: 'short', hour: '2-digit', minute: '2-digit'});
      li.append(t, x.texte); return li;
    }) : [Object.assign(document.createElement('li'), {textContent: 'Rien de prévu.'})]));
    const p = infos.projet; $('bloc-projet').hidden = !p;
    if (p) {
      $('projet-nom').textContent = p.nom; $('projet-compte').textContent = p.taches ? `${p.faites} sur ${p.taches}` : 'aucune';
      $('projet-barre').style.setProperty('--part', (p.taches ? 100 * p.faites / p.taches : 0) + '%');
      $('projet-suite').replaceChildren(...p.suite.map(x => el('li', {className: x.etat === 'bloquée' ? 'bloquee' : ''}, x.texte, x.etat === 'à faire' ? null : el('small', {textContent: x.etat}))));
    }
    liste($('rappels'), infos.rappels, x => `${quand(x.quand)} : ${x.texte}`, 'annuler', 'Annuler', 'Aucun rappel prévu.');
  }
}
$('effacer').onclick = async () => { await api('effacer', {}); $('echange').replaceChildren(); };

// ---------- mémoire et projets
const GENRES = {tache: 'Tâche', objectif: 'Objectif', decision: 'Décisions', architecture: 'Architecture', technologie: 'Technologies', probleme: 'Problèmes', solution: 'Solutions', idee: 'Idées et fonctions prévues', document: 'Documents', fait: 'Notes'};
const AVANCEMENT = ['à faire', 'en cours', 'bloquée', 'faite'], ORDRE = {'en cours': 0, bloquée: 1, 'à faire': 2, faite: 3};
let memoireVue = -1, edition = false, carnet = {projets: [], general: [], projet: [], actif: 0};
const avis = (texte, erreur) => { const p = $('info-memoire'); p.className = erreur ? 'erreur' : ''; p.textContent = texte; };
async function changer(chemin, corps) { // un geste de votre part, puis la liste à jour
  edition = false; avis('');
  try { await api(chemin, corps); } catch (e) { avis(e.message, true); $('info-memoire').scrollIntoView({block: 'nearest'}); }
  await rafraichir(); await remplirMemoire();
}
function corriger(ou, valeur, aide, fini) { // remplace un texte par une case à remplir : Entrée garde, Échap annule
  edition = true;
  const i = el('input', {value: valeur, maxLength: 500, placeholder: aide, ariaLabel: aide});
  let clos = false;
  const fermer = garde => { if (clos) return; clos = true; edition = false; garde && i.value.trim() && i.value.trim() !== valeur ? fini(i.value.trim()) : remplirMemoire(); };
  i.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); fermer(true); } if (e.key === 'Escape') { e.stopPropagation(); fermer(false); } };
  i.onblur = () => fermer(true);
  ou.replaceChildren(i); i.focus(); i.select();
}
function ligneInfo(x) {
  const tache = x.genre === 'tache', texte = el('span', {textContent: x.texte}), notes = el('small');
  const jour = new Date(x.modifie).toLocaleDateString('fr-FR', {day: 'numeric', month: 'short'});
  if (!tache && x.etat !== 'vérifié') notes.append(el('b', {textContent: x.etat === 'supposé' ? 'À confirmer' : 'Dépassé'}), ', ');
  if (x.detail) notes.append(x.detail, ', ');
  if (x.adresse && /^https?:/.test(x.adresse)) notes.append('selon ', el('a', {href: x.adresse, target: '_blank', rel: 'noreferrer', textContent: x.source}), ', ');
  else if (x.source !== 'vous') notes.append(x.source === 'Jarvis' ? 'noté par Jarvis, ' : `selon ${x.source}, `);
  notes.append(jour);
  const geste = (nom, faire) => el('button', {type: 'button', textContent: nom, ariaLabel: `${nom} : ${x.texte}`, onclick: faire});
  const gestes = el('div', {className: 'gestes'}, notes,
    !tache && x.etat !== 'vérifié' ? geste('Confirmer', () => changer('info', {id: x.id, etat: 'vérifié'})) : null,
    !tache && x.etat === 'vérifié' ? geste('Dépassé', () => changer('info', {id: x.id, etat: 'dépassé'})) : null,
    geste('Modifier', () => corriger(texte, x.texte, 'Nouveau texte', v => changer('info', {id: x.id, texte: v}))),
    geste('Oublier', () => changer('oublier', {id: x.id})));
  let etatTache = null;
  if (tache) {
    etatTache = el('select', {ariaLabel: `Avancement : ${x.texte}`}, ...AVANCEMENT.map(e => new Option(e[0].toUpperCase() + e.slice(1), e, false, e === x.etat)));
    etatTache.onchange = async () => {
      await changer('info', {id: x.id, etat: etatTache.value});
      if (etatTache.value === 'bloquée') { const s = document.querySelector(`#m-taches [data-id="${x.id}"] small`); if (s) corriger(s, '', 'Pourquoi est-elle bloquée ?', v => changer('info', {id: x.id, etat: 'bloquée', detail: v})); }
    };
  }
  const li = el('li', {className: 'info' + (['dépassé', 'faite'].includes(x.etat) ? ' passe' : '')}, el('div', {className: 'ligne'}, texte, etatTache), gestes);
  li.dataset.id = x.id; return li;
}
const sansAccent = t => t.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
async function remplirMemoire() {
  if (edition) return;
  try { carnet = await api('memoire'); } catch { return; }
  memoireVue = infos.memoire;
  const c = carnet, ouvert = c.projets.find(p => p.id === c.actif), cherche = sansAccent($('m-filtre').value.trim());
  const garder = xs => xs.filter(x => !cherche || sansAccent(x.texte + ' ' + x.detail).includes(cherche));
  const vide = t => [el('li', {textContent: cherche ? 'Rien à ce sujet.' : t})];
  $('m-projet').replaceChildren(new Option('Aucun, conversation générale', 0), ...c.projets.map(p => new Option(p.nom + (p.taches ? ` (${p.faites} sur ${p.taches})` : ''), p.id, false, p.id === c.actif)));
  $('m-ouvert').hidden = !ouvert; $('m-filtre').hidden = c.general.length + c.projet.length < 9;
  const taches = garder(c.projet.filter(x => x.genre === 'tache')).sort((a, b) => ORDRE[a.etat] - ORDRE[b.etat] || a.id - b.id);
  $('m-taches').replaceChildren(...(taches.length ? taches.map(ligneInfo) : vide('Aucune tâche. Dites « découpe ce projet en étapes ».')));
  $('m-notes').replaceChildren(...Object.entries(GENRES).slice(1).flatMap(([g, nom]) => {
    const xs = garder(c.projet.filter(x => x.genre === g)); return xs.length ? [el('h3', {textContent: nom}), el('ul', {}, ...xs.map(ligneInfo))] : [];
  }));
  const general = garder(c.general);
  $('souvenirs').replaceChildren(...(general.length ? general.map(ligneInfo) : vide('Dites « retiens que… » pour commencer.')));
  if ($('m-supprimer').dataset.sur !== String(c.actif)) { $('m-supprimer').textContent = 'Supprimer le projet'; delete $('m-supprimer').dataset.sur; }
}
$('m-genre').append(...Object.entries(GENRES).map(([k, v]) => new Option({decision: 'Décision', probleme: 'Problème', solution: 'Solution', idee: 'Idée', document: 'Document', technologie: 'Technologie', fait: 'Note'}[k] || v, k)));
$('m-filtre').oninput = remplirMemoire;
$('m-projet').onchange = () => changer('projet', {id: +$('m-projet').value});
$('f-projet').onsubmit = e => { e.preventDefault(); const nom = $('m-nouveau').value.trim(); if (nom) { $('m-nouveau').value = ''; changer('projet', {nom}); } };
$('f-note').onsubmit = e => { e.preventDefault(); const texte = $('m-texte').value.trim(); if (texte) { $('m-texte').value = ''; changer('info', {texte, genre: $('m-genre').value, projet: carnet.actif}); } };
$('f-souvenir').onsubmit = e => { e.preventDefault(); const texte = $('m-souvenir').value.trim(); if (texte) { $('m-souvenir').value = ''; changer('info', {texte, genre: 'fait', projet: 0}); } };
$('m-renommer').onclick = () => { const o = $('m-renommer').parentElement, avant = [...o.children], p = carnet.projets.find(x => x.id === carnet.actif), c = el('span', {className: 'case'}); o.replaceChildren(c); const remettre = () => o.replaceChildren(...avant);
  corriger(c, p.nom, 'Nom du projet', v => { remettre(); changer('projet', {id: p.id, nom: v}); }); c.firstChild.addEventListener('blur', remettre); };
$('m-supprimer').onclick = () => { // deux clics ; et le journal permet encore de revenir en arrière
  const b = $('m-supprimer');
  if (b.dataset.sur !== String(carnet.actif)) { b.dataset.sur = carnet.actif; b.textContent = 'Cliquez encore pour supprimer'; return; }
  delete b.dataset.sur; changer('supprimer-projet', {id: carnet.actif}).then(() => avis('Projet supprimé. Vous pouvez le restaurer depuis le journal, dans Permissions.'));
};

// ---------- permissions et journal
const NIVEAUX = {internet: {toujours: 'Toujours permettre', demander: 'Demander à chaque fois', jamais: 'Jamais'}, code: {demander: 'Demander à chaque fois', jamais: 'Jamais'}, ecran: {toujours: 'Quand je le demande', demander: 'Demander à chaque fois', jamais: 'Jamais'}, application: {demander: 'Demander', toujours: 'Toujours permettre', jamais: 'Jamais'}, dossier: {interdit: 'Interdit', lecture: 'Lecture', modification: 'Modification'}};
NIVEAUX.mains = NIVEAUX.ecran; NIVEAUX.messages = {demander: 'Demander avant d’envoyer', permanent: 'Accès permanent'};
const GENERALES = ['internet', 'ecran', 'mains', 'messages', 'code'];
// L'accès permanent : l'allumer demande un clic après lecture, le couper est immédiat.
$('b-acces').onclick = () => infos.permanent ? permettre('messages', 'messages', 'demander') : $('acces').showModal();
$('acces-oui').onclick = () => { $('acces').close(); permettre('messages', 'messages', 'permanent').then(() => { if ($('p-mains').value !== 'jamais') return; if ($('permissions').hidden) $('b-permissions').click(); $('info-permissions').textContent = 'La souris et le clavier sont coupés : rallumez-les ci-dessous pour que l’accès permanent serve.'; }); };
$('acces-non').onclick = () => $('acces').close();
function montrerAcces() { const b = $('b-acces'); b.setAttribute('aria-pressed', !!infos.permanent); b.textContent = infos.permanent ? 'Accès permanent allumé' : 'Accès permanent'; }
let tableauVu = '';
async function permettre(genre, nom, niveau) {
  const p = $('info-permissions'); p.className = ''; p.textContent = '';
  try { await api('permettre', {genre, nom, niveau}); } catch (e) { p.className = 'erreur'; p.textContent = e.message; p.scrollIntoView({block: 'nearest'}); tableauVu = ''; }
  await remplirPermissions();
}
async function remplirPermissions() {
  let t; try { t = await api('permissions'); } catch { return; }
  if (JSON.stringify(t) === tableauVu) return;
  tableauVu = JSON.stringify(t);
  const ici = document.activeElement?.dataset.cle; // la liste est refaite : on garde la place au clavier
  for (const [genre, elements] of [['application', t.applications], ['dossier', t.dossiers]]) {
    $(`p-${genre}s`).replaceChildren(...elements.map(x => {
      const li = document.createElement('li'), s = document.createElement('span'), c = document.createElement('select'), b = document.createElement('button');
      s.textContent = genre === 'application' ? x.nom[0].toUpperCase() + x.nom.slice(1) : x.nom;
      c.append(...Object.entries(NIVEAUX[genre]).map(([k, v]) => new Option(v, k, false, k === x.niveau)));
      c.dataset.cle = genre + x.nom; c.setAttribute('aria-label', 'Permission pour ' + x.nom); c.onchange = () => permettre(genre, x.nom, c.value);
      b.textContent = 'Retirer'; b.setAttribute('aria-label', 'Retirer ' + x.nom); b.onclick = () => permettre(genre, x.nom, '');
      li.append(s, c, b); return li;
    }));
  }
  for (const g of GENERALES) $('p-' + g).replaceChildren(...Object.entries(NIVEAUX[g]).map(([k, v]) => new Option(v, k, false, k === t[g])));
  $('refusees').replaceChildren(...t.refusees.map(x => Object.assign(document.createElement('li'), {textContent: x})));
  $('journal').replaceChildren(...(t.journal.length ? t.journal.map(x => {
    const li = document.createElement('li'), s = document.createElement('span'), i = document.createElement('small');
    li.className = /refus|échec/.test(x.etat) ? 'refus' : ''; s.textContent = `${x.action} : ${x.detail}`;
    i.textContent = `${quand(x.quand)}, ${x.par === 'vous' ? 'par vous' : x.etat}`; s.append(i); li.append(s);
    if (x.copie) {
      const b = document.createElement('button'); b.textContent = 'Restaurer';
      b.onclick = async () => {
        const p = $('info-permissions'); p.className = '';
        try { p.textContent = (await api('restaurer', {copie: x.copie})).message; } catch (e) { p.className = 'erreur'; p.textContent = e.message; }
        p.scrollIntoView({block: 'nearest'});
      };
      li.append(b);
    }
    return li;
  }) : [Object.assign(document.createElement('li'), {textContent: 'Rien pour l’instant. Chaque action de Jarvis s’inscrira ici.'})]));
  if (ici) document.querySelector(`[data-cle="${CSS.escape(ici)}"]`)?.focus();
}
async function connaitreApplis() {
  if ($('p-connues').children.length) return;
  try { $('p-connues').append(...(await api('applications')).map(n => new Option(n))); } catch {}
}
for (const g of GENERALES) $('p-' + g).onchange = () => permettre(g, g, $('p-' + g).value);
$('f-application').onsubmit = e => { e.preventDefault(); const n = $('p-nom').value.trim(); if (n) { $('p-nom').value = ''; permettre('application', n, 'demander'); } };
$('p-choisir').onclick = async () => {
  $('p-choisir').disabled = true;
  try { const {dossier} = await api('choisir-dossier', {}); if (dossier) await permettre('dossier', dossier, 'lecture'); } catch {} finally { $('p-choisir').disabled = false; }
};

function remplirReglages() {
  $('prenom').value = infos.prenom; $('limite').value = infos.limite;
  $('publiee').hidden = !infos.publiee;
  if (infos.publiee) { $('numero').textContent = `Version ${infos.publiee.version} du ${new Date(infos.publiee.date).toLocaleDateString('fr')}. ${(infos.publiee.nouveautes || []).join(' ')}`; $('maj-auto').checked = infos.publiee.auto; }
  $('fournisseur').replaceChildren(...infos.fournisseurs.map(f => new Option(f.nom + (f.pret ? ' ✓' : ''), f.id, false, f.id === (infos.fournisseur || 'claude'))));
  changerFournisseur();
}
function changerFournisseur() {
  const f = infos.fournisseurs.find(x => x.id === $('fournisseur').value);
  $('l-cle').hidden = !f.cle; $('cle').value = ''; $('cle').placeholder = f.pret ? 'Clé enregistrée' : 'Collez la clé ici';
  $('retirer').hidden = !f.pret; $('info-cerveau').textContent = ''; $('info-cerveau').className = '';
  $('l-modele').hidden = !f.pret; $('modele').replaceChildren(new Option(infos.modeles[f.id] || '', infos.modeles[f.id] || ''));
}
$('fournisseur').onchange = changerFournisseur;
$('f-cerveau').onsubmit = async e => {
  e.preventDefault(); const id = $('fournisseur').value, p = $('info-cerveau');
  p.className = ''; p.textContent = 'Vérification…';
  try {
    const {dispo} = await api('regler', {fournisseur: id, cle: $('cle').value, modele: $('modele').value});
    await rafraichir(); remplirReglages();
    $('modele').replaceChildren(...dispo.map(m => new Option(m, m, false, m === infos.modeles[id])));
    p.textContent = `Relié. Modèle utilisé : ${infos.modeles[id]}`;
  } catch (x) { p.className = 'erreur'; p.textContent = x.message; }
};
$('modele').onchange = () => $('f-cerveau').requestSubmit();
$('retirer').onclick = async () => { await api('regler', {retirer: $('fournisseur').value}); await rafraichir(); remplirReglages(); };
$('maj-auto').onchange = async e => { await api('regler', {maj_auto: e.target.checked}); await rafraichir(); };
$('f-vous').onsubmit = async e => { e.preventDefault(); await api('regler', {prenom: $('prenom').value, limite: +$('limite').value}); await rafraichir(); $('conso').textContent = 'Enregistré.'; };
$('voix').onchange = () => garder('voix', $('voix').value);
const essayer = v => { if (!demande) dire( // une vraie demande n'est pas couverte par un essai de voix
  'Bonjour. Tous les systèmes sont opérationnels. Que puis-je faire pour vous ?', v); };
$('essai').onclick = () => essayer();
async function remplirVoix() {
  const d = await api('voix'); naturel = d.moteur;
  for (const [genre, id] of [['film', 'film'], ['fr', 'francaises']]) $(id).hidden = !d.voix.some(v => v.genre === genre);
  $('naturelles').hidden = !naturel; $('windows').hidden = naturel; $('effet').checked = d.effet;
  for (const [genre, id] of [['film', 'film'], ['fr', 'francaises'], ['h', 'hommes'], ['f', 'femmes']]) $(id).append(...d.voix.filter(v => v.genre === genre).map(v => {
    const l = document.createElement('label'), i = Object.assign(document.createElement('input'), {type: 'radio', name: 'jarvis-voix', value: v.id, checked: v.id === d.choix});
    l.className = 'voix'; i.onchange = () => { essayer(v.id); api('regler', {voix: v.id}).catch(() => {}); };
    l.append(i, v.nom, Object.assign(document.createElement('small'), {textContent: v.note})); return l;
  }));
}
$('effet').onchange = () => { if (effet) effet.gain.value = $('effet').checked ? .55 : 0; api('regler', {effet: $('effet').checked}).catch(() => {}); essayer(); };
$('b-plein').onclick = () => document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen().catch(() => {});
document.addEventListener('fullscreenchange', () => { $('b-plein').textContent = document.fullscreenElement ? 'Quitter le plein écran' : 'Plein écran'; });

// ---------- le cœur : il suit la voix de Jarvis quand il parle, la vôtre quand il écoute
const calme = matchMedia('(prefers-reduced-motion: reduce)'), spectre = new Float32Array(64);
function mesurer() {
  const a = etat === 'parle' ? (naturel ? sortie : null) : ['ecoute', 'veille'].includes(etat) ? sonde : null;
  spectre.fill(0);
  if (a) {
    const o = new Uint8Array(a.frequencyBinCount); a.getByteFrequencyData(o);
    const hz = a.context.sampleRate / a.fftSize; // 64 bandes, de 80 à 6000 Hz, serrées dans les graves
    for (let i = 0; i < 64; i++) spectre[i] = Math.max(0, o[Math.round(80 * 75 ** (i / 63) / hz)] / 255 - .25) / .75 * (etat === 'veille' ? .4 : 1);
  } else if (etat === 'parle') for (let i = 0; i < 64; i++) spectre[i] = .25 + .2 * Math.sin(performance.now() / 130 + i * .7) * Math.sin(performance.now() / 410 + i);
  return spectre;
}
let dernier = -1e9, scene = null, lueurVue = '';
const placer = () => { scene = $('scene').getBoundingClientRect(); const s = document.documentElement.style; s.setProperty('--cx', scene.x + scene.width / 2 + 'px'); s.setProperty('--cy', scene.y + scene.height / 2 + 'px'); s.setProperty('--d', Math.min(scene.width, scene.height) * 1.25 + 'px'); dernier = -1e9; };
new ResizeObserver(placer).observe($('scene')); addEventListener('resize', placer);
const image = () => requestAnimationFrame(animer);
function animer(t) {
  // Au repos, 12 images par seconde suffisent ; sinon 60 au plus, même sur un écran plus rapide.
  const repos = (etat === 'muet' || etat === 'veille') && t > 3000 && t - bouge > 1500;
  const pas = calme.matches ? 1000 : repos ? 80 : 14;
  if (!scene || t - dernier < pas) return repos || calme.matches ? setTimeout(image, Math.max(0, pas - (t - dernier) - 8)) : image();
  repos || calme.matches ? setTimeout(image, pas - 8) : image();
  dernier = t;
  const fils = [];
  if (innerWidth > 1080) {
    for (const b of document.querySelectorAll('[data-fil]:not([hidden])')) { const r = b.getBoundingClientRect(); fils.push([r.right + 10, r.top + Math.min(r.height / 2, 34)]); }
    const m = etat === 'parle' && [...document.querySelectorAll('.jarvis')].at(-1), e = $('echange').getBoundingClientRect();
    if (m) { const r = m.getBoundingClientRect(); fils.push([e.left - 12, Math.max(e.top + 50, Math.min(e.bottom - 10, r.top + 14))]); }
  }
  const v = Coeur(t, {etat, spectre: mesurer(), rappels: infos.rappels.map(r => new Date(r.quand)), date: new Date(), fils, calme: calme.matches,
    x: scene.x + scene.width / 2, y: scene.y + scene.height / 2, taille: Math.min(scene.width - 50, scene.height - 34)});
  const lueur = `rgb(${v.c.map(x => Math.round(x * 42) * 5).join(' ')})`; // repeindre le halo coûte cher : seulement s'il change
  if (lueur !== lueurVue) $('halo').style.setProperty('--lueur', lueurVue = lueur);
  $('halo').style.opacity = Math.min(1, v.eclat * .55 + v.force * .7).toFixed(2);
}
image();
const horloge = () => {
  const d = new Date(), h = d.toLocaleTimeString('fr-FR', {hour: '2-digit', minute: '2-digit'});
  if (h === $('heure').textContent) return;
  $('heure').textContent = h; $('date').textContent = d.toLocaleDateString('fr-FR', {weekday: 'long', day: 'numeric', month: 'long'});
};
horloge(); setInterval(horloge, 1000);
let pcVu = '';
async function regarderPC() {
  if (document.hidden) return;
  let m; try { m = await api('machine'); } catch { return; }
  if (JSON.stringify(m) === pcVu) return; pcVu = JSON.stringify(m);
  const lignes = [['processeur', 'Processeur'], ['memoire', 'Mémoire vive'], ['graphique', 'Carte graphique'], ['disque', 'Disque']].filter(([k]) => m[k] !== undefined);
  $('bloc-machine').hidden = !lignes.length;
  $('machine').replaceChildren(...lignes.map(([k, nom]) => {
    const d = document.createElement('div'), dt = document.createElement('dt'), dd = document.createElement('dd'), i = document.createElement('i');
    dt.textContent = nom; dd.textContent = k === 'disque' ? `${m.libre} Go libres` : `${m[k]} %` + (k === 'graphique' ? `, ${m.degres} °C` : '');
    i.style.setProperty('--part', m[k] + '%'); d.append(dt, dd, i); return d;
  }));
}
regarderPC(); setInterval(regarderPC, 5000);

// ---------- rappels arrivés à l'heure (on attend que Jarvis soit libre)
let sonnerie = false;
async function verifierRappels() {
  if (retrait || sonnerie || demande || phrase || encours || (voixLa && etat === 'ecoute') || etat === 'pense' || etat === 'parle' || !(infos.sonne || infos.annonce)) return;
  sonnerie = true;
  try {
    if (infos.sonne) for (const r of await api('echus', {})) { ajouter('Rappel : ' + r.texte, 'jarvis'); await dire('Rappel : ' + r.texte); }
    if (infos.annonce) for (const t of await api('annonces', {})) { ajouter(t, 'jarvis'); await dire(t); } // ce que l'atelier veut vous dire
  }
  catch {} finally { sonnerie = false; }
}
// Jarvis prévient la page quand quelque chose change : elle n'a plus rien à demander en boucle.
function suivre() {
  const s = new EventSource('/api/suivre');
  s.onmessage = e => { if (horsLigne) { horsLigne = false; passer(etat); } montrerEtat(JSON.parse(e.data)); verifierRappels(); };
  s.onerror = () => { horsLigne = true; $('statut').textContent = 'Jarvis est arrêté'; if (s.readyState === 2) setTimeout(suivre, 5000); };
}
let horsLigne = false;

(async () => {
  prendreLaMain();
  await rafraichir().catch(() => {}); suivre();
  await remplirVoix().catch(() => {});
  if (!$('echange').children.length) await montrerConversation();
  if (!infos.fournisseur) { ajouter('Bonjour. Donnez-moi un cerveau : ouvrez les réglages et collez une clé.', 'jarvis'); $('b-reglages').click(); }
})();
