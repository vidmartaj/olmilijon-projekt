import json
import os
import sys

MAPA = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(MAPA, "..", "app"))

from matching import normaliziraj

POT_BAZE = os.path.join(MAPA, "..", "data", "vprasanja.json")
MIN_ODGOVOROV = 80
MIN_BREZ_SEZNAMA = 250
VHOD_MEJE = (3, 12)
KAPNIK_MEJE = (4, 30)
PODZEMNA_MIN = 0.05
PODZEMNA_MAX = 0.35
BREZNO_MIN = 0.40
OPIS_MIN = 20
OPIS_MAX = 220
WIKIDATA_MIN = 50


def nalozi_bazo():
    with open(POT_BAZE, encoding="utf-8") as datoteka:
        return json.load(datoteka)


def zapisi_bazo(baza):
    vrstice = ["["]
    for i, vprasanje in enumerate(baza):
        vrstice.append("  {")
        if vprasanje.get("id"):
            vrstice.append('    "id": ' + json.dumps(vprasanje["id"]) + ",")
        vrstice.append('    "vprasanje": ' + json.dumps(vprasanje["vprasanje"], ensure_ascii=False) + ",")
        vrstice.append('    "kategorija": ' + json.dumps(vprasanje["kategorija"], ensure_ascii=False) + ",")
        if vprasanje.get("osebe"):
            vrstice.append('    "osebe": true,')
        if vprasanje.get("seznam"):
            vrstice.append('    "seznam": ' + json.dumps(vprasanje["seznam"]) + ",")
        if vprasanje.get("vir"):
            vrstice.append('    "vir": ' + json.dumps(vprasanje["vir"], ensure_ascii=False) + ",")
        if vprasanje.get("wikidata"):
            vrstice.append('    "wikidata": ' + json.dumps(vprasanje["wikidata"], ensure_ascii=False) + ",")
        vrstice.append('    "stopnje": ' + json.dumps(vprasanje["stopnje"]) + ",")
        vrstice.append('    "odgovori": {')
        postavke = list(vprasanje["odgovori"].items())
        for j, (kljuc, podatek) in enumerate(postavke):
            vejica = "" if j == len(postavke) - 1 else ","
            vrstice.append(
                "      " + json.dumps(kljuc, ensure_ascii=False) + ": "
                + json.dumps(podatek, ensure_ascii=False) + vejica
            )
        vrstice.append("    }")
        vrstice.append("  }" + ("," if i < len(baza) - 1 else ""))
    vrstice.append("]")
    with open(POT_BAZE, "w", encoding="utf-8") as datoteka:
        datoteka.write("\n".join(vrstice) + "\n")


def naredi_id(besedilo, zasedeni):
    besede = normaliziraj(besedilo).split()
    if besede and besede[0] in ("navedi", "nastej", "napisi"):
        besede = besede[1:]
    osnova = "-".join(besede[:3]) or "vprasanje"
    oznaka = osnova
    stevec = 2
    while oznaka in zasedeni:
        oznaka = osnova + "-" + str(stevec)
        stevec = stevec + 1
    return oznaka


def je_celo(vrednost):
    return isinstance(vrednost, int) and not isinstance(vrednost, bool)


def preveri_stopnje(stopnje, navadnih):
    if not isinstance(stopnje, dict) or set(stopnje.keys()) != {"vhod", "kapnik", "podzemna"}:
        return ["polje stopnje mora vsebovati vhod, kapnik in podzemna"]
    for ime in ("vhod", "kapnik", "podzemna"):
        if not je_celo(stopnje[ime]) or stopnje[ime] < 1:
            return ["stopnje morajo biti cela števila, večja od 0"]

    napake = []
    vhod = stopnje["vhod"]
    kapnik = stopnje["kapnik"]
    podzemna = stopnje["podzemna"]
    brezno = navadnih - vhod - kapnik - podzemna
    if not VHOD_MEJE[0] <= vhod <= VHOD_MEJE[1]:
        napake.append("vhod mora imeti " + str(VHOD_MEJE[0]) + " do " + str(VHOD_MEJE[1]) + " odgovorov, ima jih " + str(vhod))
    if not KAPNIK_MEJE[0] <= kapnik <= KAPNIK_MEJE[1]:
        napake.append("kapnik mora imeti " + str(KAPNIK_MEJE[0]) + " do " + str(KAPNIK_MEJE[1]) + " odgovorov, ima jih " + str(kapnik))
    if podzemna < PODZEMNA_MIN * navadnih or podzemna > PODZEMNA_MAX * navadnih:
        napake.append("podzemna mora imeti " + str(round(PODZEMNA_MIN * 100)) + " do " + str(round(PODZEMNA_MAX * 100)) + " % odgovorov, ima jih " + str(podzemna) + " od " + str(navadnih))
    if brezno < BREZNO_MIN * navadnih:
        napake.append("brezno mora imeti vsaj " + str(round(BREZNO_MIN * 100)) + " % odgovorov, ima jih " + str(brezno) + " od " + str(navadnih))
    return napake


