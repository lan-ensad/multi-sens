# multi-sens — Résumé capteurs & liste d'achats

Synthèse de la nomenclature (détails complets : [README.md](README.md)). Station ESP32 mesurant **éclairement solaire (W/m²)**, **température (°C)** et **humidité relative (% HR)**, log 1 Hz horodaté sur microSD, export Wi-Fi optionnel.

**Capteurs retenus : Captec (flux radiatif, W/m², livré — sensibilité calibrée 12,6 µV/(W/m²)) + Sensirion SHT40 (T°/HR).**
**Montage : PCB maison en CMS** (puces nues) ; le XIAO ESP32S3 est monté en module sur le PCB porteur.

Prix relevés en juin 2026.

> **État au 8 septembre 2026 — l'horodatage matériel est abandonné.** Le DS3231 (U3) monté sur la carte s'est révélé défaillant à la mise au point, puis a été détruit par une pile insérée à l'envers ; le composant a été dessoudé et l'heure se règle désormais depuis la page du portail. Les postes « RTC » et « Pile RTC » de la liste ci-dessous sont **sans objet** en l'état. Analyse complète : [README.md — section 4](README.md) ; conditions d'un retour de la RTC : [EVOLUTION-RTC.md](EVOLUTION-RTC.md).

## Fonctionnalités couvertes

| Fonction | Réalisée par |
|---|---|
| Mesure éclairement solaire W/m² | Capteur Captec (thermopile) + ampli d'instrumentation + ADC 16 bits différentiel |
| Mesure température + humidité | SHT40 (module DFRobot Fermion, Gotronic réf. 39125) déporté par câble |
| ~~Horodatage précis~~ | ~~RTC DS3231 ±2 ppm + pile de sauvegarde~~ — **abandonné le 8 septembre 2026** : heure réglée depuis la page du portail, valable jusqu'à la coupure suivante |
| Stockage local | microSD (intégrée au module XIAO Sense) |
| Calcul / Wi-Fi / BLE | XIAO ESP32S3 (MQTT/HTTP, synchro NTP) |
| Alimentation | USB-C 5 V secteur, ou LiPo 3,7 V (chargeur intégré au XIAO) |

L'ADS1115 et le SHT40 cohabitent sur **un seul bus I2C** (adresses 0x48 et 0x44), sans multiplexeur. Pull-ups I2C portés par le PCB. L'adresse 0x68 était celle du DS3231, retiré depuis.

## Liste d'achats (montage PCB)

| Poste | Référence | Fournisseur | Prix TTC |
|---|---|---|---|
| **Capteur W/m²** | **Fluxmètre radiatif Captec 50 × 50 mm (thermopile, auto-alimenté) — livré, S = 12,6 µV/(W/m²)** | **Captec, devis OP/918086 du 23/06/2026** | **343,20 € TTC** (286 € HT sans support ; 403,20 € TTC avec support alu 0,8×70×90 mm ; option thermocouple T +24 € TTC) |
| Ampli d'instrumentation | AD8237ARMZ-RL (MSOP-8) — *variante INA333* | Farnell | ~3 € |
| Buffer référence 1,65 V | OPA333AIDBVR (SOT-23-5) | Farnell / Mouser | ~2 € |
| ADC | ADS1115IDGST (VSSOP-10, puce nue) | Farnell | ~4 € |
| ~~RTC~~ | ~~DS3231SN#T&R (SO-16, ±2 ppm TCXO, puce nue)~~ — **poste abandonné** | Farnell | ~~~8 €~~ |
| Capteur T°/HR | Sensirion SHT40 — module DFRobot Fermion (SEN0428, déporté) | Gotronic réf. 39125 | ~9,90 € |
| Résistances + condensateurs | RF = 100 kΩ et **RG = 1,30 kΩ** (film mince 0,1 %, ≤ 25 ppm/°C, même famille), Rs/Rb/diviseur (0,1 %), Cd, Ccm, découplages, perle ferrite, bornier, porte-pile | Farnell | ~10 € |
| MCU + microSD | XIAO ESP32S3 Sense (monté en module) | Gotronic réf. 38234 | 16,90 € |
| ~~Pile RTC~~ | ~~CR1220 lithium 3 V~~ — **poste abandonné** | Gotronic / commerce | ~~~1 €~~ |
| Carte microSD | FAT32, ≤ 32 Go | — | ~8 € |
| PCB porteur | Fabrication (JLCPCB/PCBWay, petite série) | — | ~10 € |

**Sous-total électronique hors capteur Captec : ~70 € TTC.**
**Total projet : ~413 € TTC** (capteur sans support) ou **~473 € TTC** (capteur avec support aluminium), option thermocouple T intégré +24 € TTC.

> Tout est sourçable chez **Farnell** (puces nues + R/C) sauf le XIAO et le module SHT40 (Gotronic) et la microSD.

## Étage d'entrée W/m² (Captec)

Le Captec est une thermopile **auto-alimentée** à sortie **différentielle de quelques µV/(W/m²)**, **bipolaire**. Sa lecture nécessite :

- un **amplificateur d'instrumentation zéro-drift AD8237** (gain µV → V, BW→GND), *variante INA333* ;
- une **référence mi-alimentation 1,65 V bufferisée (OPA333)** pour mesurer le signal bipolaire ;
- l'**ADS1115** lisant en différentiel `OUT − REF` (gain ×2, 0,064 W/m²/bit).

**Gain acté** : RF = R8 = 100 kΩ, **RG = R9 = 1,30 kΩ** → G = 77,9, soit 1,473 V à 1500 W/m² (89 % de l'excursion utile, saturation vers 1630 W/m²). Valeur déduite de la sensibilité calibrée 12,6 µV/(W/m²) ; méthode de calcul, sensibilités voisines et choix des séries E24/E96 : [README.md — section 3, « Gain — calcul et valeurs usuelles »](README.md).

Aucun GPIO du XIAO supplémentaire, aucune alimentation sur le bornier capteur. Schéma complet, valeurs des résistances/condensateurs et réglage du gain : [README.md — section 3](README.md).

## Conception PCB

- **PCB porteur** (seul PCB à fabriquer) : XIAO ESP32S3 Sense en module (conserve microSD, USB-C, Wi-Fi, chargeur LiPo sans routage RF) + ADS1115 + pull-ups I2C + étage d'entrée Captec (AD8237 + OPA333) + embase 4 fils pour le SHT40 déporté. *La révision fabriquée porte en outre un DS3231 et un porte-pile, tous deux abandonnés depuis.*
- **T°/HR déporté** : module DFRobot Fermion SHT40 relié par câble 4 fils, placé hors du boîtier électronique (isolation thermique vis-à-vis de l'ESP32, indispensable pour tenir le ±0,2 °C) — pas de PCB dédié.

Datasheets, empreintes KiCad, calcul du gain et directives de layout : [README.md — section 3](README.md). Contraintes : ADS1115 (VSSOP 0,5 mm) en refusion ; le module SHT40, pré-assemblé, ne demande aucune soudure CMS (seul un connecteur 4 fils à souder).
