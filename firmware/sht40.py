# multi-sens — pilote minimal du capteur SHT40
#
# Mutualisé entre le portail (main.py) et le test autonome (test_sht40.py).
# Bus I2C du XIAO ESP32S3 : SDA = D4 = GPIO5, SCL = D5 = GPIO6.

import time

SDA = 5              # broche D4 du XIAO ESP32S3
SCL = 6              # broche D5 du XIAO ESP32S3
ADDR = 0x44          # adresse fixe du SHT40

CMD_MESURE = b"\xfd"   # mesure haute répétabilité, sans chauffage
CMD_SERIE = b"\x89"    # lecture du numéro de série
CMD_RESET = b"\x94"    # remise à zéro logicielle


def crc8(donnees):
    """CRC-8 du SHT4x : polynôme 0x31, valeur initiale 0xFF."""
    crc = 0xFF
    for octet in donnees:
        crc ^= octet
        for _ in range(8):
            crc = ((crc << 1) ^ 0x31) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def echanger(bus, commande, taille, attente_ms):
    """Émettre une commande, patienter, relire et vérifier les CRC.

    Le SHT40 renvoie des mots de 16 bits suivis chacun de leur CRC ; une
    somme fausse signale un câblage douteux plutôt qu'une valeur aberrante.
    """
    bus.writeto(ADDR, commande)
    time.sleep_ms(attente_ms)
    trame = bus.readfrom(ADDR, taille)
    mots = []
    for pos in range(0, taille, 3):
        bloc = trame[pos:pos + 2]
        if crc8(bloc) != trame[pos + 2]:
            raise ValueError("CRC invalide sur le mot %d" % (pos // 3))
        mots.append((bloc[0] << 8) | bloc[1])
    return mots


def reinitialiser(bus):
    """Remettre le capteur à zéro avant toute interrogation."""
    bus.writeto(ADDR, CMD_RESET)
    time.sleep_ms(10)


def serie(bus):
    """Renvoyer le numéro de série 32 bits du capteur."""
    mots = echanger(bus, CMD_SERIE, 6, 10)
    return (mots[0] << 16) | mots[1]


def mesurer(bus):
    """Renvoyer (température °C, humidité relative %) selon la fiche technique.

    T[°C] = -45 + 175 × brut / 65535 ; RH[%] = -6 + 125 × brut / 65535,
    cette dernière bornée à 0–100 comme le prescrit le constructeur.
    """
    brut_t, brut_h = echanger(bus, CMD_MESURE, 6, 10)
    temperature = -45.0 + 175.0 * brut_t / 65535.0
    humidite = -6.0 + 125.0 * brut_h / 65535.0
    return temperature, min(100.0, max(0.0, humidite))
