# multi-sens — relevés des capteurs de la station
#
# Le bus I2C est ouvert une fois pour toutes au démarrage et tenu dans le
# module ; les derniers relevés connus sont servis tels quels à chaque
# requête, l'acquisition suivant sa propre cadence.
#
# Deux capteurs le partagent — le SHT40 pour la température et l'humidité,
# l'ADS1115 pour le fluxmètre Captec. Ils sont reconnus séparément : l'absence
# de l'un ne prive pas la station de l'autre.

import time
from machine import Pin, I2C
import ads1115
import sante
import sht40
from reglages import TRACE

# Cadence du bus. Le SHT40 est déporté par câble sur le bornier J1 : la
# capacité de cette liaison ralentit les fronts et le capteur décroche entre
# 50 et 80 kHz, quand l'ADS1115, soudé sur la carte, tient les 100 kHz sans
# faute. 40 kHz laisse la marge nécessaire aux deux — relevé à 120 transactions
# sur 120 pour chacun, Wi-Fi actif, le 9 septembre 2026. Le surcoût est sans
# portée : une trame du SHT40 passe de 0,75 à 1,9 ms, devant une période
# d'acquisition qui se compte au minimum en centaines de millisecondes.
FREQUENCE_HZ = 40000

ESSAIS = 2                   # tentatives par lecture, la seconde après reprise
IMPULSIONS_DEGAGEMENT = 9    # un octet entier, de quoi libérer une trame en cours

# Derniers relevés connus. Une valeur vaut None tant que le capteur
# correspondant n'a pas répondu.
mesures = {"t": None, "h": None, "wm2": None, "erreurs": 0}

# Régimes du convertisseur. Le nominal laisse l'ADS1115 convertir en continu
# et lit le dernier résultat sans attendre. Le repli déclenche une conversion
# à chaque relevé et la lit dans la foulée : c'est le seul régime qu'un
# circuit ne tenant plus sa configuration puisse encore honorer, sa consigne
# de conversion unique étant celle vers laquelle il retombe de lui-même.
#
# Essais du 10 décembre 2026 sur la carte en service : l'ADS1115 se remet
# lui-même à zéro dès qu'une conversion dépasse ~8 ms — 128 SPS aboutit,
# 64 SPS et en deçà échouent, bus I2C muet ou non. Seul le repli à 128 SPS y
# fonctionne, au prix du bruit (4,4 W/m² d'écart-type contre 0,69 à 8 SPS).
# Défaut matériel présumé : alimentation de U1 (soudure de VDD, broche 8, ou
# de GND, broches 1 et 3) ou circuit défectueux ; le schéma est conforme.
CONTINU = "continu"
DECLENCHE = "declenche"
RELEVES_AVANT_RETOUR = 60    # relevés entre deux tentatives de retour au nominal

bus = None                   # None tant que le bus n'a pas pu être ouvert
sht_present = False
ads_present = False
regime = CONTINU             # régime en cours du convertisseur
depuis_essai = 0             # relevés depuis la dernière tentative de retour
reprises = 0                 # récupérations du bus depuis la mise sous tension


def liberer_lignes():
    """Dégager une ligne SDA qu'un esclave tiendrait basse.

    Une transaction interrompue laisse l'esclave au milieu d'un octet, SDA
    tenue à zéro : le maître ne peut alors plus produire de condition de
    départ. Neuf impulsions d'horloge lui font achever l'octet qu'il croit
    émettre, la condition d'arrêt le ramenant au repos.
    """
    scl = Pin(sht40.SCL, Pin.OPEN_DRAIN, value=1)
    sda = Pin(sht40.SDA, Pin.OPEN_DRAIN, value=1)
    for _ in range(IMPULSIONS_DEGAGEMENT):
        scl.value(0)
        time.sleep_us(20)
        scl.value(1)
        time.sleep_us(20)
    sda.value(0)                 # condition d'arrêt : SDA monte, SCL déjà haute
    time.sleep_us(20)
    scl.value(1)
    time.sleep_us(20)
    sda.value(1)
    time.sleep_ms(2)


def rouvrir_bus():
    """Reprendre le bus après un échec : dégager les lignes, refaire l'objet.

    Les deux gestes comptent — libérer les lignes ne suffit pas si le
    contrôleur est resté sur une transaction avortée, et le refaire ne suffit
    pas si un esclave tient encore SDA.
    """
    global bus, reprises
    reprises += 1
    liberer_lignes()
    bus = I2C(0, sda=Pin(sht40.SDA), scl=Pin(sht40.SCL), freq=FREQUENCE_HZ)


def tenter(lecture):
    """Exécuter une lecture, la reprendre une fois après récupération du bus.

    Un CRC faux est traité comme un échec de transmission au même titre qu'une
    erreur du bus : dans les deux cas la trame est perdue, et dans les deux cas
    une reprise a des chances d'aboutir.
    """
    for reste in range(ESSAIS - 1, -1, -1):
        try:
            return lecture()
        except (OSError, ValueError) as exc:
            derniere = exc
            if reste:
                rouvrir_bus()
    raise derniere


