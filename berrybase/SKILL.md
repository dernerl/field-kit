---
name: berrybase
description: Produktsuche, Preis- und Verfügbarkeitscheck auf berrybase.de (deutscher Elektronik-/Maker-Shop, Raspberry Pi, Arduino, ESP32, Sensoren, Bauteile, Lötzubehör). Nutze diesen Skill IMMER wenn der User Teile für ein Elektronik-/Maker-/IoT-Projekt zusammenstellen will, nach Verfügbarkeit oder Preis eines Bauteils fragt, eine Einkaufsliste für ein Bastelprojekt braucht, oder explizit "berrybase" erwähnt — auch wenn der User nur "Raspberry Pi Zero verfügbar?" oder "was brauche ich für X" ohne den Shopnamen sagt. Deckt Recherche/Einkaufsliste ab (schnell, ohne Browser); das tatsächliche In-den-Warenkorb-Legen läuft separat über die claude-in-chrome Extension, siehe Abschnitt "Warenkorb füllen" unten.
---

# BerryBase Produktrecherche

BerryBase läuft auf Shopware 6 und rendert Such- und Produktseiten serverseitig.
Das bedeutet: Preise, Verfügbarkeit, Artikelnummer stecken direkt im HTML —
kein Login, kein API-Key, kein Browser nötig, um sie auszulesen.

## Werkzeug

`scripts/berrybase_search.py` — reines stdlib-Python (kein `pip install`, läuft
sofort). Zwei Modi:

```bash
python3 scripts/berrybase_search.py search "<suchbegriff>" [--page N] [--json]
python3 scripts/berrybase_search.py detail "<produkt-url>" [--json]
```

`search` liefert eine Trefferliste mit Name, Artikelnummer, Preis, Verfügbarkeit
und Link. `detail` liest die schema.org-JSON-LD-Daten einer einzelnen Produktseite
(robuster als CSS-Klassen, ändert sich nicht mit Theme-Updates) und gibt zusätzlich
den rohen Verfügbarkeitsstatus zurück (`InStock`, `LimitedAvailability`, `SoldOut`, …).

Nutze `--json` wenn du die Ausgabe weiterverarbeiten willst (z.B. mehrere Suchen
zu einer Einkaufsliste zusammenführen), sonst ist die Textausgabe direkt lesbar.

## Workflow für ein Elektronikprojekt

1. Leite aus der Projektbeschreibung des Users die Bauteilliste ab (z.B. "ESP32-Wetterstation"
   → ESP32 Board, BME280 Sensor, Breadboard, Jumper-Kabel, Gehäuse …).
2. Für jedes Teil: `search` mit einem naheliegenden Suchbegriff, ggf. mehrere Kandidaten
   vergleichen (Preis/Variante).
3. Stelle dem User eine kompakte Liste zusammen: Artikel, Preis, Verfügbarkeit (✅/❌), Link.
   Bei nicht verfügbaren Teilen: sag das explizit und schlage ggf. eine Alternative aus den
   Suchergebnissen vor, statt es zu verschweigen.
4. Frag, ob der User die Liste so übernehmen will, bevor du zum Warenkorb übergehst — er kennt
   sein Projekt besser als die Suchergebnisse es zeigen (Variante, Farbe, Menge).

## Warenkorb füllen — bewusst NICHT per Skript

`robots.txt` von berrybase.de disallowed `/checkout/`, `/widgets/` und `/account/` explizit —
genau die Endpunkte, über die Shopware Artikel per POST in den Warenkorb legt. Zusätzlich hängt
der Warenkorb an einer Server-Session-Cookie: selbst ein per curl/requests erzeugter Warenkorb
würde nicht automatisch im echten Chrome-Fenster des Users auftauchen, ohne Cookies manuell
zu übertragen — fehleranfällig und unnötig kompliziert.

Für den eigentlichen "in den Warenkorb legen"-Schritt daher: die `claude-in-chrome` Extension
verwenden (echte Browser-Session des Users) und dabei möglichst token-sparsam vorgehen:
- Direkt per `navigate` zur Produkt-URL aus der Recherche springen (nicht durch die Kategorie
  klicken).
- `find` nutzen, um den "In den Warenkorb"-Button zu lokalisieren, statt Screenshot-für-Screenshot
  vorzugehen.
- Nur bei Unklarheiten (z.B. Variantenauswahl) einen Screenshot zur Bestätigung machen.

Falls die Extension nicht verbunden ist: dem User kurz sagen, dass sie für diesen Schritt
gebraucht wird (claude.ai/chrome, danach Chrome neu starten), und in der Zwischenzeit die
recherchierte Liste mit Direktlinks als Zwischenergebnis liefern.

## Grenzen

- Varianten (z.B. Farbe, RAM-Ausbau) landen als separate Suchtreffer, nicht als Unteroptionen
  eines Produkts — bei Produkten mit vielen Varianten ggf. mehrere `search`-Aufrufe oder gezielt
  nach der Variante suchen.
- Für Mengenrabatte/Staffelpreise gibt das Skript nur den angezeigten Basispreis zurück.
- Rein lesend — keine Warenkorb-, Konto- oder Checkout-Aktionen.
