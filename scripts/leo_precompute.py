"""Build the small summary tables the dashboard loads on Binder.

The raw shot files (about 88 MB, 4.5M rows) are too slow to download and load
every time Binder starts the dashboard. This script runs once on your computer,
reads every season, and writes a few small files to dashboard_data/, which are
committed to the repo.

Run from the repo root:
    python scripts/leo_precompute.py
"""
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

RAW = Path("data")                 # raw zips (git-ignored)
OUT = Path("dashboard_data")       # small files (committed)
SEASONS = range(2004, 2026)        # 2004 = the 2003-04 season, 2025 = 2024-25
BASE = "https://raw.githubusercontent.com/DomSamangy/NBA_Shots_04_25/main"

COLS = ["SEASON_1", "TEAM_ID", "TEAM_NAME", "SHOT_MADE", "SHOT_TYPE",
        "BASIC_ZONE", "LOC_X", "LOC_Y", "SHOT_DISTANCE"]
ZONE_MAP = {"Restricted Area": "At the rim", "In The Paint (Non-RA)": "Paint",
            "Mid-Range": "Mid-range", "Left Corner 3": "Corner 3",
            "Right Corner 3": "Corner 3", "Above the Break 3": "Above-break 3"}

HEX_R = 1.0  # hexagon radius in feet (center to corner)


def load_shots():
    RAW.mkdir(exist_ok=True)
    frames = []
    for season in SEASONS:
        path = RAW / f"NBA_{season}_Shots.csv.zip"
        if not path.exists():
            print("downloading", path.name)
            urllib.request.urlretrieve(f"{BASE}/{path.name}", path)
        with zipfile.ZipFile(path) as z:  # zips also hold a __MACOSX entry
            df = pd.read_csv(z.open(f"NBA_{season}_Shots.csv"), usecols=COLS)
        frames.append(fix_coordinates(df, season))
    shots = pd.concat(frames, ignore_index=True).rename(columns={"SEASON_1": "SEASON"})
    shots["ZONE"] = shots["BASIC_ZONE"].map(ZONE_MAP)
    shots = shots.dropna(subset=["ZONE"])                 # drop backcourt heaves
    shots["SHOT_MADE"] = shots["SHOT_MADE"].astype(str).str.upper().eq("TRUE")
    shots["IS_3"] = shots["SHOT_TYPE"].str.startswith("3")
    shots["PTS"] = np.where(shots["SHOT_MADE"], np.where(shots["IS_3"], 3, 2), 0)
    shots["Y"] = shots["LOC_Y"] - 5.25                    # hoop at (0, 0)
    return shots


def fix_coordinates(df, season):
    """Put every season's court positions in feet.

    In the source data the 2019-20, 2020-21 and 2021-22 files store LOC_X and LOC_Y on a
    different scale: x runs from -2.5 to 2.5 instead of -25 to 25, and y from about 5 to
    14 instead of 0 to 90. Converting with x * 10 and (y - 5.25) * 10 puts every shot within
    1 ft of its recorded SHOT_DISTANCE, the same check the other seasons pass.
    The bad seasons are spotted from the data (no shot wider than 5 ft from the middle),
    so a corrected dataset is left alone.
    """
    if df["LOC_X"].abs().max() < 5:
        print(f"fixing court coordinates for {season}")
        df["LOC_X"] = df["LOC_X"] * 10
        df["LOC_Y"] = (df["LOC_Y"] - 5.25) * 10   # = (hoop-relative y) + 5.25, like other seasons
    return df


def check_coordinates(shots):
    """Stop if any season's x/y positions don't match the recorded shot distance."""
    dist = np.floor(np.hypot(shots["LOC_X"], shots["Y"]))
    match = (np.abs(dist - shots["SHOT_DISTANCE"]) <= 1).groupby(shots["SEASON"]).mean()
    bad = match[match < 0.99]
    if len(bad):
        raise ValueError(f"court coordinates don't match shot distance in seasons:\n{bad}")
    print(f"coordinates check: every season >= {match.min():.1%} of shots match SHOT_DISTANCE")


def hex_centers(x, y, r=HEX_R):
    """Snap each point to the center of its pointy-top hexagon.

    The hex centers form two offset rectangular grids; each point goes to
    whichever of the two nearest candidate centers is closer.
    """
    a, b = np.sqrt(3) * r, 3 * r
    x1, y1 = np.round(x / a) * a, np.round(y / b) * b
    x2 = (np.floor(x / a) + 0.5) * a
    y2 = (np.floor(y / b) + 0.5) * b
    first = (x - x1) ** 2 + (y - y1) ** 2 <= (x - x2) ** 2 + (y - y2) ** 2
    return np.where(first, x1, x2).round(3), np.where(first, y1, y2).round(3)


def main():
    OUT.mkdir(exist_ok=True)
    shots = load_shots()
    print(f"{len(shots):,} shots, seasons {shots['SEASON'].min()}-{shots['SEASON'].max()}")
    check_coordinates(shots)

    # Franchise names: TEAM_ID stays the same through renames, so use the latest name
    teams = (shots.sort_values("SEASON").groupby("TEAM_ID")["TEAM_NAME"].last()
             .rename("TEAM").reset_index().sort_values("TEAM"))
    teams.to_csv(OUT / "teams.csv", index=False)

    # RQ1: shots binned into hexagons, per season and team (half court only)
    half = shots[shots["Y"] < 30].copy()
    half["HX"], half["HY"] = hex_centers(half["LOC_X"].to_numpy(), half["Y"].to_numpy())
    hexes = (half.groupby(["SEASON", "TEAM_ID", "HX", "HY"])
             .agg(FGA=("PTS", "size"), FGM=("SHOT_MADE", "sum"), PTS=("PTS", "sum"))
             .reset_index())
    hexes.to_csv(OUT / "shot_hexes.csv.gz", index=False)

    # RQ2: attempts, makes and points by zone, per season and team
    zones = (shots.groupby(["SEASON", "TEAM_ID", "ZONE"])
             .agg(FGA=("PTS", "size"), FGM=("SHOT_MADE", "sum"), PTS=("PTS", "sum"))
             .reset_index())
    zones.to_csv(OUT / "zone_season.csv", index=False)

    for f in sorted(OUT.iterdir()):
        print(f"{f.name:22s} {f.stat().st_size / 1e6:5.2f} MB")


if __name__ == "__main__":
    main()
