import copy
import datetime
import hmac
import os
import re
import time
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import BaseModel

import baza
from daily import dnevna_vprasanja
from niz import izracunaj_niz
import urejanje
from matching import najdi_odgovor, normaliziraj, podatek_odgovora, predlagaj, seznam_vprasanja, zgradi_vzdevke
from podatki import nalozi_vprasanja
from rarity import najpogostejsi_odgovor, uporabi_stetje
from scoring import STOPNJE, izracunaj_globino

CAS = 25
ST_NA_DAN = 7
TOLERANCA = 2
CASOVNI_PAS = ZoneInfo("Europe/Ljubljana")
ZACETEK_IGRE = datetime.date(2026, 12, 21)
VZOREC_IGRALCA = re.compile(r"^[A-Za-z0-9-]{8,64}$")

app = FastAPI(title="Olmilijon API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("DOVOLJENI_IZVORI", "*").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)

motor = baza.povezi()
vsa_vprasanja = nalozi_vprasanja()
po_id = {vprasanje["id"]: vprasanje for vprasanje in vsa_vprasanja}
predpomnilnik = {}


class Igralec(BaseModel):
    igralec: str


class Odgovor(BaseModel):
    igralec: str
    id: str
    vnos: str


class NovoVprasanje(BaseModel):
    datum: str
    mesto: int
    podatki: dict
    opomba: str = ""


class Paket(BaseModel):
    vprasanja: list[NovoVprasanje]


class Urejanje(BaseModel):
    dejanje: str
    ime: str = ""
    kljuc: str = ""
    stopnja: str = ""
    sinonim: str = ""


class Status(BaseModel):
    status: str


class Neznani(BaseModel):
    besedilo: str


def danes():
    return datetime.datetime.now(CASOVNI_PAS).date()


def preveri_igralca(igralec):
    if not VZOREC_IGRALCA.match(igralec):
        raise HTTPException(400, "neveljaven igralec")


def izberi_za_dan(datum):
    kljuc = str(datum)
    zgodovina = baza.preberi_dnevne(motor)
    odobrena = {vprasanje["id"]: vprasanje for vprasanje in baza.preberi_vprasanja_dneva(motor, kljuc)}
    vsa = {**po_id, **odobrena}
    if kljuc in zgodovina and all(oznaka in vsa for oznaka in zgodovina[kljuc]):
        return [vsa[oznaka] for oznaka in zgodovina[kljuc]]
    izbrana = list(odobrena.values())[:ST_NA_DAN]
    if len(izbrana) < ST_NA_DAN:
        besedila = {normaliziraj(vprasanje["vprasanje"]) for vprasanje in izbrana}
        prejsnji = {dan: oznake for dan, oznake in zgodovina.items() if dan != kljuc}
        bazen = [vprasanje for vprasanje in vsa_vprasanja if normaliziraj(vprasanje["vprasanje"]) not in besedila]
        izbrana = izbrana + dnevna_vprasanja(bazen, datum, prejsnji)[: ST_NA_DAN - len(izbrana)]
    baza.shrani_dnevne(motor, kljuc, [vprasanje["id"] for vprasanje in izbrana])
    shranjeno = baza.preberi_dnevne(motor).get(kljuc)
    if shranjeno and all(oznaka in vsa for oznaka in shranjeno):
        return [vsa[oznaka] for oznaka in shranjeno]
    return izbrana


def vprasanja_dneva(datum):
    kljuc = str(datum)
    if kljuc in predpomnilnik:
        return predpomnilnik[kljuc]
    izbrana = izberi_za_dan(datum)
    pripravljena = {}
    for vprasanje in izbrana:
        kopija = copy.deepcopy(vprasanje)
        kopija["vzdevki"] = zgradi_vzdevke(kopija)
        uporabi_stetje(kopija, baza.stetje_izbir(motor, kopija["id"], kljuc))
        pripravljena[kopija["id"]] = kopija
    predpomnilnik.clear()
    predpomnilnik[kljuc] = pripravljena
    return pripravljena


def vprasanje_danes(oznaka):
    vprasanja = vprasanja_dneva(danes())
    if oznaka not in vprasanja:
        raise HTTPException(404, "tega vprašanja danes ni")
    return vprasanja[oznaka]


def ime_olma(vprasanje):
    for podatek in vprasanje["odgovori"].values():
        if podatek.get("olm"):
            return podatek
    return None


MIN_IGRALCEV_ZA_DELEZ = 20


def najredkejsi_olm(kandidati):
    najboljsi = None
    for mesto, (vprasanje, olm, zadetkov, odgovorov) in enumerate(kandidati):
        delez = zadetkov / odgovorov if odgovorov else 0
        if najboljsi is None or delez < najboljsi[0]:
            najboljsi = (delez, mesto, vprasanje, olm)
    return najboljsi


def vcerajsnji_olm():
    vceraj = str(danes() - datetime.timedelta(days=1))
    zgodovina = baza.preberi_dnevne(motor)
    vsa = {**po_id, **{vprasanje["id"]: vprasanje for vprasanje in baza.preberi_vprasanja_dneva(motor, vceraj)}}
    kandidati = []
    for oznaka in zgodovina.get(vceraj, []):
        if oznaka not in vsa:
            continue
        vprasanje = vsa[oznaka]
        kljuc_olma = None
        for kljuc, podatek in vprasanje["odgovori"].items():
            if podatek.get("olm"):
                kljuc_olma = kljuc
        if kljuc_olma is None:
            continue
        zadetkov = baza.stetje_izbir(motor, oznaka).get(kljuc_olma, 0)
        kandidati.append((vprasanje, vprasanje["odgovori"][kljuc_olma], zadetkov, baza.odgovorov_vprasanja(motor, oznaka, vceraj)))
    izbran = najredkejsi_olm(kandidati)
    if izbran is None:
        return None
    delez, mesto, vprasanje, olm = izbran
    rezultat = {"vprasanje": vprasanje["vprasanje"], "ime": olm["ime"], "opis": olm["opis"]}
    if baza.statistika_dneva(motor, vceraj)["igralcev"] >= MIN_IGRALCEV_ZA_DELEZ:
        rezultat["delez"] = round(delez * 100, 1)
    return rezultat


def preveri_skrbnika(zeton):
    pravi = os.environ.get("ADMIN_TOKEN", "")
    if not pravi:
        raise HTTPException(503, "skrbniški dostop ni nastavljen")
    if not hmac.compare_digest(zeton or "", pravi):
        raise HTTPException(401, "napačen skrbniški žeton")


@app.post("/api/admin/vprasanja")
def dodaj_vprasanja(paket: Paket, x_admin_token: str = Header(default="")):
    preveri_skrbnika(x_admin_token)
    vrstice = []
    for novo in paket.vprasanja:
        try:
            datetime.date.fromisoformat(novo.datum)
        except ValueError:
            raise HTTPException(422, "neveljaven datum: " + novo.datum)
        podatki = novo.podatki
        if not 1 <= novo.mesto <= ST_NA_DAN or not podatki.get("vprasanje") or not isinstance(podatki.get("odgovori"), dict) or not podatki.get("stopnje"):
            raise HTTPException(422, "nepopolno vprašanje: " + str(podatki.get("vprasanje")))
        olm = next((p["ime"] for p in podatki["odgovori"].values() if p.get("olm")), None)
        if olm is None:
            raise HTTPException(422, "vprašanje nima odgovora olm: " + podatki["vprasanje"])
        podatki.pop("id", None)
        podatki["vrstni_red"] = list(podatki["odgovori"])
        vrstice.append({
            "id": novo.datum + "-" + str(novo.mesto),
            "datum": novo.datum,
            "mesto": novo.mesto,
            "besedilo": podatki["vprasanje"],
            "olm": olm,
            "vir": podatki.get("vir", ""),
            "opomba": novo.opomba,
            "podatki": podatki,
        })
    baza.shrani_vprasanja(motor, vrstice)
    predpomnilnik.clear()
    return {"shranjenih": len(vrstice)}


@app.post("/api/admin/dan/{datum}/ponastavi")
def ponastavi_dan(datum: str, x_admin_token: str = Header(default="")):
    preveri_skrbnika(x_admin_token)
    try:
        datetime.date.fromisoformat(datum)
    except ValueError:
        raise HTTPException(422, "neveljaven datum")
    baza.ponastavi_dan(motor, datum)
    predpomnilnik.clear()
    return {"ponastavljeno": datum, "vprasanja": [v["vprasanje"] for v in vprasanja_dneva(datetime.date.fromisoformat(datum)).values()]}


@app.get("/api/admin/vprasanja")
def pregled(x_admin_token: str = Header(default="")):
    preveri_skrbnika(x_admin_token)
    return {"vprasanja": [dict(vrstica) for vrstica in baza.pregled_vprasanj(motor)], "bazen": [v["vprasanje"] for v in vsa_vprasanja]}


@app.post("/api/admin/igralec/{igralec}/izbrisi")
def izbrisi_igralca(igralec: str, x_admin_token: str = Header(default="")):
    preveri_skrbnika(x_admin_token)
    preveri_igralca(igralec)
    stevilo = baza.izbrisi_igralca(motor, igralec)
    predpomnilnik.clear()
    return {"izbrisanih": stevilo}


def skrbniski_pogled(oznaka):
    vrstica = baza.preberi_vprasanje(motor, oznaka)
    if vrstica is None:
        raise HTTPException(404, "vprašanja ni v bazi")
    podatki = vrstica["podatki"]
    stetje = baza.stetje_izbir(motor, oznaka)
    odgovori = []
    for kljuc, stopnja in urejanje.razvrscen(podatki):
        podatek = podatki["odgovori"][kljuc]
        odgovori.append({
            "kljuc": kljuc,
            "ime": podatek["ime"],
            "sinonimi": podatek.get("sinonimi", []),
            "stopnja": stopnja,
            "opis": podatek.get("opis"),
            "izbire": stetje.get(kljuc, 0),
        })
    priprava = copy.deepcopy(podatki)
    priprava["vzdevki"] = zgradi_vzdevke(priprava)
    neznani = []
    for vnos in baza.neznani_vprasanja(motor, oznaka):
        izvirno = vnos["izvirno"] or vnos["besedilo"]
        if izvirno == izvirno.lower():
            izvirno = izvirno[:1].upper() + izvirno[1:]
        neznani.append({"besedilo": vnos["besedilo"], "izvirno": izvirno, "stevilo": vnos["stevilo"], "predlog": predlagaj(priprava, vnos["besedilo"])})
    return {
        "id": oznaka,
        "datum": vrstica["datum"],
        "mesto": vrstica["mesto"],
        "besedilo": vrstica["besedilo"],
        "status": vrstica["status"],
        "opomba": vrstica["opomba"],
        "vir": podatki.get("vir", ""),
        "stopnje": podatki["stopnje"],
        "seznam": bool(podatki.get("seznam") or podatki.get("seznam_vnosi")),
        "seznam_velikost": len(seznam_vprasanja(copy.deepcopy(podatki))),
        "odgovori": odgovori,
        "neznani": neznani,
    }


@app.get("/api/admin/vprasanje/{oznaka}")
def skrbnik_vprasanje(oznaka: str, x_admin_token: str = Header(default="")):
    preveri_skrbnika(x_admin_token)
    return skrbniski_pogled(oznaka)


def iskanje_po_seznamu(podatki, stetje, iskano, najvec=60):
    priprava = copy.deepcopy(podatki)
    priprava["vzdevki"] = zgradi_vzdevke(priprava)
    priprava["_stetje"] = (stetje, sum(stetje.values()))
    stopnje = dict(urejanje.razvrscen(podatki))
    kljuc = normaliziraj(iskano)
    if not kljuc:
        return []
    seznam = seznam_vprasanja(priprava)
    kandidati = [k for k in seznam if kljuc in k]
    kandidati.sort(key=lambda k: (k != kljuc, not k.startswith(kljuc), len(k), k))
    zadetki = []
    for kandidat in kandidati[:najvec]:
        cilj = najdi_odgovor(priprava, kandidat)
        if cilj in priprava["odgovori"]:
            zadetki.append({"ime": seznam[kandidat], "stopnja": stopnje.get(cilj, "brezno"), "povezan_z": priprava["odgovori"][cilj]["ime"], "izbire": stetje.get(cilj, 0)})
        else:
            podatek = podatek_odgovora(priprava, kandidat)
            zadetki.append({"ime": podatek["ime"], "stopnja": podatek["stopnja"], "povezan_z": None, "izbire": stetje.get(kandidat, 0)})
    return zadetki


@app.get("/api/admin/vprasanje/{oznaka}/seznam")
def skrbnik_seznam(oznaka: str, q: str = "", x_admin_token: str = Header(default="")):
    preveri_skrbnika(x_admin_token)
    vrstica = baza.preberi_vprasanje(motor, oznaka)
    if vrstica is None:
        raise HTTPException(404, "vprašanja ni v bazi")
    zadetki = iskanje_po_seznamu(vrstica["podatki"], baza.stetje_izbir(motor, oznaka), q)
    return {"q": q, "zadetki": zadetki}


@app.post("/api/admin/vprasanje/{oznaka}/uredi")
def skrbnik_uredi(oznaka: str, telo: Urejanje, x_admin_token: str = Header(default="")):
    preveri_skrbnika(x_admin_token)
    vrstica = baza.preberi_vprasanje(motor, oznaka)
    if vrstica is None:
        raise HTTPException(404, "vprašanja ni v bazi")
    podatki = vrstica["podatki"]
    try:
        if telo.dejanje == "dodaj":
            kljuc = urejanje.dodaj_odgovor(podatki, telo.ime, telo.stopnja or "brezno")
            baza.izbrisi_neznanega(motor, oznaka, kljuc)
        elif telo.dejanje == "odstrani":
            urejanje.odstrani_odgovor(podatki, telo.kljuc)
        elif telo.dejanje == "premakni":
            urejanje.premakni_odgovor(podatki, telo.kljuc, telo.stopnja)
        elif telo.dejanje == "sinonim":
            urejanje.dodaj_sinonim(podatki, telo.kljuc, telo.sinonim)
            baza.izbrisi_neznanega(motor, oznaka, normaliziraj(telo.sinonim))
        elif telo.dejanje == "odstrani_sinonim":
            urejanje.odstrani_sinonim(podatki, telo.kljuc, telo.sinonim)
        else:
            raise HTTPException(422, "neznano dejanje")
    except urejanje.NapakaUrejanja as napaka:
        raise HTTPException(409, str(napaka))
    baza.posodobi_vprasanje(motor, oznaka, podatki=podatki)
    predpomnilnik.clear()
    return skrbniski_pogled(oznaka)


@app.post("/api/admin/vprasanje/{oznaka}/status")
def skrbnik_status(oznaka: str, telo: Status, x_admin_token: str = Header(default="")):
    preveri_skrbnika(x_admin_token)
    if telo.status not in ("odobreno", "zavrnjeno"):
        raise HTTPException(422, "status je odobreno ali zavrnjeno")
    baza.posodobi_vprasanje(motor, oznaka, status=telo.status)
    predpomnilnik.clear()
    return skrbniski_pogled(oznaka)


@app.post("/api/admin/vprasanje/{oznaka}/neznani/izbrisi")
def skrbnik_prezri(oznaka: str, telo: Neznani, x_admin_token: str = Header(default="")):
    preveri_skrbnika(x_admin_token)
    baza.izbrisi_neznanega(motor, oznaka, telo.besedilo)
    return skrbniski_pogled(oznaka)


@app.get("/api/admin/neznani")
def neznani(datum: str = "", x_admin_token: str = Header(default="")):
    preveri_skrbnika(x_admin_token)
    if datum and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", datum):
        raise HTTPException(422, "datum mora biti YYYY-MM-DD")
    return {"neznani": [dict(vrstica) for vrstica in baza.najpogostejsi_neznani(motor, 500, datum or None)]}


@app.get("/api/zdravje")
def zdravje():
    return {"ok": True, "baza": baza.preveri_povezavo(motor), "vprasanj": len(vsa_vprasanja)}


def niz_igralca(igralec):
    if not igralec or not VZOREC_IGRALCA.match(igralec):
        return None
    return izracunaj_niz(baza.dnevi_igralca(motor, igralec), danes())


@app.get("/api/dnevni")
def dnevni(igralec: str = ""):
    datum = danes()
    vprasanja = vprasanja_dneva(datum)
    return {
        "niz": niz_igralca(igralec),
        "datum": str(datum),
        "stevilka": (datum - ZACETEK_IGRE).days + 1,
        "cas": CAS,
        "statistika": baza.statistika_dneva(motor, str(datum), len(vprasanja)),
        "vceraj": vcerajsnji_olm(),
        "stopnje": {oznaka: {"ime": ime, "tocke": tocke} for oznaka, (ime, tocke) in STOPNJE.items()},
        "vprasanja": [{"id": v["id"], "vprasanje": v["vprasanje"]} for v in vprasanja.values()],
    }


@app.post("/api/vprasanje/{oznaka}/zacni")
def zacni(oznaka: str, telo: Igralec):
    preveri_igralca(telo.igralec)
    vprasanje_danes(oznaka)
    datum = str(danes())
    baza.zacni_spust(motor, telo.igralec, datum, oznaka, time.time())
    spust = baza.preberi_spust(motor, telo.igralec, datum, oznaka)
    preostalo = CAS - (time.time() - spust["zacetek"])
    return {"cas": max(0, round(preostalo))}


@app.post("/api/odgovor")
def odgovor(telo: Odgovor):
    preveri_igralca(telo.igralec)
    vprasanje = vprasanje_danes(telo.id)
    datum = str(danes())
    spust = baza.preberi_spust(motor, telo.igralec, datum, telo.id)
    if spust is None:
        raise HTTPException(400, "vprašanje še ni začeto")
    if spust["koncano"]:
        raise HTTPException(409, "na to vprašanje si že odgovoril")
    najpogostejsi = najpogostejsi_odgovor(vprasanje)["ime"]
    if time.time() - spust["zacetek"] > CAS + TOLERANCA:
        baza.koncaj_spust(motor, telo.igralec, datum, telo.id)
        return {"ujemanje": False, "potekel": True, "najpogostejsi": najpogostejsi}

    kljuc = najdi_odgovor(vprasanje, telo.vnos)
    if kljuc is None:
        besedilo = normaliziraj(telo.vnos)[:80]
        if besedilo:
            baza.zabelezi_neznanega(motor, telo.id, besedilo, " ".join(telo.vnos.split())[:80])
        rezultat = {"ujemanje": False}
        predlog = predlagaj(vprasanje, telo.vnos)
        if predlog:
            rezultat["predlog"] = predlog
        return rezultat

    podatek = podatek_odgovora(vprasanje, kljuc)
    ime_stopnje, tocke = STOPNJE[podatek["stopnja"]]
    drugih = baza.stetje_izbir(motor, telo.id).get(kljuc, 0)
    baza.koncaj_spust(motor, telo.igralec, datum, telo.id, kljuc, podatek["ime"], podatek["stopnja"], tocke)
    rezultat = {
        "ujemanje": True,
        "ime": podatek["ime"],
        "stopnja": podatek["stopnja"],
        "imeStopnje": ime_stopnje,
        "tocke": tocke,
        "globina": izracunaj_globino(tocke),
        "drugih": drugih,
        "najpogostejsi": najpogostejsi,
    }
    if podatek.get("olm"):
        rezultat["opis"] = podatek["opis"]
    return rezultat


@app.post("/api/vprasanje/{oznaka}/potekel")
def potekel(oznaka: str, telo: Igralec):
    preveri_igralca(telo.igralec)
    vprasanje = vprasanje_danes(oznaka)
    baza.koncaj_spust(motor, telo.igralec, str(danes()), oznaka)
    return {"potekel": True, "najpogostejsi": najpogostejsi_odgovor(vprasanje)["ime"]}


def vsi_odgovori(vprasanje, stetje):
    odgovori = []
    for kljuc, podatek in vprasanje["odgovori"].items():
        odgovori.append([podatek["ime"], podatek["stopnja"], stetje.get(kljuc, 0)])
    vzdevki = vprasanje.get("vzdevki", {})
    for kljuc in seznam_vprasanja(vprasanje):
        if kljuc in vprasanje["odgovori"] or kljuc in vzdevki:
            continue
        podatek = podatek_odgovora(vprasanje, kljuc)
        odgovori.append([podatek["ime"], podatek["stopnja"], stetje.get(kljuc, 0)])
    return odgovori


@app.post("/api/vprasanje/{oznaka}/vsi")
def vsi(oznaka: str, telo: Igralec):
    preveri_igralca(telo.igralec)
    datum = danes()
    vprasanja = vprasanja_dneva(datum)
    if oznaka not in vprasanja:
        raise HTTPException(404, "vprašanja danes ni")
    if oznaka not in baza.preberi_dan_igralca(motor, telo.igralec, str(datum)):
        raise HTTPException(403, "vprašanje še ni odigrano")
    return {"id": oznaka, "odgovori": vsi_odgovori(vprasanja[oznaka], baza.stetje_izbir(motor, oznaka))}


@app.post("/api/konec")
def konec(telo: Igralec):
    preveri_igralca(telo.igralec)
    datum = danes()
    vprasanja = vprasanja_dneva(datum)
    moji = baza.preberi_dan_igralca(motor, telo.igralec, str(datum))
    skupaj = 0
    rezultati = []
    vsi_odgovori = []
    for oznaka, vprasanje in vprasanja.items():
        moj = moji.get(oznaka)
        tocke = moj["tocke"] if moj else 0
        skupaj = skupaj + tocke
        rezultati.append({
            "id": oznaka,
            "vprasanje": vprasanje["vprasanje"],
            "ime": moj["ime"] if moj else None,
            "stopnja": moj["stopnja"] if moj else None,
            "tocke": tocke,
        })
        stetje = baza.stetje_izbir(motor, oznaka)
        odgovori = []
        for kljuc, podatek in vprasanje["odgovori"].items():
            vnos = {
                "ime": podatek["ime"],
                "stopnja": podatek["stopnja"],
                "tocke": STOPNJE[podatek["stopnja"]][1],
                "drugih": stetje.get(kljuc, 0),
            }
            if podatek.get("olm"):
                vnos["opis"] = podatek["opis"]
            odgovori.append(vnos)
        seznam = seznam_vprasanja(vprasanje)
        izbrani = sorted(((n, kljuc) for kljuc, n in stetje.items() if kljuc not in vprasanje["odgovori"] and kljuc in seznam), reverse=True)
        for n, kljuc in izbrani:
            podatek = podatek_odgovora(vprasanje, kljuc)
            odgovori.append({
                "ime": podatek["ime"],
                "stopnja": podatek["stopnja"],
                "tocke": STOPNJE[podatek["stopnja"]][1],
                "drugih": n,
                "s_seznama": True,
            })
        vsi_odgovori.append({"id": oznaka, "vprasanje": vprasanje["vprasanje"], "odgovori": odgovori, "seznam_velikost": len(seznam)})
    return {
        "niz": niz_igralca(telo.igralec),
        "datum": str(datum),
        "stevilka": (datum - ZACETEK_IGRE).days + 1,
        "skupaj": skupaj,
        "globina": izracunaj_globino(skupaj),
        "rezultati": rezultati,
        "vprasanja": vsi_odgovori,
    }
