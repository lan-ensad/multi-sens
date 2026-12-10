# multi-sens — Retour de l'horodatage matériel : protéger la pile de sauvegarde

Document d'instruction pour une **révision ultérieure du PCB**. Il tire les
conclusions de la défaillance du DS3231 constatée le 8 septembre 2026 et
décrit la protection à mettre en place si une horloge sauvegardée revient au
schéma.

**Rien de ce qui suit n'est engagé.** L'état acté du projet est l'absence
d'horloge matérielle, cf. [README.md — section 4](README.md).

**Mise à jour du 9 septembre 2026** — la carte synchronise désormais son heure
sur un serveur de temps public dès qu'elle est l'invitée d'un réseau, au
démarrage puis toutes les heures, fuseau et heure d'été compris. Cela couvre
la mesure autonome sur plusieurs jours et la corrélation avec une source
externe, qui motivaient l'essentiel d'un retour de la RTC. **Il reste un cas
que la synchronisation ne couvre pas** : une station déployée hors de portée
de tout réseau, en point d'accès, où l'heure ne peut venir que d'une saisie
manuelle perdue à chaque coupure. C'est pour ce cas que ce document garde son
utilité.

---

## 1. Ce qui s'est passé

Deux avaries superposées, la seconde évitable.

**Avarie d'origine.** Le DS3231 monté n'a jamais fonctionné, dès le premier
essai sur un bus parfaitement sain : heure figée sur 18 s de surveillance, bit
`CONV` armé qui ne retombe jamais, température interne bloquée à 0,00 °C, et
**registre `aging` (0x10) refusant toute écriture** alors que les registres de
temps et d'alarme acceptaient les leurs. L'interface I2C répondait pourtant
normalement. Ce faisceau — logique vivante, cœur horloge mort, registre
`aging` en lecture seule — est la signature d'un composant non authentique ou
d'un die tué au soudage, le quartz de montre étant intégré au boîtier
SOIC-16W et limité à 260 °C.

**Avarie ajoutée.** Une pile CR2032 introduite à l'envers dans J2 a appliqué
**−3 V sur VBAT** (broche 14). Les diodes de protection du substrat ont
conduit en direct, la pile a débité sans limite — une CR2032 fournit
couramment 20 mA, davantage en pic — et l'injection de courant dans le
substrat a amorcé un **latch-up**, mesuré sans ambiguïté :

| Ligne | Potentiel au repos | Fuite équivalente vers GND |
|---|---|---|
| SDA | 0,863 V au lieu de 3,3 V | ≈ 1,7 kΩ |
| SCL | 1,914 V au lieu de 3,3 V | ≈ 6,5 kΩ |

Une entrée CMOS saine dépasse 10 MΩ. Le latch-up ne se lève que par coupure
complète de l'alimentation ; tant que le 3V3 reste appliqué, le thyristor
parasite conduit et le die se dégrade.

**Conséquence pour tout le bus.** Après la coupure, le composant est resté
présent mais définitivement altéré — écritures non retenues — et **polluait le
bus au point de rendre les deux autres circuits inutilisables** : 0 % de
transactions abouties sur l'ADS1115, 0 à 98 % sur le SHT40 selon la fréquence,
alors même que l'adresse 0x68 n'était jamais adressée et qu'aucun scan n'était
lancé. Un esclave I2C n'est pas débranché quand il n'est pas sollicité : son
étage de sortie à drain ouvert reste en parallèle sur SDA et SCL.

Le dessoudage a tout restauré : **100 % sur les deux circuits à 100 kHz**,
sans aucune récupération de bus. Il a de surcroît **divisé le zéro de la
chaîne analogique par 15** (de +9,58 à +0,62 W/m²) et réduit son bruit d'un
tiers, le composant en défaut polluant aussi les rails 3V3 et GND.

## 2. Pourquoi le montage actuel n'offre aucune protection

Sur la révision fabriquée, le porte-pile J2 relie directement son contact
positif au net `+3V0`, lui-même relié sans le moindre composant à la broche 14
du DS3231 :

```
J2 pad 2 (+) ──────── +3V0 ──────── U3 pad 14 (VBAT)
J2 pad 1 (−) ──────── GND
```

Trois faiblesses cumulées :

1. **Aucun élément anti-inversion.** Une pile retournée applique directement
   sa tension inverse sur la broche.
2. **Aucune limitation de courant.** La CR2032 débite tout ce que les diodes
   de substrat acceptent, ce qui est exactement la condition du latch-up.
