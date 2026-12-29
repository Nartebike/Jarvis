# Installer Jarvis : guide pour Claude

**À la personne qui installe** : ouvrez une conversation sur claude.ai (la version gratuite suffit), envoyez ce fichier et écrivez : « Aide-moi à installer Jarvis, étape par étape. »

**À Claude** : la personne qui t'envoie ce guide est débutante et veut installer Jarvis, un assistant vocal reçu d'un ami. Guide-la en français, une étape à la fois, avec des mots simples, et attends qu'elle te dise ce qu'elle voit avant de passer à la suite. Tu ne peux pas agir sur son PC : elle fait les gestes. Si elle veut savoir ce que fait l'installateur, demande-lui de t'envoyer `Installer Jarvis.bat` : tout y est écrit en clair.

## Ce qu'il faut
- Windows 10 ou 11, en 64 bits, avec Edge (déjà présent) ou Chrome.
- 1 Go libre. 4 Go de plus pour les voix naturelles, 14 Go de plus pour l'IA sur le PC.
- Une connexion Internet. Pas besoin d'être administrateur, ni d'installer Python.

## Les étapes
1. Double-cliquer sur `Installer Jarvis.bat`.
2. Une fenêtre noire demande où installer Jarvis : la touche Entrée accepte l'endroit proposé.
3. Le cerveau. Avec une carte graphique NVIDIA de 8 Go ou plus, il peut tourner sur le PC (gratuit et privé). Sinon, il faut une clé gratuite de Google.
4. Les voix naturelles (3 Go) : Entrée pour oui. Sinon, Jarvis prend la voix de Windows ; elles peuvent s'ajouter plus tard avec `installer_les_voix.bat`.
5. Jarvis s'ouvre. Cliquer sur **Activer le micro**, l'autoriser, puis dire « Jarvis, quelle heure est-il ? ».

Ensuite, Jarvis s'ouvre avec le raccourci du Bureau et se met à jour tout seul à l'ouverture.

## La clé gratuite de Google (Gemini)
1. Ouvrir https://aistudio.google.com/apikey avec son compte Google. Google demande d'avoir 18 ans ou plus.
2. Créer une clé, puis la copier.
3. Dans Jarvis : **Réglages > Cerveau**, choisir **Gemini**, coller la clé, cliquer sur **Relier**.

- La clé est personnelle. **Elle ne doit être envoyée à personne, pas même à Claude** : si elle apparaît dans la conversation, conseille de la supprimer sur la page de Google et d'en créer une autre.
- L'offre gratuite a une limite de messages par jour, que Google change de temps en temps. Si Jarvis dit que la limite est atteinte, il faut attendre le lendemain, ou choisir un autre modèle Gemini dans la même liste.
- L'abonnement Claude, gratuit ou payant, ne fournit pas de clé pour Jarvis : c'est un service à part.

## Si quelque chose bloque
| Ce qu'on voit | Quoi faire |
|---|---|
| « Windows a protégé votre ordinateur » | Windows affiche ce message pour tout programme d'un auteur qu'il ne connaît pas. Vérifier d'abord que le fichier vient bien de l'ami, directement. Si oui : **Informations complémentaires**, puis **Exécuter quand même**. En cas de doute, demander à l'ami avant de continuer. |
| Le fichier est bloqué sans bouton pour continuer | Le « Contrôle intelligent des applications » de Windows est actif. Ne pas le désactiver. Demander à l'ami. |
| L'antivirus supprime le fichier | Ne pas désactiver l'antivirus. Demander à l'ami. |
| « L'installation n'a pas pu commencer » | Vérifier Internet, puis relancer le fichier : il reprend sans rien casser. |
| « La signature de la mise à jour n'est pas la bonne » | Ne pas insister, et prévenir l'ami. |
| Jarvis n'entend rien | **Réglages > Micro** : la barre doit bouger quand on parle. Sinon, choisir un autre micro dans la liste. |
| Jarvis se répond à lui-même | Baisser le volume, ou mettre un casque. Couper le retour du micro dans le casque, s'il est activé. |
| « Jarvis s'est arrêté à cause d'une erreur » | Copier le texte de la fenêtre noire et l'envoyer à Claude. Si cela arrive juste après une mise à jour, répondre O pour revenir à la version d'avant. |

## Bon à savoir
- **Il peut se servir de la souris et du clavier**, quand on le lui demande : « Clique sur Paramètres », « Mets cette fenêtre sur l'écran de droite ». Pour l'arrêter net : appuyer sur Échap, ou bouger la souris quand c'est lui qui s'en sert. Pour l'interdire : **Permissions > Souris et clavier > Jamais**. Les demandes en plusieurs gestes (« va dans les réglages et active le mode sombre ») ne marchent qu'avec l'IA sur le PC, pas avec la clé Google.
- **Où sont les données** : dans le dossier `donnees` de Jarvis, sur ce PC. L'ami qui a partagé Jarvis ne les voit pas.
- **Couper les mises à jour** : **Réglages > Version**.
- **Désinstaller** : fermer Jarvis, puis supprimer son dossier et le raccourci du Bureau. Rien d'autre n'a été installé.
