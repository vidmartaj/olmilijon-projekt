import os

from rapidfuzz import fuzz, process

from rarity import prilagodi_stopnjo

ZAMENJAVE = {"č": "c", "š": "s", "ž": "z", "ć": "c", "đ": "d", "ü": "u", "ö": "o", "ä": "a", "é": "e", "ë": "e"}
LOCILA = "-.,'’\"!?()/"
MAPA_SEZNAMOV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "seznami")
MEJA_PREDLOGA = 74
KONCNICE = [
    ("nica", "nik"),
    ("ica", ""),
    ("ka", "ec"),
    ("ka", ""),
    ("ki", "ek"),
    ("ovi", ""),
    ("evi", ""),
    ("ji", ""),
    ("je", ""),
    ("i", ""),
    ("e", "a"),
]
NAJKRAJSI_PREDLOG = 4

_seznami = {}
SPLOSNE = {
    "sir", "cheese", "fromage", "queso", "formaggio", "kase", "pdo", "zop", "zgo", "pgi",
    "automobili", "automobiles", "automobile", "automotive", "motors", "motor", "cars", "car", "supercars",
    "company", "co", "group", "ag", "gmbh", "spa", "inc", "ltd", "doo", "dd", "sa", "corporation", "corp", "brand",
}
LOCILA_DELOV = [" & ", "&", " + ", " - ", ",", "/"]


def normaliziraj(besedilo):
    besedilo = besedilo.strip().lower()
    for crka, zamenjava in ZAMENJAVE.items():
        besedilo = besedilo.replace(crka, zamenjava)
    for znak in LOCILA:
        besedilo = besedilo.replace(znak, " ")
    return " ".join(besedilo.split())


def nalozi_seznam(ime):
    if ime not in _seznami:
        pot = os.path.join(MAPA_SEZNAMOV, ime + ".txt")
        vnosi = {}
        if os.path.exists(pot):
            with open(pot, encoding="utf-8") as datoteka:
                for vrstica in datoteka:
                    vrstica = vrstica.strip()
                    if vrstica and not vrstica.startswith("#"):
                        vnosi[normaliziraj(vrstica)] = vrstica
        _seznami[ime] = vnosi
    return _seznami[ime]


def izpeljanke(ime):
    oblike = []
    deli = [ime]
    for locilo in LOCILA_DELOV:
        if locilo in ime:
            deli.append(ime.split(locilo)[0])
    for del_imena in deli:
        besede = normaliziraj(del_imena).replace("d o o", "doo").replace("d d", "dd").replace("s p a", "spa").split()
        while len(besede) > 1 and besede[-1] in SPLOSNE:
            besede = besede[:-1]
        while len(besede) > 1 and besede[0] in SPLOSNE:
            besede = besede[1:]
        oblika = " ".join(besede)
        if len(oblika) >= 3:
            oblike.append(oblika)
    return oblike


def seznam_vprasanja(vprasanje):
    if "_seznam" not in vprasanje:
        if vprasanje.get("seznam_vnosi"):
            vprasanje["_seznam"] = {normaliziraj(ime): ime for ime in vprasanje["seznam_vnosi"]}
        elif vprasanje.get("seznam"):
            vprasanje["_seznam"] = nalozi_seznam(vprasanje["seznam"])
        else:
            vprasanje["_seznam"] = {}
        kratka = {}
        for kljuc, ime in vprasanje["_seznam"].items():
            for oblika in izpeljanke(ime):
                if oblika not in vprasanje["_seznam"] and oblika not in kratka:
                    kratka[oblika] = kljuc
        vprasanje["_seznam_kratka"] = kratka
        vprasanje["_seznam_vrstni"] = {}
    return vprasanje["_seznam"]


def kratka_imena(vprasanje):
    seznam_vprasanja(vprasanje)
    return vprasanje["_seznam_kratka"]


def zgradi_vzdevke(vprasanje):
    vzdevki = {}
    for kljuc, podatek in vprasanje["odgovori"].items():
        vzdevki[normaliziraj(podatek["ime"])] = kljuc
        for sinonim in podatek.get("sinonimi", []):
            vzdevki[normaliziraj(sinonim)] = kljuc

    if vprasanje.get("osebe"):
        razvrsceni = {normaliziraj(podatek["ime"]): kljuc for kljuc, podatek in vprasanje["odgovori"].items()}
        dodatni = {kljuc: kljuc for kljuc in seznam_vprasanja(vprasanje) if kljuc not in razvrsceni}
        for skupina in (razvrsceni, {**razvrsceni, **dodatni}):
            pogostost = {}
            for ime in skupina:
                besede = ime.split()
                if len(besede) > 1:
                    pogostost[besede[-1]] = pogostost.get(besede[-1], 0) + 1
            for ime, kljuc in skupina.items():
                besede = ime.split()
                if len(besede) > 1 and pogostost[besede[-1]] == 1 and besede[-1] not in vprasanje["odgovori"]:
                    vzdevki.setdefault(besede[-1], kljuc)

    for kljuc, cilj in vprasanje.get("seznam_povezave", {}).items():
        if cilj in vprasanje["odgovori"]:
            vzdevki.setdefault(kljuc, cilj)

    for kljuc in vprasanje["odgovori"]:
        vzdevki.pop(kljuc, None)
    return vzdevki