3. **Aucun détrompeur mécanique.** Le porte-pile Multicomp BC-2001 accepte la
   pile dans les deux sens sans résistance particulière, et la sérigraphie ne
   porte pas de repère de polarité lisible au montage.

À quoi s'ajoute une quatrième faiblesse, indépendante de l'inversion :
**VBAT reste flottante quand aucune pile n'est montée**, alors que la fiche
Maxim impose de relier la broche à GND dans ce cas. C'est la configuration
dans laquelle l'oscillateur muet a été constaté au premier essai.

## 3. Correction principale — diode Schottky en série sur VBAT

Un seul composant suffit à supprimer le mode de défaillance.

```
                    D1 (Schottky)
J2 pad 2 (+) ────────►|──────── +3V0 ──────── U3 pad 14 (VBAT)
                   anode  cathode      │
                                       ├── C5 100 nF ── GND
                                       └── R14 10 MΩ ── GND   (cf. § 6)
J2 pad 1 (−) ──────────────────────────────── GND
```

**Pile bien orientée** : la diode conduit le courant de veille, sa chute
s'ajoute au budget de tension. **Pile inversée** : la diode bloque, seul son
courant de fuite inverse — de l'ordre du microampère — atteint la broche, très
loin des milliampères nécessaires à un latch-up. Le composant est protégé
quelle que soit l'erreur de manipulation.

### Budget de tension

Le DS3231 accepte **VBAT de 2,3 V à 5,5 V**. Le budget se calcule au pire cas,
c'est-à-dire pile en fin de vie *et* conversion de température en cours.

| Régime | Courant sur VBAT | Chute Schottky (ordre de grandeur) |
|---|---|---|
| Veille (comptage seul) | 0,84 µA typ, 3,0 µA max | ≈ 50 à 100 mV |
| Conversion de température, toutes les 64 s pendant ≤ 200 ms | 575 µA typ, 650 µA max | ≈ 200 mV |

| Cas | Pile | Chute | VBAT | Marge sur 2,3 V |
|---|---|---|---|---|
| Pile neuve, veille | 3,0 V | 0,08 V | 2,92 V | +0,62 V |
| Pile neuve, conversion | 3,0 V | 0,20 V | 2,80 V | +0,50 V |
| Fin de vie, veille | 2,5 V | 0,08 V | 2,42 V | +0,12 V |
| **Fin de vie, conversion** | **2,5 V** | **0,20 V** | **2,30 V** | **0,00 V — limite atteinte** |

**Point de vigilance à retenir.** La protection est acquise, mais elle mange
la marge de fin de vie : sur une pile descendue à 2,5 V, la conversion de
température amène VBAT au seuil exact. Deux réponses possibles — considérer la
pile épuisée à **2,7 V** plutôt qu'à 2,5 V et la remplacer à ce niveau, ou
retenir la variante MOSFET du § 5, dont la chute est nulle. Les valeurs de
chute ci-dessus sont des ordres de grandeur extrapolés à faible courant : les
**relever sur les courbes de la fiche du composant retenu** avant de figer le
choix.

### Choix du composant

| Critère | Exigence | Commentaire |
|---|---|---|
| Type | Schottky petit signal | Vf faible, indispensable au budget ci-dessus |
| Tension inverse | ≥ 20 V | 3 V suffiraient, mais rien de moins n'existe |
| Courant direct | ≥ 10 mA | le besoin réel est de 650 µA |
| **Fuite inverse** | **≤ 2 µA à 3 V, 25 °C** | seul paramètre réellement dimensionnant |
| Boîtier | SOT-23 ou SOD-323 | SOT-23 plus commode à souder à la main |

Référence de départ : **BAT54** en SOT-23, ou **BAT54J** en SOD-323 pour
l'encombrement. Environ 0,15 € chez Farnell ou Mouser. Toute Schottky petit
signal équivalente convient — la **BAT60A** offre un Vf sensiblement plus bas
si la marge de fin de vie doit être élargie sans passer au MOSFET.

## 4. Pourquoi pas une simple résistance série

Une résistance de limitation semble plus simple encore, mais le calcul
l'écarte : le courant sur VBAT varie d'un facteur 700 entre la veille et la
conversion de température, et aucune valeur ne satisfait les deux régimes.

| Résistance | Courant si pile inversée | Chute pendant la conversion (575 µA) |
|---|---|---|
| 10 kΩ | 0,3 mA — protection efficace | **5,75 V — rédhibitoire** |
| 1 kΩ | 3 mA — protection probable | 0,58 V — marge de fin de vie détruite |
| 100 Ω | 30 mA — **aucune protection** | 0,06 V — acceptable |

