# multi-sens — Station de mesure W/m², température, humidité (ESP32)

Fork du dispositif de mesure microclimatique du projet **H3 Sensing** (ANR-21-CE36-0012-02), décrit dans l'article de J. Kamara et al., « Détermination d'un profil d'exposition au stress thermique d'un participant de l'étude H3 Sensing », conférence IBPSA France, Lyon, 2026 (cf. [Sources](#sources)).

Instrument compact (boîte unique, pilotage **ESP32**) mesurant trois grandeurs :

| Grandeur | Unité | Capteur |
|---|---|---|
| Éclairement énergétique solaire | W/m² | fluxmètre radiatif **Captec** (thermopile) |
| Température d'air | °C | **Sensirion SHT40** |
| Humidité relative | % HR | **Sensirion SHT40** |

Montage sur **PCB maison en CMS** : XIAO ESP32S3 monté en module, ADS1115 (ADC 16 bits, puce nue) et étage d'amplification du signal Captec ; le SHT40 déporté par câble.

## Organisation du dépôt

| Chemin | Contenu |
|---|---|
| [firmware/](firmware/) | firmware MicroPython de la carte (XIAO ESP32S3) et sa documentation : [firmware/README.md](firmware/README.md) |
| [outils/](outils/) | outils PC : console série horodatée, essai d'endurance du portail |
| [kicad_multi-sens/](kicad_multi-sens/) | projet KiCad (schéma, PCB), Gerber, nomenclature interactive (`bom/ibom.html`) |
| [3d/](3d/) | boîtier : STL et 3MF d'impression, sources Blender, modèles du PCB et du SHT40 |
| [RESUME-ACHATS.md](RESUME-ACHATS.md) | résumé des capteurs et liste d'achats |
| [EVOLUTION-RTC.md](EVOLUTION-RTC.md) | conditions d'un retour de l'horloge matérielle (RTC) |
| [.vscode/tasks.json](.vscode/tasks.json) | tâches de test et de déploiement via `mpremote` |

## 1. Capteur W/m² — fluxmètre radiatif Captec

