# goldbot mit MetaTrader 5 einrichten und laufen lassen

Vollständige Schritt-für-Schritt-Anleitung: von null auf einen laufenden
Bot, der gegen echte MT5-Kurse Paper-Trading macht (empfohlener
Startpunkt) oder echte Orders platziert (erst danach).

> **Risikohinweis:** Automatisiertes Trading, insbesondere Scalping,
> kann zu schnellen und erheblichen Verlusten führen. Diese Anleitung
> führt dich zu einem lauffähigen Setup, ist aber keine Anlageberatung
> und keine Gewinngarantie. Überspringe keinen der Prüfschritte.

## 0. Voraussetzungen

- **Windows** (oder Wine unter Linux/Mac) — das `MetaTrader5`-Python-Paket
  funktioniert nur dort, weil es mit dem lokalen MT5-Terminal kommuniziert.
- **Python 3.10+**
- Ein **MT5-Handelskonto** bei einem Broker, der Gold (XAUUSD) anbietet.
  Fang mit einem **Demokonto** an, nicht mit echtem Geld.
- Das **MT5-Terminal deines Brokers** (Download meist direkt auf der
  Broker-Website, oder das generische Terminal von metatrader5.com).

## 1. MT5-Terminal installieren und einloggen

1. Terminal installieren, starten.
2. Mit deinen Demokonto-Zugangsdaten einloggen (Datei → Konto anmelden,
   oder beim ersten Start).
3. Sicherstellen, dass in der Symbolliste (Market Watch, meist links)
   ein Gold-Symbol auftaucht. Der genaue Name variiert je nach Broker:
   `XAUUSD`, `XAUUSD.m`, `XAUUSDm`, `GOLD#`, `GOLD.spot` u. Ä. Merke dir
   den exakten Namen — er wird gleich gebraucht.

## 2. Projekt vorbereiten

