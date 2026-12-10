# multi-sens — aiguillage des requêtes du portail
#
# Une route par entrée de ROUTES ; tout chemin inconnu est redirigé vers la
# racine, ce qui couvre les sondes de détection de captivité d'Android
# (/generate_204), d'iOS (/hotspot-detect.html), de Windows (/ncsi.txt) et de
# Firefox (/success.txt) : un code 302 leur signale un réseau captif, ce qui
# déclenche l'ouverture automatique de la fenêtre du portail.

import acquisition
import gabarit
import horloge
import journal
import reglages
import reseau
import sante
import web

API_MESURES = "/api/mesures"     # relevés au format JSON, interrogés par la page
API_CONFIG = "/api/config"       # réglage de la cadence d'acquisition
API_JOURNAL = "/api/journal"     # bascule entre lecture seule et enregistrement
API_FICHIERS = "/api/fichiers"   # inventaire des journaux présents sur la carte
API_HORLOGE = "/api/horloge"     # réglage manuel de la date et de l'heure
API_RESEAU = "/api/reseau"       # réseau rejoint, ou point d'accès de repli
API_SANTE = "/api/sante"         # mémoire, erreurs rattrapées, cause du démarrage
JOURNAUX = "/journaux/"          # préfixe de téléchargement d'un journal

# Journal d'évènements de la carte et son archive, lisibles sans console série.
EVENEMENTS = {"/evenements.log": (sante.EVENEMENTS, "text/plain"),
              "/evenements.1.log": (sante.ARCHIVE, "text/plain")}

# Écritures acceptées par /api/config, dans l'ordre où elles sont cherchées.
REGLAGES_CADENCE = (("hz", reglages.appliquer_hz),
                    ("s", reglages.appliquer_secondes),
                    ("min", reglages.appliquer_minutes))


def api_config(client, recus, uptime):
    """Régler la cadence d'acquisition, ou la lire faute de paramètre."""
    issue = "lecture"                                 # interrogation sans réglage
    for cle, appliquer in REGLAGES_CADENCE:
        if cle in recus:
            try:
                issue = appliquer(recus[cle])
                reglages.enregistrer()
            except (ValueError, OverflowError):
                issue = "refus"                       # valeur non numérique ou infinie
            break
    web.envoyer_json(client, reglages.decrire(issue))


def api_journal(client, recus, uptime):
    """Ouvrir ou refermer le journal, ou en lire l'état faute de paramètre."""
    if "actif" in recus:
        issue = journal.basculer(recus["actif"] in ("1", "true", "on"))
    else:
        issue = "lecture"                             # interrogation sans bascule
    web.envoyer_json(client, journal.decrire(issue))


def api_horloge(client, recus, uptime):
    """Régler la date et l'heure, ou les lire faute de paramètre."""
    issue = horloge.regler(recus["iso"]) if "iso" in recus else "lecture"
    web.envoyer_json(client, horloge.decrire(issue))


def api_reseau(client, recus, uptime):
    """Lire l'état du réseau, l'enregistrer, ou balayer les réseaux visibles.

    Une bascule n'est ici que réclamée : la boucle l'applique une fois la
    réponse partie, la radio étant coupée le temps de rejoindre le réseau.
    """
    if "scan" in recus:
        web.envoyer_json(client, reseau.scanner())
        return
    if "oublier" in recus:
        reglages.regler_wifi("", "")
        reseau.reclamer("hotspot")
        issue = "hotspot"
    elif "ssid" in recus:
        ssid = recus["ssid"].strip()
        # Un mot de passe absent de la requête vaut « inchangé » pour le
        # réseau déjà enregistré : la page n'a pas à le redemander pour une
        # simple reconnexion, et ne le connaît d'ailleurs pas.
        enregistre, retenu = reglages.wifi()
        mdp = recus["mdp"] if "mdp" in recus else (retenu if ssid == enregistre else "")
        if not ssid:
            issue = "refus"                       # SSID vide : voir « oublier »
        else:
            reglages.regler_wifi(ssid, mdp)
            reseau.reclamer("connecter", ssid, mdp)
            issue = "bascule"
    else:
        issue = "lecture"                         # interrogation sans réglage
    web.envoyer_json(client, reseau.decrire(issue))


def api_fichiers(client, recus, uptime):
    """Inventorier les journaux présents sur la carte microSD."""
    web.envoyer_json(client, journal.inventaire())


def api_sante(client, recus, uptime):
    """Décrire la santé de la station : mémoire, erreurs, cause du démarrage."""
    web.envoyer_json(client, sante.decrire())


