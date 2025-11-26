# #30DayMapChallenge 2025

A collection of interactive map visualizations for the [#30DayMapChallenge](https://30daymapchallenge.com/) — a daily social mapping project held every November.

[![Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/kdmonroe/30daymapchallenge_2025/main)

> 🚀 **Live on Binder** — Run these notebooks interactively in your browser without any setup!
> 
> 📁 **Portfolio** — Interactive map demonstrations will be featured on my portfolio.

## Completed Days

| Day | Theme | Description | Tech |
|-----|-------|-------------|------|
| 17 | A New Tool | Global urban population visualization with GPU-accelerated rendering | Python, Lonboard, DuckDB |
| 18 | Out of This World | Real-time ISS satellite tracking with orbital mechanics | Python, Skyfield, Folium |
| 25 | Hexagons | Global mangrove distribution with H3 hexagonal aggregation | Python, PyDeck, DuckDB, H3 |

---

## Day 17: A New Tool

Interactive global urban population visualization using DuckDB Spatial for analytics and Lonboard for GPU-accelerated rendering.

📍 `day17_demographic_map/day17_demographic_map.ipynb`

**Generate HTML maps directly:**
```bash
cd day17_demographic_map
python generate_maps.py
```

---

## Day 18: Out of This World

Real-time International Space Station tracking with live position data and orbital path visualization.

📍 `day18_satellite_tracker/day18_satellite_tracker.ipynb`

**Generate HTML maps directly:**
```bash
cd day18_satellite_tracker
python generate_maps.py
```

---

## Day 25: Hexagons

Global mangrove distribution visualization using H3 hexagonal aggregation from Global Mangrove Watch v3 data.

📍 `day25_mangrove_hexagons/day25_mangrove_hexagons.ipynb`

**Generate HTML maps directly:**
```bash
cd day25_mangrove_hexagons
python generate_maps.py
```

---

## Quick Setup

```bash
# Clone
git clone https://github.com/kdmonroe/30daymapchallenge_2025.git
cd 30daymapchallenge_2025

# Activate conda environment (recommended)
conda activate mappy25

# Or install Python dependencies directly
pip install -r requirements.txt

# Run Jupyter notebooks
jupyter lab
```

---

## Run on Binder

Launch Jupyter notebooks directly in the browser — no installation required:

| Day | Launch |
|-----|--------|
| Day 17: A New Tool | [![Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/kdmonroe/30daymapchallenge_2025/main?urlpath=lab%2Ftree%2Fday17_demographic_map%2Fday17_demographic_map.ipynb) |
| Day 18: Out of This World | [![Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/kdmonroe/30daymapchallenge_2025/main?urlpath=lab%2Ftree%2Fday18_satellite_tracker%2Fday18_satellite_tracker.ipynb) |
| Day 25: Hexagons | [![Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/kdmonroe/30daymapchallenge_2025/main?urlpath=lab%2Ftree%2Fday25_mangrove_hexagons%2Fday25_mangrove_hexagons.ipynb) |

> **Note**: First launch may take 2-5 minutes while the environment builds.

---

## Credits

- **[#30DayMapChallenge](https://30daymapchallenge.com/)** created by [@tjukanov](https://twitter.com/tjukanov)
- Data sources credited in individual notebooks
- Built with Python, DuckDB, PyDeck, Folium, Skyfield, and H3

---

*#30DayMapChallenge 2025*
