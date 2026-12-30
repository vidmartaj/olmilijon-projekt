K = 200
ZIPF = 1.1
PRAG_ODGOVOROV = 100
MEJE = [("vhod", 10.0), ("kapnik", 4.0), ("podzemna", 1.5)]
VRSTA = ["vhod", "kapnik", "podzemna", "brezno"]


def izracunaj_delez(zacetni_delez, izbire, skupaj):
    return (K * zacetni_delez + 100 * izbire) / (K + skupaj)


def navadni_kljuci(vprasanje):
    kljuci = []
    for kljuc, podatek in vprasanje["odgovori"].items():
        if not podatek.get("olm"):
            kljuci.append(kljuc)
    return kljuci


def zacetni_deleli(kljuci):
    utezi = []
    for mesto in range(1, len(kljuci) + 1):
        utezi.append(1 / mesto ** ZIPF)
    vsota = sum(utezi)
    deleli = {}
    for i, kljuc in enumerate(kljuci):
        deleli[kljuc] = 100 * utezi[i] / vsota
    return deleli


def prilagodi_stopnjo(stopnja, izbire, skupaj):
    if stopnja not in VRSTA or skupaj < PRAG_ODGOVOROV:
        return stopnja
    delez = 100 * izbire / skupaj
    for oznaka, meja in MEJE:
        if delez >= meja:
            return oznaka if VRSTA.index(oznaka) < VRSTA.index(stopnja) else stopnja
    return stopnja


def uvrsti_v_stopnje(vprasanje, kljuci):
    razvrsceni = [(0, mesto, kljuc) for mesto, kljuc in enumerate(kljuci)]

    meje = vprasanje["stopnje"]
    prva = meje["vhod"]
    druga = prva + meje["kapnik"]
    tretja = druga + meje["podzemna"]
    for polozaj, vnos in enumerate(razvrsceni):
        kljuc = vnos[2]
        if polozaj < prva:
            oznaka = "vhod"
        elif polozaj < druga:
            oznaka = "kapnik"
        elif polozaj < tretja:
            oznaka = "podzemna"
        else:
            oznaka = "brezno"
        vprasanje["odgovori"][kljuc]["stopnja"] = oznaka

    for podatek in vprasanje["odgovori"].values():
        if podatek.get("olm"):
            podatek["stopnja"] = "olm"


def uporabi_stetje(vprasanje, stetje):
    kljuci = navadni_kljuci(vprasanje)
    zacetni = zacetni_deleli(kljuci)
    skupaj = sum(stetje.values())
    for kljuc in kljuci:
        izbire = stetje.get(kljuc, 0)
        vprasanje["odgovori"][kljuc]["trenutni_delez"] = izracunaj_delez(zacetni[kljuc], izbire, skupaj)
    uvrsti_v_stopnje(vprasanje, kljuci)
    for kljuc in kljuci:
        podatek = vprasanje["odgovori"][kljuc]
        podatek["stopnja"] = prilagodi_stopnjo(podatek["stopnja"], stetje.get(kljuc, 0), skupaj)
    vprasanje["_stetje"] = (stetje, skupaj)


def najpogostejsi_odgovor(vprasanje):
    najpogostejsi = None
    for podatek in vprasanje["odgovori"].values():
        if podatek.get("olm"):
            continue
        if najpogostejsi is None or podatek["trenutni_delez"] > najpogostejsi["trenutni_delez"]:
            najpogostejsi = podatek
    return najpogostejsi
