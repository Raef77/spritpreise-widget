# Spritpreise von tankbillig.ch lesen (siehe README)
"""Liest die Spritpreise (Bleifrei 95, Bleifrei 98, Diesel) von tankbillig.ch
fuer ausgewaehlte Orte und schreibt eine kompakte JSON-Datei.

Aufruf: python scrape.py <ausgabedatei>
Endet mit Fehlercode 1, wenn keine Tankstelle gelesen werden konnte.
Dann bleibt die zuletzt veroeffentlichte Datei bestehen.
"""
import datetime
import json
import sys
import time
import unicodedata
import urllib.request
from zoneinfo import ZoneInfo

ZURICH = ZoneInfo("Europe/Zurich")

TOWNS = [
	"Solothurn",
	"Derendingen",
	"Subingen",
	"Biberist",
	"Kriegstetten",
	"Herzogenbuchsee",
	"Wangen an der Aare",
]

CENTERS = [
	(47.2085, 7.5375),
	(47.1900, 7.5800),
	(47.1740, 7.5980),
	(47.1880, 7.7060),
	(47.2330, 7.6550),
]

URL = "https://tankbillig.ch/index.php?long={lon}&lat={lat}&treibstoff=super-e10"
USER_AGENT = "spritpreise-widget/1.0 (+https://github.com/Raef77/spritpreise-widget)"
FUELS = {"super95": "p95", "super98": "p98", "diesel": "diesel"}

def norm(text):
	text = unicodedata.normalize("NFKD", text or "")
	text = "".join(c for c in text if not unicodedata.combining(c))
	return " ".join(text.lower().replace(".", " ").split())

TOWN_KEYS = {norm(t): t for t in TOWNS}

def extract_results(html):
	"""Schneidet das JSON-Array 'results = [...]' aus dem Seitenquelltext."""
	start = html.find("results = [")
	if start < 0:
		raise ValueError("results-Array nicht gefunden")
	i = start + len("results = ")
	depth, in_str, esc = 0, False, False
	for j in range(i, len(html)):
		c = html[j]
		if in_str:
			if esc:
				esc = False
			elif c == "\\":
				esc = True
			elif c == '"':
				in_str = False
			continue
		if c == '"':
			in_str = True
		elif c == "[":
			depth += 1
		elif c == "]":
			depth -= 1
			if depth == 0:
				return json.loads(html[i:j + 1])
	raise ValueError("results-Array nicht abgeschlossen")

def fetch(lat, lon):
	req = urllib.request.Request(URL.format(lat=lat, lon=lon), headers={"User-Agent": USER_AGENT})
	with urllib.request.urlopen(req, timeout=30) as resp:
		return resp.read().decode("utf-8", "replace")

def to_price(entry):
	if not entry or entry.get("equalHigher"):
		return None, None
	try:
		value = round(float(entry.get("amount") or entry.get("price")), 3)
	except (TypeError, ValueError):
		return None, None
	if not 0.5 < value < 5:
		return None, None
	t = entry.get("reporttime") or entry.get("validtime")
	try:
		local = datetime.datetime.strptime(t, "%Y-%m-%d %H:%M:%S").replace(tzinfo=ZURICH)
		return value, local.isoformat()
	except (TypeError, ValueError):
		return value, None

def build(raw_lists):
	stations = {}
	for results in raw_lists:
		for s in results:
			if s.get("ad"):
				continue
			town = TOWN_KEYS.get(norm(s.get("city")))
			if not town:
				continue
			item = {
				"name": " ".join((s.get("gasStationName") or "").split()),
				"brand": s.get("brand") or "",
				"address": " ".join((s.get("address") or "").split()),
				"town": town,
				"lat": float(s.get("latitude") or 0),
				"lon": float(s.get("longitude") or 0),
			}
			newest = ""
			prices = s.get("prices") or {}
			for key, short in FUELS.items():
				value, t = to_price(prices.get(key))
				item[short] = value
				item["t_" + short] = t
				newest = max(newest, t or "")
			if all(item[v] is None for v in FUELS.values()):
				continue
			key = (town, norm(item["address"]))
			old = stations.get(key)
			if old is None or newest > old[0]:
				stations[key] = (newest, item)
	items = [v[1] for v in stations.values()]
	items.sort(key=lambda x: (TOWNS.index(x["town"]), x["name"]))
	return items

def main():
	out = sys.argv[1] if len(sys.argv) > 1 else "preise.json"
	raw, errors = [], []
	for lat, lon in CENTERS:
		try:
			raw.append(extract_results(fetch(lat, lon)))
		except Exception as exc:
			errors.append(f"{lat},{lon}: {exc}")
		time.sleep(2)
	stations = build(raw)
	for e in errors:
		print("Fehler:", e, file=sys.stderr)
	if not stations:
		print("Keine Tankstellen gelesen, Datei wird nicht ueberschrieben.", file=sys.stderr)
		sys.exit(1)
	data = {
		"updated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
		"source": "tankbillig.ch",
		"towns": TOWNS,
		"stations": stations,
	}
	with open(out, "w", encoding="utf-8") as fh:
		json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
	print(f"{len(stations)} Tankstellen geschrieben nach {out}")

if __name__ == "__main__":
	main()
