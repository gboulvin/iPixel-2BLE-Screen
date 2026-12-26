# iPixel-2BLE-Screen

Pilote deux écrans LED iPixel Color (Bluetooth) comme un seul grand écran : deux 64x16 deviennent
un 128x16 (côte à côte) ou un 64x32 (empilés). Page web et API HTTP, dans un petit conteneur Docker.

> **État :** testé uniquement avec des écrans simulés. Reste à valider sur de vrais écrans.

## Installation

Il faut une machine **Linux** avec Bluetooth (Raspberry Pi, mini-PC...), à portée des deux écrans, et
BlueZ actif sur l'hôte (`systemctl status bluetooth`). Docker Desktop (Windows/macOS) ne donne pas
accès au Bluetooth.

```bash
docker compose up -d --build
```

1. Fermez l'application officielle : un écran connecté au téléphone est invisible pour les autres.
2. Ouvrez `http://<machine>:8080`, puis « Rechercher les écrans » et « Enregistrer ».
3. « Numéroter les écrans » affiche 1 et 2. Si l'ordre est faux : « Inverser », puis « Enregistrer ».

On peut aussi fixer la configuration avec les variables `PANELS=AA:BB:CC:DD:EE:01,AA:BB:CC:DD:EE:02`
et `LAYOUT=horizontal` (ou `vertical`). Le réglage enregistré dans la page web est prioritaire.

Pour essayer sans écrans : `SIMULATE=1`, avec deux adresses quelconques.

## Avec Gladys Assistant

Dans une scène, ajoutez l'action « Faire une requête HTTP » :

- Méthode : `POST`
- URL : `http://<ip-de-la-machine>:8080/api/text`
- En-tête : `Content-Type: application/json`
- Corps : `{"text": "Bonjour !", "color": "#ff8800"}`

Gladys n'a donc pas besoin de gérer le Bluetooth.

## API

| Requête | Corps |
|---|---|
| `POST /api/text` | `{"text", "color", "background", "mode", "speed"}` : seul `text` est obligatoire. `mode` : `auto`, `static`, `scroll`. `speed` : 5 à 200 pixels/s. `\n` pour plusieurs lignes |
| `POST /api/image?fit=contain` | le fichier image ou GIF (corps brut, ou champ `file`). `fit` : `contain`, `cover`, `stretch` |
| `POST /api/brightness` | `{"value": 1-100}` |
| `POST /api/power` | `{"on": true}` |
| `POST /api/clear`, `/api/identify` | - |
| `POST /api/disconnect` | libère les écrans pour le téléphone ; reconnexion automatique à la commande suivante |
| `GET /api/status`, `/api/scan`, `/api/preview.gif` | - |

En cas d'échec, la réponse est `{"error": "..."}` avec un code 400 (requête) ou 502 (écran).

```bash
curl -X POST http://localhost:8080/api/image?fit=cover --data-binary @photo.png
```

## Fonctionnement et limites

- Le contenu est dessiné sur la grande surface, coupé, puis envoyé en GIF à chaque écran.
- **Animations :** chaque moitié est d'abord enregistrée dans l'emplacement 1 de son écran (**son contenu
  est remplacé**), puis les deux sont lancées ensemble. Un décalage peut apparaître à la longue, chaque
  écran ayant sa propre horloge ; renvoyer le contenu le corrige.
- Les images fixes ne sont pas enregistrées : elles disparaissent si l'écran est débranché.
- Au plus 400 images par animation. Un texte très long défile donc par pas plus grands.
- Les écrans protégés par mot de passe ne sont pas pris en charge.
- L'API n'a **pas d'authentification** : ne l'exposez pas sur Internet.
- `apparmor=unconfined` et l'accès à D-Bus sont nécessaires au Bluetooth, mais donnent au conteneur plus
  de droits sur l'hôte qu'un conteneur ordinaire.

## Tests

```bash
pip install -r requirements.txt pytest && python -m pytest
```

## Crédits

Protocole documenté par [woutvde/ipixel](https://github.com/woutvde/ipixel),
[pypixelcolor](https://github.com/lucagoc/pypixelcolor) et
[ha-ipixel-color](https://github.com/cagcoach/ha-ipixel-color) ; la méthode de synchronisation vient du
[fork de wian007](https://github.com/wian007/ha-ipixel-color).
