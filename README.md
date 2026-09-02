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

Für Live-Trading über MetaTrader 5 (nur Windows/Wine, MT5-Terminal
erforderlich):

```bash
pip install MetaTrader5
```

Zugangsdaten kommen **nie** in die Config-Datei, sondern über
Umgebungsvariablen:

```bash
export MT5_LOGIN=12345678
export MT5_PASSWORD="..."
export MT5_SERVER="BrokerName-Live"
```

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

## Nächste sinnvolle Schritte

- Eigene historische Gold-Tickdaten/M1-Daten besorgen und die
  Strategie-Parameter (EMA/RSI/ATR-Perioden, Session-Filter) darauf
  kalibrieren, statt die Defaults blind zu übernehmen.
- Eine Handelssession-/Newsfilter-Komponente ergänzen (z. B. keine neuen
  Positionen kurz vor/nach US-Wirtschaftsdaten), da Gold um solche
  Events herum sehr volatil und spread-lastig ist.
- Slippage-/Spread-Annahmen im Paper-Broker anhand echter Broker-Daten
  kalibrieren, bevor Backtest-Ergebnisse als belastbar gelten.
