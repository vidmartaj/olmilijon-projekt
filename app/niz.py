import datetime


def izracunaj_niz(dnevi, danes):
    odigrani = {datetime.date.fromisoformat(dan) for dan in dnevi}
    najdaljsi = 0
    tekoci = 0
    prejsnji = None
    for dan in sorted(odigrani):
        if prejsnji is not None and dan - prejsnji == datetime.timedelta(days=1):
            tekoci = tekoci + 1
        else:
            tekoci = 1
        najdaljsi = max(najdaljsi, tekoci)
        prejsnji = dan
    zacetek = danes if danes in odigrani else danes - datetime.timedelta(days=1)
    trenutni = 0
    while zacetek in odigrani:
        trenutni = trenutni + 1
        zacetek = zacetek - datetime.timedelta(days=1)
    return {"trenutni": trenutni, "najdaljsi": najdaljsi, "danes": danes in odigrani}
