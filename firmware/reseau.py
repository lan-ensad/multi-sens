# multi-sens — mode réseau : station sur un réseau existant, point d'accès sinon
#
# Deux modes exclusifs, la carte n'ayant qu'une radio :
#
#   « sta » — la carte rejoint le réseau enregistré ; le portail est servi à
#             l'adresse que lui remet le serveur DHCP du réseau, et le DNS
#             « attrape-tout » reste fermé : détourner les résolutions d'un
#             réseau qui n'appartient pas à la station n'aurait aucun sens ;
#   « ap »  — la carte ouvre son propre réseau, avec portail captif. C'est le
#             mode de repli : aucun réseau enregistré, réseau injoignable, ou
#             lien perdu en cours de campagne.
#
# La bascule demandée depuis la page n'est pas appliquée sur-le-champ : elle
# est réclamée, la réponse HTTP part, puis la boucle l'exécute. Couper la radio
# avant l'envoi laisserait le navigateur sans réponse.

import network
import time
import reglages
import sante

SSID_AP = "multi-sens"       # réseau ouvert : aucune saisie de mot de passe
AP_IP = "192.168.4.1"        # adresse servie par le portail captif
AP_OCTETS = bytes(int(octet) for octet in AP_IP.split("."))
HOTE = "multi-sens"          # nom annoncé au DHCP du réseau rejoint

# Au-delà, le réseau est tenu pour indisponible. Mesuré le 10 décembre 2026
# sur un réseau d'entreprise à huit bornes : 1,3 à 2,5 s d'ordinaire, 8,9 s
# radio froide, et deux échecs consécutifs à 15 s juste après un redémarrage.
DELAI_STA_MS = 30000
DELAI_AP_MS = 5000           # au-delà, le point d'accès est tenu pour en panne
VEILLE_MS = 5000             # intervalle de surveillance du lien en station
REPRISE_MS = 300000          # depuis le repli, première nouvelle tentative à 5 min
REPRISE_MAX_MS = 3600000     # intervalle doublé à chaque échec, jusqu'à 1 h

# Mode courant et ce qu'il faut en dire à la page. « ssid » nomme le réseau
# effectivement rejoint, distinct de celui qui est enregistré : les deux
# divergent le temps d'un repli.
etat = {"mode": "ap", "ssid": None, "ip": AP_IP, "erreur": None}

ap = None                    # interface point d'accès, active en mode « ap »
sta = None                   # interface station, active en mode « sta »
demande = None               # bascule réclamée depuis la page, appliquée ensuite
echeance_ms = 0              # prochaine surveillance ou tentative de reprise
# Chaque tentative coupe le point d'accès et bloque la boucle 30 s : un
# réseau durablement absent est retenté de moins en moins souvent.
reprise_ms = REPRISE_MS


def diagnostic(statut):
    """Nommer en clair le refus rendu par la pile Wi-Fi.

    Les constantes absentes d'un portage donné sont simplement ignorées, la
    comparaison ne pouvant alors aboutir.
    """
    for nom, message in (("STAT_WRONG_PASSWORD", "mot de passe refuse"),
                         ("STAT_NO_AP_FOUND", "reseau introuvable"),
                         ("STAT_ASSOC_FAIL", "association refusee"),
                         ("STAT_HANDSHAKE_TIMEOUT", "authentification interrompue"),
                         ("STAT_BEACON_TIMEOUT", "signal perdu"),
                         ("STAT_CONNECT_FAIL", "connexion refusee")):
        if getattr(network, nom, None) == statut:
            return message
    return "delai depasse"


def fermer(interface):
    """Désactiver une interface Wi-Fi sans se soucier de son état."""
    if interface is None:
        return
    try:
        interface.active(False)
    except OSError:
        pass


def couper():
    """Éteindre la radio : plus de service, plus de réseau annoncé.

    Appelé à la sortie de la boucle. Un point d'accès laissé actif annonçait
    un portail qui ne répondait plus — le symptôme même des arrêts constatés
    sur le terrain —, et figeait le REPL de MicroPython 1.28 au bout d'une
    minute, radio coupée rien de tel (essais du 10 décembre 2026).
    """
    global ap, sta
    fermer(network.WLAN(network.AP_IF))
    fermer(network.WLAN(network.STA_IF))
    ap = None
    sta = None


def ouvrir_ap():
    """Activer le point d'accès ouvert et fixer son adressage.

    Le quatrième champ d'ifconfig désigne le serveur DNS annoncé par le
    serveur DHCP embarqué : le pointer sur la carte elle-même conditionne
    tout le portail captif.
    """
    global ap, sta
    fermer(sta)
    sta = None
    ap = network.WLAN(network.AP_IF)
    ap.active(False)
    ap.active(True)
    try:
        ap.config(essid=SSID_AP, security=0)       # MicroPython >= 1.24
    except (OSError, ValueError, TypeError):
        ap.config(essid=SSID_AP, authmode=0)       # versions antérieures
    ap.ifconfig((AP_IP, "255.255.255.0", AP_IP, AP_IP))
    try:
        ap.config(pm=network.WLAN.PM_NONE)         # aucune veille radio
    except (OSError, ValueError, AttributeError):
        pass
    # Attente bornée : une radio qui ne démarre pas laissait la boucle
    # tourner ici pour toujours. L'exception remonte jusqu'au redémarrage.
    limite = time.ticks_add(time.ticks_ms(), DELAI_AP_MS)
    while not ap.active():
        if time.ticks_diff(limite, time.ticks_ms()) <= 0:
            raise OSError("point d'acces inactif apres %d ms" % DELAI_AP_MS)
        time.sleep_ms(100)
    etat["mode"] = "ap"
    etat["ssid"] = None
    etat["ip"] = AP_IP
    print("AP actif :", ap.ifconfig())
    sante.consigner("RESEAU point d'acces '%s' ouvert" % SSID_AP)
    return ap


