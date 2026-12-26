# iPixel-2BLE-Screen

![Démonstration (simulation)](docs/images/demo.gif)

Pilote deux écrans LED iPixel Color (Bluetooth) comme un seul grand écran : deux 64x16 deviennent
un 128x16 (côte à côte) ou un 64x32 (empilés). Page web et API HTTP, dans un petit conteneur Docker.

Texte multicolore avec emojis, effets, fonds animés, bordures, images et GIF, galerie de modèles.

## Installation

Il faut une machine **Linux** avec Bluetooth (Raspberry Pi, mini-PC...), à portée des deux écrans, et
BlueZ actif sur l'hôte (`systemctl status bluetooth`). Docker Desktop (Windows/macOS) ne donne pas
accès au Bluetooth.

```bash
docker compose up -d --build
```

La même commande, après `git pull`, installe une mise à jour.

Si la recherche affiche « The name org.bluez was not provided », BlueZ manque sur l'hôte :
`sudo apt install bluez && sudo systemctl enable --now bluetooth`.

1. Fermez l'application officielle : un écran connecté au téléphone est invisible pour les autres.
2. Ouvrez `http://<machine>:8080`, puis « Rechercher les écrans » et « Enregistrer ».
3. « Numéroter les écrans » affiche 1 et 2. Si l'ordre est faux : « Inverser », puis « Enregistrer ».

On peut aussi fixer la configuration avec les variables `PANELS=AA:BB:CC:DD:EE:01,AA:BB:CC:DD:EE:02`
et `LAYOUT=horizontal` (ou `vertical`). Le réglage enregistré dans la page web est prioritaire.

Pour essayer sans écrans : `SIMULATE=1`, avec deux adresses quelconques.

## Avec Gladys Assistant

Tutoriel illustré, avec des exemples de scènes : [docs/TUTORIEL-GLADYS.md](docs/TUTORIEL-GLADYS.md).

Dans une scène, ajoutez l'action « Faire une requête HTTP » :

- Méthode : `POST`
- URL : `http://<ip-de-la-machine>:8080/api/text`
- En-tête : `Content-Type: application/json`
- Corps : `{"text": "Bonjour !", "color": "#ff8800"}`

Gladys n'a donc pas besoin de gérer le Bluetooth. Autres exemples :

| But | URL | Corps |
|---|---|---|
| Afficher un modèle | `/api/template` | `{"name": "sonnette"}` |
| Modèle avec un autre texte | `/api/template` | `{"name": "colis", "text": "📦 Colis de Léa"}` |
| Image de la bibliothèque | `/api/library/chat/show` | - |
| Un seul écran | `/api/text` | `{"text": "21°", "screen": 1}` |
| Texte de deux couleurs | `/api/text` | `{"text": "[red]21°[/] dedans"}` |

## API

Toutes les requêtes et options, avec des exemples : [docs/API.md](docs/API.md).

Pour ajouter un modèle, complétez `app/templates.py`.

## Fonctionnement et limites

- Le contenu est dessiné sur la grande surface, coupé, puis envoyé en GIF à chaque écran.
- **Animations :** chaque moitié est d'abord enregistrée dans l'emplacement 1 de son écran (**son contenu
  est remplacé**), puis les deux sont lancées ensemble. Un décalage peut apparaître à la longue, chaque
  écran ayant sa propre horloge ; renvoyer le contenu le corrige.
- Les images fixes ne sont pas enregistrées : elles disparaissent si l'écran est débranché.
- Les animations pèsent souvent 30 à 150 Ko par écran : comptez quelques secondes d'envoi, davantage si le
  Bluetooth est faible.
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

## Licence

[MIT](LICENSE) : vous pouvez copier, modifier et redistribuer ce code en conservant la mention de copyright.
