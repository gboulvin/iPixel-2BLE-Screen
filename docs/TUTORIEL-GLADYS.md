# [Tuto] Des écrans LED iPixel pilotés par vos scènes Gladys

![Démonstration](https://raw.githubusercontent.com/gboulvin/iPixel-2BLE-Screen/main/docs/images/demo.gif)

Les petits écrans LED Bluetooth « iPixel Color » sont bon marché, mais leur application a deux limites : elle ne
sait pas réunir deux écrans 64x16, et elle ne se connecte à aucune domotique.

**iPixel-2BLE-Screen** règle les deux. C'est un petit conteneur Docker, libre (licence MIT), qui :

- pilote un ou deux écrans en Bluetooth, réunis en un seul (128x16 côte à côte, 64x32 empilés) ou séparément ;
- propose une page web pour envoyer textes, emojis, effets, images et GIF ;
- offre une API HTTP, donc **utilisable depuis n'importe quelle scène Gladys**, sans intégration à installer.

> Les animations de ce tutoriel sont des simulations du rendu. Les captures de Gladys viennent d'une vraie
> instance (v5.3.8).

**Sommaire :** 1. Matériel · 2. Installation · 3. Première scène · 4. Exemples · 5. Aller plus loin · 6. Dépannage

## 1. Ce qu'il faut

- Un ou deux écrans compatibles avec l'application iPixel Color. Leur nom Bluetooth commence par `LED_BLE_`.
  Le projet a été essayé sur deux écrans 64x16 ; les autres tailles sont reconnues, mais pas testées.
- Une machine **Linux** avec Bluetooth et Docker, à portée des écrans. Ce peut être celle de Gladys. Docker
  Desktop (Windows, macOS) ne donne pas accès au Bluetooth.

## 2. Installation

**Installez BlueZ**, le service Bluetooth de Linux, s'il manque (Debian, Ubuntu, Raspberry Pi OS) :

```bash
sudo apt update && sudo apt install -y bluez git
```

```bash
sudo systemctl enable --now bluetooth
```

**Récupérez le projet et démarrez-le :**

```bash
git clone https://github.com/gboulvin/iPixel-2BLE-Screen
```

```bash
cd iPixel-2BLE-Screen && docker compose up -d --build
```

**Déclarez vos écrans :**

1. Fermez l'application iPixel sur le téléphone : un écran déjà connecté est introuvable.
2. Ouvrez `http://<ip-de-la-machine>:8080`.
3. En bas de la page, cliquez sur « Rechercher les écrans », choisissez la disposition, puis « Enregistrer ».
4. « Numéroter les écrans » affiche 1 et 2. Si l'ordre est faux : « Inverser », puis « Enregistrer ».

Vous pouvez déjà jouer avec les effets et les 35 modèles :

![Page web](https://raw.githubusercontent.com/gboulvin/iPixel-2BLE-Screen/main/docs/images/page-web.png)

## 3. Première scène Gladys

Créez une scène, ajoutez l'action **« Faire une requête HTTP »** et remplissez :

| Champ | Valeur |
|---|---|
| Méthode | `POST` |
| URL | `http://localhost:8080/api/template` |
| Headers | `Content-Type` : `application/json` |
| Body | `{"name": "sonnette"}` |

Cliquez sur **« Essayer »** : l'écran s'anime et Gladys affiche la réponse.

![Requête HTTP dans Gladys](https://raw.githubusercontent.com/gboulvin/iPixel-2BLE-Screen/main/docs/images/gladys-requete.png)

`localhost` convient si l'appli tourne sur la même machine que Gladys. Sinon, mettez l'adresse IP de l'autre
machine.

## 4. Exemples

### 🔔 Quelqu'un sonne

![Sonnette](https://raw.githubusercontent.com/gboulvin/iPixel-2BLE-Screen/main/docs/images/sonnette.gif)

- **Déclencheur :** « Changement d'état de l'appareil », avec votre sonnette ou bouton
- **Action 1 :** la requête ci-dessus
- **Action 2 :** « Attendre » 15 secondes
- **Action 3 :** requête `POST` vers `http://localhost:8080/api/clear`, sans body, pour effacer

### 🌡️ Température intérieure et extérieure, une par écran

![Températures](https://raw.githubusercontent.com/gboulvin/iPixel-2BLE-Screen/main/docs/images/temperatures.png)

- **Déclencheur :** « Déclenchement programmé », toutes les 10 minutes
- **Étape 1 :** deux actions « Récupérer le dernier état », une par thermomètre
- **Étape 2 :** deux requêtes `POST` vers `http://localhost:8080/api/text`

```json
{"text": "🏠 21.3°", "color": "#ffb040", "screen": 1}
```

```json
{"text": "🌳 4.6°", "color": "#60c0ff", "screen": 2}
```

À la place de `21.3` et `4.6`, tapez `{{` et choisissez le thermomètre dans la liste :

![Scène Températures](https://raw.githubusercontent.com/gboulvin/iPixel-2BLE-Screen/main/docs/images/gladys-temperatures.png)

`screen` choisit l'écran. Sans lui, le contenu s'étend sur les deux.

Astuce : à la fin de la scène « sonnette », remplacez l'effacement par l'action « Démarrer la scène » et
choisissez celle-ci. Les températures reviennent aussitôt.

### 🗑️ Les poubelles, le lundi à 19 h

![Poubelles](https://raw.githubusercontent.com/gboulvin/iPixel-2BLE-Screen/main/docs/images/poubelles.gif)

- **Déclencheur :** « Déclenchement programmé », chaque lundi à 19:00
- **Action :** requête vers `/api/template`

```json
{"name": "poubelles"}
```

### 📅 Le prochain rendez-vous

![Calendrier](https://raw.githubusercontent.com/gboulvin/iPixel-2BLE-Screen/main/docs/images/calendrier.gif)

- **Déclencheur :** « Un évènement dans le calendrier arrive », 30 minutes avant
- **Action :** requête vers `/api/text`, en remplaçant `Dentiste` par la variable « Nom de l'évènement »

```json
{"text": "📅 [#ffa020]Dentiste[/] dans 30 min", "mode": "scroll"}
```

Les balises `[couleur]...[/]` colorent une partie du texte. Attention : si la variable contient un guillemet `"`,
le JSON devient invalide et rien ne s'affiche.

### 🌙 Luminosité réduite la nuit

- **Déclencheur :** « A chaque coucher de soleil »
- **Action :** requête vers `/api/brightness`

```json
{"value": 10}
```

Faites la scène inverse au lever du soleil, avec par exemple `{"value": 60}`.

### Autres idées

Colis livré, lessive finie (`{"name": "lessive"}`), alarme armée, alerte météo, message de bienvenue au retour à la
maison, anniversaires...

## 5. Aller plus loin

Tout se combine : mouvement, effet, couleurs, fond animé, bordure.

![Effets](https://raw.githubusercontent.com/gboulvin/iPixel-2BLE-Screen/main/docs/images/effets.gif)

```json
{"text": "🎃 BOUH ! 👻", "color": "#ff8000", "scene": "fire"}
```

```json
{"text": "Bienvenue !", "effect": "wave", "fill": "rainbow"}
```

Un modèle peut aussi recevoir votre texte :

```json
{"name": "colis", "text": "📦 Colis de Léa"}
```

**Vos images et GIF :** ajoutez-les à la bibliothèque dans la page web, sous le nom `chat` par exemple, puis
affichez-les avec un `POST` sans body vers `http://localhost:8080/api/library/chat/show`.

Toutes les options sont dans la [documentation de l'API](https://github.com/gboulvin/iPixel-2BLE-Screen/blob/main/docs/API.md).

## 6. Dépannage

| Problème | Solution |
|---|---|
| `The name org.bluez was not provided` | BlueZ manque ou est arrêté : voir le début de l'installation |
| Aucun écran trouvé | Fermez l'application du téléphone, rapprochez la machine des écrans, vérifiez leur alimentation |
| Bluetooth instable sur la machine de Gladys | L'intégration Bluetooth de Gladys peut se disputer l'adaptateur : essayez de la désactiver |
| « Essayer » affiche une erreur dans Gladys | Gladys attend 20 secondes au plus. Un long texte animé ou une première connexion peut dépasser ce délai ; l'envoi continue quand même |
| Le port 8080 est déjà pris | Dans `docker-compose.yml`, remplacez `"8080:8080"` par `"8090:8080"`, et utilisez 8090 dans les URL |
| Autre chose | `docker compose logs --tail 50` dans le dossier du projet |

**Mettre à jour :**

```bash
git pull && docker compose up -d --build
```

**Bon à savoir**

- L'API n'a pas de mot de passe : gardez-la sur votre réseau local.
- Pour accéder au Bluetooth, le conteneur a plus de droits que d'habitude sur la machine (accès à D-Bus,
  AppArmor désactivé).
- Les animations utilisent l'emplacement mémoire 1 de chaque écran et remplacent son contenu.

## Liens

- [Code source et signalement de problèmes](https://github.com/gboulvin/iPixel-2BLE-Screen)
- Le protocole Bluetooth a été documenté par [woutvde/ipixel](https://github.com/woutvde/ipixel),
  [pypixelcolor](https://github.com/lucagoc/pypixelcolor) et
  [ha-ipixel-color](https://github.com/cagcoach/ha-ipixel-color), et la synchronisation des écrans s'inspire du
  [fork de wian007](https://github.com/wian007/ha-ipixel-color). Merci à eux !

Vos retours, idées de modèles et essais sur d'autres tailles d'écran sont les bienvenus !
