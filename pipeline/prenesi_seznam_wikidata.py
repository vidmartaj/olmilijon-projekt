import unicodedata
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

MAPA = os.path.dirname(os.path.abspath(__file__))
MAPA_SEZNAMOV = os.path.join(MAPA, "..", "data", "seznami")
NASLOV = "https://query.wikidata.org/sparql"
POIZVEDBE = {
    "sportniki": """
SELECT DISTINCT ?oseba ?ime WHERE {
  { ?oseba wdt:P1532 wd:Q215 }
  UNION { ?oseba wdt:P27 wd:Q215 ; wdt:P641 ?sport }
  UNION { ?ekipa wdt:P31/wdt:P279* wd:Q1194951 ; wdt:P17 wd:Q215 . ?oseba wdt:P54 ?ekipa }
  ?oseba wdt:P31 wd:Q5 .
  OPTIONAL { ?oseba rdfs:label ?sl . FILTER(LANG(?sl) = "sl") }
  OPTIONAL { ?oseba rdfs:label ?en . FILTER(LANG(?en) = "en") }
  BIND(COALESCE(?sl, ?en) AS ?ime)
  FILTER(BOUND(?ime))
}
""",
}


POSKUSI = 6


def poizvedi(sparql):
    url = NASLOV + "?" + urllib.parse.urlencode({"query": sparql, "format": "json"})
    zahteva = urllib.request.Request(url, headers={"User-Agent": "olmilijon-solski-projekt/0.1 (python urllib)"})
    for poskus in range(POSKUSI):
        try:
            with urllib.request.urlopen(zahteva, timeout=120) as odziv:
                return json.loads(odziv.read().decode("utf-8"))["results"]["bindings"]
        except urllib.error.HTTPError as napaka:
            if napaka.code not in (429, 500, 502, 503, 504) or poskus == POSKUSI - 1:
                raise
            cakaj = int(napaka.headers.get("Retry-After") or 0) or 5 * 2 ** poskus
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ConnectionError):
            if poskus == POSKUSI - 1:
                raise
            cakaj = 5 * 2 ** poskus
        time.sleep(min(cakaj, 90))


def ocisti(besedilo):
    besedilo = besedilo.strip()
    if besedilo.endswith(")") and " (" in besedilo:
        besedilo = besedilo[: besedilo.rindex(" (")].strip()
    if not besedilo or (besedilo[0] == "Q" and besedilo[1:].isdigit()):
        return None
    if ":" in besedilo or "''" in besedilo:
        return None
    if any(znak.isalpha() and "LATIN" not in unicodedata.name(znak, "") for znak in besedilo):
        return None
    return besedilo


MEJA_KAPNIK = 60
MEJA_PODZEMNA = 25
VRSTA = ["vhod", "kapnik", "podzemna", "brezno"]


def omejitev(sitelinkov, ima_sl):
    if sitelinkov >= MEJA_KAPNIK:
        return "kapnik"
    if sitelinkov >= MEJA_PODZEMNA or ima_sl:
        return "podzemna"
    return None


def podatki_elementov(oznake):
    slavnost = {}
    vzdevki = {}
    for i in range(0, len(oznake), 250):
        vrednosti = " ".join("wd:" + oznaka for oznaka in oznake[i:i + 250])
        poizvedbe = [
            ("SELECT ?x ?s ?sl WHERE { VALUES ?x { " + vrednosti + " } ?x wikibase:sitelinks ?s . "
             "OPTIONAL { ?c schema:about ?x ; schema:isPartOf <https://sl.wikipedia.org/> . BIND(1 AS ?sl) } }", "s"),
            ("SELECT ?x ?a WHERE { VALUES ?x { " + vrednosti + " } ?x skos:altLabel ?a . FILTER(LANG(?a) IN ('sl','en')) }", "a"),
        ]
        for sparql, vrsta in poizvedbe:
            try:
                vrstice = poizvedi(sparql)
            except Exception:
                continue
            for vrstica in vrstice:
                oznaka = vrstica["x"]["value"].rsplit("/", 1)[1]
                if vrsta == "s":
                    slavnost[oznaka] = (int(vrstica["s"]["value"]), "sl" in vrstica)
                else:
                    besedilo = ocisti(vrstica["a"]["value"])
                    if besedilo and len(besedilo) <= 60:
                        vzdevki.setdefault(oznaka, set()).add(besedilo)
            time.sleep(1)
    return slavnost, vzdevki


def prenesi_seznam(sparql):
    if "?x" in sparql:
        sparql = re.sub(r"SELECT\s+(DISTINCT\s+)?\?ime\s+WHERE", "SELECT DISTINCT ?x ?ime WHERE", sparql, count=1)
    imena = set()
    po_elementu = {}
    for vrstica in poizvedi(sparql):
        if "ime" not in vrstica:
            continue
        besedilo = ocisti(vrstica["ime"]["value"])
        if not besedilo:
            continue
        imena.add(besedilo)
        if "x" in vrstica and vrstica["x"].get("type") == "uri" and "/entity/Q" in vrstica["x"]["value"]:
            po_elementu.setdefault(vrstica["x"]["value"].rsplit("/", 1)[1], set()).add(besedilo)
    omejitve = {}
    if po_elementu:
        slavnost, vzdevki = podatki_elementov(sorted(po_elementu))
        for oznaka, nabor in vzdevki.items():
            po_elementu.setdefault(oznaka, set()).update(nabor)
            imena.update(nabor)
        for oznaka, nabor in po_elementu.items():
            stopnja = omejitev(*slavnost.get(oznaka, (0, False)))
            if stopnja is None:
                continue
            for ime in nabor:
                prej = omejitve.get(ime)
                if prej is None or VRSTA.index(stopnja) < VRSTA.index(prej):
                    omejitve[ime] = stopnja
    skupine = [sorted(nabor) for nabor in po_elementu.values() if len(nabor) > 1]
    return sorted(imena), omejitve, skupine


def prenesi_imena(sparql):
    return prenesi_seznam(sparql)[0]


def shrani_seznam(ime, imena, opis):
    os.makedirs(MAPA_SEZNAMOV, exist_ok=True)
    pot = os.path.join(MAPA_SEZNAMOV, ime + ".txt")
    with open(pot, "w", encoding="utf-8") as datoteka:
        datoteka.write("# Vir: Wikidata (CC0). " + opis + "\n")
        for besedilo in imena:
            datoteka.write(besedilo + "\n")
    return pot


def main():
    for ime, sparql in POIZVEDBE.items():
        imena = prenesi_imena(sparql)
        shrani_seznam(ime, imena, "Poizvedba v pipeline/prenesi_seznam_wikidata.py: osebe, ki so nastopale za Slovenijo ali imajo slovensko državljanstvo in šport.")
        print(ime + ":", len(imena), "imen")
    with open(os.path.join(MAPA, "..", "data", "vprasanja.json"), encoding="utf-8") as datoteka:
        vprasanja = json.load(datoteka)
    for vprasanje in vprasanja:
        if vprasanje.get("wikidata") and vprasanje.get("seznam"):
            imena = prenesi_imena(vprasanje["wikidata"])
            shrani_seznam(vprasanje["seznam"], imena, "Poizvedba iz polja wikidata vprašanja " + vprasanje["id"] + ".")
            print(vprasanje["seznam"] + ":", len(imena), "imen")


if __name__ == "__main__":
    main()
