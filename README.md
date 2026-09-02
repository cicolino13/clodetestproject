# goldbot

Modularer automatischer Trading-Bot für schnelles Gold-Trading (XAU/USD
Scalping) mit Backtest-Engine, Risikomanagement und austauschbarer
Broker-Anbindung (Paper-Trading oder MetaTrader 5).

> **Risikohinweis:** Automatisiertes Trading, insbesondere Scalping, kann
> zu schnellen und erheblichen Verlusten führen. Dieser Code ist ein
> Ausgangspunkt, keine Anlageberatung und keine Gewinngarantie. Teste
> jede Konfiguration ausgiebig im Backtest und danach im Paper-Trading,
> bevor du echtes Geld riskierst, und setze niemals mehr Risiko pro
> Trade ein, als du verlieren kannst.

> **Komplette Schritt-für-Schritt-Anleitung** (MT5-Terminal einrichten,
> Verbindung prüfen, Backtest, Paper-Trading, Live-Trading):
> [docs/ANLEITUNG.md](docs/ANLEITUNG.md)

## Architektur

```
src/goldbot/
  config.py           Konfiguration (YAML + Umgebungsvariablen für Secrets)
  strategy/
    indicators.py      EMA, RSI, ATR
    scalping_ema_rsi.py EMA-Crossover + RSI-Filter Scalping-Strategie
  risk/
    manager.py          Positionsgrößen-Berechnung, Tagesverlust-Limit
  broker/
    base.py              Broker-Interface
    paper.py              Simulierter Broker (Spread/Slippage/Kommission)
    mt5_broker.py          Live-Broker über MetaTrader 5 (optional)
  backtest/
    engine.py             Bar-für-Bar Backtest-Engine
  bot.py                  Live-/Paper-Loop (pollt MT5-Kurse)
scripts/
  fetch_yahoo_data.py     Historische Kursdaten laden (Yahoo Finance API)
  calibrate.py             Parameter-Grid-Search mit Train/Test-Split
  check_mt5_connection.py  MT5-Verbindung/Symbol/Kontraktgröße prüfen (keine Orders)
  run_backtest.py         CLI für Backtests auf historischen CSV-Daten
  run_live.py              CLI für Live-/Paper-Betrieb
tests/                     pytest-Suite für Strategie, Risiko, Backtest
```

Die Strategie liefert nur Signale (`generate_signals`); der `RiskManager`
entscheidet, **ob** und **wie groß** gehandelt wird; der `Broker` führt
Orders aus. Backtest und Live-Betrieb teilen sich dieselbe Logik, damit
Ergebnisse aus dem Backtest möglichst realistisch auf den Live-/Paper-Modus
übertragbar sind.

### Strategie: EMA-Crossover + RSI-Filter (Scalping)

- Schneller/langsamer EMA-Crossover (Default: EMA 8 / EMA 21) fängt
  kurzlebige Momentum-Ausbrüche ab, wie sie beim Scalping ausgenutzt
  werden.
- Ein RSI-Filter verhindert den Einstieg in bereits überkaufte/überverkaufte
  Bewegungen (häufige Ursache für Scalping-Verluste bei Gold-News-Spikes).
- Stop-Loss/Take-Profit werden über ATR-Vielfache gesetzt, passen sich
  also an die aktuelle Volatilität an (ruhige Asien-Session vs.
  volatile London/NY-Überlappung).
- Zusätzlich ein zeitbasierter Exit (`max_holding_bars`), typisch für
  Scalping: Position wird spätestens nach N Bars geschlossen, auch wenn
  weder SL noch TP erreicht wurden.

### Risikomanagement

- Positionsgröße = Prozentsatz des Kontos pro Trade, geteilt durch den
  ATR-basierten Stop-Loss-Abstand (`risk_per_trade_pct`,
  `contract_size`).
- Tagesverlust-Limit (`max_daily_loss_pct`): Sobald der realisierte
  Tagesverlust die Grenze erreicht, werden keine neuen Positionen mehr
  eröffnet (bis zum nächsten Handelstag).
- Begrenzung gleichzeitig offener Positionen (`max_concurrent_positions`).

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

cp config/config.example.yaml config/config.yaml
# config/config.yaml nach Bedarf anpassen (Symbol, Risiko, Broker)
```

## MetaTrader 5 verbinden

Das `MetaTrader5`-Python-Paket funktioniert nur unter Windows (oder
Wine) mit installiertem MT5-Terminal -- läuft dieses Repo z. B. in einer
Linux-Umgebung, muss dieser Teil auf deiner eigenen Windows-Maschine
laufen (`git clone`, dann die folgenden Schritte dort ausführen).

1. **MT5-Terminal installieren und einloggen** (Demokonto zum Start
   empfohlen), z. B. das Terminal deines Brokers oder das offizielle
   MetaTrader-5-Terminal.

2. **Python-Paket installieren:**

   ```bash
   pip install MetaTrader5
   # oder: pip install -e ".[mt5]"
   ```

3. **Zugangsdaten** kommen **nie** in die Config-Datei, sondern über
   Umgebungsvariablen (weglassen, wenn du im Terminal bereits eingeloggt
   bist -- dann verbindet sich goldbot mit der laufenden Sitzung):

   ```bash
   export MT5_LOGIN=12345678
   export MT5_PASSWORD="..."
   export MT5_SERVER="BrokerName-Demo"
   # falls das Terminal nicht automatisch gefunden wird:
   export MT5_TERMINAL_PATH="C:\Program Files\MetaTrader 5\terminal64.exe"
   ```

4. **Verbindung prüfen, bevor irgendetwas live läuft** (platziert keine
   Orders):

   ```bash
   python scripts/check_mt5_connection.py --config config/config.yaml
   ```

   Der Check verbindet sich, zeigt Kontostand/Equity, prüft ob dein
   konfiguriertes Symbol (`strategy.symbol`, Default `XAUUSD`) beim
   Broker existiert -- viele Broker nutzen andere Namen wie `XAUUSD.m`,
   `XAUUSDm` oder `GOLD#`, der Check listet passende Kandidaten falls
   nicht -- und ob `risk.contract_size` in deiner Config zum tatsächlichen
   Kontraktgröße des Brokers passt. Eine falsche `contract_size` sorgt
   für falsch berechnete Positionsgrößen, ohne dass es auffällt, also
   diesen Check nicht überspringen.

