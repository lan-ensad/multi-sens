# multi-sens — firmware de la station de mesure
#
# Point d'entrée exécuté à chaque mise sous tension de la carte. Tout le
# fonctionnement est tenu par des modules séparés, chacun responsable d'une
# seule chose :
#
#   sante.py        durée de fonctionnement, chien de garde, journal d'évènements
#   reglages.py     cadence d'acquisition et réglages retenus dans config.json
#   horloge.py      date et heure : synchronisation réseau, réglage manuel
#   acquisition.py  bus I2C et relevés des capteurs
#   journal.py      enregistrement CSV sur la carte microSD
#   gabarit.py      marqueurs de index.html
#   web.py          primitives HTTP : lecture d'une requête, émission d'une réponse
#   routes.py       aiguillage des requêtes du portail
#   reseau.py       point d'accès Wi-Fi et DNS « attrape-tout »
#   portail.py      boucle : cadence d'acquisition et évènements réseau
#
#   sht40.py        pilote du capteur T°/HR, partagé avec test_sht40.py
#   ads1115.py      pilote du convertisseur W/m², partagé avec test_ads1115.py
#   carte_sd.py     montage de la microSD, partagé avec test_sd.py
#
# Supervision : le chien de garde est armé avant tout le reste, imports
# compris ; une exception échappée au portail est consignée dans
# evenements.log, puis la carte redémarre. Sous « mpremote run », ni l'un ni
# l'autre : l'erreur reste affichée dans le terminal.
#
# Cible : Seeed XIAO ESP32S3 sous MicroPython.

import sante

# Les modules restent importables un à un pour des essais au REPL ; le portail
# ne démarre que lorsque ce fichier est exécuté (boot de la carte ou
# mpremote run).
if __name__ == "__main__":
    sante.armer()
    try:
        import portail
        portail.demarrer()
    except Exception as exc:
        sante.erreur("arret du portail", exc)
        if not sante.production:
            raise
        sante.redemarrer("arret du portail sur erreur")
    finally:
        # Atteint après Ctrl-C, ou en essai : la main revient au REPL, que le
        # chien de garde ne doit pas interrompre.
        sante.relacher()