def nommer(interface):
    """Annoncer le nom de la carte au serveur DHCP, selon ce que gère le port.

    Une box qui reprend ce nom rend la carte joignable par
    <http://multi-sens/> ou <http://multi-sens.local/>, à défaut de connaître
    l'adresse attribuée.
    """
    try:
        network.hostname(HOTE)                     # MicroPython >= 1.20
        return
    except (AttributeError, OSError, ValueError):
        pass
    try:
        interface.config(dhcp_hostname=HOTE)       # versions antérieures
    except (OSError, ValueError, TypeError):
        pass


def rejoindre(ssid, mdp):
    """Tenter de rejoindre un réseau existant ; rendre True s'il est joint.

    L'échec renseigne etat["erreur"] et laisse la radio libre : l'appelant
    ouvre alors le point d'accès de repli.
    """
    global sta, ap
    fermer(ap)
    ap = None
    sta = network.WLAN(network.STA_IF)
    sta.active(True)
    nommer(sta)
    try:
        if mdp:
            sta.connect(ssid, mdp)
        else:
            sta.connect(ssid)                      # réseau ouvert
    except OSError as exc:
        etat["erreur"] = "connexion impossible (%s)" % exc
        fermer(sta)
        sta = None
        return False
    limite = time.ticks_add(time.ticks_ms(), DELAI_STA_MS)
    while not sta.isconnected():
        if time.ticks_diff(limite, time.ticks_ms()) <= 0:
            etat["erreur"] = diagnostic(sta.status())
            fermer(sta)
            sta = None
            return False
        sante.nourrir()
        time.sleep_ms(200)
    try:
        sta.config(pm=network.WLAN.PM_NONE)        # aucune veille radio
    except (OSError, ValueError, AttributeError):
        pass
    etat["mode"] = "sta"
    etat["ssid"] = ssid
    etat["ip"] = sta.ifconfig()[0]
    etat["erreur"] = None
    sante.consigner("RESEAU '%s' rejoint : %s" % (ssid, etat["ip"]))
    return True


def demarrer():
    """Ouvrir le réseau : station si un réseau est enregistré, sinon point d'accès."""
    ssid, mdp = reglages.wifi()
    if ssid:
        print("Connexion au reseau '%s'..." % ssid)
        if rejoindre(ssid, mdp):
            return etat["mode"]
        sante.consigner("RESEAU '%s' injoignable (%s) : repli en point d'acces"
                        % (ssid, etat["erreur"]))
    ouvrir_ap()
    return etat["mode"]


def rssi():
    """Puissance du signal reçu en station, en dBm ; None en point d'accès."""
    if etat["mode"] != "sta" or sta is None:
        return None
    try:
        return sta.status("rssi")
    except (OSError, ValueError, TypeError):
        return None


def clients():
    """Nombre de postes associés au point d'accès.

    Sert à ne pas couper le portail sous les pieds de qui s'en sert : une
    interrogation en échec compte zéro client, la reprise du réseau primant
    alors sur un doute.
    """
    if etat["mode"] != "ap" or ap is None:
        return 0
    try:
        return len(ap.status("stations"))
    except (OSError, ValueError, TypeError):
        return 0


def dns_utile():
    """Le DNS « attrape-tout » n'a lieu d'être que sur le réseau de la carte."""
    return etat["mode"] == "ap"


def reclamer(action, ssid="", mdp=""):
    """Réclamer une bascule, appliquée par la boucle une fois la réponse partie."""
    global demande
    demande = (action, ssid, mdp)


def appliquer_demande():
    """Exécuter la bascule réclamée ; rendre True si le mode a changé."""
    global demande, reprise_ms
    if demande is None:
        return False
    action, ssid, mdp = demande
    demande = None
    reprise_ms = REPRISE_MS                         # réglage neuf : délai neuf
    avant = etat["mode"]
    # Laisser la réponse quitter la carte avant de couper la radio : le
    # navigateur qui vient de demander la bascule est encore au bout du fil.
    time.sleep_ms(300)
    if action == "connecter":
        print("Bascule demandee vers le reseau '%s'" % ssid)
        if not rejoindre(ssid, mdp):
            sante.consigner("RESEAU '%s' injoignable (%s) : repli en point d'acces"
                            % (ssid, etat["erreur"]))
            ouvrir_ap()
    else:
        etat["erreur"] = None
        ouvrir_ap()
    programmer()
    return etat["mode"] != avant


