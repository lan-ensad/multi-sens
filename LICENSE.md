# Licences

Copyright © 2026 les contributeurs du projet multi-sens.

Le dépôt réunit trois sortes de contenus, chacune sous sa propre licence. Les
textes officiels complets sont dans [LICENSES/](LICENSES/).

| Contenu | Chemins | Licence |
|---|---|---|
| Matériel : schéma, circuit imprimé, fichiers de fabrication, boîtier | [kicad_multi-sens/](kicad_multi-sens/), [3d/](3d/) | [CERN-OHL-S-2.0](LICENSES/CERN-OHL-S-2.0.txt) |
| Logiciel : firmware MicroPython, outils PC, tâches de déploiement | [firmware/](firmware/) (hors `README.md`), [outils/](outils/), [.vscode/](.vscode/) | [GPL-3.0-or-later](LICENSES/GPL-3.0-or-later.txt) |
| Documentation | fichiers `*.md` | [CC-BY-SA-4.0](LICENSES/CC-BY-SA-4.0.txt) |

## Matériel — CERN-OHL-S-2.0

CERN Open Hardware Licence Version 2, variante « Strongly Reciprocal ». Toute
version modifiée du matériel distribuée ou fabriquée doit l'être sous la même
licence, sources comprises. La « Source Location » au sens de la section 4.1
est l'adresse publique de ce dépôt.

Ce matériel est fourni tel quel, sans garantie d'aucune sorte, notamment de
qualité marchande, de qualité satisfaisante ou d'adéquation à un usage
particulier (sections 6 et 7 de la licence).

## Logiciel — GPL-3.0-or-later

Ce programme est un logiciel libre : sa redistribution et sa modification
sont permises selon les termes de la GNU General Public License publiée par
la Free Software Foundation, version 3 de la licence ou, au choix, toute
version ultérieure. Il est distribué sans aucune garantie.

## Documentation — CC-BY-SA-4.0

Creative Commons Attribution – Partage dans les mêmes conditions 4.0
International.

## Éléments de tiers

- [kicad_multi-sens/bom/ibom.html](kicad_multi-sens/bom/ibom.html) est généré
  par [InteractiveHtmlBom](https://github.com/openscopeproject/InteractiveHtmlBom),
  dont le code embarqué reste sous licence MIT.
- Les modèles 3D de composants référencés par le circuit imprimé proviennent
  des bibliothèques KiCad, de la bibliothèque AMz3D et des fabricants, sous
  leurs licences propres. Les exports [3d/pcb.gltf](3d/pcb.gltf) et
  [3d/pcb.bin](3d/pcb.bin) en intègrent les maillages.
- Les fiches techniques, noms de produits et marques cités appartiennent à
  leurs détenteurs respectifs.
