# Matrix Control Center

A web-based control center for a **64×32 HUB75 RGB LED matrix** running on a Raspberry Pi 4 with an Adafruit RGB Matrix HAT.

## Features

- **Web UI** — Flask + Bootstrap 5 dark-theme dashboard
- **Live browser preview** — pixel-perfect WebSocket framebuffer mirror
- **Layout Designer** — drag-and-drop widget editor with live deploy
- **Widget engine** — Clock, Date, Scroll Text, CPU Temp, Fan Status, Free Mem, Image, **Weather**
- **Weather system** — Open-Meteo (no API key), pixel-art animated icons, 7 display modes
- **Fan Shim controller** — auto/manual mode, temperature history charts, time-range selector
- **Physical HUB75 output** — rpi-rgb-led-matrix bindings, 20 fps, `adafruit-hat` mapping

## Hardware

| Component | Detail |
|---|---|
| SBC | Raspberry Pi 4 |
| HAT | Adafruit RGB Matrix Bonnet/HAT |
| Panel | HUB75 64×32 RGB LED matrix |
| Fan | GPIO18 Fan Shim |

## Quick start

```bash
# 1. Clone
git clone https://github.com/mskuijper/matrix-control-center
cd matrix-control-center

# 2. Create venv and install dependencies
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 3. Install rpi-rgb-led-matrix Python bindings
#    See: https://github.com/hzeller/rpi-rgb-led-matrix
pip install rgbmatrix          # or build from source for the Pi

# 4. Copy and edit config
cp config.json.example config.json   # adjust as needed

# 5. Run (as root for GPIO access)
sudo venv/bin/python run.py
```

Open **http://\<pi-ip\>:5000** in your browser.

## Configuration (`config.json`)

```json
{
  "matrix": {
    "rows": 32, "cols": 64,
    "hardware_mapping": "adafruit-hat",
    "gpio_slowdown": 4,
    "brightness": 80,
    "simulation_mode": false
  },
  "weather": {
    "city": "Castricum",
    "latitude": 52.55, "longitude": 4.67,
    "refresh_minutes": 15
  }
}
```

Set `simulation_mode: true` to run without physical hardware.

## Running as a systemd service

```bash
sudo cp matrix-control-center.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now matrix-control-center
```

## Weather widget display modes

| Mode | Description |
|---|---|
| `current` | Large icon + temperature |
| `today` | Today's forecast |
| `carousel` | Cycles through 7-day forecast |
| `ticker` | Scrolling EN ticker |
| `ticker_nl` | Scrolling Dutch ticker |
| `clock_weather` | Clock (top) + weather (bottom) |
| `dashboard` | 5-screen rotating dashboard |

## License

MIT
