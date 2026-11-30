"""Build the small summary tables for the RQ3 chart and the About section (Person 2).

Like scripts/leo_precompute.py, this runs once on your computer, reads every season of
raw shots, and writes small files to dashboard_data/ that are committed to the repo, so
the dashboard never has to download or load the 4.4M raw shots on Binder. The dashboard
notebook only reads these finished tables and plots them.

Run from the repo root (it downloads the raw zips into data/ the first time). Run
scripts/leo_precompute.py first, because the league zone table is built from its output:
    python scripts/person2_precompute.py

Writes:
    dashboard_data/player_season.csv       RQ3: one row per player per season (20+ attempts)
    dashboard_data/position_season.csv     About: threes by position and season
    dashboard_data/points_breakdown.csv    About: where field-goal points come from
    dashboard_data/league_zone_season.csv  About: share of shots by court zone and season
    dashboard_data/hex_season_team.csv.gz  RQ1: shot-map hexagons per season and team (+ league)
    dashboard_data/zone_team_season.csv    RQ2: zone shares and points per shot per season and team (+ league)
    dashboard_data/team_win_three.csv      RQ4: each team's three-point share and win % per season

RQ4 also needs win-loss records, which are not in the shot data. dashboard_data/team_records.csv
holds each team's regular-season record for 2003-04 to 2024-25, typed in from the Wikipedia
season pages ("2003-04 NBA season" and so on). Old team names are matched to the franchise
IDs in teams.csv (Nets, Bobcats, Hornets, SuperSonics). Every season passes two checks:
total wins equal total losses, and each team's games match the season length.

The last two come from Leo's tables and need no raw data. They add the whole-league rows
(TEAM_ID = 0) and work out SHARE, PPS and FG_PCT here, so the notebook only plots them.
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

# The 2024-25 file has no POSITION_GROUP column, so read whichever of these exist.
COLS = {"SEASON_1", "PLAYER_ID", "PLAYER_NAME", "POSITION_GROUP", "SHOT_MADE", "SHOT_TYPE",
        "BASIC_ZONE", "ACTION_TYPE"}
MIN_FGA = 20  # drop player-seasons with fewer attempts; the chart's slider starts at 20
POS_NAMES = {"G": "Guard", "F": "Forward", "C": "Center"}
LABELED_THROUGH = 2024             # the last season that has position labels
WAFFLE_ORDER = ["Threes", "Mid-range", "Layups", "Dunks", "Other paint"]


def load_shots():
    RAW.mkdir(exist_ok=True)
    frames = []
    for season in SEASONS:
        path = RAW / f"NBA_{season}_Shots.csv.zip"
        if not path.exists():
            print("downloading", path.name)
            urllib.request.urlretrieve(f"{BASE}/{path.name}", path)
        with zipfile.ZipFile(path) as z:  # zips also hold a __MACOSX entry
            frames.append(pd.read_csv(z.open(f"NBA_{season}_Shots.csv"), usecols=lambda c: c in COLS))
    shots = pd.concat(frames, ignore_index=True).rename(columns={"SEASON_1": "SEASON"})
    shots = shots[shots["BASIC_ZONE"] != "Backcourt"].copy()        # same shots Leo's tables keep
    shots["SHOT_MADE"] = shots["SHOT_MADE"].astype(str).str.upper().eq("TRUE")
    shots["IS_3"] = shots["SHOT_TYPE"].str.startswith("3")
    shots["PTS"] = np.where(shots["SHOT_MADE"], np.where(shots["IS_3"], 3, 2), 0)
    return shots


def shot_category(shots):
    """Group every shot into one of five kinds for the 'where points come from' waffles.

    Threes and mid-range come from the shot type and zone. Everything at the rim or in the
    paint is split by how it was taken: dunks, layups (every ACTION_TYPE with "layup" in it,
    such as driving, reverse and alley-oop layups), and the rest (finger rolls, hooks, tips,
    floaters and jumpers from close range) as 'Other paint'. This split reproduces the
    waffle numbers on our mockup slide (2003-04: 29 / 25 / 21 / 16 / 9).
    """
    action = shots["ACTION_TYPE"].fillna("").str.lower()
    cat = np.select(
        [shots["IS_3"],
         shots["BASIC_ZONE"].eq("Mid-Range"),
         action.str.contains("dunk"),
         action.str.contains("layup")],
        ["Threes", "Mid-range", "Dunks", "Layups"],
        default="Other paint")
    return pd.Series(cat, index=shots.index)


def player_labels(ps):
    """One display name per player. Names shared by two different players get their years."""
    span = ps.groupby("PLAYER_ID")["SEASON"].agg(["min", "max"])
    names = ps.groupby("PLAYER_ID")["PLAYER"].last()
    dup = names.duplicated(keep=False)
    labels = names.copy()
    for pid in names[dup].index:
        lo, hi = span.loc[pid]
        labels[pid] = f"{names[pid]} ({lo - 1}-{str(hi)[-2:]})"
    return ps["PLAYER_ID"].map(labels)


def name_positions(ps):
    """Write positions as Guard / Forward / Center, and fill in 2024-25.

    The 2024-25 file has no position labels, so each player there borrows his position from
    the last season that had one (players seldom change position). Rookies with no earlier
    season stay empty. POS_BORROWED marks the borrowed rows so the dashboard can say so.
    """
    ps["POS"] = ps["POS"].map(POS_NAMES)
    last_seen = (ps[ps["SEASON"] <= LABELED_THROUGH].dropna(subset=["POS"])
                 .sort_values("SEASON").groupby("PLAYER_ID")["POS"].last())
    new = ps["POS"].isna() & (ps["SEASON"] > LABELED_THROUGH)
    ps["POS_BORROWED"] = False
    ps.loc[new, "POS"] = ps.loc[new, "PLAYER_ID"].map(last_seen)
    ps.loc[new & ps["POS"].notna(), "POS_BORROWED"] = True
    return ps


def squares(shares):
    """Turn shares into whole squares out of 100 (largest-remainder rounding, so they add to 100)."""
    raw = np.asarray(shares, dtype=float) * 100
    n = np.floor(raw).astype(int)
    for i in np.argsort(-(raw - n))[: 100 - n.sum()]:
        n[i] += 1
    return n


def add_league_and_rates(table, keys, group):
    """Stack a whole-league copy (TEAM_ID = 0) under the team rows, then add SHARE, PPS, FG_PCT.

    keys   : the columns that identify one row apart from the team (e.g. HX, HY or ZONE)
    group  : the columns that one season-and-team's shares add up over
    """
    league = table.groupby(["SEASON"] + keys)[["FGA", "FGM", "PTS"]].sum().reset_index()
    league["TEAM_ID"] = 0
    out = pd.concat([table, league], ignore_index=True)
    out["SHARE"] = (out["FGA"] / out.groupby(group)["FGA"].transform("sum")).round(6)
    out["PPS"] = (out["PTS"] / out["FGA"]).round(4)
    out["FG_PCT"] = (out["FGM"] / out["FGA"]).round(4)
    return out.sort_values(group + keys).reset_index(drop=True)


def build_rq_tables():
    OUT.mkdir(exist_ok=True)
    hexes = pd.read_csv(OUT / "shot_hexes.csv.gz")
    h = add_league_and_rates(hexes, ["HX", "HY"], ["SEASON", "TEAM_ID"])
    h[["SEASON", "TEAM_ID", "HX", "HY", "FGA", "FGM", "PTS", "SHARE", "PPS", "FG_PCT"]].to_csv(
        OUT / "hex_season_team.csv.gz", index=False)
    zones = pd.read_csv(OUT / "zone_season.csv")
    z = add_league_and_rates(zones, ["ZONE"], ["SEASON", "TEAM_ID"])
    z[["SEASON", "TEAM_ID", "ZONE", "FGA", "FGM", "PTS", "SHARE", "PPS", "FG_PCT"]].to_csv(
        OUT / "zone_team_season.csv", index=False)
    for f in ("hex_season_team.csv.gz", "zone_team_season.csv"):
        print(f"{f:24s} {(OUT / f).stat().st_size / 1e6:5.2f} MB")


ERAS = [(2004, 2011, "2003-04 to 2010-11"), (2012, 2018, "2011-12 to 2017-18"),
        (2019, 2025, "2018-19 to 2024-25")]


def build_win_table():
    """RQ4: one row per team and season with its three-point share of shots and its win %."""
    rec = pd.read_csv(OUT / "team_records.csv")
    z = pd.read_csv(OUT / "zone_team_season.csv")
    z = z[(z["TEAM_ID"] != 0) & z["ZONE"].isin(["Corner 3", "Above-break 3"])]
    three = z.groupby(["SEASON", "TEAM_ID"])["SHARE"].sum().rename("THREE_SHARE").reset_index()
    out = rec.merge(three, on=["SEASON", "TEAM_ID"], how="inner", validate="one_to_one")
    assert len(out) == len(rec), "every record needs a matching team in the shot data"
    assert (out.groupby("SEASON")["W"].sum() == out.groupby("SEASON")["L"].sum()).all()
    out["WIN_PCT"] = (out["W"] / (out["W"] + out["L"])).round(4)
    out["THREE_SHARE"] = out["THREE_SHARE"].round(4)
    out["ERA"] = ""
    for first, last, name in ERAS:
        out.loc[out["SEASON"].between(first, last), "ERA"] = name
    out.to_csv(OUT / "team_win_three.csv", index=False)
    print(f"team_win_three.csv       {len(out)} rows")


def main():
    build_rq_tables()
    build_win_table()
    shots = load_shots()
    print(f"{len(shots):,} shots, seasons {shots['SEASON'].min()}-{shots['SEASON'].max()}")

    # RQ3: every player's attempts and three-point attempts, per season.
    # POSITION_GROUP (G, F or C) never changes within a player-season. It is empty for 2024-25.
    ps = (shots.groupby(["SEASON", "PLAYER_ID"])
          .agg(PLAYER=("PLAYER_NAME", "last"), POS=("POSITION_GROUP", "first"),
               FGA=("PTS", "size"), FG3A=("IS_3", "sum"))
          .reset_index())
    ps = ps[ps["FGA"] >= MIN_FGA].copy()
    ps["PLAYER"] = player_labels(ps)
    ps["SHARE3"] = (ps["FG3A"] / ps["FGA"]).round(4)
    ps = name_positions(ps)
    ps = ps[["SEASON", "PLAYER_ID", "PLAYER", "POS", "POS_BORROWED", "FGA", "FG3A", "SHARE3"]]
    ps.to_csv(OUT / "player_season.csv", index=False)

    # About section: every shot counted, by position and season (empty for 2024-25)
    pos = (shots.dropna(subset=["POSITION_GROUP"]).groupby(["SEASON", "POSITION_GROUP"])
           .agg(FGA=("PTS", "size"), FG3A=("IS_3", "sum")).reset_index()
           .rename(columns={"POSITION_GROUP": "POS"}))
    pos["POS"] = pos["POS"].map(POS_NAMES)
    pos["RATE3"] = (pos["FG3A"] / pos["FGA"]).round(4)
    pos.to_csv(OUT / "position_season.csv", index=False)

    # About section: field-goal points by kind of shot, with the 100 waffle squares worked out
    shots["CATEGORY"] = shot_category(shots)
    pb = (shots.groupby(["SEASON", "CATEGORY"])
          .agg(FGA=("PTS", "size"), FGM=("SHOT_MADE", "sum"), PTS=("PTS", "sum"))
          .reset_index())
    pb["ORDER"] = pb["CATEGORY"].map({c: i for i, c in enumerate(WAFFLE_ORDER)})
    pb = pb.sort_values(["SEASON", "ORDER"]).reset_index(drop=True)
    pb["SHARE"] = (pb["PTS"] / pb.groupby("SEASON")["PTS"].transform("sum")).round(4)
    pb["SQUARES"] = 0
    for season, grp in pb.groupby("SEASON"):
        pb.loc[grp.index, "SQUARES"] = squares(grp["PTS"] / grp["PTS"].sum())
    pb.to_csv(OUT / "points_breakdown.csv", index=False)

    # About section: league-wide share of shots by court zone, from Leo's team-level table
    z = pd.read_csv(OUT / "zone_season.csv")
    lz = z.groupby(["SEASON", "ZONE"])[["FGA", "FGM", "PTS"]].sum().reset_index()
    lz["SHARE"] = (lz["FGA"] / lz.groupby("SEASON")["FGA"].transform("sum")).round(4)
    lz["PPS"] = (lz["PTS"] / lz["FGA"]).round(4)
    lz.to_csv(OUT / "league_zone_season.csv", index=False)

    for f in ("player_season.csv", "position_season.csv", "points_breakdown.csv", "league_zone_season.csv"):
        print(f"{f:24s} {(OUT / f).stat().st_size / 1e6:5.2f} MB")


if __name__ == "__main__":
    main()
