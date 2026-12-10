# multi-sens — marqueurs de la page servie par le portail
#
# Le gabarit reste un fichier autonome, modifiable et prévisualisable hors de
# la carte : seuls ses marqueurs {{…}} sont substitués à la volée, ligne à
# ligne, par web.envoyer_gabarit(). Un marqueur ne doit donc jamais être coupé
# par un saut de ligne.

import horloge
import reglages
import reseau
import sante
from acquisition import mesures

PAGE = "index.html"          # gabarit HTML servi par le portail
STATIC = {"/style.css": ("style.css", "text/css")}   # ressources servies telles quelles

# Origine de l'horloge, telle qu'affichée dans la carte « Réglages ». Une date
# non réglée est signalée : celle du compteur reparti de 2000-01-01 est fausse,
# et le nom des journaux ouverts ensuite en dépend.
SOURCE_RESEAU = "Synchronis&eacute;e sur le r&eacute;seau"
SOURCE_REGLEE = "R&eacute;gl&eacute;e &agrave; la main"
SOURCE_INTERNE = "&#9888;&#65039; Horloge interne, non r&eacute;gl&eacute;e"
LIBELLE_SOURCE = {horloge.RESEAU: SOURCE_RESEAU,
                  horloge.MANUELLE: SOURCE_REGLEE,
                  horloge.AUCUNE: SOURCE_INTERNE}

SECOURS = ("<!DOCTYPE html><html lang=\"fr\"><meta charset=\"utf-8\">"
           "<title>multi-sens</title><h1>hello world</h1>"
           "<p>Gabarit " + PAGE + " absent de la carte.</p></html>")


def echapper(texte):
    """Neutraliser ce qui ouvrirait une balise ou une entité.

    Le nom d'un réseau voisin est écrit par un tiers : il traverse la page
    comme du texte, jamais comme du balisage.
    """
    return (texte.replace("&", "&amp;").replace("<", "&lt;")
                 .replace(">", "&gt;").replace('"', "&quot;"))


def decrire_reseau():
    """Nommer le mode réseau courant, tel qu'affiché en tête de la page."""
    if reseau.etat["mode"] == "sta":
        return "R&eacute;seau " + echapper(reseau.etat["ssid"] or "")
    return "Point d'acc&egrave;s " + echapper(reseau.SSID_AP)


def format_mesure(valeur, decimales):
    """Rendre une mesure absente par un tiret cadratin plutôt que par None."""
    if valeur is None:
        return "&mdash;"
    return ("%." + str(decimales) + "f") % valeur


def plage(bas, haut):
    """Écrire les bornes d'un champ, « bas – haut », à la française.

    La borne basse est arrondie à deux chiffres significatifs, vers l'intérieur
    de l'intervalle : la valeur annoncée est donc toujours admise telle quelle,
    jamais écrêtée par la carte.
    """
    return ("%.2g &ndash; %g" % (bas, haut)).replace(".", ",")


def format_memoire(libre, plancher):
    """Écrire la RAM interne libre et son plancher, en kilo-octets."""
    if libre is None:
        return "&mdash;"
    return "%d ko, plancher %d ko" % (round(libre / 1024), round(plancher / 1024))


def marqueurs(uptime):
    """Rendre les couples (marqueur, valeur) à substituer dans le gabarit, en octets.

    Le premier rendu est déjà peuplé côté serveur : la page affiche des
    valeurs avant même que son propre rafraîchissement n'ait eu lieu. Le
    gabarit n'est plus chargé en RAM pour être rendu : web.envoyer_gabarit()
    l'émet ligne à ligne.
    """
    secondes = reglages.periode_ms() / 1000.0
    force = reseau.rssi()
    libre, _bloc, plancher = sante.memoire()
    couples = (
        ("uptime", str(uptime)),
        ("t", format_mesure(mesures["t"], 2)),
        ("h", format_mesure(mesures["h"], 1)),
        ("wm2", format_mesure(mesures["wm2"], 1)),
        ("hz", "%g" % reglages.hz_courant()),
        ("s", "%d" % round(secondes) if secondes >= 1 else ""),
        ("min", "%.5g" % (secondes / 60.0)),
        # Bornes rappelées dans chaque libellé, tirées des constantes du
        # firmware : les trois écritures d'un même intervalle n'ont ainsi rien
        # à tenir à jour.
        ("plage_hz", plage(1000.0 / reglages.PERIODE_MAX_MS,
                           1000.0 / reglages.PERIODE_MIN_MS)),
        # Le champ en secondes n'accepte que des entiers : sa borne basse est
        # la seconde, non les 100 ms de la période minimale.
        ("plage_s", plage(1, reglages.PERIODE_MAX_MS / 1000.0)),
        ("plage_min", plage(reglages.PERIODE_MIN_MS / 60000.0,
                            reglages.PERIODE_MAX_MS / 60000.0)),
        ("alerte", "" if horloge.reglee else "alerte"),
        ("source_horloge", LIBELLE_SOURCE.get(horloge.source, SOURCE_INTERNE)),
        ("reseau_mode", decrire_reseau()),
        ("reseau_ip", reseau.etat["ip"] or "&mdash;"),
        ("reseau_rssi", "%d dBm" % force if force else "&mdash;"),
        ("redemarrage", sante.cause),
        ("erreurs_rattrapees", str(sante.erreurs)),
        ("incidents", str(sante.incidents)),
        ("memoire", format_memoire(libre, plancher)),
    )
    return [(("{{%s}}" % nom).encode(), valeur.encode()) for nom, valeur in couples]
