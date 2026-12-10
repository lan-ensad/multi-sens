# Firmware multi-sens — démarrage

Étape 1 du firmware : valider la carte, la radio Wi-Fi et la chaîne de
déploiement, avant toute acquisition de mesure.

Le code est découpé en modules d'une responsabilité chacun, copiés côte à côte
à la racine du système de fichiers de la carte :

| Module | Rôle |
|---|---|
| [main.py](main.py) | point d'entrée exécuté à chaque mise sous tension : appelle `portail.demarrer()` |
| [portail.py](portail.py) | boucle unique : cadence d'acquisition et évènements réseau |
| [sante.py](sante.py) | durée de fonctionnement, chien de garde, journal d'évènements, cf. section 11 |
| [reseau.py](reseau.py) | point d'accès Wi-Fi et serveur DNS « attrape-tout » |
| [routes.py](routes.py) | aiguillage des requêtes, une fonction par route |
| [web.py](web.py) | primitives HTTP : lire une requête, émettre une réponse |
| [gabarit.py](gabarit.py) | valeurs des marqueurs de `index.html` |
| [reglages.py](reglages.py) | cadence d'acquisition, réglages retenus dans `config.json` |
| [horloge.py](horloge.py) | date et heure de la carte, réglables depuis la page |
| [acquisition.py](acquisition.py) | bus I2C et relevés du SHT40 |
| [journal.py](journal.py) | enregistrement CSV sur la carte microSD |
| [sht40.py](sht40.py) | pilote du capteur, partagé avec [test_sht40.py](test_sht40.py) |
| [carte_sd.py](carte_sd.py) | montage de la microSD, partagé avec [test_sd.py](test_sd.py) |

Les dépendances vont dans un seul sens — `main` → `portail` → `routes` → les
modules de mesure, de réglage et d'horloge —, sans jamais former de cycle.
Chaque module reste donc importable seul au REPL, pour un essai fonction par
fonction :

```python
>>> import acquisition, journal
>>> acquisition.ouvrir_bus(); acquisition.relever(); acquisition.mesures
>>> journal.inventaire()
```

Deux ressources accompagnent les modules :

- [index.html](index.html) — page servie par le portail, fichier autonome
  ouvrable directement dans un navigateur pour retoucher la mise en forme
  sans carte. Ses marqueurs `{{…}}` — mesures, cadence, bornes admises, état
  de l'horloge, santé de la carte — sont substitués à la volée, ligne à ligne,
  sans jamais charger la page entière en RAM ([gabarit.py](gabarit.py) fournit
  les valeurs, [web.py](web.py) émet). Le premier rendu est ainsi déjà peuplé
  et juste. Un marqueur ne doit jamais être coupé par un saut de ligne ;
- [style.css](style.css) — identité visuelle reprise de
  <https://lan.ensad.fr/> : mêmes variables de thème, même accent `#4a90d9`,
  même barre de navigation, bascule clair/sombre mémorisée par le
  navigateur. Aucune dépendance externe, le portail étant sans accès
  Internet : ni CDN, ni police distante, ni Font Awesome.

Ajouter un module suppose de l'ajouter aussi aux tâches de déploiement de
[../.vscode/tasks.json](../.vscode/tasks.json), qui énumèrent les fichiers
copiés sur la carte.

Fonctionnement d'ensemble :

- **connexion à un réseau Wi-Fi existant**, enregistré depuis la page ; à
  défaut de réseau joignable, repli sur un point d'accès **ouvert** nommé
  `multi-sens`, adresse `192.168.4.1` ;
- serveur DNS « attrape-tout » (port 53) renvoyant systématiquement cette
  adresse — mécanisme de base du portail captif, ouvert avec le point d'accès
  et refermé dès que la carte est l'invitée d'un réseau existant ;
- acquisition du SHT40 à cadence réglable depuis la page (**2 Hz** par
  défaut), exposée en JSON sur `/api/mesures` et rafraîchie sans
  rechargement ;
- date et heure **synchronisées automatiquement sur un serveur de temps**
  quand la carte est l'invitée d'un réseau, fuseau et heure d'été compris, et
  renseignables depuis la page en point d'accès ;
- enregistrement des relevés sur microSD au format CSV, ouvert et refermé
  depuis la page par un bouton d'action placé à côté d'un indicateur d'état,
  et journaux consultables puis téléchargeables depuis la page ;
- serveur HTTP (port 80) servant **index.html** sur `/` et
  redirigeant tout autre chemin vers `/`, ce qui couvre les sondes de
  détection de captivité d'Android (`/generate_204`), d'iOS
  (`/hotspot-detect.html`) et de Windows (`/ncsi.txt`) : la fenêtre du
  portail s'ouvre donc d'elle-même dès la connexion au réseau.

Les trois grandeurs sont relevées : le SHT40 pour la température et
l'humidité, l'ADS1115 pour le flux radiatif du fluxmètre Captec.
L'horodatage du journal part du 1er janvier 2000 tant que l'heure n'a pas été
posée depuis la page (cf. section 6) : la carte ne porte pas d'horloge
sauvegardée, l'emplacement DS3231 ayant été abandonné le 8 septembre 2026
(cf. [EVOLUTION-RTC.md](../EVOLUTION-RTC.md)).

---

## 1. Installer MicroPython sur le XIAO ESP32S3 (une seule fois)

Le module embarque 8 Mo de PSRAM en mode octal : prendre la variante
**`ESP32_GENERIC_S3-SPIRAM_OCT`** sur <https://micropython.org/download/ESP32_GENERIC_S3/>.

Outil de flash :

```bash
pipx install esptool        # ou : pip install --user esptool
```

Passer la carte en mode bootloader : maintenir **BOOT**, appuyer brièvement
sur **RESET**, relâcher **BOOT**. Un port `/dev/ttyACM0` apparaît.

> Vérifier la variante réellement installée :
> `mpremote connect auto exec "import sys; print(sys.implementation._build)"`
> doit afficher `ESP32_GENERIC_S3-SPIRAM_OCT`. Sans PSRAM
> (`ESP32_GENERIC_S3`), le tas Python, le Wi-Fi et lwIP se disputent ~125 Ko
> de RAM interne, cf. section 11. La carte en service portait cette variante
> jusqu'au 10 décembre 2026, date de son passage à
> `ESP32_GENERIC_S3-SPIRAM_OCT-20260406-v1.28.0.bin` ; l'image complète de
> la flash d'avant est gardée hors dépôt, dans `sauvegardes/2026-12-10/`,
> avec les fichiers de la carte (`config.json` compris) : non publiée, sa zone
> NVS pouvant contenir des identifiants Wi-Fi.
>
> Constaté ce jour-là : `mpremote bootloader` (`machine.bootloader()`) fige
> l'USB sans faire entrer la carte en mode téléchargement — passer par les
> boutons. Le reset par RTS en fin de flash laissait ensuite la carte en mode
> téléchargement ; `--after watchdog-reset`, ou le bouton **RESET**, la fait
> démarrer :
>
> ```bash
> esptool --chip esp32s3 --port /dev/ttyACM0 --before no-reset \
>         --after watchdog-reset chip-id
> ```
>
> Revenir à l'état antérieur :
> `esptool --chip esp32s3 --port /dev/ttyACM0 write-flash 0 flash-complete-avant-psram.bin`
> (image locale citée plus haut).

```bash
esptool --chip esp32s3 --port /dev/ttyACM0 erase-flash
esptool --chip esp32s3 --port /dev/ttyACM0 --baud 921600 \
        write-flash -z 0 ESP32_GENERIC_S3-SPIRAM_OCT-<version>.bin
```

> Sous esptool < 5, les sous-commandes s'écrivent `erase_flash` et
> `write_flash` (tiret bas). Appuyer sur **RESET** après le flash.

