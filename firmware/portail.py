# multi-sens — boucle du portail
#
# Ordonnancement d'un seul fil : l'acquisition tient sa cadence, l'attente du
# poll est bornée par la prochaine échéance, et les évènements réseau sont
# traités dans l'intervalle.
#
# Le mode réseau peut changer en cours de route — repli en point d'accès,
# reprise du réseau enregistré : le serveur DNS suit, ouvert avec le portail
# captif et refermé dès que la carte est l'invitée d'un réseau existant.
#
# Chaque traitement est isolé : une exception est consignée par sante.py, et
# la boucle continue. Une seule exception échappée arrêtait auparavant le
# portail pour de bon, le point d'accès continuant d'émettre sans plus rien
# servir. Le chien de garde, nourri à chaque tour, couvre les blocages :
# l'attente du poll est plafonnée en conséquence.
#
# Cible : Seeed XIAO ESP32S3 sous MicroPython.

import gc
import socket
import select
import time
import acquisition
import horloge
import journal
import reglages
import reseau
import routes
import sante
import web
from reglages import TRACE

PORT_DNS = 53
PORT_HTTP = 80
PORT_TLS = 443                # sondes HTTPS, refermées sans réponse possible
FILE_HTTP = 8                 # connexions HTTP en attente d'acceptation
FILE_TLS = 4
ATTENTE_MIN_MS = 5            # plancher d'attente du poll, même échéance dépassée
ATTENTE_MAX_MS = 1000         # plafond : le chien de garde est nourri chaque seconde
LOT_DNS = 320                 # taille maximale d'une requête DNS acceptée

# Synchronisation de l'horloge sur un serveur de temps. La dérive du quartz de
# l'ESP32 se compte en secondes par jour : une remise à l'heure horaire suffit
# largement. Un échec est retenté plus tôt, le réseau pouvant n'être
# indisponible qu'un moment.
NTP_PERIODE_MS = 3600000      # une synchronisation par heure quand elle aboutit
NTP_REESSAI_MS = 300000       # nouvelle tentative cinq minutes après un échec

# Requêtes servies depuis le démarrage, reprises dans le relevé horaire de
# santé : un trafic inhabituel précédant une erreur s'y lit.
compteurs = {"http": 0, "dns": 0, "tls": 0}

echeance_releve = 0           # prochaine échéance d'acquisition


def ecouter_udp(port):
    """Ouvrir un socket UDP réutilisable sur toutes les interfaces."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", port))
    return sock


def ecouter_tcp(port, file_attente):
    """Ouvrir un socket TCP en écoute sur toutes les interfaces."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", port))
    sock.listen(file_attente)
    return sock


def ouvrir_services(poller):
    """Ouvrir HTTP et TLS, et le DNS si le mode réseau le justifie."""
    services = {"dns": None,
                "http": ecouter_tcp(PORT_HTTP, FILE_HTTP),
                "tls": ecouter_tcp(PORT_TLS, FILE_TLS)}
    poller.register(services["http"], select.POLLIN)
    poller.register(services["tls"], select.POLLIN)
    ajuster_dns(services, poller)
    return services


def ajuster_dns(services, poller):
    """Ouvrir le DNS « attrape-tout » en point d'accès, le refermer sinon.

    Répondre aux résolutions d'un réseau qui n'appartient pas à la station
    serait un détournement ; le socket n'existe donc qu'en mode point d'accès.
    """
    utile = reseau.dns_utile()
    if utile and services["dns"] is None:
        services["dns"] = ecouter_udp(PORT_DNS)
        poller.register(services["dns"], select.POLLIN)
    elif not utile and services["dns"] is not None:
        poller.unregister(services["dns"])
        services["dns"].close()
        services["dns"] = None


def fermer_services(services, poller):
    """Retirer les sockets du poller et les refermer."""
    for nom in ("dns", "http", "tls"):
        sock = services[nom]
        if sock is not None:
            poller.unregister(sock)
            sock.close()
            services[nom] = None


