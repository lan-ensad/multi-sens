# multi-sens — test minimal de la carte microSD
#
# Verifier que la carte inseree dans le lecteur de la carte d'extension Sense
# est detectee, montee en FAT, lisible et inscriptible, puis mesurer le debit.
#
# Execution sans ecriture sur la memoire du XIAO :
#     mpremote connect auto run firmware/test_sd.py
#
# Le module carte_sd.py doit etre present sur la carte.

import os
import time
import carte_sd

ESSAI = "/sd/multi-sens-essai.bin"
BLOC = 4096          # taille d'un bloc d'ecriture
BLOCS = 64           # 64 x 4 ko = 256 ko ecrits puis relus


def humain(octets):
    """Rendre une taille en octets sous une unite lisible."""
    for unite, seuil in (("Go", 1000000000), ("Mo", 1000000), ("ko", 1000)):
        if octets >= seuil:
            return "%.2f %s" % (octets / seuil, unite)
    return "%d o" % octets


def debit(octets, duree_ms):
    """Rendre un debit en ko/s, en evitant la division par zero."""
    return octets / max(1, duree_ms)


def parcourir(chemin, prefixe=""):
    """Lister recursivement le contenu d'un repertoire, au plus deux niveaux."""
    try:
        entrees = sorted(os.listdir(chemin))
    except OSError as exc:
        print("  %s<illisible : %s>" % (prefixe, exc))
        return
    if not entrees:
        print("  %s<vide>" % prefixe)
        return
    for nom in entrees:
        complet = chemin + "/" + nom
        try:
            stat = os.stat(complet)
        except OSError:
            print("  %s%s  <stat impossible>" % (prefixe, nom))
            continue
        if stat[0] & 0x4000:
            print("  %s%s/" % (prefixe, nom))
            if not prefixe:
                parcourir(complet, "    ")
        else:
            print("  %s%s  %s" % (prefixe, nom, humain(stat[6])))


def main():
    print("Lecteur microSD : SCK=GPIO%d (D8), MISO=GPIO%d (D9), "
          "MOSI=GPIO%d (D10), CS=GPIO%d (interne)"
          % (carte_sd.SCK, carte_sd.MISO, carte_sd.MOSI, carte_sd.CS))

    try:
        sd, capacite, secteur = carte_sd.monter()
    except OSError as exc:
        print("Montage impossible : %s" % exc)
        print("Verifier l'insertion de la carte, son formatage en FAT32 "
              "et l'enfichage de la carte d'extension Sense.")
        return

    try:
        total, libre = carte_sd.espace()
        print("Carte detectee : %s annonces par le lecteur, secteur de %d o"
              % (humain(capacite), secteur))
        print("Systeme de fichiers FAT : %s au total, %s libres (%.1f %% occupes)"
              % (humain(total), humain(libre),
                 100.0 * (total - libre) / total if total else 0.0))
        print("Contenu de la racine :")
        parcourir("/sd")

        motif = bytes(range(256)) * (BLOC // 256)
        depart = time.ticks_ms()
        with open(ESSAI, "wb") as fichier:
            for _ in range(BLOCS):
                fichier.write(motif)
        duree_ecriture = time.ticks_diff(time.ticks_ms(), depart)

        ecrits = BLOC * BLOCS
        lus = 0
        conforme = True
        depart = time.ticks_ms()
        with open(ESSAI, "rb") as fichier:
            while True:
                bloc = fichier.read(BLOC)
                if not bloc:
                    break
                # Relecture comparee au motif ecrit : un montage reussi ne
                # garantit pas encore l'integrite des donnees restituees.
                if bloc != motif[:len(bloc)]:
                    conforme = False
                lus += len(bloc)
        duree_lecture = time.ticks_diff(time.ticks_ms(), depart)

        print("Ecriture %s : %d ms (%.0f ko/s)"
              % (humain(ecrits), duree_ecriture, debit(ecrits, duree_ecriture)))
        print("Lecture  %s : %d ms (%.0f ko/s)"
              % (humain(lus), duree_lecture, debit(lus, duree_lecture)))
        os.remove(ESSAI)

        if lus == ecrits and conforme:
            print("Carte lisible et inscriptible : relecture conforme a "
                  "l'octet pres, fichier d'essai efface.")
        else:
            print("ANOMALIE : %d o relus sur %d ecrits, contenu %s."
                  % (lus, ecrits, "conforme" if conforme else "different"))
    finally:
        carte_sd.demonter(sd)
        print("Carte demontee.")


main()