Le groupe `dialout` doit être acquis pour accéder au port série — déjà le cas
sur ce poste ; sinon : `sudo usermod -aG dialout $USER` puis reconnexion.

## 2. Déployer depuis VSCodium

Les tâches sont définies dans [../.vscode/tasks.json](../.vscode/tasks.json).
Les lancer par **Terminal ▸ Exécuter la tâche…** (`Ctrl+Maj+P` →
`Tasks: Run Task`) :

| Tâche | Effet |
|---|---|
| `MicroPython : lister les cartes` | vérifier que la carte est détectée |
| `MicroPython : essai sans ecriture (run)` | copier les modules et la page, puis exécuter `main.py` en RAM — la carte garde son `main.py` précédent, sortie visible dans le terminal, `Ctrl+C` pour interrompre |
| `MicroPython : deployer le firmware` | copier modules et ressources sur la carte |
| `MicroPython : deployer et redemarrer` | copier puis redémarrer — **tâche de compilation par défaut**, `Ctrl+Maj+B` |
| `MicroPython : deployer la page seule (html + css)` | retoucher la page sans retoucher le code ; le rechargement du navigateur suffit ensuite |
| `MicroPython : tester le SHT40 (2 Hz)` | relever température et humidité sans rien écrire sur la carte, `Ctrl+C` pour interrompre |
| `MicroPython : tester la chaine W/m2 (2 Hz)` | relever le flux radiatif et les points de polarisation de l'étage analogique, `Ctrl+C` pour interrompre et obtenir le zéro à retrancher |
| `MicroPython : REPL` | ouvrir la console MicroPython (`Ctrl+]` pour quitter) |
| `MicroPython : lister les fichiers de la carte` | inventaire du système de fichiers embarqué |
| `MicroPython : effacer les fichiers de la carte` | revenir à un démarrage inerte : tout `.py`, `.html` et `.css` de la racine est supprimé, `config.json` conservé |

Effacer `config.json` sur la carte ramène la cadence à 2 Hz :
`mpremote connect auto fs rm :config.json`.

## 3. Commandes équivalentes en ligne de commande

Depuis la racine du dépôt :

```bash
# Détecter la carte
mpremote connect list

# Modules et ressources attendus par le portail, main.py mis à part
MODULES="firmware/sante.py firmware/reglages.py firmware/horloge.py firmware/acquisition.py \
         firmware/journal.py firmware/gabarit.py firmware/web.py \
         firmware/reseau.py firmware/routes.py firmware/portail.py \
         firmware/sht40.py firmware/ads1115.py firmware/carte_sd.py \
         firmware/index.html firmware/style.css"

# Essai : les modules sont copiés, main.py s'exécute en RAM sans être installé
mpremote connect auto fs cp $MODULES : + run firmware/main.py

# Déploiement définitif : main.py est exécuté à chaque mise sous tension.
# Il est copié en dernier, de sorte qu'une coupure en cours de copie ne laisse
# jamais un main.py privé des modules qu'il importe.
mpremote connect auto fs cp $MODULES firmware/main.py : + reset

# Retouche de la page seule : recopier, puis recharger le navigateur
mpremote connect auto fs cp firmware/index.html firmware/style.css :

# Tests matériels, sans écriture sur la mémoire du XIAO
mpremote connect auto fs cp firmware/sht40.py :sht40.py \
                       + run firmware/test_sht40.py
mpremote connect auto fs cp firmware/ads1115.py :ads1115.py \
                       + run firmware/test_ads1115.py
mpremote connect auto fs cp firmware/carte_sd.py :carte_sd.py \
                       + run firmware/test_sd.py

# Console interactive (quitter par Ctrl-])
mpremote connect auto repl

# Inventaire et suppression de tout le firmware, config.json conservé
mpremote connect auto fs ls
mpremote connect auto exec "import os; [os.remove('/' + nom) for nom in \
    os.listdir('/') if nom.split('.')[-1] in ('py', 'html', 'css')]" + fs ls
```

Interrompre un `main.py` déjà lancé au démarrage : ouvrir le REPL et
envoyer `Ctrl-C`, puis `Ctrl-D` pour un redémarrage logiciel.

## 4. Vérification attendue

1. Après redémarrage, aucun réseau Wi-Fi n'étant encore enregistré, la sortie
   série affiche :

   ```
   Cadence d'acquisition : 2 Hz (500 ms)
   AP actif : ('192.168.4.1', '255.255.255.0', '192.168.4.1', '192.168.4.1')
   Bus I2C : 0x44
   SHT40 present, numero de serie : 0x14A05790
   Portail captif pret : SSID 'multi-sens' (ouvert) -> http://192.168.4.1/
   ```

   Un réseau enregistré est rejoint avant tout le reste, cf. section 7.

2. Le réseau `multi-sens` apparaît dans la liste des réseaux Wi-Fi.
3. La connexion déclenche l'ouverture de la page **hello world** ; sinon,
   ouvrir <http://192.168.4.1/> manuellement.
4. Avec `TRACE = True`, chaque requête reçue est tracée sur la sortie série
   (`HTTP …`, `DNS …`). Démarrages, erreurs et bascules réseau s'écrivent
   en toute circonstance dans `evenements.log`, cf. section 11.

Si la page affiche « Gabarit index.html absent de la carte », seul le module
a été copié : relancer une tâche de déploiement complet. Une page sans mise
en forme signale un `style.css` manquant sur la carte.

La trace série journalise chaque requête reçue — utile pour comprendre le
comportement d'un client :

```
DNS  192.168.4.2 -> connectivity.murena.io type 1
HTTP 192.168.4.2 -> /generate_204 (Host: connectivity.murena.io)
TLS  192.168.4.2 -> sonde chiffree, sans reponse possible
```

Elle est désactivée par défaut : passer `TRACE = True` dans
[reglages.py](reglages.py) le temps d'un essai, console branchée.

Point de vigilance : certains téléphones basculent automatiquement sur les
données mobiles face à un réseau sans accès Internet, et referment le
portail. Désactiver temporairement les données mobiles lors du test.

## 5. Mesures dans la page

L'acquisition suit sa propre cadence dans la boucle du serveur, indépendante
du rythme des rafraîchissements : le relevé le plus récent est simplement
servi à qui le demande.

- `GET /api/mesures` renvoie
  `{"t": 28.53, "h": 44.47, "wm2": 412.6, "erreurs": 0, "hz": 2.0,
  "periode_s": 0.5, "periode_min": 0.00833, "uptime": 42, …}`
  — `null` pour toute grandeur indisponible — suivi de l'état de la station :
  enregistrement (`journal`, `fichier`, `lignes`, `journal_erreur`, cf.
  section 6), horloge (`horloge`, `horloge_reglee`, `horloge_source`, cf.
  « Date et heure »), réseau (`reseau_mode`, `reseau_ssid`, `reseau_ip`,
  `reseau_rssi`, cf. section 7) et santé (`sante_cause`, `sante_erreurs`,
  `sante_incidents`, `sante_ram_libre`, `sante_plancher`, cf. section 11).
  Liste complète des routes : section 12 ;
- la page interroge cette route à la cadence d'acquisition et met à jour les valeurs
  sans rechargement ; le premier rendu est déjà peuplé côté serveur, par
  substitution des marqueurs `{{t}}`, `{{h}}`, `{{wm2}}` et `{{uptime}}` ;
- une lecture en échec incrémente `erreurs`, visible dans la carte « Carte » ;
- **les deux capteurs sont reconnus séparément au démarrage** : l'absence de
  l'un ne prive pas la station de l'autre, et n'empêche pas le portail de
  servir. Les mesures correspondantes restent vides, la sortie série nommant
  le capteur manquant (« SHT40 absent », « ADS1115 present mais sans effet ») ;
- **une lecture manquée est reprise** après récupération du bus — neuf
  impulsions d'horloge sur SCL, condition d'arrêt, puis réouverture de l'objet
  I2C. `erreurs` ne compte que les relevés définitivement perdus ;
