# multi-sens — date et heure de la carte
#
# L'horloge de l'ESP32 n'est pas sauvegardée : « source » dit d'où vient la
# date affichée — serveur de temps, saisie depuis la page, ou compteur reparti
# de 2000-01-01. En point d'accès, aucune route ne mène à un serveur de temps :
# le réglage depuis la page reste alors le seul moyen. L'emplacement DS3231 du
# PCB a été abandonné le 8 septembre 2026, cf. EVOLUTION-RTC.md à la racine.

import time
from machine import RTC
import sante

AUCUNE = "aucune"            # compteur reparti de 2000-01-01, date fausse
MANUELLE = "manuelle"        # date posée depuis la page
RESEAU = "reseau"            # date obtenue d'un serveur de temps

# Fuseau de l'Europe de l'Ouest continentale — Paris, Bruxelles, Berlin :
# UTC+1 en heure normale, UTC+2 du dernier dimanche de mars au dernier
# dimanche d'octobre, la bascule ayant lieu à 01:00 UTC dans les deux sens.
# Changer ces deux valeurs suffit à déplacer la station d'un fuseau à l'autre ;
# la règle de saisonnalité, elle, est propre à l'Union européenne.
FUSEAU_NORMAL = 1
FUSEAU_ETE = 2

NTP_DELAI_S = 3              # au-delà, le serveur de temps est tenu pour muet
ECART_NOTABLE_S = 2          # déplacement d'horloge digne du journal d'évènements

reglee = False               # vrai dès qu'une date fiable a été posée
source = AUCUNE              # d'où vient cette date


def civil():
    """Rendre (année, mois, jour, heure, minute, seconde, milliseconde).

    Sans horloge sauvegardée, l'ESP32 compte depuis le 1er janvier 2000 : la
    date absolue est alors fausse, mais les écarts restent justes.
    """
    ns = time.time_ns()
    return time.localtime(ns // 1000000000)[:6] + ((ns // 1000000) % 1000,)


def horodatage():
    """Rendre l'instant courant au format ISO 8601, à la milliseconde."""
    return "%04d-%02d-%02dT%02d:%02d:%02d.%03d" % civil()


def dernier_dimanche(an, mois):
    """Rendre le quantième du dernier dimanche du mois.

    Mars et octobre, les deux seuls mois concernés par la bascule, comptent
    31 jours : reculer du jour de la semaine du 31 donne le dimanche cherché.
    """
    semaine = time.localtime(time.mktime((an, mois, 31, 0, 0, 0, 0, 0)))[6]
    return 31 - (semaine + 1) % 7


def decalage(secondes_utc):
    """Rendre le décalage à appliquer à l'UTC pour cet instant, en heures."""
    an, mois, jour, heure = time.localtime(secondes_utc)[:4]
    if mois < 3 or mois > 10:
        return FUSEAU_NORMAL
    if 3 < mois < 10:
        return FUSEAU_ETE
    # Mois de bascule : la comparer au dernier dimanche, à 01:00 UTC près.
    bascule = dernier_dimanche(an, mois)
    passee = jour > bascule or (jour == bascule and heure >= 1)
    if mois == 3:
        return FUSEAU_ETE if passee else FUSEAU_NORMAL
    return FUSEAU_NORMAL if passee else FUSEAU_ETE


def noter_reglage(avant, secondes_avant, origine):
    """Consigner un réglage qui déplace l'horloge ou en change l'origine.

    La ligne relie l'ancienne date à la nouvelle : les journaux datés de
    2000, ouverts avant tout réglage, se recalent ainsi après coup. Les
    resynchronisations horaires, qui ne corrigent qu'une dérive, sont tues.
    """
    ecart = time.time() - secondes_avant
    if origine != source or abs(ecart) > ECART_NOTABLE_S:
        sante.consigner("HORLOGE %s : %s -> %s (ecart %+d s)"
                        % (origine, avant, horodatage(), ecart))


def synchroniser():
    """Régler l'horloge sur un serveur de temps public, fuseau compris.

    Rendre vrai si la date a été posée. Un échec laisse l'horloge en l'état :
    une date saisie à la main vaut mieux qu'une date perdue, et un compteur
    reparti de 2000 reste préférable à une date fausse posée d'autorité.
    """
    global reglee, source
    try:
        import ntptime
        ntptime.timeout = NTP_DELAI_S
        utc = ntptime.time()
    except Exception as exc:
        # Le module lève selon les cas OSError, ValueError ou son propre
        # dépassement de délai : les distinguer n'apporterait rien ici.
        print("Serveur de temps injoignable :", exc)
        return False
    local = time.localtime(utc + decalage(utc) * 3600)
    avant, secondes_avant = horodatage(), time.time()
    RTC().datetime((local[0], local[1], local[2], local[6],
                    local[3], local[4], local[5], 0))
    noter_reglage(avant, secondes_avant, RESEAU)
    reglee = True
    source = RESEAU
    print("Horloge synchronisee sur le reseau :", horodatage())
    return True


def regler(iso):
    """Fixer date et heure d'après « AAAA-MM-JJTHH:MM » ou « …:SS ».

    C'est la forme que produit le champ datetime-local du navigateur, donc
    l'heure du téléphone ou du poste qui consulte le portail. Le réglage tient
    jusqu'à la prochaine coupure : la carte ne porte aucune horloge
    sauvegardée. La synchronisation réseau suivante le remplacera, un serveur
    de temps étant plus juste qu'une saisie.
    """
    global reglee, source
    try:
        date, _, heure = iso.partition("T")
        an, mois, jour = [int(part) for part in date.split("-")]
        parties = heure.split(":")
        heures, minutes = int(parties[0]), int(parties[1])
        secondes = int(float(parties[2])) if len(parties) > 2 else 0
        # Bornes vérifiées ici : la route est appelable hors du champ du
        # navigateur, qui ne laisse jamais passer une date impossible.
        for valeur, bas, haut in ((an, 2000, 2099), (mois, 1, 12), (jour, 1, 31),
                                  (heures, 0, 23), (minutes, 0, 59), (secondes, 0, 59)):
            if not bas <= valeur <= haut:
                return "refus"
        avant, secondes_avant = horodatage(), time.time()
        RTC().datetime((an, mois, jour, 0, heures, minutes, secondes, 0))
    except (ValueError, IndexError, OSError, TypeError, OverflowError):
        return "refus"                             # « inf » levait OverflowError
    noter_reglage(avant, secondes_avant, MANUELLE)
    reglee = True
    source = MANUELLE
    print("Horloge reglee :", horodatage())
    return "applique"


def decrire(issue):
    """Décrire l'horloge : instant courant, origine du réglage, suite donnée."""
    return {"horloge": horodatage(), "reglee": reglee,
            "source": source, "etat": issue}