In PowerShell (Startmenü → „PowerShell"), im Ordner, in dem das Projekt
liegen soll:

```powershell
git clone https://github.com/cicolino13/clodetestproject.git
cd clodetestproject
git checkout claude/gold-trading-bot-auto-0jz0y8

python -m venv .venv
.venv\Scripts\activate

pip install -r requirements-dev.txt
pip install MetaTrader5
```

(Auf Linux/Mac/Wine stattdessen `source .venv/bin/activate` zum
Aktivieren verwenden.)

`git` und `python` müssen vorher installiert sein (git-scm.com bzw.
python.org — bei der Python-Installation „Add python.exe to PATH"
ankreuzen), sonst meldet PowerShell den Befehl als unbekannt.

## 3. Konfiguration anlegen

```powershell
copy config\config.example.yaml config\config.yaml
```

`config/config.yaml` öffnen (z. B. `notepad config\config.yaml`) und
mindestens anpassen:

```yaml
strategy:
  symbol: XAUUSD   # <- exakter Symbolname aus Schritt 1

broker:
  kind: paper      # bleibt erstmal auf "paper" -- siehe Schritt 6
```

Zugangsdaten kommen **nicht** in diese Datei, sondern als
Umgebungsvariablen (weglassen, wenn du im Terminal schon eingeloggt
bist — dann nutzt goldbot einfach die laufende Sitzung). In derselben
PowerShell-Sitzung, in der du gleich die Skripte startest:

```powershell
$env:MT5_LOGIN = "12345678"
$env:MT5_PASSWORD = "dein-passwort"
$env:MT5_SERVER = "BrokerName-Demo"
# nur falls das Terminal nicht automatisch gefunden wird:
$env:MT5_TERMINAL_PATH = "C:\Program Files\MetaTrader 5\terminal64.exe"
```

Diese Variablen gelten nur für das aktuelle PowerShell-Fenster — nach
dem Schließen musst du sie beim nächsten Mal neu setzen (oder dauerhaft
über die Windows-Systemeinstellungen "Umgebungsvariablen" hinterlegen).

## 4. Verbindung prüfen (platziert keine Orders)

```powershell
python scripts/check_mt5_connection.py --config config/config.yaml
```

Erwartete Ausgabe u. a.:

```
OK: connected as account #12345678 on BrokerName-Demo
OK: 'XAUUSD' found (visible=True)
  trade_contract_size=100.0
  risk.contract_size in config matches the broker. Good.
  supported filling modes: ['IOC']
All checks passed. No orders were placed.
```

**Typische Probleme und Lösungen:**

| Meldung | Ursache | Lösung |
|---|---|---|
| `FAILED: mt5.initialize()` | Terminal läuft nicht / falsche Zugangsdaten | Terminal starten, Login/Server prüfen |
| `NOT FOUND: 'XAUUSD' doesn't exist` | Broker nutzt anderen Symbolnamen | Aus der ausgegebenen Kandidatenliste den echten Namen in `config.yaml` übernehmen |
| `WARNING: risk.contract_size ... != ...` | Konto-Kontraktgröße weicht von 100 ab | `risk.contract_size` in `config.yaml` auf den angezeigten Wert setzen — sonst sind alle Positionsgrößen falsch |

Diesen Schritt so oft wiederholen, bis alles grün ist, bevor du weitermachst.

## 5. (Optional, empfohlen) Strategie mit echten Daten kalibrieren

```powershell
python scripts/fetch_yahoo_data.py --symbol GC=F --range 8d --interval 1m --out data/gc_1m.csv
python scripts/calibrate.py --data data/gc_1m.csv --out config/config.calibrated.yaml
```

Das durchsucht einen Parameter-Grid und bewertet die besten Kandidaten
out-of-sample. Wichtig: Bei der letzten Kalibrierung mit echten Daten
(siehe `config/config.calibrated.yaml`) hat **keine** Parameter-Kombination
einen Profit-Faktor über 1,0 out-of-sample erreicht — die Default-Strategie
hat aktuell keinen belegten Edge. Nicht blind eine "kalibrierte" Config
für profitabel halten; lies die Kennzahlen im Datei-Header.

## 6. Backtest laufen lassen

```powershell
python scripts/run_backtest.py --data data/gc_1m.csv --config config/config.yaml
```

Zeigt Trades, Win-Rate, Profit-Faktor, Max-Drawdown. Erst weitermachen,
wenn du die Zahlen verstehst und nachvollziehen kannst, warum sie so
aussehen.

## 7. Paper-Trading gegen echte MT5-Kurse

`broker.kind: paper` bleibt aktiv (Default). Der Bot holt sich live
Kurse über MT5, simuliert aber alle Fills lokal — **keine echten
Orders**:

```powershell
python scripts/run_live.py --config config/config.yaml
```

Läuft dauerhaft (Strg+C zum Beenden), pollt alle paar Sekunden neue,
abgeschlossene Bars und loggt Einstiege/Ausstiege. Mehrere Tage/Wochen
in verschiedenen Marktphasen beobachten, bevor du weitergehst.

## 8. Live-Trading (erst nach gründlicher Prüfung von Schritt 4–7)

In `config/config.yaml`:

```yaml
broker:
  kind: mt5
```

```powershell
python scripts/run_live.py --config config/config.yaml
```

Das Skript warnt beim Start explizit, dass jetzt echte Orders platziert
werden. Unbedingt zuerst auf dem **Demokonto** laufen lassen, danach
erst auf einem echten Konto mit kleinem Kapital und niedrigem
`risk.risk_per_trade_pct`.

## Laufenden Betrieb überwachen

- Logs laufen nach stdout — für Dauerbetrieb umleiten, z. B.
  `python scripts/run_live.py --config config/config.yaml | Tee-Object -FilePath goldbot.log -Append`.
- `risk.max_daily_loss_pct` stoppt neue Positionen automatisch für den
  Rest des Handelstags, sobald der Tagesverlust die Grenze erreicht —
  im Log als `Daily loss limit reached` sichtbar.
- Offene Positionen lassen sich jederzeit auch direkt im MT5-Terminal
  einsehen/schließen; der Bot liest den aktuellen Stand bei jedem Zyklus
  neu ein.

## Nächste Schritte

Siehe README-Abschnitt „Daten besorgen & Parameter kalibrieren" für den
aktuellen Kalibrierungs-Stand und Vorschläge, um einen echten Edge zu
finden (mehr/diversere Daten, Session-/Newsfilter, alternative Signale).
