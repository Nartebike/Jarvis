'use strict';
// ---------- atelier : le plan, l'avancement, les vrais résultats, et vos décisions
const PHASES = {'étude': 'Je prépare le plan', plan: 'Le plan attend votre accord', travail: 'Je travaille sur une copie', accord: 'J’attends votre accord pour lancer le code',
  'à valider': 'Terminé : à vous d’accepter ou non', finie: 'Changements acceptés', 'arrêtée': 'Arrêté', 'refusée': 'Changements refusés'};
const ATTEND = ['plan', 'accord', 'à valider'], ACTIVE = ['étude', 'travail', 'accord'];
let mission = null, missionVue = '';
const paragraphe = (t, c = '') => el('p', {textContent: t, className: c});
const enListe = (l, balise = 'ul') => el(balise, {}, ...l.map(x => el('li', {textContent: x})));

async function deciderAtelier(decision, plus = {}) {
  const p = $('info-atelier'); p.className = ''; p.textContent = '';
  try { p.textContent = (await api('atelier', {decision, ...plus})).message; } catch (e) { p.className = 'erreur'; p.textContent = e.message; }
  missionVue = ''; await remplirAtelier();
}
const bouton = (texte, action, classe = '') => el('button', {type: 'button', textContent: texte, className: classe, onclick: async e => { e.target.disabled = true; await action(); e.target.disabled = false; }});
function boutonsDe(m, court) {
  if (m.phase === 'plan') return [bouton('Commencer', () => deciderAtelier('commencer'), 'fort'), bouton('Abandonner', () => deciderAtelier('arreter'))];
  if (m.phase === 'accord') return [bouton('Oui', () => deciderAtelier('autoriser'), 'fort'), court ? null : bouton('Oui, pour toute cette mission', () => deciderAtelier('autoriser-tout')), bouton('Non', () => deciderAtelier('refuser-execution'))];
  return [];
}

function montrerAtelier() { // le bloc du tableau de bord, à chaque changement d'état
  const m = infos.atelier, visible = m && !['finie', 'arrêtée', 'refusée'].includes(m.phase);
  $('bloc-atelier').hidden = !visible; $('b-atelier').classList.toggle('attend', !!(m && ATTEND.includes(m.phase)));
  if (visible) {
    $('atelier-nom').textContent = m.titre; $('atelier-phase').textContent = PHASES[m.phase] || m.phase; $('atelier-barre').style.setProperty('--part', (m.etape + (m.phase === 'à valider')) / 13 * 100 + '%');
    $('atelier-fait').textContent = m.phase === 'travail' || m.phase === 'étude' ? m.derniere : m.attente?.quoi || '';
    $('atelier-gestes').replaceChildren(...boutonsDe(m, true).filter(Boolean), bouton('Voir', () => { if ($('atelier').hidden) $('b-atelier').click(); }));
  }
  if (!$('atelier').hidden) remplirAtelier();
}

function diffEnCouleurs(texte) {
  return el('pre', {}, ...texte.split('\n').slice(1).map(l => el('span', {className: l[0] === '+' ? 'plus' : l[0] === '-' ? 'moins' : l.startsWith('@@') ? 'repere' : '', textContent: (l || ' ') + '\n'})));
}
function dossierDuChoix() { return api('choisir-dossier', {}).then(r => r.dossier).catch(() => ''); }

