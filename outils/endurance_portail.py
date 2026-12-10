#!/usr/bin/env python3
"""Éprouver le portail multi-sens : le trafic de plusieurs jours en quelques heures.

À lancer depuis un poste connecté au réseau « multi-sens » de la carte. Chaque
cycle enchaîne, dans un ordre tiré au hasard, les sollicitations qu'un
téléphone ou un réseau peu soigneux fait subir à un portail captif :

    page            GET / complet, taille annoncée vérifiée
    mesures         GET /api/mesures, la sonde de vie du portail
    abandon_http    connexion au port 80 coupée par RST avant la fin de la requête
    abandon_tls     connexion au port 443 coupée par RST aussitôt ouverte
    binaire_http    octets non UTF-8 envoyés au port 80 (poignée de main TLS)
    dns_valide      résolution A d'un nom tiré au hasard, réponse attendue
    dns_invalide    nom DNS non UTF-8, à ignorer sans tomber
    valeur_infinie  /api/config?min=inf et /api/horloge…:inf, à refuser

ATTENTION : sur le firmware antérieur au 10 décembre 2026, binaire_http,
dns_invalide et valeur_infinie arrêtent le portail. C'est voulu pour vérifier
la cause d'un arrêt, mais à ne jamais lancer contre une carte en campagne.
Aucune sollicitation ne modifie les réglages d'un firmware corrigé : les
valeurs infinies y sont refusées.

Une ligne d'état par minute : santé de la carte (/api/sante), compteurs de
réussites et d'échecs par sollicitation. Le portail est déclaré MUET après
cinq sondes de vie manquées d'affilée ; son retour est noté, avec la cause du
redémarrage rapportée par la carte.

Usage, depuis la racine du dépôt :

    python3 outils/endurance_portail.py                       # 2 h, 192.168.4.1
    python3 outils/endurance_portail.py --duree 12h --pause 0.5
    python3 outils/endurance_portail.py --sans valeur_infinie,dns_invalide

Le relevé est aussi écrit dans endurance-AAAAMMJJ-HHMMSS.log. Bibliothèque
standard seule.
"""

import argparse
import collections
import json
import random
import socket
import struct
import sys
import time

DELAI_S = 5                  # délai de chaque sollicitation
MUET_APRES = 5               # sondes de vie manquées d'affilée avant alerte


def http(hote, chemin, delai=DELAI_S):
    """Émettre un GET et rendre (code, entêtes, corps)."""
    with socket.create_connection((hote, 80), timeout=delai) as sock:
        sock.sendall(("GET %s HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n"
                      % (chemin, hote)).encode())
        recu = b""
        while True:
            bloc = sock.recv(4096)
            if not bloc:
                break
            recu += bloc
    entete, _, corps = recu.partition(b"\r\n\r\n")
    lignes = entete.decode("latin-1").split("\r\n")
    code = int(lignes[0].split()[1])
    entetes = {}
    for ligne in lignes[1:]:
        cle, _, valeur = ligne.partition(":")
        entetes[cle.strip().lower()] = valeur.strip()
    return code, entetes, corps


def couper_par_rst(sock):
    """Refermer une connexion par RST plutôt que par FIN, comme un client qui abandonne."""
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    sock.close()


def requete_dns(nom_brut, ident):
    """Composer une question DNS de type A à partir de labels en octets."""
    question = b"".join(bytes([len(label)]) + label for label in nom_brut) + b"\x00"
    return struct.pack(">HHHHHH", ident, 0x0100, 1, 0, 0, 0) + question + b"\x00\x01\x00\x01"


def dns(hote, labels, reponse_attendue):
    """Interroger le DNS de la carte ; vérifier qu'il répond, ou qu'il se tait."""
    ident = random.randrange(65536)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(2)
        sock.sendto(requete_dns(labels, ident), (hote, 53))
        try:
            reponse, _ = sock.recvfrom(512)
        except socket.timeout:
            if reponse_attendue:
                raise
            return
    if not reponse_attendue:
        raise AssertionError("reponse inattendue a une question illisible")
    if struct.unpack(">H", reponse[:2])[0] != ident:
        raise AssertionError("identifiant DNS different")
    if socket.inet_ntoa(reponse[-4:]) != hote:
        raise AssertionError("adresse renvoyee : %s" % socket.inet_ntoa(reponse[-4:]))


def page(hote):
    code, entetes, corps = http(hote, "/", delai=15)
    if code != 200:
        raise AssertionError("code %d" % code)
    if int(entetes.get("content-length", -1)) != len(corps):
        raise AssertionError("taille annoncee %s, recue %d"
                             % (entetes.get("content-length"), len(corps)))
    if b"{{" in corps:
        raise AssertionError("marqueur non substitue")


def mesures(hote):
    code, _, corps = http(hote, "/api/mesures")
    if code != 200:
        raise AssertionError("code %d" % code)
    json.loads(corps)


def abandon_http(hote):
    sock = socket.create_connection((hote, 80), timeout=DELAI_S)
    sock.sendall(b"GET /api/mes")
    couper_par_rst(sock)