- **la consigne du convertisseur est vérifiée avant chaque lecture.** Un
  ADS1115 revenu à sa configuration de sortie d'usine repasse en conversion
  unique et son registre de résultat garde zéro : `wm2` vaut alors `null`,
  jamais `0.0`. Publier ce zéro donnerait une mesure fausse là où il n'y en a
  plus.

### Cadence de relevé

La carte « Réglages » expose **trois champs pour un même réglage**, appliqués à
chaud et conservés d'une mise sous tension à l'autre dans `config.json`, sur
la carte :

| Champ | Type | Plage admise | Usage |
|---|---|---|---|
| **fréquence en hertz** | décimal | 0,00028 – 10 Hz | relevés rapides |
| **période en secondes** | entier | 1 – 3600 s | relevés courants ; une mesure par minute s'écrit `60` plutôt que `0,0167 Hz` |
| **période en minutes** | décimal | 0,0017 – 60 min | relevés lents ; `2.5` vaut 150 s |

Le firmware ne retient qu'une période en millisecondes ; hertz, secondes et
minutes n'en sont que trois écritures, converties l'une dans l'autre. Bornes
communes : **100 ms (10 Hz)** — la conversion haute répétabilité durant
environ 8 ms — à **3 600 000 ms (1 h)**.

Chaque libellé rappelle la plage admise dans l'unité de son champ. Elle est
calculée par la carte à partir des seules constantes `PERIODE_MIN_MS` et
`PERIODE_MAX_MS` de [reglages.py](reglages.py), et arrondie vers l'intérieur
de l'intervalle : une borne annoncée est donc toujours acceptée telle quelle,
jamais écrêtée.

`GET /api/config?hz=<valeur>`, `?s=<valeur>` ou `?min=<valeur>` applique le
réglage et renvoie
`{"hz": …, "periode_ms": …, "periode_s": …, "periode_min": …, "etat": …}` ;
sans paramètre, la route se contente de lire la valeur en cours :

| État renvoyé | Signification |
|---|---|
| `applique` | valeur admise et retenue telle quelle |
| `arrondi` | période décimale ramenée à la seconde entière (champ secondes seul) |
| `borne` | valeur hors intervalle, ramenée à 100 ms ou 1 h |
| `refus` | valeur non numérique ou infinie, réglage inchangé |
| `lecture` | interrogation sans réglage |

Sous la seconde, aucune valeur entière ne représente la période : le champ en
secondes se vide alors et affiche `< 1 s`, plutôt que d'exposer une valeur
hors de ses propres bornes. Les champs en hertz et en minutes acceptent les
décimales et restent donc toujours renseignés. La ligne « Cadence
d'acquisition » s'énonce en minutes au-delà de la minute, en secondes au-delà
de la seconde, en hertz en deçà. Le rafraîchissement du navigateur suit la cadence
retenue, sans descendre sous 200 ms ni dépasser 5 s : interroger plus vite ne
montrerait rien de neuf. L'écriture sur le flash n'a lieu qu'à la validation
d'un champ, jamais à chaque relevé.

### Date et heure

La carte « Réglages » affiche en permanence **la date et l'heure de la carte**,
accompagnées de leur origine :

| Origine | Affichage | D'où vient la date |
|---|---|---|
| `reseau` | *Synchronisée sur le réseau* | serveur de temps public, fuseau appliqué |
| `manuelle` | *Réglée à la main* | saisie depuis la page |
| `aucune` | *⚠️ Horloge interne, non réglée*, **en rouge** | compteur reparti de 2000-01-01, date fausse |

L'origine est déjà juste au premier octet servi : elle est substituée par la
carte au rendu de la page, avant même le premier rafraîchissement.

#### Synchronisation automatique

Dès que la carte est **l'invitée d'un réseau existant**, elle interroge un
serveur de temps public (`pool.ntp.org`) et pose l'heure elle-même — au
démarrage, avant d'ouvrir un journal, puis **une fois par heure**. La dérive du
quartz de l'ESP32 se compte en secondes par jour : cette cadence suffit
largement. Un échec est retenté **cinq minutes** plus tard, le réseau pouvant
n'être indisponible qu'un moment, et une bascule de mode réseau déclenche une
tentative immédiate.

En **point d'accès**, la carte est seule sur son réseau : aucune route ne mène
à un serveur de temps, et la synchronisation n'est pas même tentée. Le réglage
depuis la page reste alors le seul moyen.

Un échec laisse l'horloge **en l'état** : une date saisie à la main vaut mieux
qu'une date perdue, et un compteur reparti de 2000 reste préférable à une date
fausse posée d'autorité.

#### Fuseau horaire

Le serveur de temps rend de l'**UTC** ; la carte y applique le fuseau de
l'Europe de l'Ouest continentale — **UTC+1** en heure normale, **UTC+2** du
dernier dimanche de mars au dernier dimanche d'octobre, la bascule ayant lieu
à 01:00 UTC dans les deux sens. Sans cela, les horodatages reculeraient d'une
à deux heures par rapport à l'heure locale.

Les constantes `FUSEAU_NORMAL` et `FUSEAU_ETE` de [horloge.py](horloge.py)
suffisent à déplacer la station d'un fuseau à l'autre ; la règle de
saisonnalité, elle, est propre à l'Union européenne. Le calcul a été éprouvé
sur les bascules de 2025 à 2028 et à trente minutes de part et d'autre de
chacune.

#### Réglage manuel

Une **case à cocher** dévoile un champ de saisie, prérempli à l'heure de
l'appareil qui consulte le portail, et un appui sur *Appliquer* la transmet.
C'est le recours en point d'accès, ou sur un réseau sans accès à l'extérieur.
**La synchronisation suivante remplacera cette saisie** : un serveur de temps
est plus juste qu'une horloge d'ordinateur relayée à la main.

`GET /api/horloge?iso=AAAA-MM-JJTHH:MM[:SS]` règle l'horloge et renvoie
`{"horloge": …, "reglee": …, "source": …, "etat": …}` ; sans paramètre, la
route se contente de lire l'heure courante :

| État renvoyé | Signification |
|---|---|
| `applique` | date et heure retenues |
| `refus` | chaîne illisible ou valeur hors bornes, horloge inchangée |
| `lecture` | interrogation sans réglage |

Les bornes sont vérifiées côté carte (année 2000–2099, mois, jour, heure,
minute, seconde), le champ du navigateur n'étant pas le seul appelant
possible.

**Ce réglage tient jusqu'à la prochaine coupure** : l'horloge de la carte
n'est pas sauvegardée. C'est le seul moyen de dater les campagnes, le projet
ayant acté de se passer d'horloge matérielle. Une fois l'heure posée, la
colonne `timestamp` du journal et le nom des fichiers ouverts ensuite portent
des dates justes.

## 6. Enregistrement des mesures sur microSD

**Deux objets distincts sur une même ligne**, placés **au-dessus de la carte
« Mesures »** — avant les valeurs qu'ils conservent :

- à gauche, un **indicateur d'état**, jamais cliquable, qui dit ce qui a lieu ;
- à droite, un **bouton d'action**, qui dit ce qu'un appui déclencherait.

| Indicateur | Aspect | Bouton | Ce qui se passe |
|---|---|---|---|
| **Lecture seule** | fond neutre, pastille bleue | `Enregistrer` | les relevés s'affichent sans être conservés |
| **Enregistrement en cours** | fond rouge, pastille blanche pulsée | `Arrêter` | chaque relevé part sur la carte microSD |
| **Carte injoignable** | texte atténué | `Enregistrer`, inactif | le portail ne répond pas |