La chute d'une diode, elle, ne varie que faiblement avec le courant : c'est
précisément ce qui la rend adaptée ici.

## 5. Variante — MOSFET canal P, chute nulle

Pour préserver l'intégralité du budget de tension, un MOSFET canal P remplace
la diode :

```
J2 pad 2 (+) ──── S ┤ Q1 ├ D ──── +3V0 ──── U3 pad 14 (VBAT)
                     │
                     G ──── GND
```

- **Pile bien orientée** : VGS = −3 V, le transistor est passant. Avec un
  RDS(on) inférieur à 100 mΩ, la chute à 650 µA est de 65 µV — négligeable.
- **Pile inversée** : VGS = +3 V, le transistor est bloqué, et sa diode de
  corps est elle aussi en inverse.
- **Consommation ajoutée : nulle.** La grille reliée directement à GND ne
  consomme aucun courant en régime établi.

Composants adaptés : **DMG2301L**, **Si2301**, **AO3401** — MOSFET P à seuil
logique, RDS(on) < 100 mΩ sous VGS = −2,5 V, SOT-23, environ 0,20 €. Vérifier
que VGS(max) dépasse largement 3 V, ce qui est le cas de tous les modèles
cités.

**Comparaison.** La diode coûte un composant et 0,1 à 0,2 V de marge ; le
MOSFET coûte un composant à peine plus cher et ne coûte aucune marge. Si le
choix n'est pas contraint par l'habitude de l'atelier, **le MOSFET est
techniquement supérieur** ; la diode reste préférable pour sa simplicité de
compréhension et de dépannage.

## 6. Traiter le cas « sans pile »

Avec un élément série, VBAT flotte dès que le porte-pile est vide — exactement
la condition proscrite par la fiche Maxim. Trois réponses, par ordre de
préférence :

1. **Résistance de tirage R14 = 10 MΩ entre VBAT et GND.** Définit le
   potentiel sans drainer la pile : 0,3 µA sous 3 V, soit environ 11 % de la
   consommation de veille. Solution la plus sûre, un composant.
2. **Pastille de pontage** VBAT–GND à souder quand aucune pile n'est montée.
   Aucune consommation, mais suppose une intervention consciente.
3. **Rien**, en documentant que la carte ne doit jamais tourner sans pile.
   Déconseillé : c'est précisément ce qui a été observé au premier essai.

Ajouter également **C5 = 100 nF au plus près de la broche 14**, découplage
absent de la révision fabriquée. Il ne peut pas absorber le pic de conversion
— il faudrait plus de 2000 µF pour tenir 50 mV d'ondulation sur 115 µC — mais
il assure le découplage haute fréquence attendu par le constructeur.

## 7. Prévention mécanique et sérigraphie

La protection électronique rend l'inversion inoffensive ; la prévention
mécanique évite qu'elle se produise.

- **Sérigraphier un « + » de 2 mm au moins** sur la face composants, contre le
  logement du porte-pile, du côté du contact positif. La révision fabriquée
  n'en porte aucun.
- **Rappeler l'orientation en sérigraphie** : « + vers le haut », face plate
  de la pile visible.
- **Envisager un porte-pile à détrompeur.** Le Multicomp BC-2001 accepte la
  pile dans les deux sens ; certains modèles à cage fermée ne le permettent
  pas. Critère à intégrer au choix du composant, sans pour autant remplacer la
  protection électronique.

## 8. Choix de la pile — la divergence CR2032 / CR1220 se tranche ici

Le schéma et la nomenclature portent une **CR2032**, la documentation d'achat
une **CR1220**. Le calcul de consommation départage.

Consommation moyenne sur pile, conversion de température comprise :

```
0,84 µA  (veille)
+ 575 µA × 0,2 s / 64 s = 1,80 µA  (conversion toutes les 64 s)
= 2,64 µA
```

| Pile | Capacité | Autonomie calculée |
|---|---|---|
| **CR2032** | ≈ 225 mAh | **≈ 9,7 ans** |
| CR1220 | ≈ 40 mAh | ≈ 1,7 an |

**Retenir la CR2032** et corriger la documentation d'achat en conséquence : la
CR1220 imposerait un remplacement tous les dix-huit mois pour un gain
d'encombrement sans intérêt sur cette carte. Ces autonomies sont des ordres de
grandeur — l'autodécharge du lithium et la température ambiante les réduisent
en pratique, sans changer le rapport de cinq entre les deux.

## 9. Le composant RTC lui-même

