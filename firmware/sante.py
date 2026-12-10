# multi-sens — santé de la station : durée de fonctionnement, chien de garde,
# journal d'évènements
#
# Une station laissée seule doit survivre à ses propres erreurs et en garder
# la trace, aucune console série n'étant branchée sur le terrain :
#
#   - la durée de fonctionnement est cumulée par écarts courts, insensible au
#     rebouclage de ticks_ms() tous les 2^30 ms (12,4 jours) : mesurée d'un
#     seul écart depuis le démarrage, elle devenait négative passé 6,2 jours ;
#   - un chien de garde matériel redémarre la carte si la boucle cesse de le
#     nourrir pendant GARDE_MS ;
#   - un journal d'évènements, en mémoire flash, retient les démarrages et
#     leur cause, les erreurs rattrapées avec leur pile d'appels, les
#     bascules réseau, les réglages d'horloge et un relevé horaire de la
#     mémoire. Il se lit depuis la page, sans console.
#
# Le chien de garde n'est armé qu'au démarrage autonome de la carte : lancé
# par « mpremote run », donc après un redémarrage logiciel, le firmware reste
# interruptible sans que la carte ne redémarre sous la main.
#
# Ce module n'importe aucun autre module du firmware : tous peuvent l'importer
# sans risque de cycle.

import gc
import io
import os
import sys
import time
import machine

GARDE_MS = 60000             # boucle tenue pour bloquée au-delà
RELACHE_MS = 86400000        # délai laissé à une session interrompue à la main
PAUSE_REDEMARRAGE_MS = 10000 # entre la décision de redémarrer et le redémarrage

EVENEMENTS = "evenements.log"
ARCHIVE = "evenements.1.log"
# Au-delà, le journal courant devient l'archive. 256 ko tiennent deux mois de
# relevés horaires, ou plusieurs jours d'incidents au quota maximal : de quoi
# couvrir une campagne longue, sur 6 Mo de flash libres.
TAILLE_MAX = 262144
BATTEMENT_MS = 3600000       # un relevé de santé par heure
# Lignes écrites au plus entre deux relevés horaires, par genre : des
# incidents ordinaires — 58 accept() avortés en dix minutes d'essai
# d'endurance — ne doivent jamais épuiser la place d'une vraie erreur.
QUOTAS = {"incident": 30, "erreur": 60}
PILE_MAX = 600               # caractères retenus d'une pile d'appels

RAFALE_MS = 60000            # fenêtre de décompte des échecs
RAFALE_MAX = 100             # échecs tolérés dans la fenêtre avant redémarrage

# MALLOC_CAP_8BIT | MALLOC_CAP_INTERNAL : la RAM interne seule, que se
# partagent le tas Python, la pile Wi-Fi et lwIP. Une PSRAM en est exclue :
# son abondance masquerait la pénurie qui compte.
RAM_INTERNE = 0x0804

CAUSES = {machine.PWRON_RESET: "mise sous tension",
          machine.HARD_RESET: "reset, bouton ou plantage",
          machine.WDT_RESET: "chien de garde",
          machine.DEEPSLEEP_RESET: "sortie de veille",
          machine.SOFT_RESET: "redemarrage logiciel"}

production = False           # vrai quand la carte a démarré seule
cause = "inconnue"           # cause du dernier démarrage, telle qu'affichée
erreurs = 0                  # exceptions inattendues, rattrapées
incidents = 0                # échecs réseau ordinaires : client parti, délai
derniere = None              # « lieu : exception » de la dernière erreur

_chien = None
delai_garde_ms = None        # délai courant du chien de garde, None s'il dort
_cumul_ms = 0
_repere = time.ticks_ms()
_battement = time.ticks_ms()
_ecrites = {"incident": 0, "erreur": 0}   # lignes écrites depuis le dernier relevé
_tues = {"incident": 0, "erreur": 0}      # lignes tues, quota atteint
_rafale_debut = time.ticks_ms()
_rafale_nb = 0


def horodatage():
    """Instant courant à la seconde, daté de 2000 tant que l'horloge n'est pas réglée."""
    return "%04d-%02d-%02dT%02d:%02d:%02d" % time.localtime()[:6]


def nourrir():
    """Cumuler la durée de fonctionnement et nourrir le chien de garde.

    À appeler au moins une fois par GARDE_MS : la boucle le fait à chaque
    tour, les opérations longues — connexion Wi-Fi, téléchargement d'un
    journal — à chaque étape.
    """
    global _cumul_ms, _repere
    maintenant = time.ticks_ms()
    _cumul_ms += time.ticks_diff(maintenant, _repere)
    _repere = maintenant
    if _chien is not None:
        _chien.feed()


