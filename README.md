# Polymarket Weather Bot v5.0

> A Python-based automated trading bot for Polymarket weather prediction markets.  
> Uses NOAA forecast data to identify +EV opportunities and executes trades based on the Kelly criterion.

---

## ⚠️ DISCLAIMER - PLEASE READ CAREFULLY

### Financial Risk
- **This software is for educational and research purposes only.**
- Past performance (backtest or paper trading) does **not** guarantee future results.
- Prediction markets involve real financial risk. You may lose **all** of your deposited funds.
- Never trade with money you cannot afford to lose.

### Security Warning
- If you switch to **live trading mode**, you will need to provide your Polymarket API keys and wallet private key directly in the source code.
- Anyone with access to your private key can **drain your wallet completely**.
- Keep your private keys secure. Do not share them. Do not commit them to public repositories.

### Author Liability
- **THE AUTHOR(S) ASSUME NO RESPONSIBILITY OR LIABILITY FOR ANY FINANCIAL LOSSES, SECURITY BREACHES, ACCOUNT BANS, OR ANY OTHER DAMAGES ARISING FROM THE USE OF THIS SOFTWARE.**
- **USE AT YOUR OWN RISK.**

---

## What is this?

| Category | Details |
|----------|---------|
| Type | Automated Trading Bot |
| Platform | [Polymarket](https://polymarket.com) |
| Market | Weather prediction (temperature, rainfall, etc.) |
| Language | Python 3.9+ |
| Mode | **Shadow/Paper Trading** (no real money by default) |
| Data Source | NOAA (National Oceanic and Atmospheric Administration) |
| Settlement | Polymarket official API |

---

## How it works

```
┌─────────────────────────────────────────────────┐
│  1. Scan Polymarket weather markets every 5 min  │
│  2. Extract city + date + weather condition      │
│  3. Fetch NOAA forecast for that city/date       │
│  4. Compare NOAA probability vs market price     │
│  5. If EV >= 10% -> place trade (Kelly sizing)   │
│  6. After event ends, query Polymarket result    │
│  7. Update P&L based on official settlement      │
└─────────────────────────────────────────────────┘
```

---

## Quick Start

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Run
**Windows**: Double-click `启动天气机器人.bat`  
**Mac/Linux**:
```bash
python weather_bot_final.py
```

### 3. Run self-test (optional)
```bash
python 自测_v5.0.py
```

---

## File Structure

| File | Purpose |
|------|---------|
| `weather_bot_final.py` | Main bot (shadow mode - paper trading) |
| `weather_data_source.py` | NOAA weather data fetcher |
| `requirements.txt` | Python dependencies |
| `启动天气机器人.bat` | Windows launcher |
| `自测_v5.0.py` | Self-test script |
| `GUIDE.md` | Full deployment & usage guide |
| `README.md` | This file |

---

## Configuration

Edit the top of `weather_bot_final.py`:

```python
SCAN_INTERVAL = 5          # Scan interval (minutes)
EV_THRESHOLD = 0.10        # Minimum EV threshold (10%)
MIN_LIQUIDITY = 1000       # Minimum market liquidity ($)
KELLY_FRACTION = 0.5       # Half Kelly
MAX_POSITION_SIZE = 0.10   # Max position size (10% of bankroll)
DEFAULT_BANKROLL = 100     # Starting virtual bankroll ($)
SHADOW_MODE = True         # True = paper trading, False = live
```

---

## Shadow Mode vs Live Trading

| | Shadow Mode (default) | Live Trading |
|:---|:---|:---|
| Funds | Virtual $100 | Real USDC |
| Orders | Local CSV only | On-chain signed transactions |
| API Keys | **Not required** | Polymarket API Key/Secret/Passphrase |
| Wallet | **Not required** | Polygon wallet + private key |
| Risk | Zero | **REAL MONEY AT RISK** |

---

## Requirements

- Python 3.9+
- Internet access to `api.weather.gov` and `gamma-api.polymarket.com`
- Windows / macOS / Linux

---

## License

MIT License - See [LICENSE](LICENSE) file for details.

---

**Version**: v5.0  
**Status**: Paper Trading (Shadow Mode)  
**Last Updated**: 2026-03-10