STOPNJE = {
    "vhod": ("Vhod", 10),
    "kapnik": ("Kapnik", 30),
    "podzemna": ("Podzemna reka", 60),
    "brezno": ("Brezno", 85),
    "olm": ("Ena v olmilijon", 100),
}


def doloci_stopnjo(oznaka):
    return STOPNJE[oznaka]


def izracunaj_globino(tocke):
    return tocke * 10