def cadencer(echeance):
    """Relever et consigner à l'échéance ; rendre la suivante.

    L'échéance est recalée sur la valeur théorique afin que la durée de
    conversion ne décale pas la période ; un relevé plus lent que sa propre
    période repart de l'instant courant plutôt que de rattraper un retard.
    Un relevé en échec est consigné, l'échéance suivante restant tenue.
    """
    if time.ticks_diff(time.ticks_ms(), echeance) < 0:
        return echeance
    echeance = time.ticks_add(echeance, reglages.periode_ms())
    try:
        acquisition.relever()
        journal.consigner()
    except Exception as exc:
        sante.erreur("acquisition", exc)
    if time.ticks_diff(time.ticks_ms(), echeance) > 0:
        echeance = time.ticks_ms()
    return echeance


def relever_si_du():
    """Relever si l'échéance est passée.

    Appelé à chaque tour de boucle, et entre deux blocs d'un téléchargement
    (web.pendant_envoi) : le journal en cours d'écriture continue alors de
    s'allonger pendant qu'il est servi, au-delà de la taille annoncée.
    """
    global echeance_releve
    echeance_releve = cadencer(echeance_releve)


def entretenir(services, poller):
    """Appliquer une bascule réclamée, surveiller le lien, ajuster le DNS.

    Rendre vrai lorsque le mode réseau a changé : l'horloge est alors à
    resynchroniser sans attendre l'échéance, un réseau tout juste rejoint
    donnant accès à un serveur de temps qui manquait jusque-là.
    """
    try:
        change = reseau.appliquer_demande() or reseau.surveiller()
        if change:
            ajuster_dns(services, poller)
            annoncer()
        return change
    except Exception as exc:
        sante.erreur("reseau", exc)
        # Radio à demi basculée, DNS ouvert ou non : l'état du réseau est
        # devenu incertain, et seul un redémarrage en rend un connu.
        sante.redemarrer("reseau dans un etat incertain")
    return False


def synchroniser_horloge(echeance):
    """Remettre l'horloge à l'heure du réseau à l'échéance ; rendre la suivante.

    La synchronisation n'a de sens qu'en station : en point d'accès, la carte
    est seule sur son réseau et aucune route ne mène à un serveur de temps.
    """
    if time.ticks_diff(time.ticks_ms(), echeance) < 0:
        return echeance
    if reseau.etat["mode"] != "sta":
        return time.ticks_add(time.ticks_ms(), NTP_REESSAI_MS)
    try:
        reussi = horloge.synchroniser()
    except Exception as exc:
        sante.erreur("horloge", exc)
        reussi = False
    return time.ticks_add(time.ticks_ms(), NTP_PERIODE_MS if reussi else NTP_REESSAI_MS)


def traiter(lieu, traitement, *arguments):
    """Exécuter le traitement d'un évènement réseau sans laisser fuir d'exception.

    Un OSError est l'ordinaire d'un portail captif — connexion avortée avant
    d'être acceptée (ECONNABORTED), client parti, tampon d'émission plein — et
    ne compte que comme incident ; toute autre exception est une erreur,
    consignée avec sa pile d'appels.
    """
    try:
        traitement(*arguments)
    except OSError as exc:
        sante.incident(lieu, exc)
    except Exception as exc:
        sante.erreur(lieu, exc)


def traiter_dns(dns):
    """Répondre à une résolution et la journaliser."""
    query, addr = dns.recvfrom(LOT_DNS)
    compteurs["dns"] += 1
    reponse, demande = reseau.dns_reponse(query)
    if reponse:
        dns.sendto(reponse, addr)
    if TRACE:
        if demande:
            print("DNS  %s -> %s type %d" % (addr[0], demande[0], demande[1]))
        else:
            print("DNS  %s -> requete ignoree" % addr[0])


def traiter_http(http):
    """Accepter une connexion, la servir et la journaliser."""
    client, addr = http.accept()
    compteurs["http"] += 1
    chemin, hote = routes.servir(client, sante.uptime_s())
    if TRACE:
        print("HTTP %s -> %s (Host: %s)" % (addr[0], chemin, hote))


