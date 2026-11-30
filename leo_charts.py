"""Leo (Person 1): the two interactive dashboard charts.

RQ1 (when & where): two half-court hex maps. The left court stays on 2003-04,
    the right court follows the season slider.
RQ2 (was it worth it?): share of shots vs points per shot for each zone, with
    each zone's path from 2003-04 up to the selected season.

Both charts read the small files in dashboard_data/ (built by
scripts/leo_precompute.py) and share one set of controls: a season slider with a
play button, and a team dropdown.

Use in a notebook:
    from leo_charts import Dashboard
    dash = Dashboard()
    display(dash.controls, dash.shot_map_panel, dash.zone_value_panel)
"""
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import ipywidgets as widgets

DATA = Path(__file__).parent / "dashboard_data"
FIRST, LAST = 2004, 2025
LEAGUE = 0  # dropdown value meaning "whole league"

ZONE_ORDER = ["At the rim", "Paint", "Mid-range", "Corner 3", "Above-break 3"]
ZONE_COLORS = {"At the rim": "#3B6EA5", "Paint": "#86A9CF", "Mid-range": "#7D8590",
               "Corner 3": "#E8702A", "Above-break 3": "#F4A36B"}
INK, COURT = "#1E2229", "#8A8F98"
LABEL_POS = {"Mid-range": "bottom center", "Paint": "top center"}  # keep the two labels apart

# Color scales for the shot map
HEAT = [[0, "#FCE9DC"], [0.35, "#F4A36B"], [0.7, "#E8702A"], [1, "#A8400F"]]
VALUE = [[0, "#3B6EA5"], [0.5, "#EDEDED"], [1, "#E8702A"]]  # blue = poor, orange = good
SHARE_MAX = 0.012   # color saturates at 1.2% of a season's shots in one hex
PPS_RANGE = (0.6, 1.4)
MIN_FGA = {LEAGUE: 100, "team": 20}  # hide hexes with too few shots to judge points per shot


def season_label(season):
    return f"{season - 1}-{str(season)[-2:]}"


# ---------------------------------------------------------------- data
def load_data():
    teams = pd.read_csv(DATA / "teams.csv")
    hexes = pd.read_csv(DATA / "shot_hexes.csv.gz")
    zones = pd.read_csv(DATA / "zone_season.csv")
    return teams, hexes, zones


def zone_table(zones, team):
    """Share of attempts and points per shot by zone and season, for one team or the league."""
    z = zones if team == LEAGUE else zones[zones["TEAM_ID"] == team]
    t = z.groupby(["SEASON", "ZONE"])[["FGA", "FGM", "PTS"]].sum().reset_index()
    t["SHARE"] = t["FGA"] / t.groupby("SEASON")["FGA"].transform("sum")
    t["PPS"] = t["PTS"] / t["FGA"]
    t["FG_PCT"] = t["FGM"] / t["FGA"]
    return t


def three_rate(zones, team, season):
    t = zone_table(zones, team)
    t = t[t["SEASON"] == season]
    return t.loc[t["ZONE"].isin(["Corner 3", "Above-break 3"]), "SHARE"].sum() if len(t) else np.nan


# ---------------------------------------------------------------- court drawing
def court_traces():
    """Half-court lines in feet, hoop at (0, 0)."""
    arc = np.linspace(np.radians(22.1), np.radians(157.9), 80)
    top = np.linspace(0, np.pi, 40)
    rim = np.linspace(0, 2 * np.pi, 30)
    lines = [
        (np.r_[-25, 25], np.r_[-5.25, -5.25]),                       # baseline
        (np.r_[-25, -25], np.r_[-5.25, 30]), (np.r_[25, 25], np.r_[-5.25, 30]),
        (np.r_[-8, -8, 8, 8], np.r_[-5.25, 13.75, 13.75, -5.25]),   # paint
        (np.r_[-22, -22], np.r_[-5.25, 8.95]), (np.r_[22, 22], np.r_[-5.25, 8.95]),
        (23.75 * np.cos(arc), 23.75 * np.sin(arc)),                 # 3-point arc
        (6 * np.cos(top), 13.75 + 6 * np.sin(top)),                 # free-throw circle
        (4 * np.cos(top), 4 * np.sin(top)),                         # restricted area
        (0.75 * np.cos(rim), 0.75 * np.sin(rim)),                   # rim
        (np.r_[-3, 3], np.r_[-1.25, -1.25]),                        # backboard
    ]
    xs, ys = [], []
    for x, y in lines:  # one trace, segments separated by None
        xs += list(x) + [None]
        ys += list(y) + [None]
    return go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=COURT, width=1),
                      hoverinfo="skip", showlegend=False)


