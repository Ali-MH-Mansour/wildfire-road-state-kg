"""Third event, tweets read one by one (drafted with AI help, to be checked by the author). Same coding
rules as make_reading2.py: tweets only, visible text only. A cut place name is completed only when one
place of the area starts with the visible letters. A road open to residents
with an ID only counts as closed; left out is the lift of another fire (Crestline). -> reading-cranston.csv"""
import csv, datetime as D
F, B = "CA 74", "CA 243"; CS, MC, LH, PC = "Cranston Station", "Mountain Center", "Lake Hemet", "Pine Cove"; R = []
def a(t, road, f="", to="", at="", st="Closed", d="", cert="stated", ext=""):
    day, hm = t.split(); R.append([int(D.datetime(2018, 7, int(day), *map(int, hm.split(":")), tzinfo=D.timezone.utc).timestamp()), t, road, d, f, to, at, st, cert, ext])
a("25 19:08", F, MC, CS); a("25 19:57", F, CS, LH); a("25 19:57", B)
a("25 21:24", F); a("25 21:24", B, MC, PC); a("25 21:36", F); a("25 21:36", B); a("25 21:37", F)
a("25 22:07", F); a("25 22:47", F); a("25 22:47", B); a("25 23:11", F, CS, LH); a("25 23:40", F)
a("26 00:18", F, "Hemet", LH); a("26 00:18", B, "Banning"); a("26 00:47", F, CS, MC); a("26 00:47", B, MC, PC)
a("26 02:22", F, CS, LH); a("26 02:22", B, PC); a("26 15:54", F); a("26 16:09", F, at="Hemet"); a("26 18:39", F); a("26 22:40", F)
a("27 02:03", F); a("27 15:23", F); a("27 15:23", B); a("27 16:32", B, "Banning", MC); a("27 16:33", B, "Banning", MC)
a("28 14:44", F); a("28 14:44", B); a("29 17:24", F); a("29 18:34", F, "Borco Street", "Morris Ranch Road"); a("29 18:35", F, "Borco Street", "Morris Ranch Road")
a("29 18:41", F); a("29 18:41", B)
# "residents only" counts as closed (author, 25 Dec 2026): form C23
a("29 17:24", B)
R.sort(key=lambda r: r[0])
w = csv.writer(open("reading-cranston.csv", "w", newline="", encoding="utf-8")); w.writerow("ts,time_utc,road,direction,from,to,at,status,certainty,extent".split(",")); w.writerows(R); print(len(R), len({r[0] for r in R}))