def uptime_s():
    """Secondes de fonctionnement depuis le chargement du firmware."""
    return (_cumul_ms + time.ticks_diff(time.ticks_ms(), _repere)) // 1000


def regler_chien(delai_ms):
    """Armer le chien de garde, ou en changer le délai s'il l'est déjà."""
    global _chien, delai_garde_ms
    _chien = machine.WDT(timeout=delai_ms)
    delai_garde_ms = delai_ms


def armer():
    """Armer le chien de garde : 60 s en production, 24 h en essai.

    Rendre vrai si la carte tourne en production, c'est-à-dire démarrée
    seule : mise sous tension, reset, chien de garde. Celui de l'ESP32 ne
    s'arrête plus une fois armé et survit au redémarrage logiciel — vérifié
    sur la carte le 10 décembre 2026 — : en essai sous « mpremote run », un
    chien hérité d'une exécution précédente couperait l'essai au bout d'une
    minute. Son délai est donc repoussé à 24 h, la boucle le nourrissant.
    """
    global production
    production = machine.reset_cause() != machine.SOFT_RESET
    if production:
        regler_chien(GARDE_MS)
        print("Chien de garde arme : %d s" % (GARDE_MS // 1000))
    else:
        regler_chien(RELACHE_MS)
        print("Chien de garde au repos (%d h) : demarrage logiciel (mpremote)"
              % (RELACHE_MS // 3600000))
    return production


def relacher():
    """Repousser le chien de garde une fois la boucle interrompue à la main.

    Sans ce sursis de 24 h, la carte redémarrerait sous une session mpremote
    ouverte par Ctrl-C. Un redémarrage matériel l'efface.
    """
    if delai_garde_ms is None or delai_garde_ms == RELACHE_MS:
        return
    regler_chien(RELACHE_MS)
    print("Chien de garde relache : %d h avant redemarrage force"
          % (RELACHE_MS // 3600000))


def memoire():
    """Rendre (RAM interne libre, plus grand bloc libre, plancher), en octets.

    Le plancher est le minimum atteint depuis la mise sous tension, sommé sur
    les régions : c'est lui qui dit si la marge a jamais manqué, la valeur
    instantanée pouvant sembler confortable entre deux pointes. None pour
    chaque valeur si le portage ne renseigne pas le tas.
    """
    try:
        import esp32
        regions = esp32.idf_heap_info(RAM_INTERNE)
        return (sum(region[1] for region in regions),
                max(region[2] for region in regions),
                sum(region[3] for region in regions))
    except Exception:
        return None, None, None


def faire_place():
    """Archiver le journal courant s'il a atteint sa taille maximale."""
    try:
        if os.stat(EVENEMENTS)[6] < TAILLE_MAX:
            return
    except OSError:
        return                   # journal absent : rien à archiver
    try:
        os.remove(ARCHIVE)       # FAT refuse de renommer sur un fichier existant
    except OSError:
        pass
    os.rename(EVENEMENTS, ARCHIVE)


def consigner(message):
    """Ajouter une ligne horodatée au journal d'évènements, et la tracer.

    Ne lève jamais : une écriture impossible — mémoire épuisée, flash pleine —
    ne doit pas devenir à son tour la cause d'un arrêt.
    """
    try:
        ligne = "%s +%ds %s\n" % (horodatage(), uptime_s(), message)
        print(ligne, end="")
        faire_place()
        with open(EVENEMENTS, "a") as fichier:
            fichier.write(ligne)
    except Exception as exc:
        try:
            print("Evenement non ecrit :", exc)
        except Exception:
            pass


def decrire_exception(exc):
    """Nommer une exception d'une ligne : type, puis message."""
    return "%s %s" % (type(exc).__name__, exc)


def quota(genre):
    """Dire si une ligne de ce genre peut encore être écrite avant le prochain relevé.

    Un échec répété en boucle userait la flash et chasserait de l'archive les
    lignes qui en expliquent l'origine : au-delà du quota, il n'est plus que
    compté.
    """
    if _ecrites[genre] < QUOTAS[genre]:
        _ecrites[genre] += 1
        return True
    _tues[genre] += 1
    return False


def compter_rafale():
    """Redémarrer si les échecs se succèdent trop vite pour être isolés.

    Un socket d'écoute en erreur fait échouer chaque tour de boucle : le
    portail serait mort sans que rien ne s'arrête. Un redémarrage rend en
    quelques secondes un état connu.
    """
    global _rafale_debut, _rafale_nb
    maintenant = time.ticks_ms()
    if time.ticks_diff(maintenant, _rafale_debut) > RAFALE_MS:
        _rafale_debut = maintenant
        _rafale_nb = 0
    _rafale_nb += 1
    if _rafale_nb > RAFALE_MAX:
        redemarrer("%d echecs en moins de %d s" % (_rafale_nb, RAFALE_MS // 1000))


def incident(lieu, exc):
    """Compter un échec réseau ordinaire : client parti, délai, tampon plein.

    Ces échecs font partie de la vie d'un portail captif ; une ligne sans pile
    d'appels suffit à les dater.
    """
    global incidents
    incidents += 1
    if quota("incident"):
        consigner("INCIDENT %s : %s" % (lieu, decrire_exception(exc)))
    compter_rafale()


def erreur(lieu, exc):
    """Consigner une exception inattendue, pile d'appels comprise."""
    global erreurs, derniere
    erreurs += 1
    try:
        if isinstance(exc, MemoryError):
            gc.collect()         # de quoi composer la ligne qui la consigne
        derniere = "%s : %s" % (lieu, decrire_exception(exc))
        if quota("erreur"):
            try:
                tampon = io.StringIO()
                sys.print_exception(exc, tampon)
                pile = tampon.getvalue()[-PILE_MAX:]
            except Exception:
                pile = decrire_exception(exc)
            consigner("ERREUR %s\n    %s"
                      % (lieu, pile.rstrip().replace("\n", "\n    ")))
    except Exception:
        pass                     # consigner ne doit jamais faire échouer
    compter_rafale()


def battement(complement=None):
    """Consigner, une fois par heure, la mémoire et les compteurs d'échecs.

    « complement » est une fonction rendant une chaîne à ajouter à la ligne :
    elle n'est appelée qu'à l'échéance, la boucle passant ici chaque seconde.
    """
    global _battement
    if time.ticks_diff(time.ticks_ms(), _battement) < BATTEMENT_MS:
        return
    _battement = time.ticks_ms()
    tues = "".join(" %s_tus=%d" % (genre, nombre) for genre, nombre in _tues.items() if nombre)
    for genre in _ecrites:
        _ecrites[genre] = 0
        _tues[genre] = 0
    libre, bloc, plancher = memoire()
    ligne = ("SANTE ram_libre=%s plus_grand_bloc=%s plancher=%s python_libre=%d "
             "erreurs=%d incidents=%d" % (libre, bloc, plancher, gc.mem_free(),
                                          erreurs, incidents))
    ligne += tues
    if complement is not None:
        try:
            ligne += " " + complement()
        except Exception as exc:
            ligne += " complement_illisible=" + decrire_exception(exc)
    consigner(ligne)


def demarrage():
    """Consigner le démarrage, sa cause et l'état de la mémoire."""
    global cause
    cause = CAUSES.get(machine.reset_cause(), "inconnue")
    libre, bloc, plancher = memoire()
    consigner("DEMARRAGE cause=%s firmware=%s-%s ram_libre=%s chien_de_garde=%s"
              % (cause, os.uname().release,
                 getattr(sys.implementation, "_build", "?"), libre,
                 "%ds" % (delai_garde_ms // 1000) if delai_garde_ms else "non"))


def redemarrer(motif):
    """Redémarrer la carte, motif consigné.

    En essai sous mpremote, la carte n'est pas redémarrée : une exception est
    levée à la place, qui reste lisible dans le terminal.
    """
    consigner("REDEMARRAGE volontaire : " + motif)
    if not production:
        raise RuntimeError(motif)
    # La pause laisse lire la trace série, et espace les redémarrages d'une
    # erreur qui se reproduirait à chaque démarrage.
    fin = time.ticks_add(time.ticks_ms(), PAUSE_REDEMARRAGE_MS)
    while time.ticks_diff(fin, time.ticks_ms()) > 0:
        nourrir()
        time.sleep_ms(500)
    machine.reset()


def decrire():
    """Décrire la santé de la station, pour /api/sante."""
    libre, bloc, plancher = memoire()
    return {"uptime": uptime_s(), "cause": cause, "production": production,
            "chien_de_garde_s": delai_garde_ms // 1000 if delai_garde_ms else None,
            "erreurs": erreurs, "incidents": incidents, "derniere_erreur": derniere,
            "ram_libre": libre, "plus_grand_bloc": bloc, "plancher": plancher,
            "python_libre": gc.mem_free()}
