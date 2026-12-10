# multi-sens — acces a la carte microSD du XIAO ESP32S3 Sense
#
# Le lecteur microSD est porte par la carte d'extension Sense et cable en SPI
# sur le controleur SPI2 : SCK = D8 = GPIO7, MISO = D9 = GPIO8,
# MOSI = D10 = GPIO9. La selection CS = GPIO21 est interne a la carte
# d'extension : elle n'apparait sur aucune pastille laterale du XIAO.
#
# Mutualise entre le test autonome (test_sd.py) et le futur journal de mesures.

from machine import SDCard
import vfs
import os

SCK = 7              # broche D8 du XIAO ESP32S3
MISO = 8             # broche D9 du XIAO ESP32S3
MOSI = 9             # broche D10 du XIAO ESP32S3
CS = 21              # selection interne du lecteur, hors pastilles
SLOT = 2             # SPI2 ; le slot 1 designe l'interface SDMMC, non cablee ici
FREQ = 20000000      # 20 MHz, plafond retenu : ~630 ko/s en ecriture
POINT = "/sd"


def monter(freq=FREQ, point=POINT):
    """Monter la carte et renvoyer (objet SDCard, capacite en octets, secteur).

    L'initialisation du peripherique reussit meme sans carte inseree ; c'est
    l'interrogation info() qui echoue alors sur ETIMEDOUT. Le lecteur est
    relache avant de propager l'erreur pour laisser le bus SPI disponible.
    """
    sd = SDCard(slot=SLOT, sck=SCK, miso=MISO, mosi=MOSI, cs=CS, freq=freq)
    try:
        capacite, secteur = sd.info()
        vfs.mount(sd, point)
    except Exception:
        sd.deinit()
        raise
    return sd, capacite, secteur


def demonter(sd, point=POINT):
    """Demonter le systeme de fichiers et relacher le lecteur."""
    try:
        vfs.umount(point)
    finally:
        sd.deinit()


def espace(point=POINT):
    """Renvoyer (total, libre) en octets, d'apres statvfs."""
    stat = os.statvfs(point)
    return stat[1] * stat[2], stat[1] * stat[4]
