import datetime
import json
import os

from sqlalchemy import create_engine, text

MAPA = os.path.dirname(os.path.abspath(__file__))
PRIVZETA_BAZA = "sqlite:///" + os.path.join(MAPA, "..", "data", "olmilijon.db")

TABELE = [
    """CREATE TABLE IF NOT EXISTS dnevni (
        datum TEXT PRIMARY KEY,
        vprasanja TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS spusti (
        igralec TEXT NOT NULL,
        datum TEXT NOT NULL,
        vprasanje TEXT NOT NULL,
        zacetek DOUBLE PRECISION NOT NULL,
        kljuc TEXT,
        ime TEXT,
        stopnja TEXT,
        tocke INTEGER NOT NULL DEFAULT 0,
        koncano INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (igralec, datum, vprasanje)
    )""",
    """CREATE TABLE IF NOT EXISTS neznani (
        vprasanje TEXT NOT NULL,
        besedilo TEXT NOT NULL,
        stevilo INTEGER NOT NULL DEFAULT 1,
        PRIMARY KEY (vprasanje, besedilo)
    )""",
]


TABELA_VPRASANJ = """CREATE TABLE IF NOT EXISTS vprasanja (
        id TEXT PRIMARY KEY,
        datum TEXT NOT NULL,
        mesto INTEGER NOT NULL,
        besedilo TEXT NOT NULL,
        olm TEXT,
        vir TEXT,
        opomba TEXT,
        status TEXT NOT NULL DEFAULT 'caka',
        podatki {json} NOT NULL,
        ustvarjeno TEXT NOT NULL
    )"""


def je_postgres(motor):
    return motor.dialect.name == "postgresql"


def povezi(naslov=None):
    naslov = naslov or os.environ.get("DATABASE_URL") or PRIVZETA_BAZA
    for predpona in ("postgres://", "postgresql://"):
        if naslov.startswith(predpona):
            naslov = "postgresql+psycopg://" + naslov[len(predpona):]
    motor = create_engine(naslov)
    with motor.begin() as povezava:
        for ukaz in TABELE:
            povezava.execute(text(ukaz))
        povezava.execute(text(TABELA_VPRASANJ.format(json="JSONB" if je_postgres(motor) else "TEXT")))
    dodaj_stolpec(motor, "neznani", "izvirno", "TEXT")
    zakleni_tabele(motor)
    return motor


def zakleni_tabele(motor):
    if not je_postgres(motor):
        return
    for tabela in ("dnevni", "spusti", "neznani", "vprasanja"):
        try:
            with motor.begin() as povezava:
                povezava.execute(text("ALTER TABLE " + tabela + " ENABLE ROW LEVEL SECURITY"))
        except Exception as napaka:
            print("RLS ni vklopljen za " + tabela + ": " + str(napaka).splitlines()[0])


def dodaj_stolpec(motor, tabela, stolpec, vrsta):
    try:
        with motor.begin() as povezava:
            povezava.execute(text("ALTER TABLE " + tabela + " ADD COLUMN " + stolpec + " " + vrsta))
    except Exception:
        return False
    return True


def shrani_vprasanja(motor, vrstice):
    vrednost = "CAST(:podatki AS JSONB)" if je_postgres(motor) else ":podatki"
    sql = (
        "INSERT INTO vprasanja (id, datum, mesto, besedilo, olm, vir, opomba, status, podatki, ustvarjeno) "
        "VALUES (:id, :datum, :mesto, :besedilo, :olm, :vir, :opomba, 'odobreno', " + vrednost + ", :ustvarjeno) "
        "ON CONFLICT (id) DO UPDATE SET datum = EXCLUDED.datum, mesto = EXCLUDED.mesto, besedilo = EXCLUDED.besedilo, "
        "olm = EXCLUDED.olm, vir = EXCLUDED.vir, opomba = EXCLUDED.opomba, podatki = EXCLUDED.podatki, ustvarjeno = EXCLUDED.ustvarjeno, "
        "status = 'odobreno' "
        "WHERE vprasanja.status <> 'zavrnjeno'"
    )
    zdaj = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    with motor.begin() as povezava:
        for vrstica in vrstice:
            povezava.execute(text(sql), {**vrstica, "podatki": json.dumps(vrstica["podatki"], ensure_ascii=False), "ustvarjeno": zdaj})


def uredi_odgovore(podatki):
    odgovori = podatki["odgovori"]
    vrstni_red = [kljuc for kljuc in podatki.get("vrstni_red", []) if kljuc in odgovori]
    ostali = [kljuc for kljuc in odgovori if kljuc not in vrstni_red]
    return {kljuc: odgovori[kljuc] for kljuc in vrstni_red + ostali}