def programmer():
    """Repousser la prochaine surveillance à l'échéance propre au mode courant."""
    global echeance_ms
    echeance_ms = time.ticks_add(time.ticks_ms(),
                                 VEILLE_MS if etat["mode"] == "sta" else reprise_ms)


def surveiller():
    """Tenir le mode courant ; rendre True lorsqu'il a changé.

    En station, un lien perdu ramène au point d'accès. En repli, le réseau
    enregistré est retenté à intervalle croissant, mais jamais tant qu'un
    poste est associé au point d'accès : la tentative couperait le portail
    qu'il consulte.
    """
    global reprise_ms
    if time.ticks_diff(time.ticks_ms(), echeance_ms) < 0:
        return False
    programmer()
    if etat["mode"] == "sta":
        if sta is not None and sta.isconnected():
            return False
        sante.consigner("RESEAU lien perdu avec '%s' : repli en point d'acces"
                        % etat["ssid"])
        etat["erreur"] = "lien perdu"
        reprise_ms = REPRISE_MS
        ouvrir_ap()
        return True
    ssid, mdp = reglages.wifi()
    if not ssid or clients():
        return False
    print("Nouvelle tentative sur le reseau '%s'..." % ssid)
    if not rejoindre(ssid, mdp):
        reprise_ms = min(REPRISE_MAX_MS, reprise_ms * 2)
        sante.consigner("RESEAU '%s' toujours injoignable (%s), prochain essai dans %d min"
                        % (ssid, etat["erreur"], reprise_ms // 60000))
        ouvrir_ap()
        programmer()
        return False
    reprise_ms = REPRISE_MS
    programmer()
    return True


def scanner():
    """Lister les réseaux visibles : nom, puissance, protection.

    Le balayage occupe la radio une paire de secondes : depuis le point
    d'accès, le portail ne répond pas pendant ce temps.
    """
    interface = sta if sta is not None else network.WLAN(network.STA_IF)
    etait_actif = interface.active()
    if not etait_actif:
        interface.active(True)
    try:
        vus = interface.scan()
    except OSError as exc:
        return {"reseaux": [], "erreur": "balayage impossible (%s)" % exc}
    finally:
        if not etait_actif:
            fermer(interface)
    meilleurs = {}
    for reseau in vus:
        nom, force, securite = reseau[0], reseau[3], reseau[4]
        try:
            nom = nom.decode()
        except (AttributeError, UnicodeError):
            continue                               # SSID masqué ou illisible
        if not nom:
            continue
        if nom not in meilleurs or force > meilleurs[nom]["rssi"]:
            meilleurs[nom] = {"ssid": nom, "rssi": force, "protege": securite != 0}
    reseaux = sorted(meilleurs.values(), key=lambda vu: -vu["rssi"])
    return {"reseaux": reseaux, "erreur": None}


def decrire(issue):
    """Décrire le réseau : mode courant, réseau joint, réseau enregistré.

    Le mot de passe n'est jamais rendu ; seul le fait qu'il y en ait un l'est.
    """
    ssid, mdp = reglages.wifi()
    return {"mode": etat["mode"],
            "ssid": etat["ssid"],
            "ip": etat["ip"],
            "rssi": rssi(),
            "enregistre": ssid,
            "protege": bool(mdp),
            "erreur": etat["erreur"],
            "etat": issue}


def dns_question(query):
    """Extraire (nom demandé, type, fin de la section question).

    Renvoyer None si le paquet est tronqué ou ne comporte pas de question
    exploitable.
    """
    if len(query) < 12 or query[4:6] != b"\x00\x01":
        return None
    labels = []
    pos = 12
    while pos < len(query) and query[pos]:
        taille = query[pos]
        if taille > 63 or pos + 1 + taille > len(query):
            return None
        try:
            labels.append(query[pos + 1:pos + 1 + taille].decode())
        except UnicodeError:
            return None                             # nom illisible : ignoré
        pos += 1 + taille
    fin = pos + 5
    if fin > len(query):
        return None
    qtype = (query[pos + 1] << 8) | query[pos + 2]
    return ".".join(labels), qtype, fin


def dns_reponse(query):
    """Répondre à toute résolution de type A par l'adresse du portail.

    Les questions d'un autre type — AAAA en particulier, systématique sur
    Android — reçoivent une réponse vide mais valide (NOERROR, aucun
    enregistrement) : y glisser un enregistrement IPv4 ferait rejeter la
    réponse et laisserait le client conclure à l'absence de réseau.
    """
    question = dns_question(query)
    if question is None:
        return None, None
    nom, qtype, fin = question
    entete = query[:2] + b"\x81\x80" + b"\x00\x01"
    if qtype == 1:                                  # A
        entete += b"\x00\x01\x00\x00\x00\x00"
        reponse = b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x1e\x00\x04" + AP_OCTETS
    else:
        entete += b"\x00\x00\x00\x00\x00\x00"
        reponse = b""
    return entete + query[12:fin] + reponse, (nom, qtype)