def osnovne_oblike(kljuc):
    oblike = []
    for koncnica, zamenjava in KONCNICE:
        if kljuc.endswith(koncnica) and len(kljuc) - len(koncnica) >= 3:
            oblike.append(kljuc[: len(kljuc) - len(koncnica)] + zamenjava)
    return oblike


def poisci_tocno(vprasanje, kljuc):
    if kljuc in vprasanje["odgovori"]:
        return kljuc
    if kljuc in vprasanje.get("vzdevki", {}):
        return vprasanje["vzdevki"][kljuc]
    if kljuc in seznam_vprasanja(vprasanje):
        return kljuc
    if kljuc in kratka_imena(vprasanje):
        return kratka_imena(vprasanje)[kljuc]
    return None


def brez_vrstnega_reda(kljuc):
    return " ".join(sorted(kljuc.split()))


def po_besedah(vprasanje):
    seznam_vprasanja(vprasanje)
    if not vprasanje["_seznam_vrstni"]:
        mapa = {}
        viri = [(kljuc, kljuc) for kljuc in vprasanje["odgovori"]]
        viri += list(vprasanje.get("vzdevki", {}).items())
        viri += [(kljuc, kljuc) for kljuc in vprasanje["_seznam"]]
        for oblika, cilj in viri:
            if " " in oblika:
                mapa.setdefault(brez_vrstnega_reda(oblika), cilj)
        vprasanje["_seznam_vrstni"] = mapa or {"": ""}
    return vprasanje["_seznam_vrstni"]


def najdi_odgovor(vprasanje, vnos):
    kljuc = normaliziraj(vnos)
    if not kljuc:
        return None
    najden = poisci_tocno(vprasanje, kljuc)
    if najden is not None:
        return najden
    for oblika in osnovne_oblike(kljuc):
        najden = poisci_tocno(vprasanje, oblika)
        if najden is not None:
            return najden
    if " " in kljuc:
        cilj = po_besedah(vprasanje).get(brez_vrstnega_reda(kljuc))
        if cilj:
            return cilj
    return None


def podatek_odgovora(vprasanje, kljuc):
    if kljuc in vprasanje["odgovori"]:
        return vprasanje["odgovori"][kljuc]
    ime = seznam_vprasanja(vprasanje)[kljuc]
    stetje, skupaj = vprasanje.get("_stetje", ({}, 0))
    osnova = vprasanje.get("seznam_omejitve", {}).get(kljuc, "brezno")
    return {"ime": ime, "stopnja": prilagodi_stopnjo(osnova, stetje.get(kljuc, 0), skupaj), "iz_seznama": True}


def predlagaj(vprasanje, vnos):
    kljuc = normaliziraj(vnos)
    if len(kljuc) < NAJKRAJSI_PREDLOG:
        return None
    kandidati = {}
    for k, podatek in vprasanje["odgovori"].items():
        kandidati[k] = podatek["ime"]
    for vzdevek, cilj in vprasanje.get("vzdevki", {}).items():
        if cilj in vprasanje["odgovori"]:
            kandidati[vzdevek] = vzdevek
    najboljsi = process.extractOne(kljuc, list(kandidati), scorer=fuzz.ratio, score_cutoff=MEJA_PREDLOGA)
    seznam = seznam_vprasanja(vprasanje)
    if seznam:
        kratka = kratka_imena(vprasanje)
        iz_seznama = process.extractOne(kljuc, list(seznam) + list(kratka), scorer=fuzz.ratio, score_cutoff=MEJA_PREDLOGA)
        if iz_seznama and (najboljsi is None or iz_seznama[1] > najboljsi[1]):
            return seznam[kratka.get(iz_seznama[0], iz_seznama[0])]
    if najboljsi is None:
        return None
    zadetek = najboljsi[0]
    if zadetek in vprasanje["odgovori"]:
        return vprasanje["odgovori"][zadetek]["ime"]
    return vprasanje["odgovori"][vprasanje["vzdevki"][zadetek]]["ime"]