def preveri_vprasanje(vprasanje, obstojeca):
    napake = []
    opozorila = []

    besedilo = vprasanje.get("vprasanje")
    if not isinstance(besedilo, str) or not besedilo.strip():
        return ["manjka besedilo vprašanja"], opozorila, None
    if normaliziraj(besedilo) in obstojeca:
        napake.append("vprašanje že obstaja")

    if not isinstance(vprasanje.get("kategorija"), str) or not vprasanje["kategorija"].strip():
        napake.append("manjka kategorija")

    if "osebe" in vprasanje and not isinstance(vprasanje["osebe"], bool):
        napake.append("polje osebe mora biti true ali false")

    if not besedilo.strip().startswith("Navedi "):
        napake.append("vprašanje se mora začeti z »Navedi «")

    vir = vprasanje.get("vir")
    if not isinstance(vir, str) or len(vir.strip()) < 5:
        napake.append("manjka vir: kje se da preveriti, kateri odgovori so pravilni")

    seznam = vprasanje.get("seznam")
    if seznam is not None and (not isinstance(seznam, str) or not os.path.exists(os.path.join(MAPA, "..", "data", "seznami", seznam + ".txt"))):
        napake.append("seznam mora biti ime datoteke v data/seznami/ (npr. moska_imena, zenska_imena, priimki, sportniki)")

    wikidata = vprasanje.get("wikidata")
    if wikidata is not None and (not isinstance(wikidata, str) or "?ime" not in wikidata):
        napake.append("polje wikidata mora biti poizvedba SPARQL, ki vrne spremenljivko ?ime")

    odgovori = vprasanje.get("odgovori")
    if not isinstance(odgovori, list) or len(odgovori) == 0:
        napake.append("manjkajo odgovori")
        return napake, opozorila, None

    slovar = {}
    navadnih = 0
    pred_olmom = None
    olmov = 0
    for odgovor in odgovori:
        if not isinstance(odgovor, dict):
            napake.append("odgovor ni objekt: " + str(odgovor))
            continue
        ime = odgovor.get("ime")
        if not isinstance(ime, str) or not ime.strip():
            napake.append("odgovor brez imena: " + str(odgovor))
            continue
        kljuc = normaliziraj(ime)
        if kljuc == "":
            napake.append("prazen ključ pri '" + ime + "'")
            continue
        if kljuc in slovar:
            napake.append("podvojen odgovor: '" + ime + "' = '" + slovar[kljuc]["ime"] + "'")
            continue
        if len(ime) > 60:
            opozorila.append("zelo dolgo ime: '" + ime + "'")
        if any(znak.isdigit() for znak in ime):
            opozorila.append("številka v imenu: '" + ime + "'")

        podatek = {"ime": ime.strip()}
        sinonimi = odgovor.get("sinonimi")
        if sinonimi is not None:
            if not isinstance(sinonimi, list) or not all(isinstance(x, str) and x.strip() for x in sinonimi):
                napake.append("sinonimi morajo biti seznam besedil: '" + ime + "'")
            else:
                podatek["sinonimi"] = [x.strip() for x in sinonimi]
        if odgovor.get("olm") is True:
            olmov = olmov + 1
            pred_olmom = navadnih
            opis = odgovor.get("opis")
            if not isinstance(opis, str) or not OPIS_MIN <= len(opis.strip()) <= OPIS_MAX:
                napake.append("odgovor olm potrebuje opis z " + str(OPIS_MIN) + " do " + str(OPIS_MAX) + " znaki: '" + ime + "'")
            else:
                podatek["olm"] = True
                podatek["opis"] = opis.strip()
        else:
            navadnih = navadnih + 1
        slovar[kljuc] = podatek

    zasedeni_sinonimi = {}
    for kljuc_odgovora, podatek in slovar.items():
        for sinonim in podatek.get("sinonimi", []):
            k = normaliziraj(sinonim)
            if k in slovar and k != kljuc_odgovora:
                napake.append("sinonim '" + sinonim + "' je že samostojen odgovor")
            elif k in zasedeni_sinonimi and zasedeni_sinonimi[k] != kljuc_odgovora:
                napake.append("sinonim '" + sinonim + "' pripada dvema odgovoroma")
            zasedeni_sinonimi[k] = kljuc_odgovora

    if olmov != 1:
        napake.append("natanko en odgovor mora imeti olm: true, najdenih: " + str(olmov))
    if navadnih < MIN_ODGOVOROV:
        napake.append("premalo odgovorov: " + str(navadnih) + " (najmanj " + str(MIN_ODGOVOROV) + ")")
    if not vprasanje.get("wikidata") and not vprasanje.get("seznam") and navadnih < MIN_BREZ_SEZNAMA:
        napake.append("vprašanje brez seznama (wikidata ali seznam) potrebuje vsaj " + str(MIN_BREZ_SEZNAMA) + " odgovorov, ima jih " + str(navadnih))

    napake.extend(preveri_stopnje(vprasanje.get("stopnje"), navadnih))

    stopnje = vprasanje.get("stopnje")
    if olmov == 1 and isinstance(stopnje, dict) and all(je_celo(stopnje.get(k)) for k in ("vhod", "kapnik", "podzemna")):
        skupaj = stopnje["vhod"] + stopnje["kapnik"] + stopnje["podzemna"]
        if pred_olmom is not None and pred_olmom < skupaj:
            napake.append("odgovor olm je preveč znan: pred njim je samo " + str(pred_olmom) + " odgovorov, mora jih biti vsaj " + str(skupaj))

    if vprasanje.get("osebe") is True:
        enobesedni = [kljuc for kljuc in slovar if len(kljuc.split()) < 2]
        if len(enobesedni) > len(slovar) * 0.2:
            opozorila.append("pri vprašanju o osebah ima veliko odgovorov samo eno besedo: " + str(len(enobesedni)))

    if napake:
        return napake, opozorila, None

    rezultat = {
        "vprasanje": besedilo.strip(),
        "kategorija": vprasanje["kategorija"].strip(),
        "stopnje": {
            "vhod": stopnje["vhod"],
            "kapnik": stopnje["kapnik"],
            "podzemna": stopnje["podzemna"],
        },
        "odgovori": slovar,
    }
    if vprasanje.get("osebe") is True:
        rezultat["osebe"] = True
    rezultat["vir"] = vir.strip()
    if seznam:
        rezultat["seznam"] = seznam
    if wikidata:
        rezultat["wikidata"] = wikidata.strip()
    return napake, opozorila, rezultat


