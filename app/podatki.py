import json
import os

MAPA = os.path.dirname(os.path.abspath(__file__))
POT = os.path.join(MAPA, "..", "data", "vprasanja.json")
POT_STETJA = os.path.join(MAPA, "..", "data", "stetje.json")
POT_ZGODOVINE = os.path.join(MAPA, "..", "data", "dnevni.json")


def nalozi_vprasanja():
    with open(POT, encoding="utf-8") as datoteka:
        return json.load(datoteka)


def nalozi_stetje():
    if not os.path.exists(POT_STETJA):
        return {}
    with open(POT_STETJA, encoding="utf-8") as datoteka:
        return json.load(datoteka)


def shrani_stetje(stetje):
    with open(POT_STETJA, "w", encoding="utf-8") as datoteka:
        json.dump(stetje, datoteka, ensure_ascii=False, indent=2)


def nalozi_zgodovino():
    if not os.path.exists(POT_ZGODOVINE):
        return {}
    with open(POT_ZGODOVINE, encoding="utf-8") as datoteka:
        return json.load(datoteka)


def shrani_zgodovino(zgodovina):
    with open(POT_ZGODOVINE, "w", encoding="utf-8") as datoteka:
        json.dump(zgodovina, datoteka, ensure_ascii=False, indent=2)
