import datetime
import random

ST_VPRASANJ = 7
DNI_BREZ_PONOVITVE = 14


def izberi_vprasanja(bazen, datum, zgodovina):
    nedavna = set()
    for dan in range(1, DNI_BREZ_PONOVITVE + 1):
        prejsnji = str(datum - datetime.timedelta(days=dan))
        nedavna.update(zgodovina.get(prejsnji, []))

    na_voljo = [id_vprasanja for id_vprasanja in bazen if id_vprasanja not in nedavna]
    if len(na_voljo) < ST_VPRASANJ:
        na_voljo = list(bazen)

    generator = random.Random(str(datum))
    return generator.sample(sorted(na_voljo), min(ST_VPRASANJ, len(na_voljo)))


def dnevna_vprasanja(vprasanja, datum, zgodovina):
    kljuc = str(datum)
    po_id = {vprasanje["id"]: vprasanje for vprasanje in vprasanja}
    if kljuc not in zgodovina or not all(oznaka in po_id for oznaka in zgodovina[kljuc]):
        zgodovina[kljuc] = izberi_vprasanja(list(po_id), datum, zgodovina)
    return [po_id[oznaka] for oznaka in zgodovina[kljuc]]
