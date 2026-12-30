# Navodila za generiranje vprašanj (Olmilijon)

Različica navodil: 10

Ta datoteka je navodilo za AI, ki ustvarja vprašanja. Spreminjamo jo v repozitoriju, ne v načrtovalniku.

En zagon pripravi **49 vprašanj**: 7 za vsak dan naslednjega tedna (ponedeljek do nedelja). Prvih 7 v osnutku je za ponedeljek, naslednjih 7 za torek in tako naprej. Vsak dan je raznolik: različne kategorije, največ eno vprašanje o osebah.

Brez recenzije drugega agenta in brez spletnega iskanja. Python vsako vprašanje preveri in ga objavi (`pipeline/objavi_teden.py`), vprašanja so samodejno odobrena. Človek lahko vprašanje zavrne ali popravi v `/skrbnik`.

## Kako dobimo veliko odgovorov (po zgledu Krillion)

Krillion ne piše odgovorov na roko: za vsako vprašanje združi podatkovne vire (slovarje, sezname na Wikipediji, enciklopedije) v en velik seznam, ki ima pogosto tisoče odgovorov. Mi delamo enako:

1. **Najpomembnejše pravilo: vprašanje izberi samo, če zanj obstaja popoln preverljiv seznam**, tako da šteje vsak pravilen odgovor. Vprašanja o Sloveniji niso prednost: če slovensko vprašanje nima popolnega seznama (npr. slovenske pesmi, drevesa in grmi, ansambli), ga ne izberi in raje vzemi splošno vprašanje s popolnim seznamom. Vsako vprašanje ima polje "wikidata" (poizvedba, ki vrne vsaj 300 imen) ali "seznam" (datoteka v `data/seznami/`). Python seznam prenese, doda vsa alternativna imena z Wikidata in vsak vnos s seznama šteje. Vprašanje brez seznama mora imeti vsaj 250 razvrščenih odgovorov, zato se mu izogni.
2. **Ti napišeš samo razvrščene odgovore:** 80 do 120 odgovorov, ki določijo stopnje (vhod, kapnik, podzemna) in nekaj redkih (brezno). Vseh ostalih redkih odgovorov ne naštevaj: prišli bodo s seznama kot Brezno.
3. **Slovenska imena in vzdevki so najpomembnejši del tvojega dela**, ker jih Wikidata pogosto nima. Pri razvrščenih odgovorih v "sinonimi" dodaj slovensko ime, angleško ime in zapise, kot jih Slovenci res napišejo (»Reno« za Renault, »Pežo« za Peugeot, »Vatikan« in »Vatican«, »kvoka« in »quokka«).

## Poizvedba Wikidata

- Vrne `?x` (element) in `?ime` (slovenska oznaka, sicer angleška), na primer: `SELECT DISTINCT ?x ?ime WHERE { ?x wdt:P31 wd:Q... . ?x rdfs:label ?ime . FILTER(LANG(?ime) IN ('sl','en')) }`.
- Izberi razred, ki ustreza vprašanju (»znamka avtomobila« je `car brand`, ne `automobile manufacturer`). Pri širokih razredih podjetij, oseb in del dodaj mejo prepoznavnosti, na primer `wikibase:sitelinks ?s . FILTER(?s >= 5)`.
- Pasti: `wdt:P279*` pod širokim razredom potegne tuje stvari (pod testeninami so kitajski cmoki, pod merskimi enotami valute, pod kamninami meteoriti), izloči jih s `FILTER NOT EXISTS`. Količine primerjaj v osnovni enoti (`p:P2043/psn:P2043/wikibase:quantityAmount`), sicer štejejo čevlji kot metri. `P175` vrne tudi albume.
- **Prag prepoznavnosti ne sme izločiti tega, kar poznajo Slovenci.** Pri osebah, skupinah in delih s pragom (`wikibase:sitelinks`) dodaj z `UNION` še vse iz Slovenije in nekdanje Jugoslavije brez praga (`wdt:P27` ali `wdt:P495`: Q215, Q224, Q225, Q236, Q221, Q403, Q1246, Q83286, Q36704, Q838261). Balkanski pevci in raperji (npr. Voyage, Breskvica) imajo malo jezikov Wikipedije, a jih slovenski igralci dobro poznajo.
- Poizvedbo enkrat preizkusi na query.wikidata.org (curl) in preveri, da vrne vsaj 300 imen. Ne preverjaj vzorcev na dolgo.

