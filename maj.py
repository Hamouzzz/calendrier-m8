import csv, re, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

# (adresse, jeu imposé ou None, obligatoire ?, mot à trouver dans le titre ou None, équipe)
SOURCES = [
    ("https://api.esportly.eu/functions/v1/calendrier/equipe/gentle-mates.ics", None, True, None, "Gentle Mates"),
    ("https://www.vlr.gg/team/ical/12694", "VALORANT", False, None, "Gentle Mates"),
    ("https://www.vlr.gg/team/ical/21093", "VALORANT GC", False, None, "Gentle Mates"),
    ("https://codmunity.gg/api/public/cdl-calendar", "Call of Duty", False, "Gentle Mates|Gentle Green|Gentle Pink", "Gentle Mates"),
    ("https://pub.fotmob.com/prod/pub/api/v2/calendar/team/8633.ics", "Football", False, None, "Real Madrid"),
    ("https://pub.fotmob.com/prod/pub/api/v2/calendar/team/6262.ics", "Football", False, None, "Maroc"),
    ("https://smartcalendars.ai/cal/625c8927fe035151ba699245dd871d143785c438ca57069495a7be540c62478a.ics", "NFL", False, None, "Chicago Bears"),
]
FMT = "%Y%m%dT%H%M%SZ"

def lire(url, obligatoire):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "calendrier-m8 (usage personnel)"})
        texte = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
        if "BEGIN:VCALENDAR" not in texte or "END:VCALENDAR" not in texte:
            raise ValueError("réponse invalide")
    except Exception as err:
        if obligatoire:  # on s'arrête : l'ancien calendrier reste en ligne
            raise SystemExit(f"Source obligatoire en échec : {err}")
        print(f"Source ignorée ({url}) : {err}")
        return []
    texte = texte.replace("\r\n", "\n").replace("\n ", "")
    return re.findall(r"BEGIN:VEVENT\n.*?\nEND:VEVENT", texte, re.S)

def champ(e, nom):
    m = re.search(rf"^{nom}[^:\n]*:(.*)$", e, re.M)
    return m.group(1) if m else ""

def propre(t):
    return t.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")

def defaire(t):
    return t.replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")

def remplacer(e, nom, valeur):
    e = re.sub(rf"^{nom}[^:\n]*:.*\n?", "", e, flags=re.M)
    return e.replace("\nEND:VEVENT", f"\n{nom}:{propre(valeur)}\nEND:VEVENT") if valeur else e

def enrichir(e, jeu_impose):
    """Titre = 'Jeu | match' ; lieu = compétition."""
    if jeu_impose:
        jeu = jeu_impose
        premiere = defaire(champ(e, "DESCRIPTION")).split("\\n")[0].strip()
        competition = "" if premiere.startswith("http") else premiere
    else:
        parties = [p.strip() for p in defaire(champ(e, "DESCRIPTION")).split(" · ")]
        jeu, competition = parties[0], " · ".join(parties[1:])
    if not jeu:
        return e
    titre = defaire(champ(e, "SUMMARY"))
    titre = re.sub(r"^CDL: ", "", titre)
    if not titre.startswith(jeu + " |"):
        titre = f"{jeu} | {titre}"
    e = remplacer(e, "SUMMARY", titre)
    if competition:
        e = remplacer(e, "LOCATION", competition)
    return e

def prefixer(e, jeu):
    """Pour le sport : on ajoute seulement 'Football | ' ou 'NFL | ' au titre."""
    titre = defaire(champ(e, "SUMMARY"))
    if not titre.startswith(jeu + " |"):
        titre = f"{jeu} | {titre}"
    return remplacer(e, "SUMMARY", titre)

def debut(e):
    try:
        return datetime.strptime(champ(e, "DTSTART"), FMT).replace(tzinfo=timezone.utc)
    except ValueError:
        return None

def jeu_de(e):
    return champ(e, "SUMMARY").split(" |")[0]

