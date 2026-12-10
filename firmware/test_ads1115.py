# multi-sens — test de la chaîne W/m² : Captec + AD8237 + ADS1115
#
# Vérifier la présence du convertisseur sur le bus I2C du XIAO ESP32S3,
# contrôler les points de polarisation de l'étage analogique, puis relever
# l'éclairement à 2 Hz avec l'écart-type glissant.
#
# Exécution sans écriture sur la carte :
#     mpremote connect auto fs cp firmware/ads1115.py :ads1115.py \
#                          + run firmware/test_ads1115.py
#
# Le pilote ads1115.py doit être présent sur la carte.

from machine import Pin, I2C
import time
import ads1115

SDA, SCL = 5, 6          # D4 et D5 du XIAO ESP32S3, comme le SHT40
PERIODE_MS = 500         # 2 Hz
FENETRE = 20             # relevés retenus pour l'écart-type glissant

# Mesure de chaque entrée par rapport à la masse, hors du réglage différentiel :
# pleine échelle ±4,096 V, conversion unique, 8 échantillons par seconde.
ABSOLU_LSB = 125e-6
VOIES = ((4, "AIN0 = VOUT AD8237"), (5, "AIN1 = VREF OPA333"))


def absolue(bus, mux):
    """Mesurer une entrée par rapport à la masse, en volts.

    Le convertisseur est sorti de sa conversion continue le temps d'une
    mesure unique, puis remis dans sa configuration de service.
    """
    config = 0x8000 | (mux << 12) | (1 << 9) | 0x0100 | 0x0003
    bus.writeto_mem(ads1115.ADDR, ads1115.REG_CONFIG,
                    bytes([config >> 8, config & 0xFF]))
    for _ in range(40):
        time.sleep_ms(10)
        if bus.readfrom_mem(ads1115.ADDR, ads1115.REG_CONFIG, 2)[0] & 0x80:
            break
    valeur = ads1115.brut(bus)
    return valeur * ABSOLU_LSB


def ecart_type(valeurs):
    """Écart-type d'un échantillon, en unités de la liste reçue."""
    if len(valeurs) < 2:
        return 0.0
    moyenne = sum(valeurs) / len(valeurs)
    return (sum((v - moyenne) ** 2 for v in valeurs) / len(valeurs)) ** 0.5


def main():
    bus = I2C(0, sda=Pin(SDA), scl=Pin(SCL), freq=100000)

    trouves = bus.scan()
    print("Bus I2C : SDA=GPIO%d (D4), SCL=GPIO%d (D5)" % (SDA, SCL))
    if ads1115.ADDR not in trouves:
        print("ADS1115 absent a l'adresse 0x%02X : test interrompu." % ads1115.ADDR)
        print("Adresses vues :", ", ".join("0x%02x" % a for a in trouves) or "aucune")
        return

    print("Points de polarisation (pleine echelle +-4,096 V) :")
    for mux, nom in VOIES:
        print("   %-20s %.4f V" % (nom, absolue(bus, mux)))

    ads1115.configurer(bus)
    print("Conversion continue a %d SPS, pleine echelle +-2,048 V" % ads1115.SPS)
    print("Resolution : %.4f W/m2 par pas, G = %.2f, S = %.1f uV/(W/m2)"
          % (ads1115.WM2_PAR_PAS, ads1115.G, ads1115.S * 1e6))
    print("Zero retranche : %.3f mV (%.2f W/m2)"
          % (ads1115.OFFSET_V * 1000, ads1115.OFFSET_V / (ads1115.G * ads1115.S)))
    print("Releves a %d Hz (Ctrl-C pour interrompre)" % (1000 // PERIODE_MS))
    print("Occulter le capteur pour relever le zero a reporter dans ads1115.py.")

    index = 0
    recents = []
    prochain = time.ticks_ms()
    try:
        while True:
            prochain = time.ticks_add(prochain, PERIODE_MS)
            try:
                pas = ads1115.brut(bus)
                wm2 = ads1115.convertir(pas)
                recents.append(wm2)
                if len(recents) > FENETRE:
                    recents.pop(0)
                print("%5d  %+9.2f W/m2  %+9.3f mV  brut %+6d  ecart-type %5.2f W/m2%s"
                      % (index, wm2, pas * ads1115.LSB_V * 1000, pas,
                         ecart_type(recents),
                         "  SATURE" if ads1115.sature(pas) else ""))
            except OSError as exc:
                print("%5d  lecture KO : %s" % (index, exc))
            index += 1
            # Cadence maintenue à partir de l'échéance théorique : la durée de
            # lecture ne décale pas la période.
            retard = time.ticks_diff(prochain, time.ticks_ms())
            if retard > 0:
                time.sleep_ms(retard)
            else:
                prochain = time.ticks_ms()
    except KeyboardInterrupt:
        print("Arret apres %d releves" % index)
        if recents:
            moyenne = sum(recents) / len(recents)
            print("Moyenne des %d derniers : %+.2f W/m2, soit %+.3f mV a retrancher"
                  % (len(recents), moyenne, moyenne * ads1115.G * ads1115.S * 1000))


main()