def main():
    if len(sys.argv) < 2:
        print("Uporaba: python3 pipeline/preveri_osnutek.py <osnutek.json> [--dodaj]")
        sys.exit(2)

    pot = sys.argv[1]
    dodaj = "--dodaj" in sys.argv

    with open(pot, encoding="utf-8") as datoteka:
        osnutek = json.load(datoteka)
    if not isinstance(osnutek, list):
        print("NAPAKA: osnutek mora biti seznam vprašanj")
        sys.exit(1)

    baza = nalozi_bazo()
    obstojeca = {normaliziraj(vprasanje["vprasanje"]) for vprasanje in baza}

    skupaj_napak = 0
    nova = []
    for stevilka, vprasanje in enumerate(osnutek, start=1):
        if not isinstance(vprasanje, dict):
            print(str(stevilka) + ". ? | NAPAKA")
            print("   napaka: vprašanje ni objekt")
            skupaj_napak = skupaj_napak + 1
            continue
        napake, opozorila, rezultat = preveri_vprasanje(vprasanje, obstojeca)
        stanje = "NAPAKA" if napake else "OK"
        print(str(stevilka) + ". " + str(vprasanje.get("vprasanje", "?")) + " | odgovorov: " + str(len(vprasanje.get("odgovori") or [])) + " | " + stanje)
        for napaka in napake:
            print("   napaka: " + napaka)
        for opozorilo in opozorila[:5]:
            print("   opozorilo: " + opozorilo)
        if len(opozorila) > 5:
            print("   ... in še " + str(len(opozorila) - 5) + " opozoril")
        skupaj_napak = skupaj_napak + len(napake)
        if rezultat is not None:
            obstojeca.add(normaliziraj(rezultat["vprasanje"]))
            nova.append(rezultat)

    if skupaj_napak > 0:
        print("Napak: " + str(skupaj_napak) + ". Nič ni dodano v bazo.")
        sys.exit(1)

    print("Vsa vprašanja so veljavna: " + str(len(nova)))
    zasedeni = {vprasanje.get("id") for vprasanje in baza}
    for vprasanje in nova:
        vprasanje["id"] = naredi_id(vprasanje["vprasanje"], zasedeni)
        zasedeni.add(vprasanje["id"])

    for vprasanje in nova:
        if not vprasanje.get("wikidata"):
            continue
        from prenesi_seznam_wikidata import prenesi_imena, shrani_seznam
        try:
            imena = prenesi_imena(vprasanje["wikidata"])
        except Exception as napaka:
            print("NAPAKA: poizvedba wikidata za '" + vprasanje["vprasanje"] + "' ni uspela: " + str(napaka))
            sys.exit(1)
        print("   wikidata: " + str(len(imena)) + " imen za '" + vprasanje["vprasanje"] + "'")
        if len(imena) < WIKIDATA_MIN:
            print("NAPAKA: poizvedba wikidata vrne premalo imen (najmanj " + str(WIKIDATA_MIN) + "). Nič ni dodano.")
            sys.exit(1)
        if dodaj:
            vprasanje["seznam"] = vprasanje["id"]
            shrani_seznam(vprasanje["id"], imena, "Poizvedba iz polja wikidata vprašanja " + vprasanje["id"] + ".")

    if dodaj:
        zapisi_bazo(baza + nova)
        print("Dodano v bazo: " + str(len(nova)) + ". Skupaj vprašanj: " + str(len(baza) + len(nova)))


if __name__ == "__main__":
    main()
