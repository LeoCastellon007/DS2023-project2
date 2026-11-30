# DS2023-project2

DS 2023, Project 2. An interactive dashboard on how NBA shot selection changed from 2003-04 to 2024-25, built from about 4.4 million regular-season shots.

[![Binder](https://2i2c.mybinder.org/badge_logo.svg)](https://2i2c.mybinder.org/v2/gh/LeoCastellon007/DS2023-project2/tree/main/HEAD?urlpath=%2Fdoc%2Ftree%2Fbasketball-dashboard.ipynb)

Link: [[https://mybinder.org/v2/gh/LeoCastellon007/DS2023-project2/HEAD?urlpath=voila%2Frender%2Fbasketball-dashboard.ipynb](https://2i2c.mybinder.org/v2/gh/LeoCastellon007/DS2023-project2/tree/main/HEAD?urlpath=%2Fdoc%2Ftree%2Fbasketball-dashboard.ipynb)](https://mybinder.org/v2/gh/LeoCastellon007/DS2023-project2/HEAD?urlpath=voila%2Frender%2Fbasketball-dashboard.ipynb)

The first launch after a new push can take several minutes while Binder builds the environment. Open the link once after pushing so viewers do not wait.

## What is on the page

- **Explanatory sections:** the dataset (source, contents, key variables), our goals and research questions, and three key insights with static charts.
- **Four interactive charts**, all on one shared season slider and team dropdown:
  - **RQ1, when and where:** shot maps of 2003-04 next to any season, colored by shots taken or points per shot (a color dropdown).
  - **RQ2, was it worth it:** share of shots against points per shot for each court zone, with each zone's path over time.
  - **RQ3, who drove it:** box plots of how many of each player's shots were threes, by position, with a minimum-shots slider, a player search and a show-every-player toggle.
  - **RQ4, did it help teams win:** each team's three-point share against its win %, for one season or all seasons by era, with trend lines and a team highlight.

## Run it on your computer

```bash
pip install -r requirements.txt
voila basketball-dashboard.ipynb --show_tracebacks=True
```

## What is in this repo

| File | What it is |
|---|---|
| `basketball-dashboard.ipynb` | **The dashboard.** The page Binder opens with Voilà. It holds all the code for the static charts, the shared controls and the four interactive charts (pandas, matplotlib and ipywidgets only). |
| `leo_charts.py` | Leo's original plotly version of the RQ1 and RQ2 charts (no longer used by the dashboard). |
| `dashboard_data/` | Small summary tables built from all 4.4M shots, so the page loads quickly. |
| `scripts/leo_precompute.py` | Builds the hexagon and zone tables. |
| `scripts/person2_precompute.py` | Builds the RQ1/RQ2 league-and-team tables, the RQ3 and RQ4 tables and the About-section tables. |
| `leo_guide.ipynb` | Guide to how the charts and data tables fit together. |
| `requirements.txt`, `runtime.txt` | What Binder installs (Python 3.12). |

The other notebooks are earlier working versions (`nba_dashboard_visualizations.ipynb`, `key_visualizations.ipynb`) and chart tests (`leo_charts.ipynb`, `leo_charts_test.ipynb`).

## Rebuilding the data tables

The raw shot files are about 150 MB and are not in the repo (`data/` is git-ignored). To rebuild everything from scratch, run Leo's script first, because the second one uses its output:

```bash
python scripts/leo_precompute.py
python scripts/person2_precompute.py
```

## Data

[NBA Shot Location Data](https://github.com/DomSamangy/NBA_Shots_04_25), compiled by Dom Samangy from NBA.com. Free throws are not in the data, so points always means field-goal points. The 2024-25 file has no position labels. Win-loss records for RQ4 (`dashboard_data/team_records.csv`) are not in that data; they come from the Wikipedia page for each NBA season.

## Team

Jorge Diaz, Alexander New, Leo Castellon, Ethan Le.
