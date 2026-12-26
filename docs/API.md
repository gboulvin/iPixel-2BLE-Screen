# API du mur iPixel

Adresse de base : `http://<ip-de-la-machine>:8080`. Les corps de requête sont en JSON, avec l'en-tête
`Content-Type: application/json`. Il n'y a pas de mot de passe : gardez l'API sur votre réseau local.

## L'essentiel

```http
POST /api/text

{"text": "Bonjour !"}
```

Avec curl :

```bash
curl -X POST http://localhost:8080/api/text -H 'Content-Type: application/json' -d '{"text": "Bonjour !"}'
```

Dans une scène Gladys : action « Faire une requête HTTP », méthode `POST`, même URL, même corps.

| Requête | Rôle |
|---|---|
| `POST /api/text` | affiche un texte, avec ses effets |
| `POST /api/template` | affiche un modèle prêt à l'emploi |
| `POST /api/image` | affiche une image ou un GIF envoyé |
| `POST /api/library/<nom>/show` | affiche une image de la bibliothèque |
| `POST /api/brightness`, `/api/power`, `/api/clear` | règle, allume, éteint ou efface |

## Choisir l'écran

Sans précision, le contenu s'étend sur les deux écrans. Avec `screen`, il n'occupe que l'écran indiqué et
l'autre garde ce qu'il affiche. L'écran 1 est celui de gauche (ou du haut).

```http
POST /api/text

{"text": "21°", "screen": 1}
```

```http
POST /api/text

{"text": "4°", "color": "#60c0ff", "screen": 2}
```

`screen` vaut `1`, `2` ou `"all"`. On peut aussi l'écrire dans l'adresse, pour toutes les requêtes
d'affichage et de réglage : `/api/clear?screen=2`.

Deux animations lancées séparément sur chaque écran ne sont pas synchronisées entre elles.

## Couleurs du texte

Une couleur s'écrit `#rrggbb` ou par son nom anglais (`red`, `orange`, `white`...).

**Une seule couleur :**

```http
POST /api/text

{"text": "Bonjour", "color": "#ff8800"}
```

**Par lettre ou groupe de lettres :** une balise `[couleur]` s'applique jusqu'à la suivante, et `[/]` revient à
la couleur normale.

```http
POST /api/text

{"text": "[red]Rou[/]ge et [#30c0ff]bleu", "color": "white"}
```

**Automatiquement**, avec `fill` :

| `fill` | Résultat |
|---|---|
| `solid` | une couleur, celle de `color` (par défaut) |
| `letters` | les couleurs de `colors`, une par lettre, en boucle |
| `gradient` | dégradé entre les couleurs de `colors` |
| `rainbow` | arc-en-ciel qui défile |

`colors` contient 2 à 8 couleurs ; sans lui, une palette vive est utilisée. Les balises et les emojis gardent
leurs couleurs dans tous les cas.

```http
POST /api/text

{"text": "Joyeux Noël", "fill": "letters", "colors": ["#ff3030", "#30ff50"]}
```

## Fond et bordure

`background` fixe une couleur unie. `scene` met un fond animé : `fire`, `matrix`, `plasma`, `rainbow`, `stars`,
`snow`, `rain`, `confetti` ou `fireworks`. Avec une `scene`, le texte est facultatif.

```http
POST /api/text

{"text": "Alerte", "color": "white", "background": "#a00000"}
```

```http
POST /api/text

{"text": "Bonne nuit", "scene": "stars"}
```

`border` ajoute un cadre : `none`, `solid`, `chase` (chenillard) ou `rainbow`. Sa couleur est `border_color`.

```http
POST /api/text

{"text": "Ouvert", "color": "#30ff50", "border": "chase", "border_color": "#30ff50"}
```

## Mouvements et effets

`mode` règle le déplacement et `effect` l'effet ; les deux se combinent.

| `mode` | Résultat |
|---|---|
| `auto` | fixe, ou défile vers la gauche si le texte est trop long (par défaut) |
| `static` | fixe et centré |
| `scroll`, `scroll_right` | défile vers la gauche, vers la droite |
| `up`, `down` | défile vers le haut, vers le bas |

| `effect` | Résultat |
|---|---|
| `none` | aucun (par défaut) |
| `blink` | clignote |
| `breathe` | varie doucement en intensité |
| `wave` | ondule |
| `typewriter` | les lettres apparaissent une à une ; `mode` est alors ignoré |

`speed` va de 5 à 200 pixels par seconde (40 par défaut) et règle le défilement et la machine à écrire.