**Choix acté : [fluxmètre radiatif Captec](https://www.captec.fr/fluxmetre-radiatif) (thermopile) + amplificateur d'instrumentation + ADS1115** — capteur **livré** (devis OP/918086 du 23 juin 2026 : 286 € HT sans support, 336 € HT avec support aluminium 0,8×70×90 mm, option thermocouple T intégré +20 €). La thermopile offre une **fidélité spectrale** (réponse plate sur tout le spectre solaire) supérieure à la photodiode silicium d'un pyranomètre d'entrée de gamme ; choix cohérent avec le capteur de flux Captec du dispositif H3 Sensing d'origine (±4,3 W/m²).

| Caractéristique | Valeur |
|---|---|
| Type | Thermopile auto-alimentée (aucune alimentation requise) |
| Sortie | Différentielle, **bipolaire**, quelques µV/(W/m²) |
| **Sensibilité (certificat de calibration, exemplaire livré)** | **12,6 µV/(W/m²)** → 18,9 mV à 1500 W/m² |
| Format | Plaque 50 × 50 mm + zone de connexion 11 × 20 mm, épaisseur ~0,3 mm, fils PTFE 1 m |
| Spectre | Plat sur tout le rayonnement (flux radiatif total) |
| Incertitude (réf. H3 Sensing) | ±4,3 W/m² |

**Chaîne de mesure** : le signal faible (µV) impose un étage analogique dédié — ampli d'instrumentation zéro-drift **AD8237** + référence mi-alimentation **OPA333**, puis lecture différentielle `OUT − REF` par **ADS1115** (ADC 16 bits I2C, gain ×2 → 0,064 W/m²/bit au gain acté, très en deçà du ±4,3 W/m² du capteur). Schéma complet, valeurs des composants et calcul du gain : **section 3**.

Précisions sur les paramètres ADS1115 (à ne pas confondre) :
- **gain PGA** (×2/3 à ×16) : amplification interne du signal avant conversion — la mention « 2 à 5 Vcc » des fiches produit concerne l'alimentation du module, pas un seuil minimal de signal : des entrées de quelques µV à quelques centaines de mV sont précisément le domaine d'usage du PGA (`ads.setGain(...)`) ;
- **cadence d'échantillonnage** (8 à 860 éch/s) : paramètre indépendant du gain (`ads.setDataRate(...)`) — choisir 8–128 éch/s pour le log à 1 Hz, les cadences lentes intégrant davantage le bruit (<1 µV efficace à 8 éch/s).

## 2. Capteur T°/HR — Sensirion SHT40 (module DFRobot Fermion)

**Choix acté : [module SHT40 — Gotronic réf. 39125](https://www.gotronic.fr/art-capteur-t-h-sht40-47498.htm)** (DFRobot Fermion SEN0428, ~9,90 € TTC ; puce Sensirion SHT40), **déporté par câble** hors du boîtier électronique — module I2C compact, pas de PCB satellite. Raccordement par 4 fils (VCC / GND / SDA / SCL) via une embase sur le PCB porteur (connecteur à souder fourni, fixation par trous M2).

| Caractéristique | Valeur |
|---|---|
| Précision température | **±0,2 °C typ.** (0–75 °C) — meilleure que le dispositif H3 Sensing d'origine (±0,5 °C) |
| Précision humidité | **±1,8 % HR typ.** (25–75 %), ±2 % typ. sur 0–100 % — équivalente à l'origine (±2 %) |
| Interface | I2C (adresse 0x44), 4 fils VCC/GND/SDA/SCL, 3,3/5 V |
| Bibliothèque | Adafruit SHT4x ou DFRobot SHT4x (Arduino) / driver esp-idf disponible |

Conditions de montage déterminantes pour tenir ces précisions :
- placer le capteur **hors du boîtier électronique** (module déporté par câble) — l'ESP32 et l'alimentation échauffent l'air interne de 1 à 3 °C ;
- protéger du rayonnement direct par une **ouverture ventilée du boîtier imprimé 3D** (chicanes blanches), sans abri météo externe dédié ;
- option : activer ponctuellement le chauffage interne du SHT40 pour chasser la condensation après exposition humide.

## 3. Architecture analogique — étage d'entrée W/m² (Captec + AD8237 + OPA333 + ADS1115)

Étage d'entrée W/m² acté (cf. section 1) : le [fluxmètre radiatif Captec](https://www.captec.fr/fluxmetre-radiatif) est une **thermopile auto-alimentée** à sortie **différentielle de quelques µV/(W/m²)**, **bipolaire**. La chaîne ajoute un **amplificateur d'instrumentation zéro-drift AD8237** (gain µV→V — **en stock Farnell**, mono-alimentation rail-to-rail, conçu pour les front-ends capteur ; *variante : INA333* via Mouser/DigiKey) et une **référence mi-alimentation 1,65 V bufferisée (OPA333)** ; l'ADS1115 lit en **différentiel `OUT − REF`** (mesure ratiométrique, insensible à la valeur absolue de la référence). Cet étage **constitue l'entrée W/m²** et **consomme AIN0/AIN1** de l'ADS1115 ; aucun GPIO XIAO supplémentaire.

**Connexion du capteur Captec** : bornier 3 contacts (CAP+ / CAP− / blindage) en entrée de l'étage AD8237 — signal différentiel bipolaire en µV, aucune alimentation (thermopile auto-alimentée), aucun GPIO du XIAO consommé ; blindage → GND côté carte uniquement. Connecteur démontable préférable pour le réétalonnage périodique. Références sourcées (juin 2026) :
- intérieur — **embase châssis métallique 3 contacts à bague vissée [CAC3, Gotronic réf. 08584, 1,40 € TTC](https://www.gotronic.fr/art-embase-chassis-cac3-4934.htm)** + fiche femelle CAF3 assortie (perçage Ø 15,7 mm) ;
- extérieur — **paire IP67 mâle/femelle 3 contacts [CUI03, Gotronic réf. 49045, 12,90 € TTC](https://www.gotronic.fr/art-connecteurs-ip67-m-f-3-contacts-cui03-23052.htm)** (montage sur câble, −40/+95 °C, >100 cycles ; à combiner avec un presse-étoupe sur la boîte), ou embase panneau M8 3 voies IP67 chez Farnell (ex. TE Connectivity T4032014031-000, Lumberg RSMCK 3 — contacts dorés, qualité instrumentation) ;
- remarque signal faible : le signal Captec en **µV** rend la qualité des contacts critique — contacts dorés recommandés ; non garantis sur CAC3/CUI03, donc pour la meilleure stabilité métrologique préférer l'embase M8 industrielle.

```
ALIMENTATION ANALOGIQUE
  +3V3 (XIAO) ──[perle L1]──┬─ +3V3A ─┬────────┬────────┬────────
                            │         │        │        │
                          1µF       100nF    100nF    100nF
                            │       (C_AMP)  (C_OPA)  (C_ADS)
                           GND        GND      GND      GND

RÉFÉRENCE 1,65 V   (OPA333 en suiveur — sortie basse impédance obligatoire)
  +3V3A ─[R5 10k]─┬─[R6 10k]─ GND
                  ├─ 100nF ─ GND
                  └─► OPA333 +IN
       OPA333 : -IN=OUT ,  OUT─► VREF ,  V+=+3V3A ,  V-=GND

VOIE CAPTEUR   (paire torsadée blindée, la plus courte possible)
  Captec(+) ═[Rs1 10k]═╤═══════════════► AD8237 +IN(2) ─[Rb1 1M]─► VREF
                       │ Cd 470n  (entre +IN et -IN)
  Captec(−) ═[Rs2 10k]═╧═══════════════► AD8237 -IN(3) ─[Rb2 1M]─► VREF
       Ccm1 1n : +IN ─► GND      Ccm2 1n : -IN ─► GND
       blindage ─────────────────────────► GND (un seul côté)

AMPLI INSTRUMENTATION   (AD8237 MSOP-8 — contre-réaction de courant indirecte)
  brochage : 1=BW  2=+IN  3=-IN  4=-VS  5=+VS  6=REF  7=FB  8=VOUT
  +IN(2) ◄ Rs1   -IN(3) ◄ Rs2   -VS(4)=GND   +VS(5)=+3V3A   REF(6)=VREF
  BW(1) ─► GND   ◄── OBLIGATOIRE : basse bande passante (moins de bruit)
  VOUT(8) ─┬─────────────────────────────► ADS1115 AIN0
           └─[RF 100k]─ FB(7) ─[RG]─ REF(6)(=VREF)     G = 1 + RF/RG
  (variante INA333 : brochage TOUT AUTRE — RG unique, ni BW ni FB ; cf. datasheet)

CONVERSION   (ADS1115 = U1)
  AIN0 ◄ AD8237 VOUT(8)    AIN1 ◄ VREF    → différentiel AIN0-AIN1, gain ×2, 8–16 éch/s
  AIN2 / AIN3 ─► bornier J4 (réserve)
  VDD=+3V3A   GND   ADDR─►GND (0x48)   SDA/SCL ─► I2C XIAO D4/D5 (pull-ups 4,7k)
```
**Gain acté** — repères du schéma KiCad : **RF = R8 = 100 kΩ** (VOUT→FB) et **RG = R9 = 1,30 kΩ** (FB→VREF), soit **G = 77,9** (valeur en place au schéma et au PCB). Justification complète et méthode de choix : *Gain — calcul et valeurs usuelles* ci-dessous.


**Composants à ajouter**

| Réf | Composant / valeur | Rôle |
|---|---|---|
| U_AMP | **AD8237ARMZ-RL** (MSOP-8, zéro-drift — **Farnell, ~3,03 € en stock**) ; *variante* INA333AIDGKT (Mouser/DigiKey, non stocké Farnell FR) | ampli d'instrumentation (offset 30 µV, dérive ~0,3 µV/°C, CMRR 140 dB) ; **BW(1)→GND** |
| U_BUF | **OPA333AIDBVR** (SOT-23-5, zéro-drift) | buffer de la référence 1,65 V |
| RF (**R8**) | **100 kΩ 0,1 %** film mince, ≤ 25 ppm/°C (AD8237 : OUT→FB) | numérateur du gain (G = 1 + RF/RG) |
| RG (**R9**) | **1,30 kΩ 0,1 %** film mince, ≤ 25 ppm/°C, même famille que RF — valeur figée pour S = 12,6 µV/(W/m²) | règle le gain (FB→REF sur AD8237 ; RG unique sur INA333) |
| Rs1, Rs2 (**R1, R2**) | 10 kΩ 0,1 % **appairées** | filtre/EMI série |
| Rb1, Rb2 (**R3, R4**) | 1 MΩ | polarisation de la source flottante → VREF |
| Rd1, Rd2 (**R12, R13**) | 10 kΩ 0,1 % | diviseur mi-alimentation (→ OPA333 +IN) |
| Cd (**C1**) | 470 nF C0G/film | filtre différentiel (~17 Hz) |
| Ccm1, Ccm2 | 1 nF C0G **appairés** (≪ Cd) | filtre mode commun (préserve le CMRR) |
| C_AMP / C_OPA / C_ADS | 100 nF | découplage |
| C_BULK | 1 µF | réservoir +3V3A |
| L1 | perle de ferrite | isole +3V3A du numérique/RF |
| J_CAP | bornier 3 points (CAP+ / CAP− / blindage) | connecteur capteur |

**Sourçage (références exactes)** : ampli **AD8237ARMZ-RL** (Farnell, en stock ~3,03 €) — *variante* **INA333AIDGKT** chez **Mouser/DigiKey** (non stocké Farnell FR) ; buffer **OPA333AIDBVR** (SOT-23-5) ; ADC **ADS1115IDGST** ([Farnell réf. 3116563](https://fr.farnell.com/texas-instruments/ads1115idgst/ic-adc-16bit-860sps-lp-10msop/dp/3116563), VSSOP-10 puce nue ; éviter la variante automobile BQDGSRQ1). **Symbole KiCad AD8237** : à récupérer sur SnapEDA ou à créer d'après le brochage ci-dessus — **le symbole AD8236 n'est PAS compatible** (brochage tout autre : broches RG au lieu de FB/BW, alimentations permutées) ; seule **l'empreinte MSOP-8** (`Package_SO:MSOP-8_3x3mm_P0.65mm`) est commune aux deux. [Datasheet AD8237](https://www.farnell.com/datasheets/1648648.pdf).

### Gain — calcul et valeurs usuelles

**Valeur actée : RG = R9 = 1,30 kΩ** avec RF = R8 = 100 kΩ (G = 1 + RF/RG = 77,9), pour la sensibilité calibrée **S = 12,6 µV/(W/m²)** de l'exemplaire livré. Même formule et mêmes valeurs pour la variante INA333 (RG unique).

**Méthode en quatre étapes**

1. **Butée haute** — la sortie de l'AD8237 est référencée à VREF = 1,65 V sous un rail de 3,3 V : excursion physique ±1,65 V, soit ~±1,6 V utiles. L'ADS1115 en PGA ×2 (±2,048 V) étant plus large, c'est le rail 3,3 V qui limite. Cible retenue : **1,5 V**, laissant ~10 % de marge.
2. **Éclairement de conception** — **1500 W/m²**, couvrant le plein soleil (~1000–1100 W/m²) et les surcotes par réflexion nuageuse. Le flux radiatif net devenant négatif la nuit (refroidissement vers le ciel, ordre de −100 W/m²), la référence médiane reste indispensable, mais ce côté ne contraint pas le gain.
3. **Calcul** — `G = V_cible / (S × E_max)` puis `RG = RF / (G − 1)`. Ici : 12,6 µV × 1500 = 18,9 mV ; G = 1,5 / 0,0189 = 79,4 ; RG = 100 kΩ / 78,4 = **1276 Ω**.
4. **Arrondi à la valeur usuelle immédiatement SUPÉRIEURE** — un RG plus grand abaisse G, donc éloigne la saturation. 1276 Ω → **1,30 kΩ**, présente à la fois en **E24** et en **E96** (donc disponible aussi bien en 1 % qu'en 0,1 %).

**Vérification de la chaîne au gain acté**

| Grandeur | Valeur |
|---|---|
| Gain effectif `G = 1 + 100k/1,30k` | **77,9** |
| Sensibilité en sortie d'ampli `G × S` | 982 µV/(W/m²) |
| Sortie à 1000 W/m² (plein soleil) | 0,982 V |
| Sortie à 1500 W/m² | 1,473 V — 89 % de l'excursion utile |
| Saturation (rail à ~1,6 V de VREF) | **~1630 W/m²** |
| Résolution ADS1115 (PGA ×2, LSB 62,5 µV) | **0,064 W/m²/bit** |
| Flux net nocturne −150 W/m² | −0,147 V, largement dans la plage bipolaire |

L'excursion maximale de l'ampli (±1,6 V) restant sous les ±2,048 V du PGA ×2, l'ADC ne sature jamais avant l'étage analogique — comportement recherché.

**Autres sensibilités** (même cible 1,5 V à 1500 W/m², RF = 100 kΩ) — colonne E96 pour du 0,1 %, colonne E24 pour du 1 % courant :

| S Captec | G requis | RG calculé | **RG E96 (0,1 %)** | RG E24 (1 %) | Sortie à 1500 W/m² (E96) |
|---|---|---|---|---|---|
| 5 µV/(W/m²) | 200 | 503 Ω | **511 Ω** | 510 Ω | 1,475 V |
| 10 µV/(W/m²) | 100 | 1010 Ω | **1,02 kΩ** | 1,1 kΩ | 1,486 V |
| **12,6 µV/(W/m²)** *(exemplaire livré)* | **79,4** | **1276 Ω** | **1,30 kΩ** | 1,3 kΩ | **1,473 V** |
| 15 µV/(W/m²) | 66,7 | 1524 Ω | **1,54 kΩ** | 1,6 kΩ | 1,483 V |
| 20 µV/(W/m²) | 50 | 2041 Ω | **2,05 kΩ** | 2,2 kΩ | 1,494 V |

**Conseils sur le choix de la résistance**

- **Tolérance ou stabilité ?** L'erreur de gain *absolue* est entièrement absorbée par le coefficient d'étalonnage firmware : une résistance à 1 % ne dégrade pas la mesure une fois l'étalonnage fait. Ce qui compte est la **dérive thermique** — préférer du **film mince ≤ 25 ppm/°C** (typique des 0,1 %) au film épais (100–200 ppm/°C), et prendre **RF et RG dans la même famille et le même boîtier** pour que leurs dérives se compensent. Ordre de grandeur : 50 ppm/°C non compensés sur 20 °C d'écart ≈ 0,1 % de gain ≈ 1,5 W/m² à 1500 W/m².
- **Valeur manquante en stock** : combiner **deux résistances en série** (ex. 1,2 kΩ + 100 Ω) ou en parallèle — la dérive reste celle de la famille, mais deux empreintes sont mobilisées. Prévoir au layout **deux empreintes 0805 en série pour RG** offre en prime un ajustement fin après mesure, sans refabrication.
- **Plancher** : ne pas descendre RG sous ~100 Ω — les quelques dizaines de mΩ des pistes et soudures deviennent alors une erreur de gain non négligeable, et le courant prélevé sur VOUT croît. Sans objet à 1,30 kΩ.
- **Plafond** : conserver RF = 100 kΩ plutôt que d'augmenter G en abaissant RF. Le réseau RF+RG ≈ 101 kΩ prélève ~15 µA sur VOUT à pleine échelle, sans effet ; un réseau beaucoup plus résistif ajouterait bruit et sensibilité aux fuites.
- **Ne pas surdimensionner le gain** : dès G ≈ 11, le LSB de 62,5 µV vaut déjà ~1,1 W/m², bien sous l'incertitude capteur de ±4,3 W/m². Le gain ne sert donc pas la résolution mais à éloigner le signal du bruit d'entrée de l'ADS1115 ; inutile de dépasser ce que dicte la pleine échelle.
- **Indépendant de RG** : l'offset RTI de l'AD8237 (30 µV max, dérive 0,3 µV/°C) ne se réduit pas par le gain. À S = 12,6 µV/(W/m²), il pèse **2,4 W/m²** (dérive 0,024 W/m²/°C) — sous l'incertitude capteur, et 2,5 fois moins qu'au plancher de 5 µV/(W/m²) du devis.
- **Bande passante** : GBW ~200 kHz de l'AD8237 → ~2,6 kHz à G = 77,9, sans conséquence pour un log à 1 Hz ; BW(1) → GND réduit encore bande et bruit.
- **Dérisquage sur un nouvel exemplaire de capteur** : monter provisoirement RG = 1 kΩ (G = 101), relever la sortie sous éclairement connu, puis figer la valeur définitive.

**Connexions clés (récapitulatif net → broches)**

| Net | Connecté à |
|---|---|
| **VREF** (1,65 V) | OPA333 OUT, AD8237 REF(6), **RG = R9** (extrémité), **ADS1115 AIN1**, Rb1, Rb2 |
| **AMP_OUT** | AD8237 VOUT(8) → **ADS1115 AIN0** et → RF |
| **FB** (gain) | AD8237 FB(7) ↔ RF = R8 (vers VOUT) ↔ RG = R9 (vers REF/VREF) |
| **+3V3A** | AD8237 +VS(5), OPA333 V+, ADS1115 VDD, R12 (haut du diviseur), découplages, sortie perle L1 |
| **GND** | AD8237 −VS(4) **et BW(1)**, OPA333 V-, ADS1115 GND + **ADDR**, R13 (bas du diviseur), Ccm1/Ccm2, blindage (un côté) |
| **CAP+ / CAP−** | Captec (J3) → Rs1/Rs2 = R1/R2 → AD8237 +IN(2) / -IN(3) |

**Correspondance repères de ce document ↔ schéma KiCad** (netlist du 3 septembre 2026) — les repères R5, R6 et R7 du schéma sont des pull-ups (~RST du DS3231, ALERT/RDY de l'ADS1115, ~INT/SQW du DS3231), R10 et R11 les pull-ups I2C 4,7 kΩ : ne pas les confondre avec les repères génériques employés ici. **R5 et R7 sont devenus sans objet** depuis le retrait de U3, cf. section 4 — leurs nets ne rejoignent aucun autre composant.

| Ce document | Schéma | Valeur | Rôle |
|---|---|---|---|
| RF | **R8** | 100 kΩ | gain, VOUT→FB |
| RG | **R9** | **1,30 kΩ** | gain, FB→VREF |
| Rs1 / Rs2 | **R1 / R2** | 10 kΩ | série d'entrée |
| Rb1 / Rb2 | **R3 / R4** | 1 MΩ | polarisation vers VREF |
| Rd1 / Rd2 | **R12 / R13** | 10 kΩ | diviseur 1,65 V |
| Cd | **C1** | 470 nF | filtre différentiel |
| Ccm1 / Ccm2 | *absents du schéma* | 1 nF | filtre mode commun — **à ajouter** |
| C_BULK / L1 / +3V3A | *absents du schéma* | 1 µF / perle | découplage analogique — **à ajouter** |
| J_CAP | **J3** | bornier **2 points** | schéma sans contact de blindage — **à revoir** |

**Montage / mise en œuvre**

- **+3V3A** dérivé du +3V3 XIAO via la **perle de ferrite + 1 µF** (isole le bruit numérique) ; **plan de masse analogique** sous l'étage ;
- **Rs et Ccm appairés** (0,1 %, C0G) pour préserver le CMRR ; **Ccm ≪ Cd** ;
- **calibration « noir »** : occulter le capteur, relever l'offset (code ADC), le soustraire en firmware ;
- **sensibilité de l'exemplaire livré : 12,6 µV/(W/m²)** — au-delà du seuil de ~10 µV/(W/m²) qui rend offset et dérive de l'ampli négligeables (2,4 W/m² d'offset RTI) : le zéro automatique périodique n'est pas nécessaire, la compensation T° via le SHT40 reste optionnelle ;
- connecteur capteur **sans alimentation** (thermopile auto-alimentée) — aucun +3V3 sur ce bornier ;
- fabrication : ADS1115 VSSOP au pas de 0,5 mm (fer fin ou refusion) ; AD8237/OPA333 MSOP-8 / SOT-23-5 sans difficulté.

**Conversion firmware**

```cpp
// gain ×2 → LSB 62,5 µV ; G = 1 + RF/RG (AD8237, RF = R8 = 100k, RG = R9 = 1,30k)
const float G = 77.92f;                       // 1 + 100k/1,30k
const float S = 12.6e-6f;                     // V/(W/m²), certificat de calibration Captec
int16_t raw = ads.readADC_Differential_0_1();
float vdiff = raw * 62.5e-6;                  // tension différentielle (V)
float wm2   = (vdiff - v_offset) / (G * S);   // 0,064 W/m²/bit ; v_offset = capteur occulté
// option : S_eff = S * (1 + alpha * (T_sht40 - T_cal));  // compensation thermique
```

## 4. Validation sur carte montée — 8 et 9 septembre 2026

Campagne menée sur la carte complètement assemblée, XIAO ESP32S3 sur
`/dev/ttyACM0`, MicroPython 1.28.0 (`ESP32_GENERIC_S3`), bus I2C SDA = D4 =
GPIO5, SCL = D5 = GPIO6.

| Fonction | Verdict | Mesure |
|---|---|---|
| Bus I2C | **conforme** | 0x44 et 0x48 vues 10 fois sur 10 à 100 kHz, lignes au repos à 3,3 V |
| SHT40 (T°/HR) | **conforme** | **80 relevés sur 80**, aucun CRC faux |
| Chaîne Captec → AD8237 → ADS1115 | **conforme le 8, défaillante le 9** | 80 conversions sur 80, puis réinitialisations répétées |
| DS3231 (horodatage) | **défaillant, composant retiré** | oscillateur muet, cf. ci-dessous |

### SHT40

Numéro de série `0x14A05790`. **T = 25,85 °C** (étendue 0,06 °C sur 80
relevés), **HR = 46,77 %** (étendue 0,11 %). Chaque mot de 16 bits validé par
son CRC-8 : aucune somme fausse sur l'ensemble de la campagne.

### Chaîne W/m²

Points de polarisation, mesurés par l'ADS1115 en PGA ±4,096 V :

| Point | Mesure | Attendu |
|---|---|---|
| AIN0 = VOUT de l'AD8237 | 1,6405 V | ≈ VREF au repos |
| AIN1 = VREF de l'OPA333 | 1,6401 V | 3V3/2 ; le 3V3 relevé vaut ≈ 3,28 V |

VOUT et VREF sont à **0,4 mV l'un de l'autre** : la sortie de l'ampli repose
pratiquement sur sa référence, comportement attendu d'une thermopile au repos.

Différentiel AIN0−AIN1, PGA ±2,048 V (LSB 62,5 µV → **0,0637 W/m² par bit**) :

| Grandeur | Valeur |
|---|---|
| **Zéro à retrancher** (capteur au repos) | **+0,61 mV → +0,62 W/m²** |
| Bruit à 8 SPS (écart-type) | 10,8 LSB → **0,69 W/m²** |
| Dispersion après moyennage de 16 lectures à 8 SPS | **0,12 W/m²** |

Le bruit décroît en racine de la bande passante — rapport de 4,19 mesuré entre
128 et 8 SPS pour un rapport théorique de 4,0 : bruit large bande, sans raie
50 Hz dominante. **Retenir 8 SPS avec moyennage ×16** plutôt que les 128 SPS
par défaut de l'ADS1115 : 0,12 W/m² de dispersion pour 2 s d'intégration,
contre 4,4 W/m² sur une lecture isolée à la cadence par défaut.

### DS3231 (U3) — défaillance et retrait

Le composant n'a jamais fonctionné : oscillateur muet dès le premier essai
(heure figée sur 18 s de surveillance, bit `CONV` armé qui ne retombe jamais,
température interne bloquée à 0,00 °C), et **registre `aging` refusant toute
écriture** — signature d'un die défectueux ou d'un composant non authentique.
L'interface I2C répondait pourtant normalement.

Une pile CR2032 introduite à l'envers dans J2 a ensuite appliqué −3 V sur
VBAT et provoqué un **latch-up**, mesuré : fuite de 1,7 kΩ sur SDA et 6,5 kΩ
sur SCL, là où une entrée CMOS saine dépasse 10 MΩ. La coupure d'alimentation
a levé le latch-up, mais le composant a gardé des séquelles — écritures non
retenues — et **polluait le bus au point de rendre les deux autres circuits
inutilisables** : 0 % de transactions abouties sur l'ADS1115, 0 à 98 % sur le
SHT40 selon la fréquence, alors même que 0x68 n'était jamais adressée.

Après dessoudage de U3, la campagne rend **100 % sur les deux circuits à
100 kHz, sans aucune récupération de bus**. Le retrait a par ailleurs
**divisé le zéro de la chaîne analogique par 15** (de +9,58 à +0,62 W/m²) et
réduit son bruit d'un tiers : le composant en défaut polluait aussi les rails
3V3 et GND, décalant la référence de l'OPA333.

**Décision actée** : le projet se passe d'horloge matérielle. Sur un réseau
existant, la carte **synchronise son heure sur un serveur de temps** au
démarrage puis toutes les heures, fuseau et heure d'été compris — la datation
des journaux est alors juste sans intervention. En point d'accès, l'heure se
règle depuis la page, réglage qui tient jusqu'à la coupure suivante. Le retour
éventuel d'une RTC, avec la protection de pile qui manquait, est instruit dans
[EVOLUTION-RTC.md](EVOLUTION-RTC.md) — la synchronisation réseau en retire
toutefois l'essentiel de l'intérêt pour une station raccordée.

### ADS1115 (U1) — défaillance constatée le 9 septembre 2026

Le convertisseur, nominal la veille (80 conversions sur 80, 49 lignes de
journal cohérentes), **se réinitialise désormais des dizaines de fois par
seconde**. La démonstration est directe : après écriture de la consigne
`0x0403`, six relectures immédiates la confirment, puis la valeur revient
seule à `0x8583` — la configuration de sortie d'usine — sans qu'aucune
écriture n'ait eu lieu.

| Délai après écriture | Consigne encore en place |
|---|---|
| 10 ms | **6 fois sur 6** |
| 30 ms et au-delà | **0 fois sur 6** |

En configuration d'usine, le circuit repasse en conversion unique : son
registre de résultat garde zéro, valeur que le firmware publiait comme une
mesure de 0,00 W/m². Ce n'est plus le cas — la consigne est vérifiée avant
chaque lecture et `wm2` vaut `null` tant qu'elle n'est pas appliquée.

**Le cœur analogique fonctionne encore.** Une conversion unique déclenchée
puis lue dans les 10 ms rend des valeurs plausibles, 10 fois sur 10. La panne
porte donc sur l'alimentation ou la remise à zéro du circuit, non sur son
convertisseur.

**Hypothèse de travail : soudure défaillante sur VDD (broche 8) ou GND
(broche 3).** L'ADS1115 est en VSSOP-10 au pas de 0,5 mm, le composant le plus
délicat de la carte, et voisine l'emplacement du DS3231 dessoudé la veille.
Un contact d'alimentation intermittent produit exactement ce tableau : le
circuit répond sur SDA et SCL, correctement soudées, mais redémarre sans cesse.
Le latch-up subi la veille par le rail 3V3 commun a pu contribuer.

**À faire** : reprendre les soudures de U1 au fer fin et au flux, VDD et GND
d'abord, inspecter à la loupe, vérifier le découplage 100 nF associé, puis
relancer le test de la section 9 du [README firmware](firmware/README.md).

**Toujours présente le 10 décembre 2026** : toute conversion de plus de ~8 ms
fait retomber le circuit à sa configuration d'usine, 128 SPS seul aboutit.
Le firmware s'y est adapté (premier relevé juste, repli à 128 SPS, bruit
accru) ; détail des essais en section 9 du [README firmware](firmware/README.md).

### Effet de bord sur le bus

Le bus tourne désormais à **40 kHz** au lieu de 100 kHz. Le SHT40, déporté par
câble sur le bornier J1, décroche entre 50 et 80 kHz — 3 % de transactions
abouties à 80 kHz, contre 100 % à 40 et 50 kHz — quand l'ADS1115 soudé tient
les 100 kHz. L'échec du SHT40 laissait ensuite le bus dans un état qui faisait
échouer l'ADS1115, d'où l'impression que les deux capteurs tombaient ensemble.

À 40 kHz, Wi-Fi actif : **120 transactions sur 120 pour chacun**. Un câble plus
court et torsadé, ou des pull-ups ramenés de 4,7 à 2,2 kΩ, rendraient les
100 kHz — à porter à la prochaine révision.

## 5. Modifications à intégrer à la prochaine révision du PCB

État au 3 septembre 2026 — schéma et PCB KiCad 10, gerbers régénérés le matin même, **ERC 0 erreur / 8 avertissements**, **DRC 0 erreur / 36 avertissements**, parité schéma/PCB correcte, aucun pad non connecté, contour de carte valide. La valeur de gain **R9 = 1,30 kΩ** est en place au schéma, au PCB et à la nomenclature.

**Mise à jour du 8 septembre 2026** — U3 (DS3231), J2 (porte-pile), R5 et R7 (ses pull-ups) sortent du périmètre : le composant a été dessoudé et l'horodatage matériel abandonné, cf. section 4. Les retirer du schéma libère de la place au layout, à moins de reprendre la RTC selon [EVOLUTION-RTC.md](EVOLUTION-RTC.md), qui décrit la protection de pile manquante.

Les écarts ci-dessous ne bloquent pas la fabrication mais dégradent la mesure ou la maintenabilité. Les traiter **avant lancement du PCB** tant que la fenêtre est ouverte : les postes analogiques se paient alors en composants quasi gratuits et une heure de layout, contre un bodge fragile ou impossible ensuite.

### Contexte de layout déterminant

- **U2 (AD8237) est à 18 mm de U4 (XIAO ESP32S3)**, module portant l'antenne Wi-Fi 2,4 GHz : un étage d'entrée à 12,6 µV/(W/m²) voisine une radio émettant par bouffées de 100 mA et plus — couplage RF direct sur les entrées et pollution conduite du rail +3V3 commun.
- **Le PCB ne comporte aucune via** (196 segments dont 29 en B.Cu) : les plans de masse F.Cu et B.Cu ne sont cousus que par les 23 pastilles traversantes des borniers et du XIAO.

### Priorité 1 — découplages et masse analogique (à faire avant fabrication)

| Manque | Effet | Rattrapable après fabrication ? |
|---|---|---|
| **100 nF sur le point milieu du diviseur R12/R13** (absent : `Net-(U5-+)` = R12.2 + R13.1 + U5.3, sans condensateur, alors que le schéma de principe le prescrit) | bruit du diviseur et du rail reporté sur VREF ; la lecture ratiométrique `OUT − REF` le compense en basse fréquence, plus au-delà de la bande de l'ampli | **oui, facilement** — 0805 en volante entre la jonction R12/R13 et un plan GND |
| **Ccm1, Ccm2 — 1 nF C0G appairés** sur +IN et −IN vers GND | aucun filtrage de mode commun HF ; le CMRR de l'AD8237 s'effondre en HF et la rectification RF produit un **offset continu parasite** indiscernable d'un vrai flux. Cd (C1, 470 nF) ne filtre que le mode différentiel (~17 Hz avec R1/R2) | **mal** — soudure au ras d'un MSOP-8 au pas de 0,65 mm, et deux capacités dépareillées **dégradent** le CMRR : un bodge approximatif est contre-productif |
| **Perle de ferrite L1 + 1 µF** créant un rail **+3V3A** distinct | l'analogique partage sans filtrage le rail du Wi-Fi | **non** — impose de couper une piste d'alimentation et d'insérer la perle en l'air |
| ~~**Découplages 100 nF par circuit** : 3 (C2–C4) pour quatre circuits alimentés (U1, U2, U3, U5)~~ | **résolu par le retrait de U3** : trois découplages pour les trois circuits restants (U1, U2, U5) | sans objet |
| **Couture de vias entre les plans GND**, en particulier sous l'étage analogique et entre celui-ci et le XIAO | masse commune de forte impédance sous une source RF proche | non |

- **Pull-ups I2C R10/R11 à 4,7 kΩ pour un SHT40 déporté par câble** : le
  capteur décroche au-delà de 50 kHz, mesuré le 9 septembre 2026. Les ramener
  à **2,2 kΩ** accélère les fronts sans dépasser le courant admissible des
  broches ; un câble plus court et torsadé y contribue autant. Rattrapable
  après fabrication — deux 0805 à remplacer.

### Priorité 2 — propreté du projet et de la fabrication

- **Moignon de piste** `track_dangling` : +3V3 de 35 µm à (150,40 ; 76,23), près de U1 — à supprimer.
- **Sérigraphie** : références de U2 et U4 à 0,64 mm pour un minimum de 0,80 mm (`text_height`) ; 15 `silk_over_copper` et le chevauchement de la référence de R2 sur R4 — cosmétique, mais gêne le repérage au montage.
- **Bibliothèques non autonomes** : `AD8237ARMZ` et `Seeed_Studio_XIAO_Series` sont cherchées sous `/usr/share/kicad/` et absentes de la table du projet (symboles seulement mis en cache dans les fichiers) — d'où aussi les 16 `lib_footprint_mismatch` au DRC. À rapatrier dans un dossier `lib/` référencé en `${KIPRJMOD}` avant tout partage ou archivage.
- **Typage des broches du symbole AD8237 maison** : BW, −VS et +VS déclarées « Bidirectionnel » au lieu de `power_in` / `passive` — origine des 3 avertissements `pin_to_pin`.
- **Labels I2C** : `ADS_SDA`/`RTC_SDA` et `ADS_SCL`/`SHT_SCL` désignent le même net (`multiple_net_names`) — un label unique `I2C_SDA`/`I2C_SCL` lèverait l'ambiguïté.

### Priorité 3 — bornier capteur J3 (non urgent)

J3 est câblé en bornier **2 points** (CAP+ / CAP−) là où la section 3 prescrit 3 points avec reprise de blindage.

- Un blindage est une simple liaison de masse, **sans contrainte de position** : il se reprend après coup sur n'importe quelle pastille GND, un trou de fixation ou une cosse, sans dégrader la mesure.
- La pertinence du contact dépend du câble livré — le devis Captec mentionne des **fils PTFE de 1 m** sans préciser de blindage. Vérifier sur l'exemplaire reçu avant d'engager la modification.
- À défaut de blindage, **torsader la paire** sur toute la longueur apporte déjà l'essentiel de l'immunité en mode commun.

### Divergences documentaires résiduelles

- ~~**J2 = porte-pile CR2032** au schéma et à la nomenclature, alors que la documentation d'achat annonce une CR1220~~ — **sans objet** depuis le retrait de U3 : plus aucune pile au montage. À trancher seulement si la RTC revient, cf. [EVOLUTION-RTC.md](EVOLUTION-RTC.md).
- **J1 étiqueté « SHT-41 »** pour un capteur SHT40.

## Sources

- Article source : J. Kamara, F. Filaine, A. Grados, B. Chaix, J. Bigorgne, L. Royon, M. Hendel, « Détermination d'un profil d'exposition au stress thermique d'un participant de l'étude H3 Sensing », conférence IBPSA France, Lyon, 2026 — projet ANR H3 Sensing (ANR-21-CE36-0012-02)
- **Capteur W/m² livré — [Captec — fluxmètres radiatifs (thermopile)](https://www.captec.fr/fluxmetre-radiatif)** · devis Captec OP/918086 du 23 juin 2026 (non publié) · sensibilité calibrée **12,6 µV/(W/m²)** · étage ampli : [datasheet AD8237](https://www.farnell.com/datasheets/1648648.pdf) (AD8237ARMZ-RL, Farnell) · OPA333AIDBVR (Farnell/Mouser)
- **Capteur T°/HR acté — [module SHT40, Gotronic réf. 39125](https://www.gotronic.fr/art-capteur-t-h-sht40-47498.htm)** (DFRobot Fermion SEN0428, déporté par câble) · [datasheet Sensirion SHT4x](https://sensirion.com/resource/datasheet/sht4x) · lib Adafruit/DFRobot SHT4x
- ADC W/m² : **[ADS1115IDGST, Farnell réf. 3116563](https://fr.farnell.com/texas-instruments/ads1115idgst/ic-adc-16bit-860sps-lp-10msop/dp/3116563)** (VSSOP-10, puce nue) · [datasheet TI ADS111x](https://www.ti.com/lit/ds/symlink/ads1115.pdf) · [lib Adafruit ADS1X15](https://github.com/adafruit/Adafruit_ADS1X15)
- Connecteur capteur Captec : [embase châssis CAC3 — Gotronic réf. 08584, 1,40 € TTC](https://www.gotronic.fr/art-embase-chassis-cac3-4934.htm) (intérieur) · [paire IP67 M/F 3 contacts CUI03 — Gotronic réf. 49045, 12,90 € TTC](https://www.gotronic.fr/art-connecteurs-ip67-m-f-3-contacts-cui03-23052.htm) (extérieur) · embases panneau M8 3 voies IP67 : [TE Connectivity T4032014031-000 — Farnell 2817794](https://fr.farnell.com/te-connectivity/t4032014031-000/connect-capteur-m8-male-3-voies/dp/2817794) · [Lumberg RSMCK 3 — Farnell 2673233](https://fr.farnell.com/lumberg-automation/rsmck-3/connecteur-de-capteur-m8-embase/dp/2673233)

## Licences

- Matériel ([kicad_multi-sens/](kicad_multi-sens/), [3d/](3d/)) : [CERN-OHL-S-2.0](LICENSES/CERN-OHL-S-2.0.txt)
- Logiciel ([firmware/](firmware/), [outils/](outils/)) : [GPL-3.0-or-later](LICENSES/GPL-3.0-or-later.txt)
- Documentation : [CC-BY-SA-4.0](LICENSES/CC-BY-SA-4.0.txt)

Détail et éléments de tiers : [LICENSE.md](LICENSE.md).