Les deux étaient auparavant confondus en un seul objet, dont le libellé
« Enregistrement » se lisait tantôt comme un constat, tantôt comme une
commande. La couleur n'appartient désormais qu'à l'indicateur — un seul objet
teinté à la fois sur la ligne —, le bouton restant sobre ; seul son verbe
`Arrêter` prend la couleur de l'enregistrement, sans en prendre le fond.

Pendant une bascule, l'indicateur affiche `Ouverture…` ou `Arrêt…` et le
bouton est désactivé sans changer de libellé : donner à lire une action qui
n'est plus offerte induirait en erreur. L'indicateur porte `role="status"` et
`aria-live="polite"`, de sorte qu'un lecteur d'écran annonce le changement
d'état sans que l'utilisateur ait à le chercher.

La ligne d'aide, sous les deux, porte le diagnostic : nom du journal et nombre
de lignes en cours d'enregistrement, message d'échec sinon — une panne de
carte ou de capteur passe avant le décompte.

### Notation du journal

Un fichier **CSV** par campagne, **un relevé par ligne** :

```
timestamp,T_C,H%,W_m2
2000-01-01T00:37:27.359,27.71,45.45,
2000-01-01T00:37:27.578,27.73,45.47,
```

| Colonne | Grandeur | Format |
|---|---|---|
| `timestamp` | instant du relevé | ISO 8601 à la milliseconde, `AAAA-MM-JJTHH:MM:SS.mmm` |
| `T_C` | température, °C | décimal à 2 décimales |
| `H%` | humidité relative, % HR | décimal à 2 décimales |
| `W_m2` | flux radiatif, W/m² | décimal à 1 décimale, vide si le convertisseur ne répond pas |

**En-tête volontairement en ASCII.** `T°` et `W/m²` traversaient mal les
tableurs et les terminaux dont l'encodage n'est pas réglé sur UTF-8 : l'unité
est donc écrite en clair, `T_C` et `W_m2`. Le fichier entier est ASCII pur,
donc lisible sans jamais avoir à déclarer un encodage.

**Convention américaine assumée** : séparateur de colonnes la **virgule**,
séparateur décimal le **point**. C'est la convention du format CSV et celle de
`pandas.read_csv()` ou de `numpy.loadtxt()` sans réglage. Un tableur
francophone attend l'inverse : à l'import, désigner la virgule comme
séparateur de colonnes et le point comme séparateur décimal.

Une grandeur indisponible laisse son **champ vide**, jamais un zéro : une
lecture en échec ne doit pas se lire comme une mesure nulle.

### Nommage des fichiers

Le journal porte **l'horodatage de son ouverture** :

```
multi-sens-20000101-010335.csv        →  campagne lancée le 01/01/2000 à 01:03:35
```

Un suffixe `-2`, `-3`… départage les rares homonymes. Ils ne sont possibles
que faute d'horloge sauvegardée, cf. ci-dessous : deux campagnes lancées à la
même seconde de deux compteurs repartis de zéro porteraient sinon le même nom.

### Horodatage des journaux

**Sur un réseau existant, la question ne se pose plus** : l'heure est
synchronisée sur un serveur de temps au démarrage, avant que le premier
journal ne soit ouvert, puis toutes les heures. Le nom du fichier et la
colonne `timestamp` portent des dates justes sans intervention.

**En point d'accès, ou sur un réseau sans accès à l'extérieur**, l'ESP32
démarre son compteur au **1er janvier 2000** faute d'horloge sauvegardée : la
date absolue est alors fausse — dans le nom du fichier comme dans la colonne
`timestamp` —, **les écarts entre lignes restant justes**. Renseigner l'heure
depuis la page avant d'ouvrir un journal, cf. *Date et heure* en section 5.

La carte ne porte pas d'horloge sauvegardée et n'en portera pas :
l'emplacement DS3231 (U3) du PCB a été abandonné le 8 septembre 2026 après
défaillance du composant. Le retour éventuel d'une horloge matérielle, avec la
protection de pile qui manquait, est instruit dans
[EVOLUTION-RTC.md](../EVOLUTION-RTC.md) — mais la synchronisation réseau en
retire l'essentiel de l'intérêt pour une station raccordée.

### Route et comportement

`GET /api/journal?actif=1` ouvre le journal (`true` et `on` valent aussi),
`?actif=0` le referme, comme toute autre valeur ; sans paramètre, la route se
contente de lire l'état. La réponse vaut
`{"actif": …, "fichier": …, "lignes": …, "erreur": …, "etat": …}` :

| État renvoyé | Signification |
|---|---|
| `enregistre` | journal ouvert, relevés écrits |
| `lecture_seule` | journal refermé, carte démontée |
| `sd_absente` | carte injoignable, retour en lecture seule |
| `sd_erreur` | carte montée mais écriture refusée |
| `lecture` | interrogation sans bascule |

`GET /api/mesures` reprend les mêmes indications sous les clés `journal`,
`fichier`, `lignes` et `journal_erreur`, de sorte que la page rafraîchit
indicateur et bouton au même rythme que les valeurs.

Quatre points de comportement :

- la carte n'est **montée que pendant l'enregistrement** : à l'arrêt, elle est
  démontée et peut être retirée sans précaution ;
- chaque ligne part immédiatement sur la carte, mais l'entrée de répertoire
  FAT n'est réécrite qu'**une fois par seconde** — une coupure brutale ne
  coûte donc au plus qu'une seconde de relevés ;
- l'intention d'enregistrer est retenue dans `config.json` : une station
  laissée sur le terrain **reprend son journal après une coupure**, dans un
  fichier neuf. Un échec de carte au redémarrage retombe en lecture seule
  plutôt que de laisser croire à un enregistrement en cours ;
- une écriture qui échoue en cours de campagne referme le journal et le
  signale dans la page, au lieu de compter des lignes qui ne partent plus.

### Consulter et récupérer les fichiers

La carte « Journaux » liste ce que porte la microSD — **nom, taille, espace
restant** — et chaque nom est un **lien de téléchargement** :

- `GET /api/fichiers` renvoie
  `{"fichiers": [{"nom": …, "taille": …}, …], "total": …, "libre": …,
  "encours": …, "erreur": null}`, trié par nom donc par date d'ouverture. Les
  noms commençant par un point en sont **écartés** : une carte passée par
  macOS ou Windows se couvre de `.Spotlight-V100`, `._…` et autres
  métadonnées, qui n'ont rien à faire dans la liste ;
- `GET /journaux/<nom>.csv` renvoie le fichier en pièce jointe
  (`Content-Disposition: attachment`), émis par blocs de 4 Ko sans
  jamais être chargé en RAM, à ~130 Ko/s. Les relevés se poursuivent entre
  deux blocs : un journal de plusieurs dizaines de Mo demande plusieurs
  minutes, qui ne laissent plus de trou dans la mesure. Le journal en cours
  est servi jusqu'à la taille qu'il avait au début du téléchargement. Tout
  autre nom qu'un `.csv` de la racine de la carte est refusé par un 404,
  chemins relatifs compris.

La liste ne se rafraîchit **pas** en continu — la carte n'étant montée que le
temps de la lecture, l'interroger à chaque seconde la solliciterait pour rien.
Elle est relue au chargement de la page, à chaque bascule du bouton
d'enregistrement, et sur appui du bouton **Actualiser**.

Deux conséquences du montage à la demande :

- un fichier peut être téléchargé **pendant** une campagne, y compris celui en
  cours d'écriture — repéré « en cours » dans la liste. Il est alors servi
  jusqu'à la taille qu'annonce la table FAT : les relevés postérieurs au
  dernier flush, soit au plus une seconde, attendent le téléchargement
  suivant ;
- hors enregistrement, la carte est montée puis démontée à chaque requête :
  la retirer entre deux consultations ne corrompt rien, la liste signalant
  alors simplement une carte injoignable.

Sur mobile, la fenêtre restreinte du portail captif bloque parfois les
téléchargements : ouvrir <http://192.168.4.1/> dans un vrai navigateur, ou
récupérer la carte et la lire sur un poste.