def lire_continu():
    """Lire le dernier résultat de la conversion continue ; None s'il est douteux.

    La consigne est relue après le résultat, non avant : un convertisseur
    remis à zéro entre les deux lectures rendrait sinon le zéro de son
    registre de résultat pour une mesure, zéro qu'aucun contrôle sur la
    valeur ne trahirait.
    """
    pas = tenter(lambda: ads1115.brut(bus))
    if tenter(lambda: ads1115.configuration_valide(bus)):
        return pas
    return None


def essayer_continu():
    """Passer en conversion continue ; rendre la première conversion, ou None.

    La première conversion n'est lue qu'une fois achevée : lu aussitôt après
    la configuration, le registre de résultat rendait zéro — le 0,0 W/m²
    affiché pendant toute la première période après chaque démarrage, et
    inscrit en tête de chaque journal. Un échec laisse le régime déclenché.
    """
    global regime
    try:
        tenter(lambda: ads1115.configurer(bus))
        time.sleep_ms(ads1115.PREMIERE_CONVERSION_MS)
        pas = lire_continu()
    except (OSError, ValueError):
        pas = None
    regime = CONTINU if pas is not None else DECLENCHE
    return pas


def lire_flux():
    """Rendre une conversion brute du fluxmètre, en tenant le régime en cours.

    En régime nominal, toute anomalie — consigne perdue, convertisseur muet —
    fait basculer au régime déclenché plutôt que de suspendre la mesure, une
    conversion lancée puis lue dans la foulée aboutissant avant la remise à
    zéro suivante. Le retour au régime nominal est retenté périodiquement : un
    circuit remis en état reprend seul sa conversion continue.
    """
    global regime, depuis_essai
    if regime == CONTINU:
        try:
            pas = lire_continu()
            motif = "consigne continue non tenue"
        except (OSError, ValueError) as exc:
            pas = None
            motif = "convertisseur muet (%s)" % exc
        if pas is not None:
            return pas
        regime = DECLENCHE
        depuis_essai = 0
        print("ADS1115 : %s, passage en conversion declenchee" % motif)
    else:
        depuis_essai += 1
        if depuis_essai >= RELEVES_AVANT_RETOUR:
            depuis_essai = 0
            pas = essayer_continu()
            if pas is not None:
                print("ADS1115 : consigne continue de nouveau tenue, retour au regime nominal")
                return pas
    return tenter(lambda: ads1115.brut_median(bus))


def ouvrir_bus():
    """Initialiser l'I2C et reconnaître les capteurs présents.

    Un capteur absent n'empêche ni l'autre de servir, ni le portail de
    répondre : les mesures correspondantes restent simplement vides.
    """
    global bus, sht_present, ads_present, depuis_essai
    try:
        liberer_lignes()         # la carte peut redémarrer sur un bus laissé pris
        pressenti = I2C(0, sda=Pin(sht40.SDA), scl=Pin(sht40.SCL), freq=FREQUENCE_HZ)
        trouves = pressenti.scan()
    except OSError as exc:
        print("Bus I2C indisponible :", exc)
        return None
    print("Bus I2C a %d kHz :" % (FREQUENCE_HZ // 1000),
          ", ".join("0x%02x" % a for a in trouves) or "aucun peripherique")
    bus = pressenti

    sht_present = sht40.ADDR in trouves
    if sht_present:
        try:
            sht40.reinitialiser(bus)
            print("SHT40 present, numero de serie : 0x%08X" % sht40.serie(bus))
        except (OSError, ValueError) as exc:
            sht_present = False
            print("SHT40 injoignable :", exc)
    else:
        print("SHT40 absent : temperature et humidite indisponibles")

    ads_present = ads1115.ADDR in trouves
    depuis_essai = 0
    if ads_present:
        # Régime établi d'après une vraie conversion, non d'après la seule
        # écriture de la consigne : celle-ci est acceptée par un circuit qui
        # se remet à zéro dès la conversion suivante.
        if essayer_continu() is not None:
            print("ADS1115 present, conversion continue a %d SPS, %.4f W/m2 par pas"
                  % (ads1115.SPS, ads1115.WM2_PAR_PAS))
        else:
            sante.consigner("ADS1115 conversion continue non tenue : mesure par "
                            "conversion declenchee a 128 SPS, bruit accru")
    else:
        print("ADS1115 absent : flux radiatif indisponible")

    return bus


def relever():
    """Relever les capteurs présents et consigner le résultat.

    Chaque capteur est interrogé pour son compte : l'échec de l'un vide sa
    seule mesure, l'autre gardant la sienne. Une lecture manquée est reprise
    après récupération du bus ; « erreurs » ne compte que les relevés
    définitivement perdus.
    """
    if bus is None:
        return
    if sht_present:
        try:
            mesures["t"], mesures["h"] = tenter(lambda: sht40.mesurer(bus))
        except (OSError, ValueError) as exc:
            mesures["t"] = mesures["h"] = None
            mesures["erreurs"] += 1
            if TRACE:
                print("SHT40 KO :", exc)
    if ads_present:
        try:
            pas = lire_flux()
            mesures["wm2"] = ads1115.convertir(pas)
            if TRACE and ads1115.sature(pas):
                print("ADS1115 sature : eclairement au-dela de la pleine echelle")
        except (OSError, ValueError) as exc:
            mesures["wm2"] = None
            mesures["erreurs"] += 1
            if TRACE:
                print("ADS1115 KO :", exc)
