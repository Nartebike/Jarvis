# Jarvis, version 1

Un assistant personnel qui tourne sur votre PC : il répond à son nom, parle, se souvient et agit.

## Démarrer (Windows)
Un ami vous a envoyé `Installer Jarvis.bat` ? Double-cliquez dessus : il fait tout, Python compris. Les étapes ci-dessous servent à l'installer à la main.

1. Installez Python 3.12 ou plus récent si besoin : https://www.python.org/downloads/
2. Il faut Edge ou Chrome : les autres navigateurs ne savent pas écouter.
3. Décompressez le dossier, puis double-cliquez sur `lancer_jarvis.bat`.
4. Dans **Réglages**, choisissez l'IA, collez la clé, puis cliquez sur **Relier**.
5. Pour les voix naturelles, fermez Jarvis et double-cliquez une fois sur `installer_les_voix.bat` (3 Go, Windows seulement). Sans elles, Jarvis prend les voix de Windows, plus robotiques.
6. Cliquez sur **Activer le micro**, autorisez-le, puis dites « Jarvis, … ».

**Il ne vous entend pas ?** Dans **Réglages > Micro**, la barre doit bouger quand vous parlez. Sinon, choisissez un autre micro dans la liste : cela ne change rien dans Windows.

Sur Mac ou Linux : `python3 jarvis.py`.

## Où créer une clé
| IA | Adresse |
|---|---|
| Claude | https://platform.claude.com |
| ChatGPT | https://platform.openai.com |
| Gemini | https://aistudio.google.com |
| OpenRouter | https://openrouter.ai |
| Ollama | Aucune clé : l'IA tourne sur votre PC (modèle conseillé : `qwen3.5:9b`, carte graphique de 8 Go ou plus) |

Google propose une offre gratuite pour Gemini, limitée en nombre de messages, à partir de 18 ans. Pour les autres, l'usage par clé se paie à part des abonnements Claude et ChatGPT, même gratuits. Fixez aussi une limite de dépense sur le site du fournisseur.