## 7. Réseau : station ou point d'accès

La carte n'a qu'une radio : elle est **soit** l'invitée d'un réseau existant,
**soit** son propre point d'accès. Le second mode est le repli du premier.

| Mode | Quand | Portail joignable sur |
|---|---|---|
| **Station** | un réseau est enregistré et répond | l'adresse remise par le réseau, et `http://multi-sens/` quand la box reprend le nom annoncé au DHCP |
| **Point d'accès** | aucun réseau enregistré, réseau injoignable, ou lien perdu | `http://192.168.4.1/`, portail captif ouvert |

**Le portail n'est pas authentifié.** Sur son propre point d'accès, il est
ouvert à qui s'y connecte ; sur un réseau existant, il l'est à tout ce réseau —
ouvrir ou refermer un journal, télécharger les relevés, régler la cadence,
lire le nom du réseau enregistré. Tenable sur un réseau maîtrisé, le temps d'un
prototype ; à ne pas exposer à un réseau public.

La carte « Réseau » de la page porte le mode courant, l'adresse, la puissance
du signal reçu, et de quoi enregistrer un réseau : nom, mot de passe, un bouton
*Rechercher les réseaux* qui déroule ce que voit la radio, et un bouton
*Revenir au point d'accès* qui oublie le réseau enregistré.

### Comportement

- **Au démarrage** : si un réseau est enregistré, la carte tente de le
  rejoindre pendant **30 s**. Passé ce délai, ou sur refus, elle ouvre son
  point d'accès et le motif est écrit sur la sortie série comme dans la page —
  *mot de passe refusé*, *réseau introuvable*, *délai dépassé*.
- **Lien perdu en cours de campagne** : vérifié toutes les **5 s**, un lien
  tombé ramène au point d'accès. L'acquisition et le journal ne sont pas
  interrompus : la mesure ne dépend pas du réseau.
- **Reprise** : depuis le repli, le réseau enregistré est retenté au bout de
  **5 minutes**, intervalle doublé à chaque échec jusqu'à **1 heure** —
  chaque tentative coupe le point d'accès et suspend la boucle jusqu'à 30 s —, mais **jamais tant qu'un appareil est connecté au point
  d'accès** — la tentative couperait le portail qu'il est en train de
  consulter. Débrancher le téléphone suffit donc à laisser la carte repartir
  sur le réseau dès qu'il revient.
- **Bascule demandée depuis la page** : la réponse HTTP part d'abord, la radio
  ne bascule qu'ensuite. Le navigateur reçoit donc sa confirmation, puis perd
  le contact — c'est attendu : se reconnecter au réseau rejoint, puis ouvrir
  `http://multi-sens/`.

### Route

`GET /api/reseau` renvoie
`{"mode": …, "ssid": …, "ip": …, "rssi": …, "enregistre": …, "protege": …,
"erreur": …, "etat": …}`, où `ssid` nomme le réseau **effectivement rejoint**
et `enregistre` celui **retenu pour la prochaine fois** : les deux divergent le
temps d'un repli. Le mot de passe n'est **jamais** rendu ; seul `protege` dit
qu'il y en a un.

| Paramètre | Effet | État renvoyé |
|---|---|---|
| *aucun* | lecture de l'état | `lecture` |
| `ssid=<nom>&mdp=<mdp>` | enregistre le réseau et le rejoint | `bascule` |
| `ssid=<nom>` | idem, mot de passe **inchangé** si c'est le réseau déjà enregistré, réseau ouvert sinon | `bascule` |
| `oublier=1` | efface le réseau et revient au point d'accès | `hotspot` |
| `scan=1` | balaie les réseaux visibles | *voir ci-dessous* |
| `ssid=` *(vide)* | refusé — c'est `oublier=1` qui efface | `refus` |

`GET /api/reseau?scan=1` renvoie
`{"reseaux": [{"ssid": …, "rssi": …, "protege": …}, …], "erreur": null}`, trié
par puissance décroissante, un réseau par nom, les SSID masqués écartés. Le
balayage occupe la radio une paire de secondes : **depuis le point d'accès, le
portail ne répond pas pendant ce temps**.

`GET /api/mesures` reprend `reseau_mode`, `reseau_ssid`, `reseau_ip` et
`reseau_rssi`, de sorte que la page tienne l'état du réseau au même rythme que
les valeurs.

### Où sont les identifiants

Dans `config.json`, sur le flash de la carte, aux côtés de la cadence :

```json
{"periode_ms": 500, "journal": false, "wifi_ssid": "labo-ensad", "wifi_mdp": "…"}
```

**Le mot de passe y est en clair** — un firmware MicroPython n'a pas de magasin
de secrets, et la carte doit pouvoir se reconnecter seule après une coupure.
Qui a la carte en main a le mot de passe : ne pas y confier celui d'un réseau
qui compte, et préférer un réseau invité. Effacer le fichier ramène la carte à
son point d'accès : `mpremote connect auto fs rm :config.json`.

### Retrouver la carte sur un réseau

L'adresse est écrite sur la sortie série au moment où le réseau est rejoint :

```
Connexion au reseau 'labo-ensad'...
Reseau 'labo-ensad' rejoint : ('192.168.1.57', '255.255.255.0', '192.168.1.1', '192.168.1.1')
Portail pret sur le reseau 'labo-ensad' -> http://192.168.1.57/ (ou http://multi-sens/)
```

Sans accès au port série : la carte annonce le nom **`multi-sens`** au serveur
DHCP, que beaucoup de box reprennent — `http://multi-sens/` ou
`http://multi-sens.local/` selon le routeur — et qui apparaît dans la liste de
leurs baux. À défaut, couper le réseau : la carte rouvre son point d'accès au
bout de trente secondes, et la page permet alors de tout reprendre.

## 8. Test du SHT40

[test_sht40.py](test_sht40.py) s'exécute en RAM, sans toucher aux fichiers de
la carte ni interrompre durablement le portail :

```bash
mpremote connect auto fs cp firmware/sht40.py :sht40.py \
                       + run firmware/test_sht40.py
```

Le capteur est câblé sur le bus I2C du XIAO — **SDA = D4 = GPIO5**,
**SCL = D5 = GPIO6**, adresse fixe **0x44**. Le script balaie le bus, nomme
les adresses connues du projet (0x44 SHT40, 0x48 ADS1115), lit le numéro de
série, puis relève à **2 Hz** :

```
Bus I2C : SDA=GPIO5 (D4), SCL=GPIO6 (D5)
Adresses vues : 0x44 (SHT40)
Numero de serie : 0x........
Releves a 2 Hz (Ctrl-C pour interrompre)
    0   22.41 degC   47.83 %HR
    1   22.42 degC   47.79 %HR
```

Chaque mot de 16 bits est validé par son CRC-8 (polynôme 0x31, initialisation
0xFF) : une somme fausse est signalée comme telle plutôt que convertie en
valeur plausible — un câblage douteux se voit donc immédiatement. La cadence
est tenue à partir de l'échéance théorique, la durée de conversion (~8 ms en
haute répétabilité) ne décalant pas la période.

Conversions appliquées, conformes à la fiche technique SHT4x :

```
T[°C]  = -45 + 175 × brut_T  / 65535
RH[%]  =  -6 + 125 × brut_RH / 65535   (borné à 0–100)
```

En cas de bus vide, vérifier l'alimentation 3V3 du module, l'inversion
SDA/SCL et la présence des pull-ups.

## 9. Test de la chaîne W/m²

[test_ads1115.py](test_ads1115.py) s'exécute en RAM, sans toucher aux fichiers
de la carte :

```bash
mpremote connect auto fs cp firmware/ads1115.py :ads1115.py \
                       + run firmware/test_ads1115.py
```