```http
POST /api/text

{"text": "🔥 Promotion", "fill": "gradient", "colors": ["#ffe000", "#ff2000"], "mode": "scroll", "effect": "wave", "speed": 60}
```

## Toutes les options de `/api/text`

| Option | Par défaut | Valeurs |
|---|---|---|
| `text` | - | 300 caractères au plus ; emojis acceptés ; `\n` pour aller à la ligne |
| `screen` | `"all"` | `1`, `2`, `"all"` |
| `color` | `#ffffff` | couleur |
| `fill` | `solid` | `solid`, `letters`, `gradient`, `rainbow` |
| `colors` | palette vive | liste de 2 à 8 couleurs |
| `background` | `#000000` | couleur |
| `scene` | - | fond animé |
| `border` | `none` | `none`, `solid`, `chase`, `rainbow` |
| `border_color` | `#ffffff` | couleur |
| `mode` | `auto` | `auto`, `static`, `scroll`, `scroll_right`, `up`, `down` |
| `effect` | `none` | `none`, `blink`, `breathe`, `wave`, `typewriter` |
| `speed` | `40` | 5 à 200 |
| `image` | - | nom d'une image de la bibliothèque, placée à gauche du texte |

## Modèles

```http
POST /api/template

{"name": "sonnette"}
```

Toute option de `/api/text` peut remplacer celle du modèle :

```http
POST /api/template

{"name": "colis", "text": "📦 Colis de Léa", "color": "#ffffff", "screen": 2}
```

| Catégorie | Noms |
|---|---|
| Messages | `bienvenue`, `bonjour`, `bonne-nuit`, `merci`, `bravo` |
| Panneaux | `ouvert`, `ferme`, `promo`, `pause`, `reunion`, `silence`, `on-air`, `attention` |
| Maison | `sonnette`, `courrier`, `colis`, `poubelles`, `lessive`, `a-table` |
| Météo | `soleil`, `pluie`, `neige`, `canicule` |
| Fêtes | `anniversaire`, `noel`, `nouvel-an`, `halloween`, `saint-valentin` |
| Ambiances | `feu`, `matrix`, `plasma`, `arc-en-ciel`, `etoiles`, `feux-artifice`, `confettis` |

`GET /api/templates` renvoie cette liste, et `GET /api/template/<nom>.gif` l'aperçu d'un modèle.

## Images et GIF

Envoyer un fichier directement :

```bash
curl -X POST 'http://localhost:8080/api/image?fit=cover&screen=1' --data-binary @photo.png
```

Ou l'ajouter une fois à la bibliothèque, puis l'afficher par son nom, ce qui est plus pratique depuis Gladys :

```bash
curl -X PUT http://localhost:8080/api/library/chat --data-binary @chat.gif
```

```bash
curl -X POST http://localhost:8080/api/library/chat/show
```

Et avec un texte à côté :

```http
POST /api/text

{"text": "Miaou !", "image": "chat"}
```

- `fit` : `contain` (image entière, par défaut), `cover` (remplit en rognant) ou `stretch` (étire).
- Nom : lettres, chiffres, `-` et `_`, 40 caractères au plus. Fichier : 10 Mo et 400 images au plus.
- `GET /api/library` liste les images, `DELETE /api/library/<nom>` en supprime une.

## Réglages

```http
POST /api/brightness

{"value": 40}
```

```http
POST /api/power

{"on": true}
```

| Requête | Rôle |
|---|---|
| `POST /api/clear` | efface l'affichage |
| `POST /api/identify` | affiche le numéro de chaque écran |
| `POST /api/disconnect` | libère le Bluetooth pour le téléphone ; reconnexion à la commande suivante |
| `GET /api/status` | écrans configurés, connexion et taille |
| `GET /api/scan` | cherche les écrans à proximité (8 secondes) |
| `POST /api/config` | `{"panels": ["AA:...", "BB:..."], "layout": "horizontal"}` (ou `vertical`) |

## Aperçu sans envoi

`POST /api/render` accepte les mêmes corps que `/api/text` et `/api/template`, mais renvoie le GIF sans rien
afficher sur les écrans. `GET /api/preview.gif` renvoie le dernier contenu envoyé.

## Réponses

| Code | Signification |
|---|---|
| 200 | affiché : `{"ok": true, "size": [128, 16], "frames": 50}` |
| 400 | requête incorrecte |
| 502 | écran injoignable ou commande refusée |

En cas d'erreur, le corps explique pourquoi : `{"error": "effect : none, blink, breathe, wave, typewriter"}`.
La réponse n'arrive qu'une fois l'envoi terminé, soit quelques secondes pour une animation.
