#!/usr/bin/env python3
"""Enregistrer la sortie série de la carte multi-sens, horodatée, sans l'interrompre.

Contrairement à « mpremote repl », rien n'est envoyé à la carte : le firmware
continue de tourner. Chaque ligne reçue est préfixée de l'heure du PC, ce qui
date aussi les traces d'une carte dont l'horloge n'est pas réglée. Un
redémarrage de la carte fait disparaître le port USB quelques instants : la
perte est notée, et l'enregistrement reprend dès que le port revient.

Usage, depuis la racine du dépôt :

    python3 outils/console_horodatee.py                 # /dev/ttyACM0
    python3 outils/console_horodatee.py --port /dev/ttyACM1 --fichier essai.log

Passer TRACE = True dans firmware/reglages.py pour voir aussi chaque requête
DNS et HTTP. Arrêt par Ctrl-C.

Dépendance : pyserial, déjà installé avec mpremote.
"""

import argparse
import datetime
import sys
import time

try:
    import serial
except ImportError:
    sys.exit("pyserial absent : pip install --user pyserial (ou installer mpremote)")


def maintenant():
    """Heure du PC, à la milliseconde."""
    return datetime.datetime.now().isoformat(timespec="milliseconds")


def noter(sortie, texte):
    """Écrire une ligne horodatée dans le fichier et sur le terminal."""
    ligne = "%s  %s" % (maintenant(), texte)
    print(ligne, flush=True)
    sortie.write(ligne + "\n")
    sortie.flush()


def lire(port, sortie):
    """Recopier les lignes reçues jusqu'à la perte du port."""
    reste = b""
    while True:
        bloc = port.read(256)
        if not bloc:
            continue
        reste += bloc
        *lignes, reste = reste.split(b"\n")
        for ligne in lignes:
            noter(sortie, ligne.decode("utf-8", errors="replace").rstrip("\r"))


def main():
    analyse = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analyse.add_argument("--port", default="/dev/ttyACM0")
    analyse.add_argument("--fichier", default=None,
                         help="journal de sortie (défaut : console-AAAAMMJJ-HHMMSS.log)")
    args = analyse.parse_args()
    fichier = args.fichier or time.strftime("console-%Y%m%d-%H%M%S.log")
    print("Enregistrement dans", fichier, "- Ctrl-C pour arreter")
    perdu = None                     # motif de la dernière perte, noté une fois
    with open(fichier, "a", encoding="utf-8") as sortie:
        noter(sortie, "--- debut de l'enregistrement sur %s" % args.port)
        while True:
            try:
                with serial.Serial(args.port, 115200, timeout=1) as port:
                    noter(sortie, "--- port ouvert")
                    perdu = None
                    lire(port, sortie)
            except (serial.SerialException, OSError) as exc:
                if perdu is None:
                    perdu = str(exc)
                    noter(sortie, "--- port perdu (%s) : carte redemarree ou debranchee"
                          % perdu)
                time.sleep(1)
            except KeyboardInterrupt:
                noter(sortie, "--- fin de l'enregistrement")
                return


if __name__ == "__main__":
    main()
