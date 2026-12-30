# Olmilijon: dnevni spust

Slovenska dnevna igra: vsak dan 7 vprašanj, enakih za vse igralce. Igralec vtipka odgovor in ugiba, dokler ne zadene veljavnega odgovora ali ne poteče 25 sekund. Redkejši veljaven odgovor prinese več točk, točke pomenijo globino spusta v kraško jamo (10 točk = 100 m, največ 7000 m).

Igra: https://olmilijon.online

Projekt pri predmetu Uvod v programiranje. Avtorji: Taj Vidmar Peternelj, Til Mušič in Gašper Nagode. 

## Stopnje

| Stopnja | Točke | Pomen |
|---|---|---|
| Vhod | 10 | najpogostejši odgovori |
| Kapnik | 30 | pogosti |
| Podzemna reka | 60 | manj pogosti |
| Brezno | 85 | redki (večina odgovorov) |
| Ena v olmilijon | 100 | natanko en odgovor na vprašanje: redek in najbolj zanimiv |

## Struktura

| Mapa | Vsebina |
|---|---|
| `app/` | logika igre v Pythonu in strežnik |
| `pipeline/` | priprava baze vprašanj: navodila za AI, preverjanje, prenos seznamov, objava |
| `data/` | vprašanja, uradni seznami (SURS, Wikidata, Wikipedija), tedenska osnutka |

### Logika igre (`app/`)

| Datoteka | Kaj dela |
|---|---|
| `main.py` | igra v terminalu |
| `matching.py` | prepoznavanje odgovora: normalizacija (šumniki, ločila), sinonimi, priimki, končnice, vrstni red besed, dolgi seznami, predlog pri tipkarski napaki. Pomagali s AI |
| `scoring.py` | stopnje, točke, globina |
| `rarity.py` | stopnje iz vrstnega reda odgovorov; znižanje stopnje, ko odgovor izbere velik delež igralcev |
| `daily.py` | izbor 7 vprašanj na dan |
| `niz.py` | niz zaporednih dni z odigrano igro |
| `podatki.py` | branje in pisanje JSON |
| `urejanje.py` | skrbniško urejanje odgovorov.|
| `baza.py` | baza (SQLite lokalno, PostgreSQL na strežniku).|
| `api.py` | spletni vmesnik (FastAPI), ki ga uporablja igra v brskalniku. Pomagali s AI |

### Priprava baze (`pipeline/`)

1. **Viri:** uradni seznami SURS (imena, priimki), poizvedbe Wikidata (SPARQL) in javni seznami (Wikipedija, Moja jezera).
2. **Vprašanja:** vsak teden AI po navodilih v `navodila_generiranje.md` pripravi 49 vprašanj (7 na dan) z razvrščenimi odgovori in poizvedbo Wikidata.
3. **Preverjanje:** `preveri_osnutek.py` preveri obliko, vir, število odgovorov, podvojitve in razporeditev po stopnjah.
4. **Seznami:** `prenesi_seznam_wikidata.py` prenese celoten seznam pravilnih odgovorov z alternativnimi imeni; `prenesi_seznam_surs.py` uradne sezname SURS.
5. **Objava:** `objavi_teden.py` vprašanja pošlje strežniku, ki jih shrani v bazo.
6. **Dopolnjevanje:** odgovore, ki jih igra ne prepozna, strežnik zabeleži; po `navodila_neznani.md` jih AI preveri in veljavne doda.

### Baza (PostgreSQL)

| Tabela | Vsebina |
|---|---|
| `vprasanja` | vprašanja po dnevih z vsemi odgovori (JSON) |
| `spusti` | vsak odgovor vsakega igralca (anonimni ID, odgovor, stopnja, točke) |
| `neznani` | odgovori, ki jih igra ni prepoznala |
| `dnevni` | zaklenjen izbor 7 vprašanj za vsak dan |

## Zagon

```bash
pip install -r requirements-dev.txt
```
```bash
python3 app/main.py
```
```bash
python3 app/main.py 2026-12-24
```
```bash
python3 -m pytest tests
```

Opomba: Vsa koda je bila napisano ročno, pri nekaterih zahtevnejših korakih, smo si morali pomagati s umetno inteligenco, kar je tudi napisano pri določenih datotekah v README.md.  