def traiter_tls(tls):
    """Refermer une sonde chiffrée : le portail ne présente aucun certificat."""
    client, addr = tls.accept()
    compteurs["tls"] += 1
    client.close()
    if TRACE:
        print("TLS  %s -> sonde chiffree, sans reponse possible" % addr[0])


def complement_sante():
    """Compléter le relevé horaire de santé : acquisition, journal, trafic."""
    return ("releves_perdus=%d reprises_i2c=%d lignes_csv=%d http=%d dns=%d tls=%d"
            % (acquisition.mesures["erreurs"], acquisition.reprises,
               journal.etat["lignes"], compteurs["http"], compteurs["dns"],
               compteurs["tls"]))


def annoncer():
    """Rappeler sur la sortie série où joindre le portail.

    En station, l'adresse est celle qu'a remise le réseau : c'est la seule
    trace dont dispose qui n'a pas de vue sur les baux du routeur.
    """
    if reseau.etat["mode"] == "sta":
        print("Portail pret sur le reseau '%s' -> http://%s/ (ou http://%s/)"
              % (reseau.etat["ssid"], reseau.etat["ip"], reseau.HOTE))
    else:
        print("Portail captif pret : SSID '%s' (ouvert) -> http://%s/"
              % (reseau.SSID_AP, reseau.AP_IP))


def boucler(services, poller):
    """Tenir la cadence d'acquisition et servir les évènements réseau."""
    global echeance_releve
    echeance_releve = time.ticks_ms()
    echeance_ntp = time.ticks_add(time.ticks_ms(), NTP_PERIODE_MS)
    web.pendant_envoi = relever_si_du
    while True:
        sante.nourrir()
        sante.battement(complement_sante)
        relever_si_du()
        echeance_ntp = synchroniser_horloge(echeance_ntp)
        if entretenir(services, poller):
            echeance_ntp = time.ticks_ms()      # réseau changé : retenter aussitôt
        attente = min(ATTENTE_MAX_MS,
                      max(ATTENTE_MIN_MS, time.ticks_diff(echeance_releve, time.ticks_ms())))
        dns = services["dns"]
        try:
            evenements = poller.poll(attente)
        except Exception as exc:
            sante.erreur("poll", exc)
            time.sleep_ms(100)
            continue
        # Honorer le DNS avant le HTTP : une résolution tardive fait conclure
        # le client à l'absence de réseau. Le tri n'a lieu d'être qu'à
        # plusieurs évènements, la boucle tournant désormais chaque seconde.
        if len(evenements) > 1:
            evenements = sorted(evenements, key=lambda item: item[0] is not dns)
        servi = False
        for sock, _evenement in evenements:
            if dns is not None and sock is dns:
                traiter("dns", traiter_dns, dns)
            elif sock is services["http"]:
                traiter("http", traiter_http, services["http"])
                servi = True
            else:
                traiter("tls", traiter_tls, services["tls"])
        if servi:
            # Tas compacté après chaque page servie : Python, Wi-Fi et lwIP se
            # partagent la même RAM interne, et un tas morcelé finit par
            # refuser un bloc que la somme libre permettrait.
            gc.collect()


def demarrer():
    """Ouvrir le réseau, les services et la station, puis servir.

    Une exception levée ici remonte à main.py, qui la consigne et redémarre
    la carte ; Ctrl-C rend la main au REPL.
    """
    sante.demarrage()
    reglages.charger()
    reseau.demarrer()
    poller = select.poll()
    services = ouvrir_services(poller)
    try:
        acquisition.ouvrir_bus()
        acquisition.relever()
        # L'heure est posée avant d'ouvrir un journal : c'est elle qui en
        # nomme le fichier et qui date sa première ligne.
        if reseau.etat["mode"] == "sta":
            horloge.synchroniser()
        journal.reprendre()
        reseau.programmer()
        annoncer()
        boucler(services, poller)
    except KeyboardInterrupt:
        print("Arret demande")
    finally:
        web.pendant_envoi = None
        journal.arreter()                          # journal refermé, carte démontée
        fermer_services(services, poller)
        reseau.couper()                            # plus de réseau sans portail