def abandon_tls(hote):
    couper_par_rst(socket.create_connection((hote, 443), timeout=DELAI_S))


def binaire_http(hote):
    with socket.create_connection((hote, 80), timeout=DELAI_S) as sock:
        sock.sendall(b"\x16\x03\x01\x02\x00\x01\x00\x01\xfc\x03\x03" + bytes(range(128, 256))
                     + b" \xff\xfe HTTP/1.1\r\nHost: \xc3\x28\r\n\r\n")
        try:
            while sock.recv(4096):
                pass
        except (ConnectionResetError, socket.timeout):
            pass


def dns_valide(hote):
    dns(hote, [b"essai%d" % random.randrange(10 ** 6), b"example", b"com"], True)


def dns_invalide(hote):
    dns(hote, [b"\xff\xfe\xc3\x28", b"com"], False)


def valeur_infinie(hote):
    for chemin in ("/api/config?min=inf", "/api/horloge?iso=2026-01-01T00%3A00%3Ainf"):
        code, _, corps = http(hote, chemin)
        etat = json.loads(corps).get("etat")
        if etat != "refus":
            raise AssertionError("%s -> %s" % (chemin, etat))


SOLLICITATIONS = {fonction.__name__: fonction for fonction in (
    page, mesures, abandon_http, abandon_tls, binaire_http,
    dns_valide, dns_invalide, valeur_infinie)}


def duree_s(texte):
    """Convertir « 90s », « 30m », « 12h » ou « 2j » en secondes."""
    unites = {"s": 1, "m": 60, "h": 3600, "j": 86400}
    if texte[-1] in unites:
        return float(texte[:-1]) * unites[texte[-1]]
    return float(texte)


def main():
    analyse = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analyse.add_argument("--hote", default="192.168.4.1")
    analyse.add_argument("--duree", default="2h", help="ex. 90m, 12h, 2j (défaut 2h)")
    analyse.add_argument("--pause", type=float, default=1.0,
                         help="pause entre deux sollicitations, en secondes")
    analyse.add_argument("--sans", default="", help="sollicitations à omettre, séparées par des virgules")
    args = analyse.parse_args()
    omises = {nom for nom in args.sans.split(",") if nom}
    inconnues = omises - set(SOLLICITATIONS)
    if inconnues:
        sys.exit("sollicitations inconnues : %s" % ", ".join(sorted(inconnues)))
    choisies = [nom for nom in SOLLICITATIONS if nom not in omises]
    fin = time.time() + duree_s(args.duree)
    journal = open(time.strftime("endurance-%Y%m%d-%H%M%S.log"), "w", encoding="utf-8")

    def noter(texte):
        ligne = "%s  %s" % (time.strftime("%Y-%m-%dT%H:%M:%S"), texte)
        print(ligne, flush=True)
        journal.write(ligne + "\n")
        journal.flush()

    reussites, echecs = collections.Counter(), collections.Counter()
    derniers_motifs = {}
    muet_depuis, manquees = None, 0
    prochain_etat = time.time()
    noter("debut : %s, %s, sollicitations : %s" % (args.hote, args.duree, ", ".join(choisies)))
    try:
        while time.time() < fin:
            for nom in random.sample(choisies, len(choisies)):
                try:
                    SOLLICITATIONS[nom](args.hote)
                    reussites[nom] += 1
                    vivant = True
                except Exception as exc:
                    echecs[nom] += 1
                    derniers_motifs[nom] = "%s %s" % (type(exc).__name__, exc)
                    vivant = False
                if nom == "mesures":
                    if vivant:
                        manquees = 0
                        if muet_depuis is not None:
                            noter("PORTAIL DE RETOUR apres %.0f s de silence"
                                  % (time.time() - muet_depuis))
                            muet_depuis = None
                    else:
                        manquees += 1
                        if manquees == MUET_APRES:
                            muet_depuis = time.time()
                            noter("PORTAIL MUET : %d sondes de vie manquees (%s)"
                                  % (manquees, derniers_motifs.get("mesures")))
                time.sleep(args.pause)
            if time.time() >= prochain_etat:
                prochain_etat = time.time() + 60
                try:
                    _, _, corps = http(args.hote, "/api/sante")
                    sante = json.loads(corps)
                    etat_carte = ("uptime=%(uptime)ss cause=%(cause)s ram_libre=%(ram_libre)s "
                                  "plancher=%(plancher)s erreurs=%(erreurs)s incidents=%(incidents)s"
                                  % sante)
                except Exception as exc:
                    etat_carte = "sante illisible (%s %s)" % (type(exc).__name__, exc)
                noter("%s | ok %s | ko %s" % (etat_carte, dict(reussites), dict(echecs)))
    except KeyboardInterrupt:
        pass
    noter("fin | ok %s | ko %s" % (dict(reussites), dict(echecs)))
    for nom, motif in sorted(derniers_motifs.items()):
        noter("  dernier echec %s : %s" % (nom, motif))


if __name__ == "__main__":
    main()