def sync_figure(live, fresh):
    """Copy a freshly built figure's traces and annotations into a FigureWidget on screen.

    Each update builds a complete new figure in Python, then sends only its data to the
    existing chart. Creating a new FigureWidget instead would resend the plotly.js library
    (about 5 MB) every time, which makes the charts lag far behind the slider on Binder.
    """
    with live.batch_update():
        for live_trace, new_trace in zip(live.data, fresh.data):
            props = new_trace.to_plotly_json()
            props.pop("type", None)
            live_trace.update(props, overwrite=True)
        live.layout.annotations = fresh.layout.annotations


# ---------------------------------------------------------------- dashboard
class Dashboard:
    def __init__(self):
        self.teams, self.hexes, self.zones = load_data()
        self._build_controls()
        self._build_shot_map()
        self._build_zone_value()
        for w in (self.season, self.team, self.color_by, self.compare):
            w.observe(self.update, "value")
        self.update()

    # ---- controls shared by both charts
    def _build_controls(self):
        seasons = [(season_label(s), s) for s in range(FIRST, LAST + 1)]
        self.season = widgets.SelectionSlider(options=seasons, value=2019, description="Season",
                                              continuous_update=False,
                                              layout=widgets.Layout(width="480px"))
        # Start the play button on the slider's season, or linking them resets the slider
        self.play = widgets.Play(value=self.season.index, min=0, max=len(seasons) - 1, step=1,
                                 interval=1500,
                                 description="Play the seasons")
        widgets.jslink((self.play, "value"), (self.season, "index"))
        team_opts = [("Whole league", LEAGUE)] + list(zip(self.teams["TEAM"], self.teams["TEAM_ID"]))
        self.team = widgets.Dropdown(options=team_opts, value=LEAGUE, description="Team")
        self.controls = widgets.HBox([self.play, self.season, self.team],
                                     layout=widgets.Layout(align_items="center", flex_flow="row wrap"))

    # ---- RQ1: shot map
    def _build_shot_map(self):
        fig = make_subplots(rows=1, cols=2, horizontal_spacing=0.03)
        for col in (1, 2):
            fig.add_trace(court_traces(), row=1, col=col)
            fig.add_trace(go.Scatter(mode="markers", marker=dict(symbol="hexagon", size=13, line_width=0),
                                     showlegend=False), row=1, col=col)
        fig.update_xaxes(range=[-25.5, 25.5], visible=False, fixedrange=True)
        fig.update_yaxes(range=[-5.75, 30.25], visible=False, fixedrange=True)
        fig.update_yaxes(scaleanchor="x", row=1, col=1)
        fig.update_yaxes(scaleanchor="x2", row=1, col=2)
        fig.update_layout(width=900, height=400, autosize=False, margin=dict(l=10, r=70, t=40, b=10),
                          plot_bgcolor="white", paper_bgcolor="white", font=dict(color=INK))
        self._shot_base = fig  # each update copies this and fills in the hexes
        self.shot_fig = None    # created on the first update, already filled in

        self.color_by = widgets.ToggleButtons(
            options=[("How many shots", "share"), ("Points per shot", "pps")],
            description="Color by", style={"button_width": "130px"})
        self.shot_title = widgets.HTML()
        self.shot_map_panel = widgets.VBox([self.shot_title, self.color_by])

    def _hex_trace_values(self, season, team, mode):
        h = self.hexes[self.hexes["SEASON"] == season]
        if team != LEAGUE:
            h = h[h["TEAM_ID"] == team]
        h = h.groupby(["HX", "HY"])[["FGA", "FGM", "PTS"]].sum().reset_index()
        if h.empty:
            return h
        h["SHARE"] = h["FGA"] / h["FGA"].sum()
        h["PPS"] = h["PTS"] / h["FGA"]
        h["FG_PCT"] = h["FGM"] / h["FGA"]
        if mode == "pps":
            h = h[h["FGA"] >= MIN_FGA[LEAGUE if team == LEAGUE else "team"]]
        else:
            h = h[h["SHARE"] >= 0.0004]  # hide near-empty hexes so the pattern reads
        return h

    def _update_shot_map(self, season, team, mode):
        fig = go.Figure(self._shot_base)  # fresh copy of the empty courts
        for i, s in enumerate((FIRST, season)):
            h = self._hex_trace_values(s, team, mode)
            tr = fig.data[2 * i + 1]
            if h.empty:
                tr.x, tr.y = [], []  # clear it, so the live chart drops the old hexes
                continue
            if mode == "share":
                color, scale, cmin, cmax = h["SHARE"], HEAT, 0, SHARE_MAX
                cbar = dict(title="Share of<br>shots", tickformat=".1%")
            else:
                color, scale, (cmin, cmax) = h["PPS"], VALUE, PPS_RANGE
                cbar = dict(title="Points<br>per shot", tickformat=".1f",
                            tickvals=[0.6, 0.8, 1.0, 1.2, 1.4])
            tr.x, tr.y = h["HX"], h["HY"]
            tr.customdata = np.c_[h["FGA"], h["SHARE"], h["FG_PCT"], h["PPS"]]
            tr.hovertemplate = (f"<b>{season_label(s)}</b><br>%{{customdata[0]:,}} shots "
                                "(%{customdata[1]:.2%} of the season)<br>"
                                "FG%: %{customdata[2]:.1%}<br>Points per shot: %{customdata[3]:.2f}"
                                "<extra></extra>")
            tr.marker.update(color=color, colorscale=scale, cmin=cmin, cmax=cmax,
                             showscale=(i == 1), colorbar=dict(cbar, len=0.9, thickness=12))
        notes = [dict(text=f"<b>{season_label(s)}</b>" + (" (fixed)" if i == 0 else ""),
                      x=x, y=1.06, xref="paper", yref="paper", showarrow=False, font_size=14)
                 for i, (s, x) in enumerate(((FIRST, 0.23), (season, 0.75)))]
        for s, x in ((FIRST, 0.23), (season, 0.75)):
            if self._hex_trace_values(s, team, "share").empty:
                notes.append(dict(text=f"No {season_label(s)} data for this team", x=x, y=0.5,
                                  xref="paper", yref="paper", showarrow=False))
        fig.layout.annotations = notes
        if self.shot_fig is None:  # first draw: create the widget already filled in
            self.shot_fig = go.FigureWidget(fig)
            self.shot_map_panel.children = [self.shot_title, self.color_by, self.shot_fig]
        else:
            sync_figure(self.shot_fig, fig)

        then, now = three_rate(self.zones, team, FIRST), three_rate(self.zones, team, season)
        who = "all NBA shots" if team == LEAGUE else f"shots by the {self.team.label}"
        if np.isnan(then):
            stat = f"In {season_label(season)}, threes were <b style='color:#E8702A'>{now:.0%}</b> of {who}. "
        else:
            stat = (f"Threes were <b>{then:.0%}</b> of {who} in {season_label(FIRST)} and "
                    f"<b style='color:#E8702A'>{now:.0%}</b> in {season_label(season)}. ")
        self.shot_title.value = (
            f"<p style='margin:4px 0'>{stat}"
            + ("Darker hexes = more shots. Watch the mid-range empty out while the rim and the arc fill in."
               if self.color_by.value == "share" else
               "Orange = worth more than one point per shot, blue = less. Hexes with few shots are hidden.")
            + "</p>")

    # ---- RQ2: share vs points per shot
    def _build_zone_value(self):
        fig = go.Figure()
        for zone in ZONE_ORDER:  # path, then current dot, then league dot, for each zone
            c = ZONE_COLORS[zone]
            fig.add_trace(go.Scatter(mode="lines", line=dict(color=c, width=2), opacity=0.45,
                                     hoverinfo="skip", showlegend=False, legendgroup=zone))
            fig.add_trace(go.Scatter(mode="markers+text", name=zone, legendgroup=zone,
                                     marker=dict(color=c, size=14, line=dict(color="white", width=1)),
                                     textposition=LABEL_POS.get(zone, "top center"),
                                     textfont=dict(color=c, size=12)))
            fig.add_trace(go.Scatter(mode="markers", name=f"{zone} (league)", legendgroup=zone,
                                     showlegend=False,
                                     marker=dict(color="white", size=11, line=dict(color=c, width=2))))
        x_max = zone_table(self.zones, LEAGUE)["SHARE"].max()
        team_t = self._all_team_tables()
        x_max = max(x_max, team_t["SHARE"].max()) * 1.05
        y_lo = min(0.6, team_t["PPS"].quantile(0.005))
        y_hi = max(1.4, team_t["PPS"].quantile(0.995))
        fig.add_hline(y=1.0, line=dict(color=COURT, width=1, dash="dot"))
        fig.update_xaxes(title="Share of all shots", tickformat=".0%", range=[-0.01, x_max],
                         gridcolor="#EEE", zeroline=False)
        fig.update_yaxes(title="Points per shot", range=[y_lo, y_hi], gridcolor="#EEE", zeroline=False)
        fig.update_layout(width=900, height=460, autosize=False, plot_bgcolor="white",
                          paper_bgcolor="white", font=dict(color=INK),
                          margin=dict(l=60, r=20, t=20, b=50),
                          legend=dict(orientation="h", y=-0.15, x=0))
        self._value_base = fig  # each update copies this and fills in the dots
        self.value_fig = None   # created on the first update, already filled in

        self.compare = widgets.Checkbox(value=True, description="Show league as hollow dots",
                                        indent=False)
        self.value_title = widgets.HTML()
        self.zone_value_panel = widgets.VBox([self.value_title, self.compare])

    def _all_team_tables(self):
        z = self.zones.groupby(["SEASON", "TEAM_ID", "ZONE"])[["FGA", "PTS"]].sum().reset_index()
        z["SHARE"] = z["FGA"] / z.groupby(["SEASON", "TEAM_ID"])["FGA"].transform("sum")
        z["PPS"] = z["PTS"] / z["FGA"]
        return z

    def _update_zone_value(self, season, team):
        t = zone_table(self.zones, team)
        league = zone_table(self.zones, LEAGUE)
        show_league = team != LEAGUE and self.compare.value
        hover = ("<b>%{fullData.name}</b>, %{customdata[0]}<br>%{x:.1%} of shots<br>"
                 "Points per shot: %{y:.2f}<br>FG%: %{customdata[1]:.1%}<br>"
                 "%{customdata[2]:,} attempts<extra></extra>")
        fig = go.Figure(self._value_base)  # fresh copy of the empty chart
        for k, zone in enumerate(ZONE_ORDER):
            path = t[(t["ZONE"] == zone) & (t["SEASON"] <= season)].sort_values("SEASON")
            now = path[path["SEASON"] == season]
            line, dot, ldot = fig.data[3 * k: 3 * k + 3]
            line.x, line.y = path["SHARE"], path["PPS"]
            dot.x, dot.y, dot.text = now["SHARE"], now["PPS"], [zone] * len(now)
            dot.customdata = np.c_[now["SEASON"].map(season_label), now["FG_PCT"], now["FGA"]]
            dot.hovertemplate = hover
            lnow = league[(league["ZONE"] == zone) & (league["SEASON"] == season)]
            ldot.visible = show_league
            ldot.x, ldot.y = lnow["SHARE"], lnow["PPS"]
            ldot.customdata = np.c_[lnow["SEASON"].map(season_label), lnow["FG_PCT"], lnow["FGA"]]
            ldot.hovertemplate = hover
        if self.value_fig is None:  # first draw: create the widget already filled in
            self.value_fig = go.FigureWidget(fig)
            self.zone_value_panel.children = [self.value_title, self.compare, self.value_fig]
        else:
            sync_figure(self.value_fig, fig)

        name = "the league" if team == LEAGUE else f"the {self.team.label}"
        now = t[t["SEASON"] == season].set_index("ZONE")
        if now.empty:
            msg = f"No data for {name} in {season_label(season)}."
        else:
            best = now["PPS"].idxmax()
            msg = (f"In {season_label(season)}, the best shot for {name} was <b>{best}</b> "
                   f"({now.loc[best, 'PPS']:.2f} points per shot). Mid-range returned "
                   f"<b>{now.loc['Mid-range', 'PPS']:.2f}</b> and made up "
                   f"<b>{now.loc['Mid-range', 'SHARE']:.0%}</b> of shots.")
        self.value_title.value = (
            f"<p style='margin:4px 0'>{msg} Each line is a zone's path since {season_label(FIRST)}: "
            "moving right means more shots, moving up means each shot is worth more. "
            "Press play to watch shots move toward the zones that pay.</p>")

    # ---- wiring
    def update(self, *_):
        season, team = self.season.value, self.team.value
        self.compare.layout.display = "none" if team == LEAGUE else None
        self._update_shot_map(season, team, self.color_by.value)
        self._update_zone_value(season, team)
