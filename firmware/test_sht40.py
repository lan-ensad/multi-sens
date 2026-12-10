# multi-sens — test minimal du SHT40
#
# Vérifier la présence du capteur sur le bus I2C du XIAO ESP32S3, lire son
# numéro de série, puis relever température et humidité à 2 Hz.
#
# Exécution sans écriture sur la carte :
#     mpremote connect auto run firmware/test_sht40.py
#
# Le pilote sht40.py doit être présent sur la carte.

from machine import Pin, I2C
import time
import sht40

PERIODE_MS = 500     # 2 Hz

CONNUS = {0x44: "SHT40", 0x48: "ADS1115"}


def main():
    bus = I2C(0, sda=Pin(sht40.SDA), scl=Pin(sht40.SCL), freq=100000)

    trouves = bus.scan()
    print("Bus I2C : SDA=GPIO%d (D4), SCL=GPIO%d (D5)" % (sht40.SDA, sht40.SCL))
    if not trouves:
        print("Aucun peripherique detecte : verifier alimentation, SDA/SCL et pull-ups.")
        return
    print("Adresses vues :", ", ".join(
        "0x%02x (%s)" % (a, CONNUS.get(a, "inconnu")) for a in trouves))
    if sht40.ADDR not in trouves:
        print("SHT40 absent a l'adresse 0x44 : test interrompu.")
        return

    sht40.reinitialiser(bus)
    print("Numero de serie : 0x%08X" % sht40.serie(bus))
    print("Releves a %d Hz (Ctrl-C pour interrompre)" % (1000 // PERIODE_MS))

    index = 0
    prochain = time.ticks_ms()
    try:
        while True:
            prochain = time.ticks_add(prochain, PERIODE_MS)
            try:
                temperature, humidite = sht40.mesurer(bus)
                print("%5d  %6.2f degC  %6.2f %%HR" % (index, temperature, humidite))
            except (OSError, ValueError) as exc:
                print("%5d  lecture KO : %s" % (index, exc))
            index += 1
            # Cadence maintenue à partir de l'échéance théorique : la durée de
            # conversion ne décale pas la période.
            retard = time.ticks_diff(prochain, time.ticks_ms())
            if retard > 0:
                time.sleep_ms(retard)
            else:
                prochain = time.ticks_ms()
    except KeyboardInterrupt:
        print("Arret apres %d releves" % index)


main()