## Phrases à essayer
- « Jarvis, retiens que j'ai entraînement le mardi. »
- « Jarvis, rappelle-moi de sortir les pâtes dans 10 minutes. », « Fais-moi penser à appeler le garage lundi à 9 h. », « Préviens-moi demain à 8 h qu'il faut payer le loyer. »
- « Jarvis, quel temps fait-il à Lyon ? »
- « Jarvis, mets du jazz. »
- « Jarvis, quelle est la dernière version de Python ? » (il cherche, lit les pages et affiche ses sources)
- « Jarvis, résume cette page : … » (collez l'adresse)
- « Jarvis, crée un projet pour notre bot Discord. » puis « Découpe-le en étapes. », « La première étape est terminée. »
- « Jarvis, reprends le projet bot. » ou « Reviens à la conversation générale. »
- « Jarvis, ouvre Discord. » (il demande votre accord : répondez « oui »)
- « Jarvis, regarde mon écran : qu'est-ce qui bloque ? »
- « Jarvis, clique sur Paramètres. », « Déplace cette fenêtre sur l'écran de droite. », « Ouvre Discord et va dans mes paramètres. »
- « Jarvis, corrige mon message. » (dans Discord ou ailleurs : il corrige les fautes sur place, sans envoyer) puis « Remets comme avant. »
- « Jarvis, corrige mon message et envoie-le. », même pendant un jeu (voir **Pendant un jeu**)
- « Jarvis, s'il pleut demain à Lyon, rappelle-moi le parapluie à 8 h. », « En fait, plutôt à 9 h. »
- « Jarvis, combien de jours avant le 14 février ? »
- Glissez des photos dans la fenêtre, puis : « Laquelle est la meilleure ? », « Éclaircis la deuxième. »
- « Jarvis, explique-moi ce projet. » (après avoir ajouté son dossier dans **Permissions**)
- « Jarvis, programme-moi un jeu du pendu. » (il propose un plan et attend votre « oui »)
- « Jarvis, … » ou « Arrête de parler » le coupe pendant qu'il parle. Un « stop » tout seul est parfois mal compris par Chrome. Le bouton **Arrêter** et la touche Échap font pareil.

## Bon à savoir
- **Clés et mémoire** : dans le dossier `.jarvis` de votre compte Windows, ou dans un dossier `donnees` placé à côté de `jarvis-pc` s'il existe. Elles n'iront donc pas sur GitHub.
- **Clés** : chiffrées par Windows. Seul votre compte, sur ce PC, peut les relire ; si vous copiez le dossier ailleurs, il faudra les recoller. Sur Mac et Linux, elles ne sont pas chiffrées.
- **Souvenirs, conversation et journal** : non chiffrés. Ne partagez pas ce dossier.
- **Discussion** : après une réponse, il vous écoute 9 secondes sans que vous redisiez « Jarvis ». Prenez votre temps : une pause ne coupe plus votre phrase, et ce que vous ajoutez pendant qu'il réfléchit compte aussi. Si vous parlez avec d'autres personnes (Discord…), décochez **Réglages > Micro > Discuter sans redire « Jarvis »**.
- **Micro** : tant qu'il est activé, la reconnaissance vocale du navigateur (Microsoft ou Google) reçoit ce qu'il entend, même avant « Jarvis ». Coupez-le quand vous ne vous en servez pas.
- **Messages** : ils sont envoyés à l'IA choisie, avec les souvenirs, le projet ouvert et les rappels. Avec Ollama, ils restent sur votre PC.
- **Voix** : 43 voix au choix dans **Réglages > Voix**. Le groupe « Style Jarvis » contient des voix de majordome français créées pour ce projet ; elles n'imitent aucun acteur. Elles sont calculées sur votre PC ; ce que dit Jarvis n'est pas envoyé en ligne.
- **Rappels** : ils ne sonnent que si Jarvis est ouvert.

## Sa façon de réfléchir
Avec l'IA de ce PC, Jarvis répond d'un trait aux demandes simples. Pour les autres (calcul, condition, plusieurs actions, « en fait », « annule-le »…), il réfléchit d'abord : comptez quelques secondes de plus, et davantage si un jeu occupe la carte graphique.
- **Calculs, heures et dates** : une calculatrice du programme les fait, l'IA ne compte pas de tête.
- **Ce qu'il promet** : s'il dit « je programme un rappel » sans l'avoir fait, le programme le rattrape avant qu'il ne parle. S'il n'y arrive pas, il vous le dit.
- **Les dates** : quand vous dites « lundi à 9 h » ou « demain soir à 8 h », c'est le programme qui compte la date, pas l'IA.
- **Ce qu'il ne sait pas** : si vous ne donnez pas l'heure d'un rappel, il la demande, et votre réponse complète la demande.
- Il peut encore se tromper : vérifiez ce qui compte vraiment.

## Internet
Jarvis cherche quand la réponse a pu changer : prix, actualité, versions, documentation. Il lit trois pages au plus par recherche, les sites officiels d'abord, et le programme affiche les adresses sous la réponse.

- **Où partent vos recherches** : vers [You.com](https://you.com), puis [Firecrawl](https://firecrawl.dev) et Wikipédia en secours. Pas de compte ni de clé, et ni votre nom ni vos souvenirs n'y sont joints. Ces services peuvent garder les mots cherchés : évitez d'y mettre quelque chose de privé.
- **Limites** : environ 100 recherches gratuites par jour. Certains sites refusent d'être lus ; Jarvis respecte ce refus et se contente alors de l'extrait du moteur. Il ne lit pas les PDF. Une petite IA peut mal comprendre une page : pour une décision importante, ouvrez la source.
- **Pages piégées** : une page peut contenir un texte écrit pour commander l'IA. Après avoir lu une page, Jarvis ne fait donc plus rien sans votre accord dans la même demande, même ce que vous avez réglé sur « Toujours ». Il ne peut lire que les pages trouvées par sa recherche ou données par vous, jamais une adresse de votre réseau.
- **Couper Internet** : **Permissions > Internet > Jamais**.

## Mémoire et projets
Tout se règle dans le panneau **Mémoire**, ou à la voix.

- **Projets** : chacun a sa fiche, ses tâches et sa propre conversation. Jarvis ne voit que le projet ouvert et ce qu'il sait de vous ; des autres, il ne connaît que le nom.
- **Vérifié, à confirmer, dépassé** : seul ce que vous avez vraiment dit est « vérifié » ; le programme compare avec vos mots. Ce que Jarvis déduit ou lit sur Internet est « à confirmer ».
- **Effacer** : un oubli ou un projet supprimé se restaure depuis le journal, dans **Permissions**.

## Voir l'écran
« Regarde mon écran » prend **une** capture, au moment où vous le demandez, jamais sans demande. Un voyant s'affiche pendant qu'il regarde.

- **Avec Ollama**, l'image reste sur votre PC. Avec une IA par clé (Claude, ChatGPT, Gemini…), elle est envoyée à ce service.
- **Rien n'est gardé** sur le disque. Si la fenêtre d'un gestionnaire de mots de passe est visible, Jarvis refuse de regarder.
- **Couper** : **Permissions > Écran > Jamais**.
- **Limites** : il lit bien les gros textes et les fenêtres, moins bien les petits caractères.

## Souris, clavier et fenêtres
Jarvis se sert de votre PC sous vos yeux, sur un ou plusieurs écrans : la souris se déplace vraiment, et un voyant orange s'affiche. Rien à installer.

| Vous voulez | Dites |
|---|---|
| Changer d'écran | « Va sur l'écran de droite. », « Reviens sur l'écran principal. » |
| Cliquer | « Clique sur Paramètres. », « Double-clique sur la corbeille. », « Clique sur le bouton en haut à droite. » |
| Écrire | « Tape bonjour dans le champ de recherche. », « Écris bonjour dans Discord. » |
| Défiler, appuyer | « Descends un peu. », « Appuie sur Ctrl S. » |
| Ranger les fenêtres | « Mets cette fenêtre sur l'écran de gauche. », « Agrandis Chrome. », « Ferme cette fenêtre. » |
| Ouvrir au bon endroit | « Ouvre Chrome sur le deuxième écran. » |
| Une demande en plusieurs gestes | « Va dans les réglages et active le mode sombre. » |

- **L'arrêter net** : appuyez sur Échap, ou dites « Arrête de parler ». Quand c'est lui qui déplace la souris ou qui clique, la bouger l'arrête aussi. Pour lire, corriger, traduire ou écrire, votre souris reste à vous : la bouger n'arrête rien.
- **Comment il vise** : il lit d'abord les noms et les places des boutons que Windows décrit, puis regarde l'image si le nom n'y est pas. S'il ne trouve pas, ou s'il hésite entre deux boutons, il ne clique pas et vous le dit.
- **Il vérifie** : après chaque geste, il regarde ce qui a changé. Pour une case ou une option, le programme lit son état dans Windows au lieu de croire l'IA.
- **Il demande votre accord** avant d'envoyer, de publier, de supprimer, d'installer ou d'accepter quelque chose, et avant d'écrire un texte que vous n'avez pas dit. Seule exception, si vous l'allumez : l'**accès permanent** à vos messages (plus bas).
- **Il refuse toujours** : les mots de passe, les cartes bancaires, les boutons de paiement, les terminaux, le gestionnaire des tâches, les gestionnaires de mots de passe et ses propres boutons.
- **Limites** : une demande en plusieurs gestes prend une vingtaine de secondes pour trois clics, s'arrête à 14 gestes ou 4 minutes, et demande l'IA sur ce PC (Ollama). Avec une IA par clé, les ordres directs marchent quand le bouton a un nom. Les logiciels lancés en administrateur ne se laissent pas commander, et il n'écrit jamais de texte dans un jeu.
- **Couper** : **Permissions > Souris et clavier > Jamais**.

## Corriger vos messages
Écrivez dans Discord, dans votre navigateur ou dans le Bloc-notes, puis demandez. Jarvis lit le champ, corrige les fautes sur place, et **n'envoie rien** sauf si vous le dites.

| Vous voulez | Dites |
|---|---|
| Corriger les fautes | « Corrige mon message. », « Corrige les fautes. », « Corrige ce que j'ai écrit sur Discord. » |
| Corriger un seul passage | Sélectionnez-le, puis « Corrige mon message. » |
| Revenir en arrière | « Remets comme avant. » |
| L'entendre | « Lis mon message. » |
| Le traduire | « Traduis mon message en anglais. », « Traduis mon message en anglais et envoie-le. » |
| Le réécrire | « Rends mon message plus poli. » |
| Un texte donné dans la discussion | « Corrige cette phrase : ils ont manger. » (il répond avec la phrase corrigée) |
| Un message Discord déjà envoyé | « Corrige mon dernier message. » |
| Corriger et envoyer | « Corrige mon message et envoie-le. » |
| Envoyer ce qui est écrit | « Envoie-le. » |
| Dicter un message | « Dis-leur que j'arrive dans cinq minutes. », « Écris j'arrive dans cinq minutes dans Discord et envoie. » |
| Dicter en français, écrire en anglais | « Dis-leur en anglais que j'arrive dans cinq minutes. » |

- **Seuls les mots fautifs changent** : les mentions, les liens, les emojis, les nombres et votre style restent. Si l'IA change le sens ou répond au message, le programme refuse et n'y touche pas.
- **Vos messages restent sur ce PC** : c'est l'IA locale qui corrige, même si vous discutez avec une IA par clé. Sans IA locale, Jarvis vous demande avant d'envoyer le texte en ligne.
- **La grammaire** : il connaît les règles qui trompent le plus (a/à, ces/ses/c'est, -er/-é, « les photos que j'ai prises », « elles se sont parlé », « si j'avais »…). Une partie est vérifiée par le programme, pas seulement par l'IA.
- **Les fautes de frappe** : « viocei » devient « voici », « srevuer » devient « serveur ». Les prénoms, les surnoms et les mots qu'il ne connaît pas restent. Il comprend aussi « le pied du cerveau » quand vous parlez de l'IP d'un serveur.
- **La traduction** : il comprend les raccourcis (« tkt », « jpp »), garde les noms, les liens et les nombres, et change l'heure à l'anglaise (« 18h » devient « 6pm »). Sans langue précisée, il traduit en anglais. L'anglais est le mieux essayé.
- **« Dis-leur… » envoie le message** dans la conversation ouverte dans Discord. « Écris… » l'écrit sans l'envoyer. « Dis à Paul… » demande votre accord si ce n'est pas sa conversation qui est ouverte.
- **Relisez quand même** : il se trompe encore quand la phrase peut se lire de deux façons (« ces devoirs » ou « ses devoirs »), ou quand la dictée a écrit un autre mot (« carte mer » pour « carte mère »).
- **Limites** : 4 000 lettres à la fois, et seulement les logiciels qui laissent Windows lire leur texte. Google Docs n'a pas été essayé.

### L'accès permanent
Par défaut, Jarvis demande « d'accord ? » avant d'envoyer un message. Le bouton **Accès permanent**, en haut de la fenêtre, lui permet de ne plus demander.

- **L'allumer** : cliquez sur le bouton, lisez, puis **Allumer**. Le bouton devient orange. Jarvis ne peut pas l'allumer lui-même, même si vous le lui dites.
- **Le couper** : cliquez de nouveau, ou dites « Jarvis, coupe l'accès permanent ». C'est immédiat.
- **Ce qu'il permet** : corriger, écrire et envoyer un message **quand vous le demandez**. « Corrige mon message » tout seul n'envoie jamais.
- **Ce qui demande toujours votre accord** : supprimer, installer, publier, ouvrir une application, envoyer après avoir lu une page web, et écrire à quelqu'un dont la conversation n'est pas ouverte (« dis à Paul… » alors que vous êtes dans #général).
- **Attention** : le message part pour de vrai, et une voix proche de votre micro peut aussi donner un ordre. Coupez-le quand vous n'en avez plus besoin. Tout est noté dans le journal.

### Pendant un jeu
Dites votre phrase sans quitter le jeu. Jarvis lit et corrige le message pendant que vous jouez, attend que vous lâchiez les touches, passe dans Discord moins d'une seconde, puis vous ramène au jeu.

- **Avant de jouer** : allumez l'accès permanent, activez le micro et laissez la bonne conversation ouverte dans Discord.
- **Lâchez les touches un instant** : tant que vous en tenez une, il attend, et vous le dit à voix haute au bout de 4 secondes (45 secondes au plus). Sinon, vos touches s'écriraient dans le message.
- **Bouger la souris ne l'arrête pas**, et Échap reste à votre jeu pendant qu'il prépare le message. Pour l'arrêter, dites « Arrête » ; une fois dans Discord, Échap l'arrête aussi.
- **Les jeux en fenêtre** sont reconnus aussi.
- **Il ne touche jamais au jeu** : rien n'y est écrit ni cliqué.
- **Mode d'affichage** : choisissez « fenêtré sans bordure » dans les options du jeu. En plein écran exclusif, le jeu peut se réduire quand Discord passe devant.

## Photo
Glissez, collez ou choisissez jusqu'à 12 photos, ou autorisez un dossier. Jarvis donne son avis (cadrage, lumière, netteté, horizon), compare, trie et retouche.

- **Vos originaux ne changent jamais** : une retouche s'affiche en avant/après, puis s'enregistre dans une copie. Le tri copie les meilleures dans « Sélection de Jarvis », avec votre accord.
- **Limites** : la netteté, la lumière et l'horizon sont mesurés par le programme ; l'avis sur l'image vient d'une petite IA, qui n'a pas l'œil d'un professionnel. Il ne lit ni les fichiers RAW, ni le format HEIC des iPhone. Il peut vous guider dans Photoshop en regardant l'écran, mais ne le commande pas.

## Atelier
Jarvis comprend un projet existant, ou écrit un petit programme, en 13 étapes : du besoin au compte rendu.

1. Il propose un plan. Rien ne commence sans votre « oui ».
2. Il travaille sur une **copie**. Votre dossier ne change pas.
3. Il demande avant de lancer du code. Ce code tourne dans un enclos de Windows : sans Internet, sans accès à vos fichiers, arrêté au bout d'une minute.
4. Il vous montre les changements, fichier par fichier. Vous acceptez, refusez ou n'en gardez qu'une partie. Les fichiers remplacés sont sauvegardés, et **Revenir en arrière** les remet.

- **Tests** : le compte rendu est écrit par le programme, à partir de ce qui a vraiment été lancé. L'IA ne peut pas annoncer un test réussi qui ne l'est pas. Vos tests d'avant sont relancés tels quels.
- **Couper** : **Permissions > Code > Jamais**. Jarvis écrit alors le code sans le lancer, et vous dit que rien n'a été testé.
- **Limites** : il lance du Python, et du JavaScript si Node est installé. L'IA locale convient aux scripts et aux petits programmes, en deux à cinq minutes ; pour un gros projet, reliez une IA plus puissante. Des tests réussis ne prouvent pas que tout marche : essayez le programme avant de vous y fier.

## Permissions
Chaque action de Jarvis passe par un « gardien » : permission, puis votre accord si l'action est sensible, copie de sauvegarde, action, journal. C'est le programme qui décide, pas l'IA.

- **Applications** : Jarvis demande avant d'en ouvrir une. Vous pouvez choisir « Toujours » ou « Jamais » pour chacune, sauf « Toujours » pour celles qui commandent le PC (PowerShell, terminal…).
- **Dossiers** : tout est interdit, sauf ce que vous ajoutez. Windows, les programmes, les fichiers de clés et les données de Jarvis restent toujours interdits. « Lecture » lui permet d'ouvrir vos photos et vos projets, « Modification » d'y écrire aussi. Dans un projet, il ne lit ni les fichiers de clés ni les `.env`.
- **Accord obligatoire** : supprimer, publier, acheter, envoyer. Sans réponse en 45 secondes, c'est non.
- **Journal** : chaque action, avec un bouton **Restaurer** quand quelque chose a été effacé. Les mots de passe et les clés n'y sont pas écrits.
- **Copies** : dans le dossier `sauvegardes` des données de Jarvis (300 copies ou 3 Go au plus, les plus anciennes partent d'abord). Un souvenir effacé y reste donc un moment ; pour l'effacer vraiment, videz ce dossier. Ces copies sont sur le même disque : elles ne protègent pas d'une panne.
- **Commandes refusées** : une liste de commandes dangereuses n'est jamais lancée. Aucune liste n'est complète : c'est votre accord, demandé à chaque commande, qui protège le mieux.

## Le partager avec des amis
Vous publiez depuis votre PC avec **Publier pour mes amis.bat** ; leur Jarvis se met à jour tout seul à l'ouverture.

- **La première fois** : créez un dépôt public et vide sur [GitHub](https://github.com/new), donnez son adresse, puis envoyez à vos amis les deux fichiers du dossier « À envoyer à mes amis ».
- **Ensuite** : relancez le même fichier après chaque changement et dites en une phrase ce qui est nouveau.
- **Ce qui est publié** : le programme et les voix, visibles par tout le monde. Pas vos données, ni l'historique de vos changements. L'outil cherche votre prénom, votre e-mail et des clés dans les fichiers, et s'arrête s'il en trouve ; il ne peut pas reconnaître toutes les informations privées.
- **Protections** : rien ne part si un test échoue ou sans votre « OUI ». Chaque version est signée avec une clé qui reste sur votre PC ; le Jarvis de vos amis refuse le reste. Ils font tourner ce que vous publiez : relisez vos changements.
- **Votre clé de signature** est dans `donnees`, chiffrée pour votre compte Windows. Si vous changez de PC, il faudra renvoyer l'installateur à vos amis.
- **Chez eux** : une nouvelle version est d'abord essayée à côté. Si elle ne démarre pas, l'ancienne reste. Si elle plante plus tard, la fenêtre noire propose de revenir à la version d'avant. Leurs données et leur `personnalite.txt` ne changent pas ; le reste du programme est remplacé.

## Le modifier
| Quoi | Fichier |
|---|---|
| Son caractère | `personnalite.txt` |
| Ses actions | `noyau/outils.py` |
| Ses limites | `noyau/gardien.py` |
| Sa recherche sur Internet | `noyau/web.py` |
| Sa mémoire et les projets | `noyau/memoire.py` |
| Ses yeux et ses conseils photo | `noyau/ecran.py`, `noyau/photo.py`, `noyau/image.py` |
| Sa correction des messages | `noyau/ecrit.py` (comparer, vérifier, ne toucher qu'aux fautes) |
| Ses calculs | `noyau/calcul.py` |
| Ses mains | `noyau/gestes.py` (comprendre un ordre direct), `noyau/agir.py` (viser, agir, vérifier), `noyau/boutons.py` (lire les boutons), `noyau/mains.py` (souris, clavier, fenêtres, arrêt) |
| Son atelier | `noyau/atelier.py`, `noyau/projet.py` (comprendre un projet), `noyau/enclos.py` (lancer le code enfermé) |
| Les IA | `noyau/cerveaux.py` |
| Le partage et les mises à jour | `partage/` et `noyau/maj.py` |
| Son oreille | `web/oreille.js` (le tour de parole) et `web/porte.js` (ne pas s'entendre lui-même) |
| Ses voix | `noyau/voix.py` (la liste), `voix-francaises/` (les voix françaises) et `noyau/diction.py` (la lecture des nombres et des heures) |
| Son interface | `web/` (l'hologramme est dans `coeur.js`) |

Vérifier que rien n'est cassé : `python -m unittest discover -s tests`

Le code garde son historique (Git) : `git log` montre les versions, `git diff` ce que vous avez changé.

## Crédits
- Voix : [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) de Kyutai (code MIT, modèle CC BY 4.0).
- Enregistrements d'origine : [Kyutai TTS voices](https://huggingface.co/kyutai/tts-voices), dont VCTK et Alba MacKenna (CC BY 4.0), Voice-Zero et dons de voix (CC0).
- Voix « Style Jarvis » : inventées à partir d'une description avec [Qwen3-TTS VoiceDesign](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign) (Apache 2.0).
- « Lecteurs français » : [CML-TTS](https://huggingface.co/datasets/ylacombe/cml-tts) (CC BY 4.0) pour Gustave, Bernard, Étienne, Lucien, Rémi, Philippe, Laurent, Olivier, Julien et Simon (prénoms inventés) ; dons de voix (CC0) pour Fred et Hugo ; enregistrement de Kyutai (CC0) pour Fabien. Préparées avec l'[export ONNX de Pocket TTS](https://huggingface.co/KevinAHM/pocket-tts-onnx) (CC BY 4.0).
- Il est interdit d'utiliser ce modèle pour imiter la voix de quelqu'un sans son accord.
