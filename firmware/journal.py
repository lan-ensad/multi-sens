# multi-sens — journal des mesures sur la carte microSD
#
# Un fichier CSV par campagne, un relevé par ligne. La carte n'est montée que
# pendant l'enregistrement : à l'arrêt, elle est démontée et peut être retirée
# sans précaution. Les consultations hors campagne la montent le temps de la
# lecture, cf. monter_ponctuel().

import os
import time
import carte_sd
import horloge
import reglages
import sante
from acquisition import mesures

# En-tête volontairement en ASCII : « T° » et « W/m² » traversaient mal les
# tableurs et les terminaux mal réglés, l'unité est donc écrite en clair.
ENTETE = "timestamp,T_C,H%,W_m2\n"
HOMONYMES_MAX = 99           # homonymes départagés au-delà du même horodatage
SYNC_MS = 1000               # intervalle maximal entre deux synchronisations FAT

# État de l'enregistrement : « actif » décrit ce qui a lieu, la clé « journal »
# des réglages ce qui a été demandé — les deux divergent le temps d'un échec
# de carte.
etat = {"actif": False, "fichier": None, "lignes": 0, "erreur": None,
        "sd": None, "flux": None, "sync_ms": 0}


def champ(valeur, decimales):
    """Rendre une mesure absente par un champ vide, convention des tableurs."""
    if valeur is None:
        return ""
    return ("%." + str(decimales) + "f") % valeur


def nom_fichier():
    """Nommer le journal d'après l'instant où l'enregistrement commence.

    Un suffixe numérique départage les homonymes : faute d'horloge
    sauvegardée, le compteur repart de 2000-01-01 à chaque mise sous tension,
    et deux campagnes peuvent tomber sur la même seconde d'un compteur remis
    à zéro.
    """
    base = "multi-sens-%04d%02d%02d-%02d%02d%02d" % horloge.civil()[:6]
    presents = os.listdir("/sd")
    if base + ".csv" not in presents:
        return "/sd/" + base + ".csv"
    for index in range(2, HOMONYMES_MAX + 1):
        nom = "%s-%d.csv" % (base, index)
        if nom not in presents:
            return "/sd/" + nom
    raise OSError("noms de journal saturés pour cette seconde")


def demarrer():
    """Monter la carte, ouvrir un journal neuf et y écrire l'en-tête.

    Renvoyer l'état atteint : « enregistre », « sd_absente » si la carte ne
    répond pas, « sd_erreur » si elle refuse l'écriture.
    """
    if etat["actif"]:
        return "enregistre"
    etat["erreur"] = None
    try:
        sd, _capacite, _secteur = carte_sd.monter()
    except OSError as exc:
        etat["erreur"] = "carte microSD injoignable (%s)" % exc
        sante.consigner("JOURNAL " + etat["erreur"])
        return "sd_absente"
    try:
        nom = nom_fichier()
        flux = open(nom, "w")
        flux.write(ENTETE)
        flux.flush()
    except OSError as exc:
        carte_sd.demonter(sd)
        etat["erreur"] = "ecriture impossible (%s)" % exc
        sante.consigner("JOURNAL " + etat["erreur"])
        return "sd_erreur"
    etat["sd"] = sd
    etat["flux"] = flux
    etat["fichier"] = nom
    etat["lignes"] = 0
    etat["sync_ms"] = time.ticks_ms()
    etat["actif"] = True
    sante.consigner("JOURNAL demarre : " + nom)
    return "enregistre"


def arreter():
    """Fermer le journal et démonter la carte, qui redevient extractible."""
    if not etat["actif"]:
        return "lecture_seule"
    etat["erreur"] = None          # l'échec précédent cesse d'être d'actualité
    try:
        etat["flux"].close()
    except OSError as exc:
        etat["erreur"] = "fermeture incomplete (%s)" % exc
    try:
        carte_sd.demonter(etat["sd"])
    except OSError as exc:
        etat["erreur"] = "demontage incomplet (%s)" % exc
    sante.consigner("JOURNAL arrete : %s, %d lignes" % (etat["fichier"], etat["lignes"]))
    etat["actif"] = False
    etat["flux"] = None
    etat["sd"] = None
    return "lecture_seule"


def consigner():
    """Écrire le dernier relevé dans le journal, si l'enregistrement est actif.

    La synchronisation FAT est espacée d'une seconde au plus : chaque ligne
    part vers la carte, mais l'entrée de répertoire n'est réécrite qu'une fois
    par seconde — une coupure brutale ne coûte donc qu'une seconde de relevés.
    """
    if not etat["actif"]:
        return
    ligne = "%s,%s,%s,%s\n" % (horloge.horodatage(),
                               champ(mesures["t"], 2),
                               champ(mesures["h"], 2),
                               champ(mesures["wm2"], 1))
    try:
        etat["flux"].write(ligne)
        etat["lignes"] += 1
        if time.ticks_diff(time.ticks_ms(), etat["sync_ms"]) >= SYNC_MS:
            etat["flux"].flush()
            etat["sync_ms"] = time.ticks_ms()
    except OSError as exc:
        sante.consigner("JOURNAL ecriture interrompue : %s" % exc)
        arreter()
        reglages.config["journal"] = False
        etat["erreur"] = "ecriture interrompue (%s)" % exc
        reglages.enregistrer()


def basculer(demande):
    """Passer en enregistrement ou revenir en lecture seule, et le retenir."""
    issue = demarrer() if demande else arreter()
    reglages.config["journal"] = etat["actif"]
    reglages.enregistrer()
    return issue


def reprendre():
    """Rouvrir un journal si la coupure a interrompu une campagne en cours.

    Un échec de carte retombe en lecture seule plutôt que de laisser croire à
    un enregistrement en cours.
    """
    if not reglages.config["journal"]:
        return
    if basculer(True) != "enregistre":
        print("Reprise de l'enregistrement impossible :", etat["erreur"])


def monter_ponctuel():
    """Monter la carte le temps d'une lecture, si le journal ne la tient pas.

    Renvoyer l'objet à démonter, ou None lorsque l'enregistrement en cours a
    déjà la carte montée : la démonter alors interromprait la campagne.
    """
    if etat["actif"]:
        return None
    sd, _capacite, _secteur = carte_sd.monter()
    return sd


def demonter_ponctuel(sd):
    """Relâcher un montage ponctuel ; ne rien faire pour un journal actif."""
    if sd is not None:
        carte_sd.demonter(sd)


def inventaire():
    """Inventorier les fichiers de la carte, leur taille et l'espace restant."""
    sd = None
    try:
        sd = monter_ponctuel()
        fichiers = []
        for nom in sorted(os.listdir("/sd")):
            if nom.startswith("."):
                continue                       # métadonnées des systèmes hôtes
            try:
                fichiers.append({"nom": nom, "taille": os.stat("/sd/" + nom)[6]})
            except OSError:
                continue                       # entrée disparue entre-temps
        total, libre = carte_sd.espace()
        return {"fichiers": fichiers, "total": total, "libre": libre,
                "encours": etat["fichier"] if etat["actif"] else None,
                "erreur": None}
    except OSError as exc:
        return {"fichiers": [], "total": 0, "libre": 0, "encours": None,
                "erreur": "carte microSD injoignable (%s)" % exc}
    finally:
        demonter_ponctuel(sd)


def decrire(issue):
    """Décrire l'enregistrement : mode courant, fichier, lignes, dernier échec."""
    return {"actif": etat["actif"],
            "fichier": etat["fichier"],
            "lignes": etat["lignes"],
            "erreur": etat["erreur"],
            "etat": issue}
