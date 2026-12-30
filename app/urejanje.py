from matching import normaliziraj

STOPNJE_UREJANJA = ["vhod", "kapnik", "podzemna", "brezno"]


class NapakaUrejanja(Exception):
    pass


def vrstni_red(podatki):
    odgovori = podatki["odgovori"]
    red = [kljuc for kljuc in podatki.get("vrstni_red", []) if kljuc in odgovori]
    red = red + [kljuc for kljuc in odgovori if kljuc not in red]
    podatki["vrstni_red"] = red
    return red


def navadni(podatki):
    return [kljuc for kljuc in vrstni_red(podatki) if not podatki["odgovori"][kljuc].get("olm")]


def stopnja_na_mestu(podatki, mesto):
    meje = podatki["stopnje"]
    if mesto < meje["vhod"]:
        return "vhod"
    if mesto < meje["vhod"] + meje["kapnik"]:
        return "kapnik"
    if mesto < meje["vhod"] + meje["kapnik"] + meje["podzemna"]:
        return "podzemna"
    return "brezno"


def razvrscen(podatki):
    seznam = []
    for mesto, kljuc in enumerate(navadni(podatki)):
        seznam.append((kljuc, stopnja_na_mestu(podatki, mesto)))
    for kljuc in vrstni_red(podatki):
        if podatki["odgovori"][kljuc].get("olm"):
            seznam.append((kljuc, "olm"))
    return seznam


def zasedeni_kljuci(podatki):
    zasedeni = {}
    for kljuc, podatek in podatki["odgovori"].items():
        zasedeni[kljuc] = kljuc
        zasedeni[normaliziraj(podatek["ime"])] = kljuc
        for sinonim in podatek.get("sinonimi", []):
            zasedeni[normaliziraj(sinonim)] = kljuc
    return zasedeni


def vstavi(podatki, kljuc, stopnja):
    if stopnja not in STOPNJE_UREJANJA:
        raise NapakaUrejanja("neznana stopnja")
    red = [k for k in navadni(podatki) if k != kljuc]
    meje = podatki["stopnje"]
    konec = {
        "vhod": meje["vhod"],
        "kapnik": meje["vhod"] + meje["kapnik"],
        "podzemna": meje["vhod"] + meje["kapnik"] + meje["podzemna"],
        "brezno": len(red),
    }[stopnja]
    red.insert(min(konec, len(red)), kljuc)
    if stopnja != "brezno":
        meje[stopnja] = meje[stopnja] + 1
    olmi = [k for k in vrstni_red(podatki) if podatki["odgovori"][k].get("olm") and k != kljuc]
    podatki["vrstni_red"] = red + olmi


def izvzemi(podatki, kljuc):
    red = navadni(podatki)
    if kljuc in red:
        stopnja = stopnja_na_mestu(podatki, red.index(kljuc))
        if stopnja != "brezno":
            podatki["stopnje"][stopnja] = podatki["stopnje"][stopnja] - 1
    podatki["vrstni_red"] = [k for k in vrstni_red(podatki) if k != kljuc]


def dodaj_odgovor(podatki, ime, stopnja):
    ime = (ime or "").strip()
    kljuc = normaliziraj(ime)
    if not kljuc or len(ime) > 60:
        raise NapakaUrejanja("neveljavno ime")
    if kljuc in zasedeni_kljuci(podatki):
        raise NapakaUrejanja("odgovor že obstaja: " + podatki["odgovori"][zasedeni_kljuci(podatki)[kljuc]]["ime"])
    podatki["odgovori"][kljuc] = {"ime": ime}
    vstavi(podatki, kljuc, stopnja)
    return kljuc


def odstrani_odgovor(podatki, kljuc):
    if kljuc not in podatki["odgovori"]:
        raise NapakaUrejanja("odgovora ni")
    if podatki["odgovori"][kljuc].get("olm"):
        raise NapakaUrejanja("odgovora Ena v olmilijon ni mogoče odstraniti")
    izvzemi(podatki, kljuc)
    del podatki["odgovori"][kljuc]


def premakni_odgovor(podatki, kljuc, stopnja):
    if kljuc not in podatki["odgovori"] or podatki["odgovori"][kljuc].get("olm"):
        raise NapakaUrejanja("tega odgovora ni mogoče premakniti")
    izvzemi(podatki, kljuc)
    vstavi(podatki, kljuc, stopnja)


def dodaj_sinonim(podatki, kljuc, sinonim):
    sinonim = (sinonim or "").strip()
    if kljuc not in podatki["odgovori"]:
        raise NapakaUrejanja("odgovora ni")
    if not normaliziraj(sinonim) or len(sinonim) > 60:
        raise NapakaUrejanja("neveljaven sinonim")
    zasedeni = zasedeni_kljuci(podatki)
    if normaliziraj(sinonim) in zasedeni:
        raise NapakaUrejanja("to že šteje kot: " + podatki["odgovori"][zasedeni[normaliziraj(sinonim)]]["ime"])
    podatki["odgovori"][kljuc].setdefault("sinonimi", []).append(sinonim)


def odstrani_sinonim(podatki, kljuc, sinonim):
    seznam = podatki["odgovori"].get(kljuc, {}).get("sinonimi", [])
    if sinonim not in seznam:
        raise NapakaUrejanja("sinonima ni")
    seznam.remove(sinonim)