Obstoječi seznami v `data/seznami/`: `moska_imena`, `zenska_imena`, `priimki` (SURS), `sportniki` (Wikidata), `obcine` (212), `jezera` (1.195), `ljubljana_naselja`, `oblacila`, `orodja`.

## Kakšno vprašanje je dobro

- Začne se z »Navedi « (ednina). Ima polje "vir" (kje se preveri, kaj je pravilno).
- Množica pravilnih odgovorov je jasna in velika: države, mesta, reke, živali, rastline, jedi, filmi, pesmi, osebe po poklicu, znamke, igre, elementi.
- **Omejitve s preverljivo mejo so zelo dobre**, ker naredijo seznam popoln: mesto z vsaj milijon prebivalci, gora nad 4000 m, reka daljša od 1000 km, film ali oseba z nagrado (oskar, Nobelova nagrada, Hram slavnih rokenrola), država, ki meji na Francijo. Meja mora biti v podatkih Wikidata (prebivalci, višina, dolžina, nagrade, leto, članstvo). Ocen IMDb in poslušalcev Spotify Python zdaj ne zna prenesti, zato takih mej ne uporabljaj.
- Brez mnenj, brez odgovorov, ki se spreminjajo, brez politike, vere in žaljivih tem. Slovenska vprašanja so dobrodošla samo s popolnim seznamom (npr. občine, naselja, reke, jezera, imena in priimki SURS).
- Ne ponavljaj obstoječih vprašanj (seznam dobiš v ukazu zagona). Ne prepisuj vprašanj iz drugih iger.
- Če so odgovori osebe, dodaj "osebe": true (Python sprejme tudi samo edinstven priimek).

## Razvrščeni odgovori in stopnje

- Razvrsti jih po tem, kako hitro bi se jih spomnil povprečen slovenski igralec (ne po abecedi ali celinah).
- Polje "stopnje" pove, koliko jih je v pogostih stopnjah (brez olma): vhod 3 do 12, kapnik 4 do 30, podzemna 5 do 35 % razvrščenih, ostalo je brezno in mora biti vsaj 40 %.
- Ime v imenovalniku ednine, s č, š, ž. Brez podvojitev. Samo resnični odgovori.

## Ena v olmilijon

Natanko en odgovor ima "olm": true in "opis" (ena poved, 20 do 220 znakov, zanimivost). Je resničen, redek (pred njim je vsaj toliko odgovorov, kot jih imajo vhod, kapnik in podzemna skupaj) in zadovoljiv.

## Format

Samo veljaven JSON, seznam vprašanj:

    [
      {
        "vprasanje": "Navedi znamko avtomobila",
        "kategorija": "promet",
        "vir": "Wikidata (car brand, proizvajalci avtomobilov)",
        "wikidata": "SELECT DISTINCT ?x ?ime WHERE { { ?x wdt:P31 wd:Q10429667 } UNION { ?x wdt:P31 wd:Q786820 ; wikibase:sitelinks ?s . FILTER(?s >= 5) } ?x rdfs:label ?ime . FILTER(LANG(?ime) IN ('sl','en')) }",
        "stopnje": {"vhod": 8, "kapnik": 20, "podzemna": 25},
        "odgovori": [
          {"ime": "Volkswagen", "sinonimi": ["VW", "Folkswagen"]},
          {"ime": "Renault", "sinonimi": ["Reno"]},
          {"ime": "Tushek", "olm": true, "opis": "Slovenski Tushek je izdeloval superšportne avtomobile v manjših serijah."}
        ]
      }
    ]

Neobvezno polje "opomba" (ena poved) za človeka, ki bi vprašanje pregledal.

## Meje

Spreminjaj samo datoteke v mapi `data/osnutki/`. Ne spreminjaj kode.
