# multi-sens — pilote de l'ADS1115 et conversion du fluxmètre Captec
#
# Mutualisé entre le portail (acquisition.py) et les essais au REPL. Le
# convertisseur partage le bus I2C du SHT40 : SDA = D4 = GPIO5,
# SCL = D5 = GPIO6, adresse 0x48 (broche ADDR câblée à la masse).

import time

ADDR = 0x48          # adresse fixe : ADDR à GND

REG_CONV = 0x00      # résultat de la dernière conversion
REG_CONFIG = 0x01

# Configuration écrite une fois pour toutes à l'ouverture du bus :
#   MUX  = 000  différentiel AIN0 − AIN1, soit VOUT − REF de l'AD8237
#   PGA  = 010  pleine échelle ±2,048 V, pas de 62,5 µV
#   MODE = 0    conversion continue — la lecture rend le dernier résultat sans
#               jamais attendre, la boucle du portail n'est donc pas bloquée
#   DR   = 000  8 échantillons par seconde, le réglage le moins bruyant
#   COMP = 11   comparateur hors service, broche ALERT/RDY inutilisée
CONFIG = 0x0403
SPS = 8                        # cadence interne du convertisseur
CONVERSION_MS = 1000 // SPS    # 125 ms entre deux résultats neufs
# Attente de la première conversion continue : oscillateur interne à ±10 %,
# marge comprise. Lu plus tôt, le registre de résultat rend zéro.
PREMIERE_CONVERSION_MS = CONVERSION_MS + CONVERSION_MS // 4

LSB_V = 62.5e-6                # volt par pas à la pleine échelle ±2,048 V
PLEINE_ECHELLE = 32767         # au-delà, la mesure est écrêtée

# Chaîne analogique — G = 1 + RF/RG avec RF = R8 = 100 kΩ et RG = R9 = 1,30 kΩ,
# S la sensibilité au certificat de calibration du fluxmètre Captec livré.
G = 77.92
S = 12.6e-6                    # V/(W/m²)

# Zéro de la chaîne, capteur occulté, à retrancher de la tension différentielle.
# Relevé à +0,61 mV le 8 septembre 2026, soit +0,62 W/m² — laissé à zéro tant
# qu'une calibration « noir » n'a pas été faite sur l'exemplaire en service,
# cette valeur étant propre à la carte et à sa température.
OFFSET_V = 0.0

WM2_PAR_PAS = LSB_V / (G * S)  # 0,0637 W/m² par pas


# Le bit de poids fort du registre de configuration (OS) reste à la main du
# convertisseur : la consigne ne porte que sur les quinze autres.
MASQUE_CONSIGNE = 0x7FFF

# Régime de repli — conversion déclenchée à la demande, lue aussitôt :
#   OS   = 1    lance une conversion
#   MUX  = 000  différentiel AIN0 − AIN1, comme en régime nominal
#   PGA  = 010  pleine échelle ±2,048 V, même pas de 62,5 µV
#   MODE = 1    conversion unique
#   DR   = 100  128 échantillons par seconde, soit 7,8 ms de conversion
#
# Cette valeur est aussi celle du registre à la sortie d'usine, ce qui la rend
# insensible aux remises à zéro : un circuit qui se réinitialise entre le
# déclenchement et la lecture garde la consigne voulue. C'est ce qui permet de
# mesurer malgré un convertisseur qui ne tient plus sa configuration.
# C'est aussi la valeur que le registre de configuration prend à la sortie
# d'usine : un convertisseur qui l'affiche alors que la consigne continue lui a
# été donnée s'est réinitialisé.
CONFIG_UNIQUE = 0x8583
ATTENTE_UNIQUE_MS = 10         # 7,8 ms de conversion, arrondis à la milliseconde
ESSAIS_UNIQUE = 3              # conversions dont la médiane est retenue


def declencher(bus):
    """Lancer une conversion unique."""
    bus.writeto_mem(ADDR, REG_CONFIG,
                    bytes([CONFIG_UNIQUE >> 8, CONFIG_UNIQUE & 0xFF]))


def brut_unique(bus):
    """Déclencher une conversion, attendre sa fin, rendre le résultat."""
    declencher(bus)
    time.sleep_ms(ATTENTE_UNIQUE_MS)
    return brut(bus)


def brut_median(bus, essais=ESSAIS_UNIQUE):
    """Rendre la médiane de plusieurs conversions déclenchées.

    Une remise à zéro survenue pendant une conversion laisse le registre de
    résultat à zéro : la médiane écarte cette valeur aberrante dès que la
    majorité des conversions aboutit. Elle atténue au passage le bruit de
    lecture, la cadence de 128 SPS filtrant moins bien que les 8 SPS du régime
    nominal.
    """
    pas = sorted(brut_unique(bus) for _ in range(essais))
    return pas[len(pas) // 2]


def configuration_lue(bus):
    """Rendre la consigne réellement appliquée par le convertisseur."""
    lu = bus.readfrom_mem(ADDR, REG_CONFIG, 2)
    return ((lu[0] << 8) | lu[1]) & MASQUE_CONSIGNE


def configuration_valide(bus):
    """Dire si le convertisseur applique toujours la consigne de service."""
    return configuration_lue(bus) == (CONFIG & MASQUE_CONSIGNE)


def configurer(bus):
    """Mettre le convertisseur en conversion continue et vérifier la prise.

    La consigne est relue : une divergence signale un circuit qui acquitte
    son adresse sans rien appliquer — l'écriture reçoit son acquittement, le
    registre reste à sa valeur d'usine. Mieux vaut suspendre la mesure que
    publier les zéros qu'un tel circuit rend.
    """
    bus.writeto_mem(ADDR, REG_CONFIG, bytes([CONFIG >> 8, CONFIG & 0xFF]))
    relu = configuration_lue(bus)
    if relu != (CONFIG & MASQUE_CONSIGNE):
        raise OSError("consigne refusee : 0x%04X au lieu de 0x%04X%s"
                      % (relu, CONFIG & MASQUE_CONSIGNE,
                         " (valeur de sortie d'usine)"
                         if relu == (CONFIG_UNIQUE & MASQUE_CONSIGNE) else ""))


def brut(bus):
    """Rendre le dernier résultat de conversion, entier signé sur 16 bits."""
    donnees = bus.readfrom_mem(ADDR, REG_CONV, 2)
    valeur = (donnees[0] << 8) | donnees[1]
    return valeur - 65536 if valeur & 0x8000 else valeur


def tension(bus):
    """Rendre la tension différentielle AIN0 − AIN1, en volts."""
    return brut(bus) * LSB_V


def convertir(pas):
    """Convertir un résultat brut en éclairement énergétique, en W/m².

    E = (Vdiff − Voffset) / (G × S) : la tension mesurée est celle qu'a
    produite la thermopile après amplification, la sensibilité S ramenant le
    volt à l'éclairement.
    """
    return (pas * LSB_V - OFFSET_V) / (G * S)


def mesurer(bus):
    """Rendre l'éclairement énergétique du fluxmètre, en W/m²."""
    return convertir(brut(bus))


def sature(pas):
    """Dire si la conversion touche la butée de la pleine échelle.

    ±2,048 V correspond à ±1630 W/m² environ : au-delà, la valeur rendue est
    écrêtée et ne représente plus l'éclairement.
    """
    return abs(pas) >= PLEINE_ECHELLE