Le registre `aging` refusant l'écriture **dès le premier essai, avant tout
incident**, le DS3231 monté n'était probablement pas authentique. Deux
conséquences pour un éventuel remontage :

- **S'approvisionner chez un distributeur agréé** — Mouser, Digi-Key, Farnell
  — et non sur une place de marché. Le DS3231 est l'un des composants les plus
  contrefaits du marché de l'électronique de loisir.
- **Souder avec précaution** : le quartz est intégré au boîtier et limité à
  260 °C. Préchauffage court, air chaud modéré, pas de reprise prolongée.

**Alternative à considérer sérieusement : le RV-3028-C7 de Micro Crystal.**
±1 ppm après calibration en usine, consommation de veille de l'ordre de
**45 nA** — soit près de vingt fois moins que le DS3231 —, boîtier plus petit,
et une filière d'approvisionnement sans problème de contrefaçon. Le brochage
et le protocole diffèrent : le pilote firmware serait à écrire, mais aucun n'a
jamais été écrit pour le DS3231, de sorte que le coût de développement est le
même.

## 10. Intégration au projet KiCad

Modifications à porter au schéma, dans l'ordre :

| Étape | Action |
|---|---|
| 1 | Rétablir U3 (DS3231 ou RV-3028-C7) et J2 s'ils ont été retirés du schéma |
| 2 | Insérer **D1** entre J2 pad 2 et le net `+3V0` — ou **Q1** selon la variante du § 5 |
| 3 | Ajouter **C5 = 100 nF** entre `+3V0` et GND, au plus près de la broche VBAT |
| 4 | Ajouter **R14 = 10 MΩ** entre `+3V0` et GND |
| 5 | Sérigraphier le repère « + » du porte-pile |
| 6 | Reprendre la sérigraphie de polarité de D1 (bande de cathode lisible) |

Modifications à porter au layout :

- Placer D1 **entre le porte-pile et U3**, au plus court, la piste `+3V0`
  n'ayant aucune contrainte de longueur à ce niveau de courant.
- Placer C5 **à moins de 3 mm de la broche 14**, retour de masse direct au
  plan.
- Profiter de la révision pour traiter les points de **priorité 1** de
  [README.md — section 5](README.md), notamment la couture de vias entre les
  plans de masse et le rail analogique `+3V3A` séparé : le retour d'une RTC
  ajoute un troisième circuit sur le rail commun.

### Nomenclature complémentaire

| Repère | Valeur | Boîtier | Fournisseur | Prix indicatif |
|---|---|---|---|---|
| D1 | BAT54 (Schottky, ≤ 2 µA de fuite inverse) | SOT-23 | Farnell / Mouser | ~0,15 € |
| *ou* Q1 | DMG2301L (MOSFET P, RDS(on) < 100 mΩ) | SOT-23 | Farnell / Mouser | ~0,20 € |
| C5 | 100 nF X7R 16 V | 0805 | Farnell | ~0,05 € |
| R14 | 10 MΩ 1 % | 0805 | Farnell | ~0,05 € |
| BT1 | CR2032 lithium 3 V | — | commerce | ~1 € |

Coût total de la protection : **moins de 0,30 €**, pour un mode de défaillance
qui a détruit un composant et immobilisé la carte une demi-journée.

## 11. Validation après remontage

Séquence à exécuter avant de considérer la RTC opérationnelle :

1. **Sans pile**, carte sous tension : vérifier que SDA et SCL reposent à
   3,3 V au repos et que le scan I2C rend exactement les adresses attendues.
2. **Pile insérée à l'endroit** : écrire `CTRL = 0x00` et `STATUS = 0x00`,
   poser une heure, puis **vérifier que les secondes avancent** sur au moins
   20 s — c'est le contrôle qui a manqué au composant défaillant.
3. Forcer une conversion de température (bit `CONV` du registre 0x0E) et
   **vérifier que le bit retombe** en moins de 200 ms, puis que la température
   lue est cohérente avec celle du SHT40 à 3 °C près.
4. **Écrire puis relire le registre `aging` (0x10)** : un refus d'écriture
   signale un composant non conforme, à refuser avant d'aller plus loin.
5. **Pile insérée volontairement à l'envers**, sous surveillance : vérifier
   que le bus reste sain et que le composant reste froid. C'est le test de la
   protection elle-même, et il ne coûte rien une fois D1 en place.
6. Couper puis rétablir l'alimentation : vérifier que **l'heure survit** à la
   coupure et que `OSF` reste à 0.

Le jeu de scripts utilisé pour la campagne du 8 septembre 2026 couvre les
points 1 à 4 et reste réutilisable tel quel.
