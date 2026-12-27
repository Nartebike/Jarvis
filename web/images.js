'use strict';
// ---------- photos déposées, images montrées par Jarvis, voyant de l'écran
const adresse = id => '/api/image/' + id;

function agrandir(id, titre) {
  $('grande').replaceChildren(el('img', {src: adresse(id), alt: titre}), el('p', {textContent: titre}), el('button', {textContent: 'Fermer', onclick: () => $('grande').close()}));
  $('grande').showModal();
}
$('grande').onclick = e => { if (e.target === $('grande') || e.target.tagName === 'IMG') $('grande').close(); };

const vignette = (id, titre) => { const b = el('button', {type: 'button', className: 'vignette', title: titre, onclick: () => agrandir(id, titre)}, el('img', {src: adresse(id), alt: titre}));
  b.firstChild.onerror = () => b.remove(); return b; };

function montrerImage(x) { // ce que Jarvis vient de regarder, ou l'avant et l'après d'une retouche
  const f = el('figure', {className: 'montre'});
  if (x.avant) {
    const cadre = el('div', {className: 'avant-apres'}, el('img', {src: adresse(x.id), alt: 'Après la retouche'}), el('img', {src: adresse(x.avant), alt: 'Avant la retouche'}));
    const curseur = el('input', {type: 'range', min: 0, max: 100, value: 50, ariaLabel: 'Comparer avant et après'});
    curseur.oninput = () => cadre.style.setProperty('--part', curseur.value + '%');
    f.append(cadre, el('div', {className: 'comparer'}, 'Avant', curseur, 'Après'));
  } else f.append(vignette(x.id, x.titre));
  f.append(el('figcaption', {}, x.titre, x.fichier ? el('a', {href: adresse(x.fichier), download: x.titre, textContent: 'Enregistrer la copie'}) : null));
  $('echange').append(f);
  for (const i of f.querySelectorAll('img')) i.onload = () => { $('echange').scrollTop = $('echange').scrollHeight; };
}

const aEnvoyer = () => (infos.photos || []).filter(p => !p.vue);
let plateauVu = '';
function montrerPhotos() { // appelée à chaque changement d'état
  $('regard').hidden = !infos.regarde && !infos.agit;
  $('regard').textContent = infos.agit ? 'Jarvis se sert de votre PC. Échap ou la souris pour l’arrêter' : 'Jarvis regarde votre écran';
  const liste = aEnvoyer(), e = JSON.stringify(liste);
  if (e === plateauVu) return;
  plateauVu = e; $('plateau').hidden = !liste.length;
  $('plateau').replaceChildren(...liste.map(p => el('div', {}, vignette(p.id, p.nom), el('button', {type: 'button', className: 'retirer', textContent: '×', title: 'Retirer', ariaLabel: 'Retirer ' + p.nom,
    onclick: () => api('retirer-photo', {id: p.id}).catch(() => {})}))));
  $('texte').placeholder = liste.length ? 'Que voulez-vous savoir sur ' + (liste.length > 1 ? 'ces photos ?' : 'cette photo ?') : 'Écrivez, ou dites « Jarvis »';
}
function joindrePhotos() { // vos photos restent visibles sous votre question
  const l = aEnvoyer(); if (l.length) $('echange').append(el('div', {className: 'jointes'}, ...l.map(p => vignette(p.id, p.nom))));
}

async function deposer(fichiers) {
  for (const f of [...fichiers].filter(f => f.type.startsWith('image/') || /\.(jpe?g|png|bmp|gif|tiff?)$/i.test(f.name))) {
    $('statut').textContent = 'J’ouvre ' + f.name;
    try {
      const r = await fetch('/api/photo?nom=' + encodeURIComponent(f.name || 'image collée.png'), {method: 'POST', headers: {'content-type': 'application/octet-stream'}, body: f});
      if (!r.ok) throw new Error((await r.json()).erreur);
    } catch (e) { ajouter(`${f.name} : ${e instanceof TypeError ? 'cette photo n’a pas pu être envoyée à Jarvis.' : e.message}`, 'erreur'); }
  }
  $('statut').textContent = LIBELLES[etat]; $('texte').focus();
}
$('b-photo').onclick = () => $('choix-photo').click();
$('choix-photo').onchange = () => { deposer($('choix-photo').files); $('choix-photo').value = ''; };
const apporte = e => [...(e.dataTransfer?.types || [])].includes('Files');
addEventListener('dragover', e => { if (apporte(e)) { e.preventDefault(); document.body.classList.add('depot'); } });
addEventListener('dragleave', e => { if (!e.relatedTarget) document.body.classList.remove('depot'); });
addEventListener('drop', e => { document.body.classList.remove('depot'); if (apporte(e)) { e.preventDefault(); deposer(e.dataTransfer.files); } });
addEventListener('paste', e => { const f = [...(e.clipboardData?.files || [])]; if (f.length) { e.preventDefault(); deposer(f); } });
