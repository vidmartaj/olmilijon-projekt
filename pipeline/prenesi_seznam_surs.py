import json
import os
import urllib.request

MAPA = os.path.dirname(os.path.abspath(__file__))
MAPA_SEZNAMOV = os.path.join(MAPA, "..", "data", "seznami")
NASLOV = "https://pxweb.stat.si/SiStatData/api/v1/sl/Data/"
SEZNAMI = {
    "zenska_imena": ["05X1010S.px"],
    "moska_imena": ["05X1005S.px"],
    "priimki": ["05X1015S.px", "05X1016S.px", "05X1017S.px", "05X1018S.px"],
}


def preberi(url, poizvedba=None):
    podatki = None
    glave = {}
    if poizvedba is not None:
        podatki = json.dumps(poizvedba).encode("utf-8")
        glave["Content-Type"] = "application/json"
    zahteva = urllib.request.Request(url, data=podatki, headers=glave)
    with urllib.request.urlopen(zahteva, timeout=120) as odziv:
        return json.loads(odziv.read().decode("utf-8-sig"))


def prenesi_tabelo(tabela):
    opis = preberi(NASLOV + tabela)
    spremenljivke = {spremenljivka["code"]: spremenljivka for spremenljivka in opis["variables"]}
    leto = spremenljivke["LETO"]["values"][-1]
    ime_spremenljivke = [koda for koda in spremenljivke if koda not in ("LETO", "MERITVE")][0]
    poizvedba = {
        "query": [
            {"code": "LETO", "selection": {"filter": "item", "values": [leto]}},
            {"code": "MERITVE", "selection": {"filter": "item", "values": ["1"]}},
        ],
        "response": {"format": "json"},
    }
    rezultat = preberi(NASLOV + tabela, poizvedba)
    besedila = dict(zip(spremenljivke[ime_spremenljivke]["values"], spremenljivke[ime_spremenljivke]["valueTexts"]))
    vrstice = []
    for vnos in rezultat["data"]:
        kljuc = vnos["key"][0]
        vrednost = vnos["values"][0]
        if vrednost.isdigit() and int(vrednost) > 0:
            vrstice.append((besedila[kljuc], int(vrednost)))
    return leto, vrstice


def main():
    os.makedirs(MAPA_SEZNAMOV, exist_ok=True)
    for ime, tabele in SEZNAMI.items():
        vse = []
        leto = None
        for tabela in tabele:
            leto, vrstice = prenesi_tabelo(tabela)
            vse.extend(vrstice)
        vse.sort(key=lambda vrstica: -vrstica[1])
        pot = os.path.join(MAPA_SEZNAMOV, ime + ".txt")
        with open(pot, "w", encoding="utf-8") as datoteka:
            datoteka.write("# Vir: Statistični urad RS (SURS), SiStat, tabele " + ", ".join(tabele) + ", leto " + str(leto) + ". Ob uporabi navedemo vir (SURS).\n")
            datoteka.write("# Razvrščeno po številu prebivalcev z imenom oziroma priimkom.\n")
            for besedilo, _ in vse:
                datoteka.write(besedilo + "\n")
        print(ime + ":", len(vse), "vnosov, leto", leto)


if __name__ == "__main__":
    main()
