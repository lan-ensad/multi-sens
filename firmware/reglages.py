# multi-sens — réglages retenus d'une mise sous tension à l'autre
#
# Cadence d'acquisition et intention d'enregistrement, tenues dans un unique
# dictionnaire et relues au démarrage depuis config.json, à la racine du
# système de fichiers de la carte.

import json

# Trace de chaque requête DNS et HTTP sur la sortie série : à réserver aux
# essais, console branchée. En campagne, personne ne la lit, et les erreurs
# vont de toute façon dans evenements.log (cf. sante.py).
TRACE = False
CONFIG_FILE = "config.json"  # réglages retenus d'une mise sous tension à l'autre

# Le réglage est tenu en période : la fréquence en hertz et la période en
# secondes n'en sont que deux écritures, converties l'une dans l'autre.
PERIODE_DEFAUT_MS = 500      # 2 Hz à la première mise en route
PERIODE_MIN_MS = 100         # 10 Hz, la conversion haute répétabilité durant ~8 ms
PERIODE_MAX_MS = 3600000     # une mesure par heure

# Réseau à rejoindre : un SSID vide vaut « aucun réseau configuré », donc
# point d'accès. Le mot de passe est écrit en clair dans config.json, seul
# format que sache relire un firmware sans magasin de secrets ; il n'est
# jamais renvoyé par le portail.
config = {"periode_ms": PERIODE_DEFAUT_MS, "journal": False,
          "wifi_ssid": "", "wifi_mdp": ""}


def appliquer_periode_ms(periode_ms):
    """Retenir une période bornée d'acquisition.

    Renvoyer « applique » ou « borne » selon que la valeur demandée tenait
    dans l'intervalle admis : écrêter en silence tromperait le réglage.
    """
    demande = int(periode_ms)
    retenu = min(PERIODE_MAX_MS, max(PERIODE_MIN_MS, demande))
    config["periode_ms"] = retenu
    return "applique" if retenu == demande else "borne"


def appliquer_hz(hz):
    """Régler la cadence exprimée en hertz."""
    demande = float(hz)
    if demande <= 0:
        return appliquer_periode_ms(PERIODE_MAX_MS + 1)   # borné, jamais nul
    return appliquer_periode_ms(round(1000.0 / demande))


def appliquer_minutes(minutes):
    """Régler la période exprimée en minutes, décimales admises."""
    return appliquer_periode_ms(round(float(minutes) * 60000))


def appliquer_secondes(secondes):
    """Régler la période exprimée en secondes entières.

    Une valeur décimale est arrondie et signalée comme telle : l'arrondir en
    silence laisserait croire à un réglage plus fin que celui appliqué.
    """
    demande = float(secondes)
    entier = int(round(demande))
    issue = appliquer_periode_ms(entier * 1000)
    if issue == "applique" and entier != demande:
        return "arrondi"
    return issue


def periode_ms():
    """Période d'acquisition retenue, en millisecondes."""
    return config["periode_ms"]


def hz_courant():
    """Fréquence correspondant à la période retenue."""
    return 1000.0 / config["periode_ms"]


def decrire(issue):
    """Décrire le réglage sous ses trois écritures : hertz, secondes, minutes."""
    return {"hz": hz_courant(),
            "periode_ms": config["periode_ms"],
            "periode_s": config["periode_ms"] / 1000.0,
            "periode_min": config["periode_ms"] / 60000.0,
            "etat": issue}


def wifi():
    """Rendre (SSID, mot de passe) du réseau à rejoindre ; SSID vide si aucun."""
    return config["wifi_ssid"], config["wifi_mdp"]


def regler_wifi(ssid, mdp):
    """Retenir le réseau à rejoindre ; un SSID vide ramène au point d'accès.

    Un mot de passe vide est conservé tel quel : c'est celui d'un réseau
    ouvert, que rien ne distingue d'un réseau protégé du point de vue du
    réglage.
    """
    config["wifi_ssid"] = ssid.strip()
    config["wifi_mdp"] = mdp
    return enregistrer()


def charger():
    """Relire les réglages enregistrés ; conserver les défauts si absents.

    L'intention d'enregistrement est relue au même titre que la cadence : une
    station laissée sur le terrain reprend son journal après une coupure.
    """
    try:
        with open(CONFIG_FILE) as fichier:
            enregistre = json.load(fichier)
        appliquer_periode_ms(enregistre.get("periode_ms", PERIODE_DEFAUT_MS))
        config["journal"] = bool(enregistre.get("journal", False))
        config["wifi_ssid"] = enregistre.get("wifi_ssid") or ""
        config["wifi_mdp"] = enregistre.get("wifi_mdp") or ""
    except (OSError, ValueError, KeyError, TypeError):
        pass
    print("Cadence d'acquisition : %g Hz (%d ms)" % (hz_courant(), config["periode_ms"]))


def enregistrer():
    """Écrire les réglages sur la carte, l'écriture restant liée à une validation."""
    try:
        with open(CONFIG_FILE, "w") as fichier:
            json.dump({"periode_ms": config["periode_ms"],
                       "journal": config["journal"],
                       "wifi_ssid": config["wifi_ssid"],
                       "wifi_mdp": config["wifi_mdp"]}, fichier)
        return True
    except OSError as exc:
        print("Enregistrement KO :", exc)
        return False
