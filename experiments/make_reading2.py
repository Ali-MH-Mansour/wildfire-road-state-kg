"""Second event, tweets read by hand (drafted with AI help, to be checked by the author).
Every tweet of the stream that names a reference road and its status; connectors, truck routes
and announcements of future openings are left out. Only the visible (truncated) text is used.
Format: time | road | direction | from | to | at | status | certainty ; extent "whole" = the text
speaks of the whole road. Writes reading-saddleridge.csv."""
import csv, datetime as D
F, S, N, B = "CA 118", "I-5", "I-210", "I-405"; C = "Calgrove Boulevard"; R = []
def a(t, road, st="Closed", d="", f="", to="", at="", cert="stated", ext=""):
    day, hm = t.split(); ts = int(D.datetime(2019, 10, int(day), *map(int, hm.split(":")), tzinfo=D.timezone.utc).timestamp())
    R.append([ts, t, road, d, f, to, at, st, cert, ext])
a("11 04:47", N, cert="hedged")
for t in ("04:50", "04:51", "04:53"): a("11 " + t, N)
a("11 04:57", N, at="Yarnell Street")
for t in ("05:30", "05:34"): a("11 " + t, N)
a("11 05:44", N, f=F, to=S); a("11 06:07", N, at=S); a("11 06:07", S, at=N)
for t in ("06:25", "06:31"): a("11 " + t, N)
a("11 06:55", S, d="NB"); a("11 07:08", S); a("11 07:18", S, d="NB")
for r in (S, N, F): a("11 07:27", r)
a("11 07:44", N, at=S); a("11 07:51", S); a("11 07:51", N); a("11 08:03", N)
a("11 09:55", S, f="Roxford Street", to=C); a("11 10:08", S); a("11 10:08", "The Old Road")
a("11 10:28", S); a("11 10:28", "CA 14"); a("11 11:01", S, d="SB", at=F); a("11 12:14", S); a("11 12:19", N, at=F); a("11 12:40", S)
for r in (S, N, "CA 14"): a("11 13:03", r)
a("11 13:14", F, at="Balboa Boulevard"); a("11 13:32", F, d="EB", at="Kuehner Drive"); a("11 13:34", F, d="EB", at="Kuehner Drive")
a("11 13:40", F, f="De Soto Avenue", to="Reseda Boulevard"); a("11 13:43", S, f="Roxford Street", to=C); a("11 13:50", S)
a("11 14:05", F, f="Kuehner Drive", to=N); a("11 14:13", F, f="Kuehner Drive", to=N); a("11 14:27", S)
a("11 14:39", F, d="WB", at="Balboa Boulevard"); a("11 14:39", F, d="EB", at="Kuehner Drive"); a("11 14:51", B, cert="hedged"); a("11 14:56", S)
a("11 15:00", "The Old Road", at="Pico Canyon Road"); a("11 15:26", N)
a("11 15:37", S, d="SB", at=C); a("11 15:37", S, d="NB", at=F); a("11 15:37", "CA 14", d="NB", at="Newhall Avenue"); a("11 15:37", N, d="WB", at=F); a("11 15:37", F, d="WB", at="Balboa Boulevard")
a("11 15:46", "CA 14", d="SB"); a("11 15:56", S); a("11 15:56", N)
def lst(t): a(t, S, d="SB", at=C); a(t, S, d="NB", at=F); a(t, "CA 14", d="SB", at="Newhall Avenue"); a(t, N, d="WB", at=F); a(t, B, d="NB", at=F)
lst("11 16:11")
for r in (N, S, B, "CA 14"): a("11 16:12", r)
a("11 16:14", F, d="EB"); a("11 16:26", S); a("11 16:26", N)
a("11 18:09", F, "Open", ext="whole"); a("11 18:13", F, "Open", ext="whole"); a("11 18:15", S); a("11 18:15", N); lst("11 18:22")
a("11 18:45", S, d="NB"); a("11 18:51", S)
for t in ("19:43", "19:45", "19:59"): a("11 " + t, S)
for r in (N, "CA 14", S): a("11 20:59", r)
a("11 21:25", S); a("11 22:28", S, "Open", d="SB", f=C, to=B); a("11 22:29", S, "Open", d="SB"); a("11 22:31", S, "Open", d="SB")
a("12 00:27", S, d="NB", f=F, to=C); a("12 00:27", S, "Open", d="SB"); a("12 00:35", S, d="NB"); a("12 00:35", "CA 14", d="NB")
a("12 01:26", "CA 14", d="SB", at="Newhall Avenue"); a("12 01:26", N, d="WB", at=F); a("12 01:26", N, d="EB", at=S); a("12 01:26", B, d="NB", at=F)
a("12 02:04", S, "Open", ext="whole"); a("12 02:04", B, "Open", d="NB", at=F)
a("12 04:51", S, "Open", ext="whole"); a("12 04:51", "CA 14", "Open", ext="whole"); a("12 08:28", S, cert="hedged")
# added after the differences with the second annotator were resolved by the author (25 Dec 2026): forms S23, S31, S72
a("11 08:58", S, cert="inferred"); a("11 12:59", F, d="WB", at="Balboa Boulevard", cert="hedged"); a("11 22:34", S, "Open", d="SB")
R.sort(key=lambda r: r[0])
w = csv.writer(open("reading-saddleridge.csv", "w", newline="", encoding="utf-8")); w.writerow("ts,time_utc,road,direction,from,to,at,status,certainty,extent".split(",")); w.writerows(R); print(len(R), len({r[0] for r in R}))