5. Erst danach `broker.kind: paper` gegen echte MT5-Kurse laufen lassen
   (siehe unten), und erst nach ausreichend Beobachtung auf `mt5`
   umstellen.

## Backtest

Erwartet eine CSV mit Spalten `time,open,high,low,close,volume`
(z. B. exportierte M1-Historie von MT5 oder einem Datenanbieter):

```bash
python scripts/run_backtest.py --data data/xauusd_m1.csv --config config/config.yaml
```

Ausgabe: Anzahl Trades, Win-Rate, Profit-Faktor, Max-Drawdown, Endkapital
sowie die letzten 10 Trades.

## Live / Paper Trading

Kursdaten kommen live über MT5. Die Order-Ausführung ist über
`broker.kind` in der Config steuerbar:

- `paper` (Default, empfohlen): simuliert Fills gegen Live-Kurse, **keine
  echten Orders**. Ideal, um eine Konfiguration unter echten
  Marktbedingungen zu beobachten, bevor echtes Kapital riskiert wird.
- `mt5`: platziert echte Orders über das MT5-Terminal. Erst nach
  gründlichem Backtest und Paper-Trading verwenden, zuerst auf einem
  Demokonto.

```bash
python scripts/run_live.py --config config/config.yaml
```

## Tests

```bash
pytest
```

## Daten besorgen & Parameter kalibrieren

`scripts/fetch_yahoo_data.py` lädt echte historische Kursdaten über die
öffentliche Yahoo-Finance-Chart-API (kein API-Key nötig). Es gibt keine
kostenlose, dauerhafte Spot-XAUUSD-Quelle ohne Anmeldung; als liquider
Proxy dient standardmäßig der COMEX-Gold-Future `GC=F`, der Spotgold eng
folgt (kleiner, ungefähr konstanter Basis-Unterschied zu echten
XAUUSD-Broker-Kursen):

```bash
python scripts/fetch_yahoo_data.py --symbol GC=F --range 8d  --interval 1m --out data/gc_1m.csv
python scripts/fetch_yahoo_data.py --symbol GC=F --range 60d --interval 5m --out data/gc_5m.csv
```

Yahoo begrenzt die Historie bei feiner Auflösung (1m ≈ 8 Tage, 5m ≈ 60
Tage). `scripts/calibrate.py` durchsucht dann einen Parameter-Grid
(EMA-Perioden, RSI-Schwellen, ATR-SL/TP-Multiplikatoren,
`max_holding_bars`), backtestet jede Kombination auf einem
chronologischen Train-Split und bewertet die besten Kandidaten
anschließend **out-of-sample** auf dem Test-Split:

```bash
python scripts/calibrate.py --data data/gc_1m.csv --out config/config.calibrated.yaml
```

### Ergebnis dieser Kalibrierung (Aug/Sep 2026, GC=F)

Auf den aktuell abgerufenen Daten (8 Tage 1-Minuten- sowie 60 Tage
5-Minuten-Bars) erreicht **keine** getestete Parameter-Kombination einen
Out-of-Sample-Profit-Faktor über 1,0 (bester Wert: 0,90 auf 1m,
0,99 auf 5m) — die Strategie ist auf diesen Daten nach realistischen
Kosten (Spread/Slippage) im Trainings-Zeitraum bestenfalls ungefähr
kostendeckend, im Test-Zeitraum leicht verlustträchtig. Die Ergebnisse
liegen als `config/config.calibrated.yaml` bzw.
`config/config.calibrated_5m.yaml` vor (inkl. Kalibrierungs-Zeitraum und
Test-Kennzahlen im Datei-Header) — **nicht** als produktionsreife,
profitable Konfiguration missverstehen.

Das ist ein ehrliches, erwartbares Ergebnis für einen reinen
EMA/RSI-Crossover auf kurzem, einzelnem Marktregime und sollte vor
jedem Live-/Paper-Einsatz nicht ignoriert werden. Sinnvolle nächste
Schritte, um einen echten Edge zu finden (oder das Fehlen eines Edges
zu bestätigen):

- Deutlich mehr und diversere Daten verwenden (mehrere Monate/Jahre,
  verschiedene Volatilitätsregime), nicht nur ein einzelnes 8-Tage-Fenster.
- Eine Handelssession-/Newsfilter-Komponente ergänzen (z. B. keine neuen
  Positionen kurz vor/nach US-Wirtschaftsdaten), da Gold um solche
  Events herum sehr volatil und spread-lastig ist — ein Großteil der
  Verluste im Test-Lauf entsteht vermutlich durch Whipsaws in genau
  solchen Phasen.
- Slippage-/Spread-Annahmen im Paper-Broker anhand echter Broker-Daten
  kalibrieren (aktuell nur Schätzwerte), bevor Backtest-Ergebnisse als
  belastbar gelten.
- Alternative oder zusätzliche Signale prüfen (z. B. Volatilitäts-/
  Session-Filter, Mean-Reversion statt/zusätzlich zu Momentum), falls
  der reine Crossover-Ansatz auf mehr Daten weiterhin keinen Edge zeigt.