async function remplirAtelier() {
  let m; try { m = await api('atelier'); } catch { return; }
  const e = JSON.stringify(m); if (e === missionVue) return;
  const change = !mission || !m || mission.id !== m.id || mission.phase !== m.phase; missionVue = e; mission = m;
  const occupe = m && [...ACTIVE, 'plan', 'à valider'].includes(m.phase);
  $('f-mission').hidden = !!occupe; $('mission').hidden = !m;
  if (!occupe) {
    const choix = $('a-dossier').value; let permis = []; try { permis = (await api('permissions')).dossiers.filter(d => d.niveau !== 'interdit'); } catch {}
    $('a-dossier').replaceChildren(new Option('Nouveau projet', ''), ...permis.map(d => new Option(d.nom + (d.niveau === 'lecture' ? ' (lecture seule)' : ''), d.nom, false, d.nom === choix)));
  }
  if (!m) return;
  const ouverts = new Set([...document.querySelectorAll('#mission details[open]')].map(d => d.dataset.cle)), decoches = new Set([...document.querySelectorAll('#mission input[data-fichier]:not(:checked)')].map(c => c.dataset.fichier));
  const bloc = (cle, titre, ouvert, ...dedans) => { const d = el('details', {open: change ? ouvert : ouverts.has(cle)}, el('summary', {textContent: titre}), ...dedans); d.dataset.cle = cle; return d; };
  const n = [el('h2', {textContent: m.nom || 'Nouvelle mission'}), paragraphe('« ' + m.demande + ' »'), el('p', {className: 'phase ' + (ATTEND.includes(m.phase) ? 'attend' : ''), textContent: PHASES[m.phase] || m.phase})];
  if (ACTIVE.includes(m.phase)) n.push(el('dl', {}, el('div', {}, el('dt', {textContent: m.noms_etapes[m.etape]}), el('dd', {textContent: `étape ${m.etape + 1} sur 13`}), (() => { const i = el('i'); i.style.setProperty('--part', m.etape / 13 * 100 + '%'); return i; })())));
  if (m.phase === 'accord') n.push(paragraphe(`${m.attente.quoi}. Le programme s’exécute dans l’enclos : sans Internet, sans accès à vos fichiers, arrêté au bout d’une minute.`));
  if (m.rapport) n.push(el('p', {className: 'rapport', textContent: m.rapport}));
  const g = boutonsDe(m).filter(Boolean); if (g.length) n.push(el('div', {className: 'rang'}, ...g));
  if (ACTIVE.includes(m.phase)) n.push(el('div', {className: 'rang'}, bouton('Arrêter la mission', () => deciderAtelier('arreter'))));
  const accepter = ou => deciderAtelier('accepter', {fichiers: [...document.querySelectorAll('#mission input[data-fichier]:checked')].map(c => c.dataset.fichier), ou});
  if (m.phase === 'à valider') n.push(el('div', {className: 'rang'}, bouton(m.dossier ? 'Accepter' : 'Accepter et ranger', () => accepter(''), 'fort'),
    m.dossier ? null : bouton('Choisir le dossier', async () => { const d = await dossierDuChoix(); if (d) await accepter(d); }), bouton('Refuser', () => deciderAtelier('refuser'))),
    paragraphe(m.dossier ? 'Vos fichiers actuels seront sauvegardés avant d’être remplacés.' : `Le projet sera rangé dans ${m.defaut}.`));
  if (m.phase === 'finie') n.push(el('div', {className: 'rang'}, bouton('Ouvrir le dossier', () => deciderAtelier('ouvrir')), m.copies.length ? bouton('Revenir en arrière', () => deciderAtelier('annuler')) : null));
  if (m.changements.length) n.push(el('h3', {textContent: 'Changements'}), ...m.changements.map(c => el('div', {className: 'changement'},
    m.phase === 'à valider' ? (() => { const i = el('input', {type: 'checkbox', checked: !decoches.has(c.fichier), ariaLabel: 'Garder ' + c.fichier}); i.dataset.fichier = c.fichier; return i; })() : null,
    bloc('diff ' + c.fichier, `${c.fichier} (${c.genre}, +${c.plus} −${c.moins})`, false, diffEnCouleurs(c.diff)))));
  if (m.essais.length) n.push(bloc('essais', 'Essais lancés', false, ...m.essais.map(x => el('div', {className: 'essai'}, el('p', {className: x.etat === 'réussi' ? 'bon' : 'mauvais',
    textContent: `${x.quoi} : ${x.etat}${x.nombre ? `, ${x.nombre - x.rates} sur ${x.nombre}` : ''} (${x.duree} s)`}), el('pre', {textContent: x.sortie.slice(-4000)})))));
  if (m.plan) n.push(bloc('plan', 'Plan', m.phase === 'plan', paragraphe(m.plan.besoin), m.plan.usage ? paragraphe('Pour s’en servir : ' + m.plan.usage) : null, enListe(m.plan.etapes, 'ol'),
    el('h3', {textContent: 'Fichiers prévus'}), enListe(m.plan.fichiers || []), el('h3', {textContent: 'Ce qui sera testé'}), enListe(m.plan.tests || []), el('h3', {textContent: 'Solutions étudiées'}), enListe(m.plan.solutions || []), paragraphe('Choix : ' + m.plan.choix)));
  if (m.lignes.length) n.push(bloc('lignes', 'Déroulé', ACTIVE.includes(m.phase), el('ul', {className: 'deroule'}, ...m.lignes.slice(-40).map(l => el('li', {className: l.genre || '', textContent: l.texte})))));
  $('mission').replaceChildren(...n.filter(Boolean));
  const d = document.querySelector('.deroule'); if (d) d.scrollTop = d.scrollHeight;
}
$('f-mission').onsubmit = async e => {
  e.preventDefault(); const demande = $('a-demande').value.trim(), p = $('info-atelier'); if (!demande) return;
  p.className = ''; p.textContent = '';
  try { await api('mission', {demande, dossier: $('a-dossier').value}); $('a-demande').value = ''; } catch (x) { p.className = 'erreur'; p.textContent = x.message; }
  remplirAtelier();
};
