'use strict';
// L'oreille de Jarvis : le micro, la reconnaissance vocale de Chrome, et le tour de parole.
const Reco = window.SpeechRecognition || window.webkitSpeechRecognition;
let micro = false, reco, minuterie, echecs = 0;
const REVEIL = /(?:^|[^\p{L}])(?:dis |ok |hey |h[ée] )?(?:djarvis|jarvis|jarvisse|jervis)(?!\p{L})[\s,.!?:]*/iu;
// « Stop » seul, ou presque : « il ne s'arrête jamais » dans une autre conversation ne coupe rien.
const STOP = /^(?:(?:non|oui|ok|mais|bon|allez|jarvis|h[ée])[\s,.!]+)*(?:stop|tais[- ]toi|silence|chut|arr[êe]te(?:[- ]toi)?|ça suffit)(?:[\s,.!]+(?:stop|jarvis|arr[êe]te|toi|de parler|ça|merci|c['’]est bon|s['’]il te pla[iî]t))*[\s.!]*$/iu;

// Le micro choisi dans les réglages, sinon celui de Windows. Le même flux sert à la barre et à l'écoute.
let flux = null, sonde = null, porte = null, source = null, propre = null, essaiMicro = false, dernierSon = 0, averti = false;
let voixLa = false, derniereVoix = 0; // parlez-vous en ce moment ? La porte le sait bien avant que Chrome n'écrive un mot
const piste = () => flux?.getAudioTracks()[0];
// Pendant qu'il parle, Chrome comprend parfois « itstop » ou « service stop » : deux ou trois mots qui finissent par un ordre d'arrêt suffisent.
const arretNet = t => { const m = enMots(t); return m.length <= 3 && /(?:stop|arrete|arretes|tais toi|silence|chut)$/.test(m.join(' ')); };
const nomMicro = l => l.replace(/ \([0-9a-f]{4}:[0-9a-f]{4}\)$/i, '');
// Chrome sait écouter un son préparé par la page ; Edge accepte la demande mais n'a pas pu être vérifié : l'ancienne méthode y reste en secours.
const pilote = (() => { if (!Reco || /Edg\//.test(navigator.userAgent)) return false; try { const r = new Reco(); r.start({}); r.abort(); return false; } catch (e) { return e instanceof TypeError; } })();

async function preparerPorte() {
  if (!son) preparerSon();
  if (son.state !== 'running') son.resume();
  if (porte || !pilote) return;
  try {
    await son.audioWorklet.addModule('/porte.js');
    porte = new AudioWorkletNode(son, 'porte', {numberOfInputs: 2, numberOfOutputs: 1, outputChannelCount: [1], channelCount: 1, channelCountMode: 'explicit'});
    porte.port.onmessage = e => { voixLa = e.data.voix; derniereVoix = Date.now(); if (e.data.sur && etat === 'parle') baisser(); };
    sortie.connect(porte, 0, 1);
    propre = son.createMediaStreamDestination(); porte.connect(propre);
  } catch { porte = null; }
}
async function ouvrirFlux() {
  const voulu = relire('micro'), base = {echoCancellation: true, noiseSuppression: false, autoGainControl: true}; // l'anti-écho du navigateur retire déjà une partie de sa voix
  let f;
  try { f = await navigator.mediaDevices.getUserMedia({audio: voulu ? {...base, deviceId: {exact: voulu}} : base}); }
  catch (e) {
    if (!voulu || !['OverconstrainedError', 'NotFoundError'].includes(e.name)) throw e;
    garder('micro', ''); // micro débranché : on reprend celui de Windows
    f = await navigator.mediaDevices.getUserMedia({audio: base});
  }
  fermerFlux(); flux = f;
  await preparerPorte();
  sonde = son.createAnalyser(); sonde.fftSize = 1024;
  source = son.createMediaStreamSource(f); source.connect(sonde); if (porte) source.connect(porte, 0, 0);
  dernierSon = Date.now(); averti = false; $('info-micro').textContent = ''; $('info-micro').className = '';
  clearTimeout(minuteurJauge); jauge();
  await listerMicros();
}
function fermerFlux() { source?.disconnect(); flux?.getTracks().forEach(t => t.stop()); flux = sonde = source = null; voixLa = false; }
async function listerMicros() {
  if (!navigator.mediaDevices) return;
  const tous = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'audioinput' && d.label);
  const defaut = tous.find(d => d.deviceId === 'default')?.label.replace(/^[^-]+- /, '');
  const vrais = tous.filter(d => !['default', 'communications', ''].includes(d.deviceId)), choisi = relire('micro') || '';
  $('entree').replaceChildren(new Option(defaut ? `Celui de Windows : ${nomMicro(defaut)}` : 'Celui de Windows', ''),
    ...vrais.map(d => new Option(nomMicro(d.label), d.deviceId, false, d.deviceId === choisi)));
}
let minuteurJauge;
function jauge() { // la barre du micro ne travaille que s'il est ouvert, et vite seulement si on la voit
  let v = 0;
  if (sonde) {
    const d = new Float32Array(sonde.fftSize); sonde.getFloatTimeDomainData(d);
    let crete = 0, somme = 0;
    for (const x of d) { crete = Math.max(crete, Math.abs(x)); somme += x * x; }
    v = Math.min(1, Math.max(0, (20 * Math.log10(Math.sqrt(somme / d.length) + 1e-9) + 60) / 50)); // -60 à -10 dB
    if (crete > 1e-4 || son.state !== 'running') { dernierSon = Date.now(); if (averti) { averti = false; $('info-micro').textContent = ''; $('info-micro').className = ''; } }
    else if (!averti && Date.now() - dernierSon > 5000) { // silence parfait : micro coupé ou virtuel
      averti = true;
      const m = `Aucun son n’arrive de « ${nomMicro(piste()?.label || 'ce micro')} ».`;
      $('info-micro').className = 'erreur'; $('info-micro').textContent = m + ' Essayez-en un autre.';
      if (micro && $('reglages').hidden) ajouter(m + ' Choisissez un autre micro dans les réglages.', 'erreur');
    }
  }
  $('niveau').firstElementChild.style.transform = `scaleX(${v})`;
  $('niveau').setAttribute('aria-valuenow', Math.round(v * 100));
  if (sonde) minuteurJauge = setTimeout(jauge, $('reglages').hidden ? 500 : 60);
}
function erreurMicro(e) {
  const m = e.name === 'NotAllowedError' ? 'Le micro est bloqué. Autorisez-le dans le navigateur, puis réessayez.'
    : e.name === 'NotFoundError' ? 'Aucun micro trouvé.' : 'Ce micro ne s’ouvre pas. Il est peut-être pris par une autre application.';
  $('info-micro').className = 'erreur'; $('info-micro').textContent = m;
  return m;
}
async function regarderMicro(oui) { // barre des réglages ; l'écoute, elle, garde son flux
  essaiMicro = oui;
  if (oui && !flux) try { await ouvrirFlux(); } catch (e) { essaiMicro = false; erreurMicro(e); }
  if (!essaiMicro && !micro) fermerFlux();
  $('tester').hidden = !!flux;
}
$('tester').onclick = () => regarderMicro(true);
$('entree').onchange = async () => {
  garder('micro', $('entree').value);
  try { await ouvrirFlux(); $('tester').hidden = true; } catch (e) { const m = erreurMicro(e); if (micro) { couperMicro(); ajouter(m, 'erreur'); } return; }
  if (micro) try { reco.abort(); } catch {} // repart aussitôt avec le nouveau micro
};
navigator.mediaDevices?.addEventListener('devicechange', () => { listerMicros(); });

// ---------- ne pas s'entendre soi-même
// La porte arrête l'écho. Par sécurité, ce qui est reconnu est aussi comparé avec ce qu'il vient de dire.
let dits = [], sourd = 0; // dits : ses dernières paroles, {mots, fin}
const enMots = t => sansAccent(t).match(/[\p{L}\p{N}]+/gu) || [];
const siens = delai => dits.filter(d => Date.now() - d.fin < delai).flatMap(d => d.mots);
function commun(m, s) { // la plus longue suite de mots de m qui se trouve aussi dans s : [longueur, fin]
  let plus = [0, 0], avant = [];
  m.forEach((x, i) => { const ici = s.map((y, j) => y === x ? (avant[j - 1] || 0) + 1 : 0), n = Math.max(0, ...ici); if (n > plus[0]) plus = [n, i + 1]; avant = ici; });
  return plus;
}
function echo(texte) { // une suite de mots qu'il vient de prononcer, même un peu mal comprise
  const m = enMots(texte), [plus] = commun(m, siens(7000));
  return plus >= 5 || (plus >= 3 && plus >= .75 * m.length && siens(3000).length > 0);
}
function horsEcho(texte) { // ce qui reste de vous quand on retire ce qu'il était en train de dire : « … vos projets stop » → « stop »
  const l = texte.match(/[\p{L}\p{N}]+(?:['’-][\p{L}\p{N}]+)*/gu) || [], m = [], ou = [];
  l.forEach((x, i) => enMots(x).forEach(y => { m.push(y); ou.push(i); }));
  const [n, fin] = commun(m, siens(4000));
  return n >= 2 && fin ? l.slice(ou[fin - 1] + 1).join(' ') : texte;
}
function viderOreille() { // sans la porte : jette ce qui est encore en cours de reconnaissance, puis réécoute
  if (porte) return;
  sourd = Date.now();
  try { reco?.abort(); } catch {}
}

// ---------- le tour de parole
// Chrome rend une phrase dès une seconde de silence, même si vous cherchez vos mots. On assemble donc les morceaux, et on n'envoie que lorsque
// vous avez vraiment fini. Si vous reprenez pendant qu'il réfléchit, la demande repart avec la phrase entière. Rien n'est jeté.
let phrase = '', encours = '', envoi, orale = null, ensuite = '', libre = relire('libre') !== 'non';
const SUSPENS = /(?:^|[\s'’])(?:et|ou|mais|donc|car|puis|que|qui|quoi|dont|de|du|des|d|l|le|la|les|un|une|à|au|aux|pour|avec|sans|dans|sur|sous|chez|par|en|vers|comme|si|quand|parce|comment|pourquoi|je|tu|il|elle|on|nous|vous|j|mon|ma|mes|ton|ta|tes|son|sa|ses|ce|cette|ces|est|suis|veux|voudrais|peux|très|plus|euh|heu|ben|alors|genre)[\s,…]*$/iu;
const oublier = () => { phrase = encours = ''; clearTimeout(envoi); };
function ecouter() { // attend une phrase, puis retourne en veille
  passer('ecoute'); patienter();
}
function patienter() {
  clearTimeout(minuterie);
  minuterie = setTimeout(() => { if (etat !== 'ecoute') return; if (voixLa || phrase || encours) return patienter(); passer('veille'); }, 9000);
}
function assembler(texte, final) {
  clearTimeout(envoi); patienter();
  if (final) { phrase = `${phrase} ${texte}`.trim(); encours = ''; } else encours = texte;
  $('statut').textContent = `${phrase} ${encours}`.trim().slice(-60) || LIBELLES.ecoute;
  const debut = Date.now(), quoi = `${phrase} ${encours}`.trim();
  const juger = () => {
    if (etat !== 'ecoute') return;
    const calme = voixLa ? 0 : Date.now() - (porte ? Math.max(derniereVoix, debut - 1100) : debut - 700), il = SUSPENS.test(quoi) ? 2300 : 1200;
    if (calme < (final ? il : Math.max(il, 1900)) && Date.now() - debut < 6000) return void (envoi = setTimeout(juger, 80)); // vous parlez encore, ou il manque la fin
    oublier();
    if (/^(?:stop|merci(?: jarvis)?|rien|c['’]est bon)[.! ]*$/i.test(quoi) || STOP.test(quoi)) return passer('veille');
    envoyer(quoi, true);
  };
  envoi = setTimeout(juger, 60);
}
function reprendre() { // vous n'aviez pas fini : la demande partie trop tôt est retirée, sa phrase continue
  const debut = orale.texte; orale.bulle?.remove(); arreter(true); phrase = debut; passer('ecoute');
}
function entendre(texte, final) {
  texte = texte.trim(); if (!texte || Date.now() - sourd < 3000) return;
  const vous = horsEcho(texte), sien = mot => siens(4000).includes(enMots(mot)[0]);
  if (confirmation) { // son propre « oui » n'accepte jamais rien à votre place
    const oui = vous.match(/(?:^|[^\p{L}])(oui|vas-y|d['’ ]accord|ok)(?!\p{L})/iu);
    if (STOP.test(vous)) arreter();
    else if (echo(texte)) return;
    else if (final && /(?:^|[^\p{L}])(non|annule|pas)(?!\p{L})/iu.test(vous)) trancher(false);
    else if (final && oui && !sien(oui[1])) trancher(true);
    return;
  }
  if (etat === 'parle') {
    if (orale && commun(enMots(texte), enMots(orale.texte))[0] >= .8 * enMots(texte).length) return; // votre demande, rendue en retard
    if ((STOP.test(vous) || arretNet(vous)) && !sien(enMots(vous).at(-1))) return arreter();
    const noms = [...vous.matchAll(new RegExp(REVEIL.source, 'giu'))], n = noms.at(-1);
    if (n && !siens(4000).includes('jarvis')) { arreter(); ecouter(); const suite = vous.slice(n.index + n[0].length); if (suite) assembler(suite, final); return; }
    if (libre && porte && final && !echo(texte) && enMots(vous).length >= 3) { arreter(); ecouter(); assembler(vous, true); } // une vraie phrase de vous : il se tait et répond
    return;
  }
  if (etat === 'pense') {
    if (STOP.test(vous)) return arreter();
    if (!orale || echo(texte)) return;
    if (commun(enMots(texte), enMots(orale.texte))[0] >= .8 * enMots(texte).length) return; // la même phrase, rendue une seconde fois
    if (!orale.agi && Date.now() - orale.quand < 7000) reprendre();
    else { if (final) ensuite = `${ensuite} ${vous}`.trim(); return; } // il a déjà commencé à agir : ce sera la demande suivante
  }
  if (etat === 'ecoute') {
    const n = [...texte.matchAll(new RegExp(REVEIL.source, 'giu'))].at(-1); // « … vos projets Jarvis, quelle heure est-il » : seule la fin est de vous
    if (n && texte.slice(n.index + n[0].length).trim()) texte = texte.slice(n.index + n[0].length);
    else if (n && !n.index && !phrase) return final ? ecouter() : undefined; // « Jarvis » tout seul
    if (echo(texte)) return;
    return assembler(texte, final);
  }
  if (etat === 'veille') {
    const m = texte.match(REVEIL); if (!m || echo(texte)) return;
    const ordre = texte.slice(m.index + m[0].length).trim();
    if (!ordre) { if (final) ecouter(); else $('statut').textContent = LIBELLES.ecoute; return; }
    if (STOP.test(ordre)) return;
    ecouter(); assembler(ordre, final);
  }
}
let baisse;
function baisser() { // vous parlez en même temps que lui : il baisse la voix, pour vous entendre
  if (!volume) return;
  retenue.gain.setTargetAtTime(.06, son.currentTime, .03); clearTimeout(baisse);
  const remonter = () => { if (voixLa) baisse = setTimeout(remonter, 300); else retenue.gain.setTargetAtTime(1, son.currentTime, .25); };
  baisse = setTimeout(remonter, 1300);
}
function demarrer() {
  reco = new Reco();
  reco.lang = 'fr-FR'; reco.continuous = true; reco.interimResults = true;
  reco.onresult = e => {
    echecs = 0; let fini = '', suite = '';
    for (let i = e.resultIndex; i < e.results.length; i++) { const t = e.results[i][0].transcript; if (e.results[i].isFinal) fini += ' ' + t; else suite += ' ' + t; }
    if (fini.trim()) entendre(fini, true);
    if (suite.trim()) entendre(suite, false);
  };
  reco.onerror = e => {
    if (e.error === 'not-allowed' || e.error === 'service-not-allowed') { couperMicro(); ajouter('Le micro est bloqué. Autorisez-le dans le navigateur, puis réessayez.', 'erreur'); }
    else if (e.error === 'audio-capture') { couperMicro(); ajouter('Aucun micro trouvé.', 'erreur'); }
    else if (e.error === 'network' && ++echecs > 4) { couperMicro(); ajouter('La reconnaissance vocale ne répond pas. Essayez avec Chrome ou Edge, et vérifiez Internet.', 'erreur'); }
  };
  reco.onstart = () => { sourd = 0; };
  reco.onend = () => { if (micro) setTimeout(relancer, 30 + echecs * 1000); };
  relancer();
}
async function relancer() {
  if (!micro) return;
  try {
    if (piste()?.readyState !== 'live') await ouvrirFlux(); // micro débranché entre-temps
    if (micro) reco.start(propre && porte ? propre.stream.getAudioTracks()[0] : piste()); else if (!essaiMicro) fermerFlux();
  } catch (e) {
    if (e.name === 'InvalidStateError') return; // déjà en écoute
    const m = erreurMicro(e); couperMicro(); ajouter(m, 'erreur');
  }
}
function couperMicro() {
  micro = false; clearTimeout(minuterie); oublier(); ensuite = ''; try { reco?.stop(); } catch {}
  $('micro').setAttribute('aria-pressed', 'false'); $('micro-texte').textContent = 'Activer le micro';
  if (etat === 'veille' || etat === 'ecoute') passer('muet');
  if (!essaiMicro) fermerFlux();
}
$('micro').onclick = () => {
  if (!Reco) return ajouter('Ce navigateur ne sait pas écouter. Ouvrez Jarvis avec Chrome ou Edge.', 'erreur');
  if (micro) return couperMicro();
  prendreLaMain(); micro = true; echecs = 0; $('micro').setAttribute('aria-pressed', 'true'); $('micro-texte').textContent = 'Couper le micro';
  if (etat === 'muet') passer('veille');
  demarrer();
};
$('libre').checked = libre; $('libre').onchange = e => { libre = e.target.checked; garder('libre', libre ? 'oui' : 'non'); };