def preberi_vprasanja_dneva(motor, datum):
    with motor.connect() as povezava:
        vrstice = povezava.execute(
            text("SELECT id, podatki FROM vprasanja WHERE datum = :datum AND status = 'odobreno' ORDER BY mesto"),
            {"datum": datum},
        ).fetchall()
    rezultat = []
    for oznaka, podatki in vrstice:
        if isinstance(podatki, str):
            podatki = json.loads(podatki)
        podatki["odgovori"] = uredi_odgovore(podatki)
        podatki["id"] = oznaka
        rezultat.append(podatki)
    return rezultat


def preberi_vprasanje(motor, oznaka):
    with motor.connect() as povezava:
        vrstica = povezava.execute(
            text("SELECT id, datum, mesto, besedilo, status, opomba, podatki FROM vprasanja WHERE id = :id"),
            {"id": oznaka},
        ).mappings().first()
    if vrstica is None:
        return None
    vrstica = dict(vrstica)
    if isinstance(vrstica["podatki"], str):
        vrstica["podatki"] = json.loads(vrstica["podatki"])
    vrstica["podatki"]["odgovori"] = uredi_odgovore(vrstica["podatki"])
    return vrstica


def posodobi_vprasanje(motor, oznaka, podatki=None, status=None):
    with motor.begin() as povezava:
        if podatki is not None:
            olm = next((p["ime"] for p in podatki["odgovori"].values() if p.get("olm")), None)
            vrednost = "CAST(:podatki AS JSONB)" if je_postgres(motor) else ":podatki"
            povezava.execute(
                text("UPDATE vprasanja SET podatki = " + vrednost + ", olm = :olm WHERE id = :id"),
                {"id": oznaka, "podatki": json.dumps(podatki, ensure_ascii=False), "olm": olm},
            )
        if status is not None:
            povezava.execute(text("UPDATE vprasanja SET status = :status WHERE id = :id"), {"id": oznaka, "status": status})


def neznani_vprasanja(motor, vprasanje, omejitev=100):
    with motor.connect() as povezava:
        return povezava.execute(
            text("SELECT besedilo, stevilo, izvirno FROM neznani WHERE vprasanje = :vprasanje ORDER BY stevilo DESC LIMIT :omejitev"),
            {"vprasanje": vprasanje, "omejitev": omejitev},
        ).mappings().all()


def izbrisi_neznanega(motor, vprasanje, besedilo):
    with motor.begin() as povezava:
        povezava.execute(text("DELETE FROM neznani WHERE vprasanje = :vprasanje AND besedilo = :besedilo"), {"vprasanje": vprasanje, "besedilo": besedilo})


def pregled_vprasanj(motor):
    with motor.connect() as povezava:
        return povezava.execute(
            text("SELECT id, datum, mesto, besedilo, olm, status FROM vprasanja ORDER BY datum, mesto")
        ).mappings().all()


def preveri_povezavo(motor):
    with motor.connect() as povezava:
        return povezava.execute(text("SELECT 1")).scalar() == 1


def preberi_dnevne(motor):
    with motor.connect() as povezava:
        vrstice = povezava.execute(text("SELECT datum, vprasanja FROM dnevni")).fetchall()
    return {vrstica[0]: vrstica[1].split(",") for vrstica in vrstice}


def shrani_dnevne(motor, datum, id_vprasanj):
    with motor.begin() as povezava:
        povezava.execute(
            text("INSERT INTO dnevni (datum, vprasanja) VALUES (:datum, :vprasanja) ON CONFLICT (datum) DO NOTHING"),
            {"datum": datum, "vprasanja": ",".join(id_vprasanj)},
        )


def preberi_spust(motor, igralec, datum, vprasanje):
    with motor.connect() as povezava:
        return povezava.execute(
            text("SELECT zacetek, kljuc, ime, stopnja, tocke, koncano FROM spusti WHERE igralec = :igralec AND datum = :datum AND vprasanje = :vprasanje"),
            {"igralec": igralec, "datum": datum, "vprasanje": vprasanje},
        ).mappings().first()


def zacni_spust(motor, igralec, datum, vprasanje, zacetek):
    with motor.begin() as povezava:
        povezava.execute(
            text("INSERT INTO spusti (igralec, datum, vprasanje, zacetek) VALUES (:igralec, :datum, :vprasanje, :zacetek) ON CONFLICT (igralec, datum, vprasanje) DO NOTHING"),
            {"igralec": igralec, "datum": datum, "vprasanje": vprasanje, "zacetek": zacetek},
        )