Le convertisseur partage le bus du SHT40 — **SDA = D4 = GPIO5**,
**SCL = D5 = GPIO6**, adresse **0x48** (broche ADDR câblée à la masse). Le
script relève d'abord les deux points de polarisation de l'étage analogique,
puis passe en conversion continue et affiche l'éclairement à **2 Hz** avec
l'écart-type glissant sur les vingt derniers relevés :

```
Bus I2C : SDA=GPIO5 (D4), SCL=GPIO6 (D5)
Points de polarisation (pleine echelle +-4,096 V) :
   AIN0 = VOUT AD8237   1.6405 V
   AIN1 = VREF OPA333   1.6401 V
Conversion continue a 8 SPS, pleine echelle +-2,048 V
Resolution : 0.0637 W/m2 par pas, G = 77.92, S = 12.6 uV/(W/m2)
    0      +0.62 W/m2     +0.606 mV  brut     +10  ecart-type  0.00 W/m2
    1      +0.57 W/m2     +0.555 mV  brut      +9  ecart-type  0.03 W/m2
```

**Points de polarisation.** VOUT et VREF doivent se tenir à quelques
millivolts l'un de l'autre, aux environs de la moitié du 3V3 : c'est le
comportement d'une thermopile au repos, dont la sortie repose sur sa
référence. Un écart de plusieurs dizaines de millivolts signale un offset
anormal ; une valeur proche de 0 V ou de 3,3 V, un étage en butée.

### Relever le zéro

La chaîne présente un offset résiduel, à retrancher pour une mesure juste.
**Occulter complètement le capteur**, laisser la lecture se stabiliser, puis
interrompre par `Ctrl-C` : le script rend la moyenne des vingt derniers
relevés et la tension correspondante.

```
Arret apres 143 releves
Moyenne des 20 derniers : +0.62 W/m2, soit +0.606 mV a retrancher
```

Reporter cette tension dans `OFFSET_V` de [ads1115.py](ads1115.py), en volts.
La constante vaut **0,0 par défaut** : l'offset est propre à chaque carte et
dépend de sa température, le figer d'usine tromperait la mesure. Relevé à
+0,61 mV le 8 septembre 2026, soit **+0,62 W/m²** — négligeable devant la
pleine échelle de 1500 W/m², d'où le choix de ne pas l'imposer.

### Conversion appliquée

```
E[W/m²] = (Vdiff − Voffset) / (G × S)
```

avec `Vdiff = brut × 62,5 µV` (pleine échelle ±2,048 V), **G = 77,92** le gain
de l'AD8237 et **S = 12,6 µV/(W/m²)** la sensibilité au certificat du
fluxmètre livré, soit **0,0637 W/m² par pas**. Le détail du calcul du gain est
en section 3 du [README principal](../README.md).

**Saturation.** ±2,048 V correspond à ±1630 W/m² environ. Au-delà, la valeur
est écrêtée et cesse de représenter l'éclairement ; le script le signale par
la mention `SATURE` en fin de ligne, le portail par une trace sur la sortie
série.

**Choix de la conversion continue.** Le convertisseur est laissé en conversion
permanente à 8 échantillons par seconde, la cadence la moins bruyante dont il
dispose — **0,69 W/m² d'écart-type**, contre 4,4 W/m² aux 128 SPS par défaut.
La lecture rend le dernier résultat disponible sans jamais attendre : la
boucle du portail, qui n'a qu'un seul fil d'exécution, n'est donc pas bloquée
par la durée de conversion de 125 ms. Un relevé plus rapide que cette durée
relit simplement la même valeur.

**Défaut de l'ADS1115 de la carte en service (10 décembre 2026).** Signalé par
un flux affiché à **0,0 W/m²** : la première conversion continue était lue
aussitôt la consigne écrite, avant d'avoir abouti, et ce zéro restait affiché
toute la première période après chaque démarrage — dix minutes au réglage du
moment —, et s'inscrivait en tête de chaque journal. Le régime est désormais
établi d'après une vraie conversion, lue après 156 ms, et la consigne est
relue *après* chaque résultat : un zéro issu d'une remise à zéro du circuit
n'est plus pris pour une mesure.

Les essais menés pour l'occasion confirment le défaut matériel relevé dès le
9 septembre 2026 (section 4 du [README principal](../README.md), même
hypothèse de soudure), qui n'a donc pas été levé depuis :

