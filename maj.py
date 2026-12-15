import csv, re, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

SOURCE = "https://api.esportly.eu/functions/v1/calendrier/equipe/gentle-mates.ics"
FMT = "%Y%m%dT%H%M%SZ"

def lire_source():
    req = urllib.request.Request(SOURCE, headers={"User-Agent": "calendrier-m8"})
    texte = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
    # En cas de réponse anormale, on s'arrête : l'ancien calendrier reste en ligne
    if "BEGIN:VCALENDAR" not in texte or "END:VCALENDAR" not in texte:
        raise SystemExit("Source invalide")
    texte = texte.replace("\r\n", "\n").replace("\n ", "")
    return re.findall(r"BEGIN:VEVENT\n.*?\nEND:VEVENT", texte, re.S)

def champ(evenement, nom):
    m = re.search(rf"^{nom}[^:\n]*:(.*)$", evenement, re.M)
    return m.group(1) if m else ""

def propre(t):
    return t.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")

def defaire(t):
    return t.replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")

def enrichir(e):
    parties = [p.strip() for p in defaire(champ(e, "DESCRIPTION")).split(" · ")]
    jeu = parties[0]
    competition = " · ".join(parties[1:])
    if not jeu:
        return e
    titre = f"{jeu} | {defaire(champ(e, 'SUMMARY'))}"
    e = re.sub(r"^SUMMARY[^:\n]*:.*$", lambda m: "SUMMARY:" + propre(titre), e, flags=re.M)
    e = re.sub(r"^LOCATION[^:\n]*:.*\n?", "", e, flags=re.M)
    if competition:
        e = e.replace("\nEND:VEVENT", "\nLOCATION:" + propre(competition) + "\nEND:VEVENT")
    return e

def deja_present(adversaire, debut, evenements):
    for e in evenements:
        try:
            d = datetime.strptime(champ(e, "DTSTART"), FMT).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if adversaire.lower() in champ(e, "SUMMARY").lower() and abs(d - debut) < timedelta(hours=12):
            return True
    return False

evenements = lire_source()
total_auto = len(evenements)
automatiques = list(evenements)
evenements = [enrichir(e) for e in evenements]
maintenant = datetime.now(timezone.utc).strftime(FMT)

with open("manuels.csv", encoding="utf-8") as f:
    for m in csv.DictReader(f):
        debut = datetime.strptime(m["date_heure_paris"], "%Y-%m-%d %H:%M")
        debut = debut.replace(tzinfo=ZoneInfo("Europe/Paris")).astimezone(timezone.utc)
        if deja_present(m["adversaire"], debut, automatiques):
            continue
        jeu, _, competition = m["competition"].partition(" · ")
        titre = f"{jeu} | Gentle Mates – {m['adversaire']}"
        evenements.append("\n".join([
            "BEGIN:VEVENT",
            f"UID:{m['id']}@calendrier-m8",
            f"DTSTAMP:{maintenant}",
            f"DTSTART:{debut.strftime(FMT)}",
            f"DTEND:{(debut + timedelta(hours=2)).strftime(FMT)}",
            f"SUMMARY:{propre(titre)}",
            f"LOCATION:{propre(competition)}",
            f"DESCRIPTION:{propre(m['competition'])} (ajout manuel)",
            "END:VEVENT"]))

lignes = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//calendrier-m8//FR",
          "X-WR-CALNAME:Gentle Mates M8", "X-WR-TIMEZONE:Europe/Paris",
          "REFRESH-INTERVAL;VALUE=DURATION:PT3H", "X-PUBLISHED-TTL:PT3H"]
lignes += "\n".join(evenements).split("\n") + ["END:VCALENDAR"]
Path("public").mkdir(exist_ok=True)
Path("public/calendrier.ics").write_bytes(("\r\n".join(lignes) + "\r\n").encode("utf-8"))
print(f"{total_auto} matchs automatiques, {len(evenements) - total_auto} manuels")