def api_mesures(client, recus, uptime):
    """Servir les derniers relevés, accompagnés de l'état de la station."""
    mesures = acquisition.mesures
    libre, _bloc, plancher = sante.memoire()
    web.envoyer_json(client, {
        "t": mesures["t"], "h": mesures["h"], "wm2": mesures["wm2"],
        "erreurs": mesures["erreurs"], "hz": reglages.hz_courant(),
        "periode_s": reglages.periode_ms() / 1000.0,
        "periode_min": reglages.periode_ms() / 60000.0,
        "uptime": uptime,
        "journal": journal.etat["actif"],
        "fichier": journal.etat["fichier"],
        "lignes": journal.etat["lignes"],
        "journal_erreur": journal.etat["erreur"],
        "horloge": horloge.horodatage(),
        "horloge_reglee": horloge.reglee,
        "horloge_source": horloge.source,
        "reseau_mode": reseau.etat["mode"],
        "reseau_ssid": reseau.etat["ssid"],
        "reseau_ip": reseau.etat["ip"],
        "reseau_rssi": reseau.rssi(),
        "sante_cause": sante.cause,
        "sante_erreurs": sante.erreurs,
        "sante_incidents": sante.incidents,
        "sante_ram_libre": libre,
        "sante_plancher": plancher,
    })


ROUTES = {API_CONFIG: api_config,
          API_JOURNAL: api_journal,
          API_HORLOGE: api_horloge,
          API_RESEAU: api_reseau,
          API_FICHIERS: api_fichiers,
          API_SANTE: api_sante,
          API_MESURES: api_mesures}


def servir_statique(client, chemin, ressource):
    """Émettre un fichier tel quel, par blocs ; rendre la trace à journaliser.

    « ressource » : couple (nom du fichier sur la carte, type MIME).
    """
    nom, mime = ressource
    try:
        octets = web.taille(nom)
    except OSError:
        web.envoyer_404(client)
        return chemin + " (absent)"
    web.envoyer_fichier(client, nom, mime + "; charset=utf-8", octets)
    return chemin


def servir_page(client, uptime):
    """Émettre la page, rendue ligne à ligne ; rendre la trace à journaliser."""
    try:
        web.taille(gabarit.PAGE)
    except OSError:
        web.envoyer_html(client, gabarit.SECOURS)
        return "/ (gabarit absent)"
    web.envoyer_gabarit(client, gabarit.PAGE, gabarit.marqueurs(uptime),
                        "text/html; charset=utf-8")
    return "/"


def servir_journal(client, nom):
    """Émettre un journal en pièce jointe ; rendre la trace à journaliser.

    Tout autre nom qu'un « .csv » de la racine de la carte est refusé, chemins
    relatifs compris. Un journal en cours d'écriture est servi jusqu'à la
    taille qu'annonce la table FAT : les relevés postérieurs au dernier flush
    attendent le téléchargement suivant.
    """
    if not nom or "/" in nom or nom.startswith(".") or not nom.endswith(".csv"):
        web.envoyer_404(client)
        return JOURNAUX + nom + " (refuse)"
    sd = None
    try:
        sd = journal.monter_ponctuel()
        chemin = "/sd/" + nom
        octets = web.taille(chemin)
    except OSError as exc:
        journal.demonter_ponctuel(sd)
        web.envoyer_404(client)
        return "%s%s (illisible : %s)" % (JOURNAUX, nom, exc)
    try:
        web.envoyer_fichier(client, chemin, "text/csv; charset=utf-8", octets,
                            ("Content-Disposition: attachment; filename=\"%s\"" % nom,))
    finally:
        journal.demonter_ponctuel(sd)
    return "%s%s (%d o)" % (JOURNAUX, nom, octets)


def servir(client, uptime):
    """Traiter une requête et refermer la connexion.

    Rendre (trace du chemin, hôte demandé), destinés à la sortie série.
    Aucune exception ne s'en échappe : un OSError — client parti, délai
    dépassé — n'est qu'un incident ; toute autre exception, qui arrêtait
    auparavant le portail, est consignée comme erreur.
    """
    chemin, hote = "?", "-"
    try:
        chemin, bruts, hote = web.analyser(client)
        traiter = ROUTES.get(chemin)
        if traiter is not None:
            traiter(client, web.parametres(bruts), uptime)
        elif chemin.startswith(JOURNAUX):
            chemin = servir_journal(client, web.decoder(chemin[len(JOURNAUX):]))
        elif chemin in gabarit.STATIC:
            chemin = servir_statique(client, chemin, gabarit.STATIC[chemin])
        elif chemin in EVENEMENTS:
            chemin = servir_statique(client, chemin, EVENEMENTS[chemin])
        elif chemin == "/":
            chemin = servir_page(client, uptime)
        else:
            web.envoyer_redirection(client, reseau.etat["ip"])
    except OSError as exc:
        sante.incident("http " + chemin, exc)
    except Exception as exc:
        sante.erreur("http " + chemin, exc)
    finally:
        try:
            client.close()
        except OSError:
            pass
    return chemin, hote
