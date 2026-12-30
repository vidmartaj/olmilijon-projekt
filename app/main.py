import datetime
import sys
import time

from matching import najdi_odgovor, podatek_odgovora, predlagaj, zgradi_vzdevke
from scoring import doloci_stopnjo, izracunaj_globino
from rarity import uporabi_stetje, najpogostejsi_odgovor
from daily import dnevna_vprasanja
from podatki import (
    nalozi_vprasanja,
    nalozi_stetje,
    shrani_stetje,
    nalozi_zgodovino,
    shrani_zgodovino,
)

CAS_ZA_VPRASANJE = 25


def zabelezi_izbiro(stetje, besedilo, kljuc):
    if besedilo not in stetje:
        stetje[besedilo] = {}
    stetje[besedilo][kljuc] = stetje[besedilo].get(kljuc, 0) + 1


def odigraj_vprasanje(vprasanje, stetje):
    print()
    print(vprasanje["vprasanje"])
    zacetek = time.time()

    while True:
        preostalo = CAS_ZA_VPRASANJE - (time.time() - zacetek)
        odgovor = input("Preostalo " + str(max(0, round(preostalo))) + " s. Tvoj odgovor: ")

        if time.time() - zacetek > CAS_ZA_VPRASANJE:
            print("Čas je potekel. 0 točk.")
            return 0

        kljuc = najdi_odgovor(vprasanje, odgovor)
        if kljuc is None:
            predlog = predlagaj(vprasanje, odgovor)
            if predlog is not None and input("Ali si mislil " + predlog + "? Enter = da, n = ne: ").strip() == "":
                kljuc = najdi_odgovor(vprasanje, predlog)
        if kljuc is not None:
            podatek = podatek_odgovora(vprasanje, kljuc)
            stopnja, tocke = doloci_stopnjo(podatek["stopnja"])
            prej = stetje.get(vprasanje["id"], {}).get(kljuc, 0)
            print(podatek["ime"], "->", stopnja, "|", tocke, "točk")
            if prej == 0:
                print("Tega odgovora do zdaj ni izbral noben drug igralec.")
            else:
                print("Ta odgovor je do zdaj izbralo", prej, "drugih igralcev.")
            if podatek.get("olm"):
                print(podatek["opis"])
            else:
                print("Najpogostejši odgovor:", najpogostejsi_odgovor(vprasanje)["ime"])
            zabelezi_izbiro(stetje, vprasanje["id"], kljuc)
            return tocke

        print("Ni na seznamu, poskusi znova.")


def razkrij_olme(vprasanja):
    print()
    print("Ena v olmilijon danes:")
    for vprasanje in vprasanja:
        for podatek in vprasanje["odgovori"].values():
            if podatek.get("olm"):
                print("-", vprasanje["vprasanje"], "->", podatek["ime"])
                print("  " + podatek["opis"])


def igraj(datum=None):
    if datum is None:
        datum = datetime.date.today()
    zgodovina = nalozi_zgodovino()
    vprasanja = dnevna_vprasanja(nalozi_vprasanja(), datum, zgodovina)
    shrani_zgodovino(zgodovina)
    stetje = nalozi_stetje()
    for vprasanje in vprasanja:
        vprasanje["vzdevki"] = zgradi_vzdevke(vprasanje)
        uporabi_stetje(vprasanje, stetje.get(vprasanje["id"], {}))

    print("=== OLMILIJON: dnevni spust ===")
    skupaj = 0
    for vprasanje in vprasanja:
        skupaj = skupaj + odigraj_vprasanje(vprasanje, stetje)
    shrani_stetje(stetje)
    print()
    print("Skupaj:", skupaj, "točk")
    print("Dosegel si globino", izracunaj_globino(skupaj), "m")
    razkrij_olme(vprasanja)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        igraj(datetime.date.fromisoformat(sys.argv[1]))
    else:
        igraj()
