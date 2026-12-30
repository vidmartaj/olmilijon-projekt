import argparse
import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.request

MAPA = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(MAPA, "..", "app"))
sys.path.insert(0, MAPA)

from matching import normaliziraj
from preveri_osnutek import WIKIDATA_MIN, nalozi_bazo, preveri_vprasanje
from prenesi_seznam_wikidata import prenesi_seznam

PRIVZETI_API = "https://olmilijon-api.onrender.com"
NA_DAN = 7
DNI = 7


def klic(api, pot, telo=None):
    glave = {"Content-Type": "application/json"}
    if os.environ.get("OLM_ADMIN_TOKEN"):
        glave["X-Admin-Token"] = os.environ["OLM_ADMIN_TOKEN"]
    podatki = json.dumps(telo, ensure_ascii=False).encode("utf-8") if telo is not None else None
    zahteva = urllib.request.Request(api + pot, data=podatki, headers=glave, method="POST" if telo is not None else "GET")
    with urllib.request.urlopen(zahteva, timeout=180) as odziv:
        return json.loads(odziv.read().decode("utf-8"))


def povezave_z_razvrscenimi(odgovori, skupine):
    znani = {}
    for kljuc, podatek in odgovori.items():
        znani[normaliziraj(podatek["ime"])] = kljuc
        for sinonim in podatek.get("sinonimi", []):
            znani[normaliziraj(sinonim)] = kljuc
    povezave = {}
    for skupina in skupine:
        kljuci = {normaliziraj(ime) for ime in skupina}
        cilji = {znani[kljuc] for kljuc in kljuci if kljuc in znani}
        if len(cilji) != 1:
            continue
        cilj = cilji.pop()
        for kljuc in kljuci:
            if kljuc and kljuc not in znani:
                povezave[kljuc] = cilj
    return povezave


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("osnutek")
    parser.add_argument("--od", required=True, help="prvi dan tedna, YYYY-MM-DD")
    parser.add_argument("--api", default=PRIVZETI_API)
    parser.add_argument("--suho", action="store_true", help="samo preveri, ne objavi")
    parser.add_argument("--brez-wikidata", action="store_true", help="ne prenašaj seznamov Wikidata")
    parser.add_argument("--samo-dan", help="objavi samo vprašanja tega dneva, YYYY-MM-DD")
    argumenti = parser.parse_args()

    zacetek = datetime.date.fromisoformat(argumenti.od)
    with open(argumenti.osnutek, encoding="utf-8") as datoteka:
        osnutek = json.load(datoteka)
    if not isinstance(osnutek, list) or len(osnutek) != NA_DAN * DNI:
        print("NAPAKA: osnutek mora imeti natanko " + str(NA_DAN * DNI) + " vprašanj, ima jih " + str(len(osnutek) if isinstance(osnutek, list) else 0))
        sys.exit(1)

    obstojeca = {normaliziraj(vprasanje["vprasanje"]) for vprasanje in nalozi_bazo()}
    v_bazi = {}
    try:
        pregled = klic(argumenti.api, "/api/admin/vprasanja")
        v_bazi = {vrstica["id"]: normaliziraj(vrstica["besedilo"]) for vrstica in pregled["vprasanja"]}
        obstojeca.update(v_bazi.values())
    except urllib.error.HTTPError as napaka:
        if not argumenti.suho:
            print("NAPAKA: API ne dovoli skrbniškega dostopa (" + str(napaka.code) + "). Preveri ADMIN_TOKEN na Renderju in žeton za olmilijon-api.onrender.com v okolju seje.")
            sys.exit(1)

    paket = []
    napak = 0
    for stevilka, vprasanje in enumerate(osnutek):
        datum = str(zacetek + datetime.timedelta(days=stevilka // NA_DAN))
        mesto = stevilka % NA_DAN + 1
        if argumenti.samo_dan and datum != argumenti.samo_dan:
            continue
        lastno = v_bazi.get(datum + "-" + str(mesto))
        primerjava = obstojeca - {lastno} if lastno == normaliziraj(str(vprasanje.get("vprasanje", ""))) else obstojeca
        napake, opozorila, rezultat = preveri_vprasanje(vprasanje, primerjava)
        print(datum + " #" + str(mesto) + " " + str(vprasanje.get("vprasanje", "?")) + " | " + ("NAPAKA" if napake else "OK"))
        for besedilo in napake:
            print("   napaka: " + besedilo)
        for besedilo in opozorila[:3]:
            print("   opozorilo: " + besedilo)
        if napake:
            napak = napak + len(napake)
            continue
        obstojeca.add(normaliziraj(rezultat["vprasanje"]))
        opomba = str(vprasanje.get("opomba", ""))
        if rezultat.get("wikidata") and not argumenti.brez_wikidata:
            try:
                imena, omejitve, skupine = prenesi_seznam(rezultat["wikidata"])
            except Exception as napaka:
                imena = None
                print("   opozorilo: Wikidata ni dosegljiva (" + str(napaka) + "), vprašanje gre brez dodatnega seznama")
                opomba = (opomba + " Seznam Wikidata ni bil prenesen, šteje samo razvrščeni seznam.").strip()
            if imena is not None:
                print("   wikidata: " + str(len(imena)) + " imen")
                if len(imena) < WIKIDATA_MIN:
                    print("   napaka: poizvedba wikidata vrne premalo imen")
                    napak = napak + 1
                    continue
                rezultat["seznam_vnosi"] = imena
                rezultat["seznam_omejitve"] = {normaliziraj(ime): stopnja for ime, stopnja in omejitve.items()}
                rezultat["seznam_povezave"] = povezave_z_razvrscenimi(rezultat["odgovori"], skupine)
                print("   omejenih po Wikipediji: " + str(len(omejitve)) + ", povezanih z razvrščenimi: " + str(len(rezultat["seznam_povezave"])))
            time.sleep(1)
        paket.append({"datum": datum, "mesto": mesto, "podatki": rezultat, "opomba": opomba})

    if napak:
        print("Napak: " + str(napak) + ". Nič ni objavljeno.")
        sys.exit(1)
    print("Vseh " + str(len(paket)) + " vprašanj je veljavnih.")
    if argumenti.suho:
        return
    odgovor = klic(argumenti.api, "/api/admin/vprasanja", {"vprasanja": paket})
    print("Shranjeno in odobreno v bazi: " + str(odgovor["shranjenih"]))


if __name__ == "__main__":
    main()