| Conversion | Durée | Issue |
|---|---|---|
| unique, 128 SPS | 7,8 ms | aboutit |
| unique, 64 SPS | 15,6 ms | le circuit se remet à zéro (consigne d'usine `0x8583`, résultat 0) |
| unique, 8 SPS | 125 ms | idem |
| continue, 128 ou 8 SPS | — | idem, ou circuit muet sur le bus |

Bus I2C muet pendant la conversion, l'issue est la même : c'est la durée de
conversion qui fait tomber le circuit, non le trafic. Un ADS1115 sain convertit
en continu pour ~150 µA ; celui-ci ne tient pas quelques millisecondes. Le
schéma est conforme — VDD directement sur le +3V3, C2 de 100 nF à 3 mm, ADDR
à la masse —, d'où les vérifications à faire sur la carte :

1. tension entre les broches 8 (VDD) et 3 (GND) de U1 : 3,3 V attendus ; une
   valeur plus basse signale une broche d'alimentation mal soudée, le circuit
   s'alimentant alors par les diodes de protection de ses entrées ;
2. continuité entre la broche 8 de U1, C2 et le +3V3 ; entre les broches 1 et
   3 de U1 et la masse ;
3. refusion de U1, puis remplacement si le défaut persiste — circuit endommagé
   ou contrefait, à vérifier aussi sur les exemplaires de la série à venir.

D'ici là, le portail mesure par conversion unique à 128 SPS, médiane de trois
— le seul régime que ce circuit tienne —, au prix du bruit : ~4,4 W/m²
d'écart-type par conversion au lieu de 0,69. Le journal d'évènements le note
à chaque démarrage (`ADS1115 conversion continue non tenue`). Le retour au
régime continu est retenté tous les 60 relevés : une carte réparée le
retrouve seule.

### Cadence du bus I2C

Le bus tourne à **40 kHz**, non aux 100 kHz usuels. Le SHT40 est déporté par
câble sur le bornier J1 : la capacité de cette liaison ralentit les fronts et
le capteur décroche entre 50 et 80 kHz, quand l'ADS1115, soudé sur la carte,
tient les 100 kHz sans faute. Relevé le 9 septembre 2026, Wi-Fi actif :

| Fréquence | SHT40 (déporté) | ADS1115 (soudé) |
|---|---|---|
| 40 kHz | **120/120** | **120/120** |
| 50 kHz | 119/120 | 119/120 |
| 80 kHz | 3 % / 0 % | 100 % |
| 100 kHz | 3 % / 0 % | 100 % |
| 150 kHz | 0 % | 0 % |

Le surcoût est sans portée : une trame du SHT40 passe de 0,75 à 1,9 ms, devant
une période d'acquisition qui se compte au minimum en centaines de
millisecondes. Un câble plus court, torsadé, ou des pull-ups ramenés de 4,7 à
2,2 kΩ rendraient les 100 kHz — à traiter à la prochaine révision.

### Récupération du bus

Une transaction interrompue laisse l'esclave au milieu d'un octet, SDA tenue à
zéro : le maître ne peut alors plus produire de condition de départ, et **tout
échoue jusqu'au redémarrage** faute de reprise en main. Le module d'acquisition
dégage la ligne par **neuf impulsions d'horloge** — un octet entier, de quoi
faire achever à l'esclave la trame qu'il croit émettre — suivies d'une
condition d'arrêt, puis rouvre l'objet I2C. Les deux gestes comptent : libérer
les lignes ne suffit pas si le contrôleur est resté sur une transaction
avortée, et le refaire ne suffit pas si un esclave tient encore SDA.

Chaque lecture dispose ainsi de deux tentatives, la seconde après récupération.
Un CRC faux est traité comme une erreur de bus : dans les deux cas la trame est
perdue, dans les deux cas une reprise a des chances d'aboutir. La même
libération est faite à l'ouverture, la carte pouvant redémarrer sur un bus
laissé pris par une coupure.

## 10. Test de la carte microSD

[test_sd.py](test_sd.py) s'exécute en RAM et repose sur le module partagé
[carte_sd.py](carte_sd.py) :

```bash
mpremote connect auto fs cp firmware/carte_sd.py :carte_sd.py \
                       + run firmware/test_sd.py
```

Le lecteur microSD est porté par la **carte d'extension Sense**, câblé en SPI
sur le contrôleur **SPI2** :

| Signal | Broche XIAO | GPIO |
|---|---|---|
| SCK | D8 | 7 |
| MISO | D9 | 8 |
| MOSI | D10 | 9 |
| CS | *interne* | 21 |

La sélection **CS = GPIO21 n'est exposée sur aucune pastille latérale** : elle
appartient au câblage interne de la carte d'extension. C'est le seul point non
devinable du brochage, et une valeur fausse se traduit par un `ETIMEDOUT` à
l'initialisation, jamais par une erreur explicite.

Le test monte la carte sur `/sd`, énonce capacité et occupation, liste la
racine, écrit 256 ko, les relit **en comparant octet à octet** au motif écrit,
mesure les deux débits, efface le fichier d'essai puis démonte :

```
Lecteur microSD : SCK=GPIO7 (D8), MISO=GPIO8 (D9), MOSI=GPIO9 (D10), CS=GPIO21 (interne)
Carte detectee : 15.63 Go annonces par le lecteur, secteur de 512 o
Systeme de fichiers FAT : 15.63 Go au total, 15.63 Go libres (0.0 % occupes)
Contenu de la racine :
  <vide>
Ecriture 262.14 ko : 365 ms (718 ko/s)
Lecture  262.14 ko : 359 ms (730 ko/s)
Carte lisible et inscriptible : relecture conforme a l'octet pres, fichier d'essai efface.
Carte demontee.
```

Un montage réussi ne prouve que la négociation du bus ; la relecture comparée
est ce qui atteste la restitution effective des données.

Débits relevés sur l'exemplaire en place, selon la fréquence SPI :

| Fréquence | Écriture | Lecture |
|---|---|---|
| **20 MHz** *(retenue)* | ~630–720 ko/s | ~730–900 ko/s |
| 10 MHz | ~540 ko/s | ~630 ko/s |
| 4 MHz | ~310 ko/s | ~350 ko/s |
| 1 MHz | ~100 ko/s | ~110 ko/s |

Aucune erreur à 20 MHz : la fréquence maximale est retenue par défaut
(`carte_sd.FREQ`), très au-delà de ce qu'exige un log à 1 Hz. Abaisser cette
valeur reste le premier réglage à tenter en cas de câble long ou de carte
capricieuse.

En cas d'échec du montage, vérifier dans l'ordre : insertion de la carte,
enfichage de la carte d'extension Sense, formatage en **FAT32** (`exFAT` n'est
pas géré par MicroPython, les cartes de plus de 32 Go en sont souvent
pourvues d'origine).

## 11. Santé de la station : chien de garde et journal d'évènements

Audit du 10 décembre 2026 : une campagne de 17,7 jours en point d'accès
s'était arrêtée net, journal complet jusque-là. Toute exception non
rattrapée — `MemoryError` au rendu de la page, `OSError` sur un `accept()`
avorté, `UnicodeError` sur une requête binaire — terminait la boucle : le
point d'accès continuait d'émettre, plus rien ne répondait, et rien ne
redémarrait la carte. [sante.py](sante.py) et l'isolement des traitements
dans [portail.py](portail.py) y répondent.

| Mécanisme | Comportement |
|---|---|
| Isolement | chaque traitement de la boucle — relevé, DNS, HTTP, TLS, réseau, horloge — rattrape ses exceptions : un `OSError` compte comme **incident** (client parti, délai), toute autre exception comme **erreur**, pile d'appels consignée |
| Rafale | plus de 100 échecs en une minute : redémarrage, un socket en erreur faisant sinon échouer chaque tour sans rien arrêter |
| Superviseur | une exception échappée au portail est consignée par [main.py](main.py), puis la carte redémarre au bout de 10 s |
| Chien de garde | `machine.WDT` de 60 s, nourri à chaque tour de boucle (l'attente du `poll` est plafonnée à 1 s), pendant les connexions Wi-Fi et les téléchargements de journaux |
| Durée de fonctionnement | cumulée par écarts courts : elle devenait négative après 6,2 jours (rebouclage de `ticks_ms()`) |

**Chien de garde et développement.** Une fois armé, il ne s'arrête plus et
survit au redémarrage logiciel. Il n'est donc réglé à 60 s qu'au démarrage
autonome (mise sous tension, reset, chien de garde). Un `mpremote run`,
précédé d'un redémarrage logiciel, le repousse à 24 h, et une erreur reste
alors affichée au lieu de redémarrer la carte. Interrompre le firmware par
Ctrl-C lui accorde le même sursis de 24 h, de quoi travailler au REPL. Une
tâche *deployer et redemarrer* le réarme à 60 s.

**Gel du REPL.** Observé deux fois le 10 décembre 2026, avec l'ancien
firmware comme avec le nouveau : laissée une minute au REPL après
interruption, point d'accès actif, la carte cesse de répondre sur l'USB
(`could not enter raw repl`), tout en restant énumérée et en émettant son
réseau. Seul un débranchement la rétablit. Radio coupée, le REPL tient :
la sortie de la boucle — Ctrl-C ou erreur — éteint donc désormais la radio
(`reseau.couper()`). Le réseau `multi-sens` disparaît ainsi avec le portail,
au lieu d'annoncer un service qui ne répond plus.

### Journal d'évènements

`evenements.log`, à la racine de la mémoire flash, archivé en
`evenements.1.log` au-delà de 256 Ko. Lisible depuis la page (carte
« Carte », lien *evenements.log*), en texte brut sur `GET /evenements.log`
et `GET /evenements.1.log` (404 tant que l'archive n'existe pas), ou par
`mpremote connect auto fs cat :evenements.log`.

```
2000-01-01T00:18:27 +1s DEMARRAGE cause=reset, bouton ou plantage firmware=1.28.0-ESP32_GENERIC_S3 ram_libre=208080 chien_de_garde=arme
2000-01-01T00:18:27 +1s RESEAU point d'acces 'multi-sens' ouvert
2000-01-01T01:18:28 +3601s SANTE ram_libre=… plus_grand_bloc=… plancher=… python_libre=… erreurs=0 incidents=0 releves_perdus=0 reprises_i2c=0 lignes_csv=6 http=0 dns=0 tls=0
2026-12-10T10:02:11 +6224s HORLOGE manuelle : 2000-01-01T01:42:10.417 -> 2026-12-10T10:02:11.003 (ecart +850206001 s)
```

| Ligne | Contenu |
|---|---|
| `DEMARRAGE` | cause du démarrage (`mise sous tension`, `chien de garde`, `reset, bouton ou plantage`…), version du firmware, RAM libre |
| `REDEMARRAGE` | redémarrage volontaire et son motif ; un `DEMARRAGE cause=reset…` qui n'en est pas précédé signale un plantage du système |
| `ERREUR` / `INCIDENT` | exception rattrapée, et son lieu ; au plus 60 lignes d'erreur et 30 d'incident par heure, quotas séparés, le reste n'étant que compté (`erreur_tus`, `incident_tus` au relevé `SANTE`) |
| `SANTE` | relevé horaire : RAM interne libre, plus grand bloc, **plancher** depuis le démarrage, compteurs |
| `HORLOGE` | réglage qui déplace l'horloge : l'ancienne date en regard de la nouvelle permet de recaler un journal daté de 2000 |
| `RESEAU`, `JOURNAL` | bascules de mode réseau, ouverture et fermeture des journaux CSV, échecs de la microSD |

La colonne `+…s` est la durée de fonctionnement : elle reste juste quand
l'horloge, jamais réglée, date tout de 2000.

`GET /api/sante` rend le même état en JSON ; la carte « Carte » de la page en
affiche l'essentiel : cause du dernier démarrage, erreurs et incidents
rattrapés, RAM libre et son plancher. **Un plancher qui descend sous une
dizaine de kilo-octets annonce une panne** : le Wi-Fi et lwIP puisent dans la
même RAM interne que Python.

| Clé de `/api/sante` | Contenu |
|---|---|
| `uptime` | durée de fonctionnement, en secondes ; juste au-delà des 12,4 jours où `ticks_ms` reboucle. Revenue près de zéro : la carte a redémarré |
| `cause` | cause du dernier démarrage, mêmes libellés que la ligne `DEMARRAGE` |
| `production` | `true` quand la carte a démarré seule, `false` sous `mpremote` |
| `chien_de_garde_s` | délai du chien de garde : 60 s en production, 86 400 s en développement |
| `erreurs` | exceptions inattendues rattrapées depuis le démarrage ; doit rester à 0 |
| `incidents` | échecs réseau ordinaires rattrapés (client parti, délai dépassé) |
| `derniere_erreur` | « lieu : type message » de la dernière erreur, `null` sinon |
| `ram_libre` | RAM interne libre, en octets |
| `plus_grand_bloc` | plus grand bloc d'un seul tenant de cette RAM |
| `plancher` | minimum de RAM interne libre atteint depuis le démarrage |
| `python_libre` | tas Python libre, en PSRAM avec `SPIRAM_OCT` |

### Mémoire

La page de 27 Ko était chargée puis copiée une vingtaine de fois en RAM pour
en substituer les marqueurs : 30 affichages successifs faisaient tomber la
RAM interne libre à **924 octets**. Rendue ligne à ligne, elle ne la fait
plus bouger que de quelques centaines d'octets, au prix de ~250 à 350 ms par
affichage : la taille est mesurée d'une première lecture, avant émission.

| Firmware | RAM interne libre | Plancher après 30 pages |
|---|---|---|
| sans PSRAM, page rendue d'un bloc (avant le 10 décembre 2026) | ~125 Ko | **924 octets** |
| sans PSRAM, page rendue ligne à ligne | ~125 Ko | 59 Ko |
| `SPIRAM_OCT`, page rendue ligne à ligne (en service) | ~230 Ko | **225 Ko** |

Avec la PSRAM, le tas Python dispose de 8 Mo et n'empiète plus sur la RAM
interne, laissée au Wi-Fi et à lwIP.

### Essai d'endurance

Deux outils côté PC, dans [../outils/](../outils/), bibliothèque standard
et pyserial :

- [console_horodatee.py](../outils/console_horodatee.py) enregistre la sortie
  série, horodatée par le PC, **sans interrompre** la carte, et survit à ses
  redémarrages. Laissé tourner pendant une campagne, carte branchée au PC,
  il capture la trace de tout arrêt ;
- [endurance_portail.py](../outils/endurance_portail.py), lancé depuis un
  poste connecté au réseau `multi-sens`, enchaîne pages, sondes d'API,
  connexions avortées par RST sur 80 et 443, requêtes binaires, questions DNS
  valides et illisibles, valeurs infinies — le trafic de plusieurs jours de
  portail captif en quelques heures. Une ligne par minute reprend
  `/api/sante` ; un portail muet est signalé.

```bash
python3 outils/console_horodatee.py &          # carte branchée en USB
python3 outils/endurance_portail.py --duree 12h
```

Sur un firmware antérieur au 10 décembre 2026, plusieurs de ces
sollicitations arrêtent le portail : à ne jamais lancer contre une carte en
campagne.

**Essai du 10 décembre 2026**, firmware corrigé, `SPIRAM_OCT`, carte en
station sur le réseau local (`--sans dns_valide,dns_invalide`, le DNS
n'existant qu'en point d'accès) : 10 minutes, **924 sollicitations, toutes
abouties, aucune erreur, aucun redémarrage**, RAM interne libre stable à
218 Ko, plancher immobile à 189 Ko. Les 296 incidents comptés sont les
connexions avortées voulues par l'essai — dont **58 `accept()` levant
`OSError ENOTCONN`**, sur 80 comme sur 443 : exactement l'exception que
l'ancienne boucle ne rattrapait pas, et la cause la plus probable des arrêts
constatés en campagne, un téléphone abandonnant couramment ses sondes HTTPS.

## 12. Récapitulatif des routes HTTP

Toutes en `GET`, paramètres dans l'URL (`?cle=valeur&…`), réponses en JSON
sauf mention contraire. Adresse : `192.168.4.1` en point d'accès, celle
qu'attribue le réseau sinon (`multi-sens.local` selon le routeur). Le détail
de chaque route est dans la section indiquée.

**Lecture seule**, sans effet sur la station :

| Route | Rend | Section |
|---|---|---|
| `/` | la page, marqueurs substitués | 5 |
| `/style.css` | la feuille de style | — |
| `/api/mesures` | derniers relevés et état complet de la station | 5 |
| `/api/sante` | durée de fonctionnement, cause du démarrage, erreurs, mémoire | 11 |
| `/api/fichiers` | journaux présents sur la microSD, espace restant | 6 |
| `/journaux/<nom>.csv` | un journal, en pièce jointe | 6 |
| `/evenements.log`, `/evenements.1.log` | journal d'évènements et son archive, en texte | 11 |
| `/api/config` | cadence d'acquisition | 5 |
| `/api/journal` | état de l'enregistrement | 6 |
| `/api/horloge` | heure courante et son origine | 5 |
| `/api/reseau` | mode, réseau rejoint, réseau enregistré | 7 |

**Réglages**, retenus dans `config.json` sauf l'heure :

| Route | Effet | Section |
|---|---|---|
| `/api/config?hz=<v>`, `?s=<v>`, `?min=<v>` | cadence, de 100 ms à 1 h | 5 |
| `/api/journal?actif=1` / `?actif=0` | ouvre / referme l'enregistrement | 6 |
| `/api/horloge?iso=AAAA-MM-JJTHH:MM[:SS]` | heure posée à la main, jusqu'à la synchronisation suivante | 5 |
| `/api/reseau?scan=1` | balayage des réseaux visibles, radio occupée ~2 s | 7 |
| `/api/reseau?ssid=<nom>&mdp=<mdp>` | enregistre un réseau et le rejoint | 7 |
| `/api/reseau?oublier=1` | efface le réseau : la carte quitte le réseau local pour son point d'accès | 7 |

Tout autre chemin reçoit une redirection 302 vers `/` : c'est ce qui ouvre le
portail captif sur un téléphone. Pendant une campagne, s'en tenir à la
lecture seule : `actif=0` interrompt l'enregistrement, `oublier=1` fait
perdre la carte de vue sur le réseau local.

## 13. Suite prévue

- **moyennage logiciel du flux radiatif** : le portail lit une conversion par
  relevé, soit 0,69 W/m² d'écart-type. Moyenner seize lectures espacées de
  125 ms ramènerait la dispersion à **0,12 W/m²**, au prix de 2 s
  d'intégration — à n'engager que pour les cadences lentes, la boucle du
  portail n'ayant qu'un seul fil d'exécution ;
- **calibration « noir » depuis la page** : relever `OFFSET_V` sans passer par
  l'édition de [ads1115.py](ads1115.py), cf. section 9 ;
- calibration « noir » (capteur occulté) mémorisée en NVS.
