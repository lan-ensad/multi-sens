# multi-sens — primitives HTTP : lire une requête, émettre une réponse
#
# Rien ici ne connaît les routes du portail : ce module ne sait que découper
# une requête et poser des entêtes. L'aiguillage est tenu par routes.py.

import os
import json
import sante

BLOC = 4096                  # taille des blocs d'émission, jamais chargés en RAM

# Tâche exécutée entre deux blocs d'un envoi de fichier. La boucle du portail
# y inscrit son acquisition : le téléchargement d'un journal de plusieurs
# dizaines de Mo — une dizaine de minutes à ~100 ko/s — ne suspend plus les
# relevés, la boucle n'ayant qu'un seul fil d'exécution.
pendant_envoi = None
RECU_MAX = 512               # entête de requête au-delà duquel la suite est ignorée


def decoder(valeur):
    """Décoder les échappements « %XX » et les « + » d'une chaîne d'URL.

    Suffisant pour ce que le portail reçoit — dates et noms de fichiers en
    ASCII ; un caractère hors ASCII, encodé sur plusieurs octets, ressortirait
    octet par octet.
    """
    valeur = valeur.replace("+", " ")
    if "%" not in valeur:
        return valeur
    morceaux = valeur.split("%")
    sortie = morceaux[0]
    for morceau in morceaux[1:]:
        try:
            sortie += chr(int(morceau[:2], 16)) + morceau[2:]
        except ValueError:
            sortie += "%" + morceau                # échappement incomplet, laissé tel quel
    return sortie


def parametres(requete):
    """Décomposer une chaîne « cle=valeur&cle=valeur » en dictionnaire."""
    resultat = {}
    for couple in requete.split("&"):
        cle, sep, valeur = couple.partition("=")
        if sep:
            resultat[cle] = decoder(valeur)
    return resultat


def texte(octets, defaut="?"):
    """Décoder des octets reçus ; rendre « defaut » s'ils ne sont pas de l'UTF-8.

    Une requête binaire — poignée de main TLS adressée au port 80, sonde mal
    formée — levait UnicodeError, qu'aucun appelant ne rattrapait.
    """
    try:
        return octets.decode()
    except UnicodeError:
        return defaut


def analyser(client):
    """Lire la requête et en rendre (chemin, chaîne de paramètres, hôte).

    Le chemin vaut « ? » et l'hôte « - » lorsque la requête est vide ou
    tronquée : la trace série reste ainsi lisible sans cas particulier.
    """
    client.settimeout(2)
    requete = client.recv(RECU_MAX)
    if not requete:
        return "?", "", "-"
    chemin, hote = "?", "-"
    champs = requete.split(b" ")
    if len(champs) > 1:
        chemin = texte(champs[1])
    chemin, _, parametres_bruts = chemin.partition("?")
    for ligne in requete.split(b"\r\n"):
        if ligne[:5].lower() == b"host:":
            hote = texte(ligne[5:].strip(), "-")
            break
    return chemin, parametres_bruts, hote


def entete(code, phrase, mime, taille, extra=()):
    """Composer un entête de réponse, toujours sans cache et sans keep-alive."""
    lignes = ["HTTP/1.1 %d %s" % (code, phrase)]
    if mime:
        lignes.append("Content-Type: " + mime)
    lignes.append("Content-Length: %d" % taille)
    lignes.extend(extra)
    lignes.append("Cache-Control: no-store")
    lignes.append("Connection: close")
    return ("\r\n".join(lignes) + "\r\n\r\n").encode()


def envoyer(client, corps, mime, code=200, phrase="OK", extra=()):
    """Émettre une réponse complète, corps déjà en octets."""
    client.send(entete(code, phrase, mime, len(corps), extra))
    if corps:
        client.send(corps)


def envoyer_json(client, objet):
    """Émettre un objet sérialisé en JSON."""
    envoyer(client, json.dumps(objet).encode(), "application/json")


def envoyer_html(client, html):
    """Émettre une page, encodée en UTF-8."""
    envoyer(client, html.encode(), "text/html; charset=utf-8")


def envoyer_404(client):
    """Refuser une ressource absente ou hors du champ servi."""
    envoyer(client, b"", None, 404, "Not Found")


def envoyer_redirection(client, ip):
    """Renvoyer vers la racine du portail — réponse des sondes de captivité."""
    envoyer(client, b"", None, 302, "Found", ("Location: http://%s/" % ip,))


def envoyer_fichier(client, chemin, mime, taille, extra=()):
    """Émettre un fichier par blocs, sans jamais le charger en RAM.

    L'émission s'arrête à la taille annoncée dans l'entête : un fichier en
    cours d'écriture est servi jusqu'à ce qu'annonce la table FAT, jamais
    au-delà.
    """
    client.send(entete(200, "OK", mime, taille, extra))
    reste = taille
    with open(chemin, "rb") as source:
        while reste > 0:
            bloc = source.read(BLOC if reste > BLOC else reste)
            if not bloc:
                break
            client.send(bloc)
            reste -= len(bloc)
            sante.nourrir()      # un journal de plusieurs Mo dure des minutes
            if pendant_envoi is not None:
                pendant_envoi()


def substituer(ligne, marqueurs):
    """Remplacer dans une ligne les marqueurs {{…}} qu'elle contient."""
    if b"{{" in ligne:
        for marqueur, valeur in marqueurs:
            if marqueur in ligne:
                ligne = ligne.replace(marqueur, valeur)
    return ligne


def envoyer_gabarit(client, chemin, marqueurs, mime):
    """Émettre un gabarit ligne à ligne, marqueurs substitués, sans le charger en RAM.

    Une première lecture mesure la taille rendue, annoncée dans l'entête ; la
    seconde émet par blocs. Rendue d'un seul tenant, la page de 27 ko et ses
    copies successives faisaient tomber la RAM interne libre, Wi-Fi compris,
    sous le kilo-octet — mesure sur la carte du 10 décembre 2026. Un marqueur
    ne doit donc jamais être coupé par un saut de ligne.

    « marqueurs » : couples (marqueur, valeur), tous deux en octets.
    """
    taille_rendue = 0
    with open(chemin, "rb") as source:
        for ligne in source:
            taille_rendue += len(substituer(ligne, marqueurs))
    client.send(entete(200, "OK", mime, taille_rendue))
    morceaux = []
    en_attente = 0
    with open(chemin, "rb") as source:
        for ligne in source:
            ligne = substituer(ligne, marqueurs)
            morceaux.append(ligne)
            en_attente += len(ligne)
            if en_attente >= BLOC:
                client.send(b"".join(morceaux))
                morceaux = []
                en_attente = 0
    if morceaux:
        client.send(b"".join(morceaux))


def taille(chemin):
    """Taille d'un fichier en octets ; propager OSError s'il est absent."""
    return os.stat(chemin)[6]