def doublon(e, existants):
    d = debut(e)
    return d is not None and any(
        jeu_de(x) == jeu_de(e) and debut(x) and abs(debut(x) - d) < timedelta(hours=3)
        for x in existants)

evenements, bilan = [], []
for url, jeu, obligatoire, filtre, equipe in SOURCES:
    ajoutes = 0
    avant = list(evenements)
    for e in lire(url, obligatoire):
        titre_brut = champ(e, "SUMMARY").lower()
        if filtre and not any(mot.lower() in titre_brut for mot in filtre.split("|")):
            continue
        jeu_e = jeu
        if jeu == "Call of Duty" and ("gentle green" in titre_brut or "gentle pink" in titre_brut):
            jeu_e = "Call of Duty Challengers"
        if equipe == "Gentle Mates":
            e = enrichir(e, jeu_e)
        else:
            e = prefixer(e, jeu_e)
        e = remplacer(e, "X-M8-EQUIPE", equipe)
        if equipe == "Gentle Mates" and doublon(e, avant):
            continue
        evenements.append(e)
        ajoutes += 1
    bilan.append(f"{ajoutes} {equipe} ({url.split('/')[2] if '//' in url else 'lien manquant'})")

maintenant = datetime.now(timezone.utc).strftime(FMT)
manuels = 0
with open("manuels.csv", encoding="utf-8") as f:
    for m in csv.DictReader(f):
        d = datetime.strptime(m["date_heure_paris"], "%Y-%m-%d %H:%M")
        d = d.replace(tzinfo=ZoneInfo("Europe/Paris")).astimezone(timezone.utc)
        jeu, _, competition = m["competition"].partition(" · ")
        e = "\n".join([
            "BEGIN:VEVENT",
            f"UID:{m['id']}@calendrier-m8",
            f"DTSTAMP:{maintenant}",
            f"DTSTART:{d.strftime(FMT)}",
            f"DTEND:{(d + timedelta(hours=2)).strftime(FMT)}",
            f"SUMMARY:{propre(f'{jeu} | Gentle Mates – ' + m['adversaire'])}",
            f"LOCATION:{propre(competition)}",
            f"DESCRIPTION:{propre(m['competition'])} (ajout manuel)",
            "X-M8-EQUIPE:Gentle Mates",
            "END:VEVENT"])
        if not doublon(e, evenements):
            evenements.append(e)
            manuels += 1

tournois = 0
if Path("tournois.csv").exists():
    with open("tournois.csv", encoding="utf-8") as f:
        for t in csv.DictReader(f):
            fin = datetime.strptime(t["fin"], "%Y-%m-%d") + timedelta(days=1)
            evenements.append("\n".join([
                "BEGIN:VEVENT",
                f"UID:{t['id']}@calendrier-m8",
                f"DTSTAMP:{maintenant}",
                f"DTSTART;VALUE=DATE:{t['debut'].replace('-', '')}",
                f"DTEND;VALUE=DATE:{fin.strftime('%Y%m%d')}",
                f"SUMMARY:{propre(t['jeu'] + ' | ' + t['titre'])}",
                f"LOCATION:{propre(t['competition'])}",
                "TRANSP:TRANSPARENT",
                "X-M8-EQUIPE:Gentle Mates",
                "END:VEVENT"]))
            tournois += 1

lignes = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//calendrier-m8//FR",
          "X-WR-CALNAME:Gentle Mates M8", "X-WR-TIMEZONE:Europe/Paris",
          "REFRESH-INTERVAL;VALUE=DURATION:PT3H", "X-PUBLISHED-TTL:PT3H"]
lignes += "\n".join(evenements).split("\n") + ["END:VCALENDAR"]
Path("public").mkdir(exist_ok=True)
Path("public/calendrier.ics").write_bytes(("\r\n".join(lignes) + "\r\n").encode("utf-8"))
print(" ; ".join(bilan) + f" ; {manuels} manuel(s) ; {tournois} tournoi(s)")