def koncaj_spust(motor, igralec, datum, vprasanje, kljuc=None, ime=None, stopnja=None, tocke=0):
    with motor.begin() as povezava:
        povezava.execute(
            text("UPDATE spusti SET kljuc = :kljuc, ime = :ime, stopnja = :stopnja, tocke = :tocke, koncano = 1 WHERE igralec = :igralec AND datum = :datum AND vprasanje = :vprasanje AND koncano = 0"),
            {"igralec": igralec, "datum": datum, "vprasanje": vprasanje, "kljuc": kljuc, "ime": ime, "stopnja": stopnja, "tocke": tocke},
        )


def ponastavi_dan(motor, datum):
    with motor.begin() as povezava:
        povezava.execute(text("DELETE FROM dnevni WHERE datum = :datum"), {"datum": datum})


def dnevi_igralca(motor, igralec):
    with motor.connect() as povezava:
        vrstice = povezava.execute(
            text("SELECT DISTINCT datum FROM spusti WHERE igralec = :igralec AND koncano = 1"),
            {"igralec": igralec},
        ).fetchall()
    return sorted(vrstica[0] for vrstica in vrstice)


def preberi_dan_igralca(motor, igralec, datum):
    with motor.connect() as povezava:
        vrstice = povezava.execute(
            text("SELECT vprasanje, ime, stopnja, tocke FROM spusti WHERE igralec = :igralec AND datum = :datum AND koncano = 1"),
            {"igralec": igralec, "datum": datum},
        ).mappings().all()
    return {vrstica["vprasanje"]: vrstica for vrstica in vrstice}


def stetje_izbir(motor, vprasanje, pred_datumom=None):
    sql = "SELECT kljuc, COUNT(*) AS n FROM spusti WHERE vprasanje = :vprasanje AND kljuc IS NOT NULL"
    parametri = {"vprasanje": vprasanje}
    if pred_datumom is not None:
        sql = sql + " AND datum < :datum"
        parametri["datum"] = pred_datumom
    with motor.connect() as povezava:
        vrstice = povezava.execute(text(sql + " GROUP BY kljuc"), parametri).fetchall()
    return {vrstica[0]: vrstica[1] for vrstica in vrstice}


def odgovorov_vprasanja(motor, vprasanje, datum):
    with motor.connect() as povezava:
        vrstica = povezava.execute(
            text("SELECT COUNT(*) FROM spusti WHERE vprasanje = :vprasanje AND datum = :datum AND koncano = 1"),
            {"vprasanje": vprasanje, "datum": datum},
        ).fetchone()
    return vrstica[0]


def statistika_dneva(motor, datum, vprasanj=7):
    with motor.connect() as povezava:
        vrstice = povezava.execute(
            text("SELECT igralec, SUM(tocke) AS skupaj, SUM(koncano) AS koncanih FROM spusti WHERE datum = :datum GROUP BY igralec"),
            {"datum": datum},
        ).fetchall()
    koncani = [vrstica[1] for vrstica in vrstice if vrstica[2] >= vprasanj]
    if not koncani:
        return {"igralcev": 0, "povprecje_m": 0}
    return {"igralcev": len(koncani), "povprecje_m": round(sum(koncani) / len(koncani) * 10)}


def izbrisi_igralca(motor, igralec):
    with motor.begin() as povezava:
        return povezava.execute(text("DELETE FROM spusti WHERE igralec = :igralec"), {"igralec": igralec}).rowcount


def zabelezi_neznanega(motor, vprasanje, besedilo, izvirno=None):
    with motor.begin() as povezava:
        povezava.execute(
            text("INSERT INTO neznani (vprasanje, besedilo, stevilo, izvirno) VALUES (:vprasanje, :besedilo, 1, :izvirno) ON CONFLICT (vprasanje, besedilo) DO UPDATE SET stevilo = neznani.stevilo + 1, izvirno = COALESCE(neznani.izvirno, EXCLUDED.izvirno)"),
            {"vprasanje": vprasanje, "besedilo": besedilo, "izvirno": izvirno},
        )


def najpogostejsi_neznani(motor, omejitev=200, datum=None):
    sql = "SELECT vprasanje, besedilo, stevilo, izvirno FROM neznani"
    parametri = {"omejitev": omejitev}
    if datum:
        sql = sql + " WHERE vprasanje LIKE :predpona"
        parametri["predpona"] = datum + "-%"
    with motor.connect() as povezava:
        return povezava.execute(text(sql + " ORDER BY stevilo DESC LIMIT :omejitev"), parametri).mappings().all()
