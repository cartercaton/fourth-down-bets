"""Team names and stadium locations."""

# The Odds API uses full team names; nflverse uses abbreviations.
FULL_TO_ABBR = {
    "Arizona Cardinals": "ARI", "Atlanta Falcons": "ATL", "Baltimore Ravens": "BAL", "Buffalo Bills": "BUF",
    "Carolina Panthers": "CAR", "Chicago Bears": "CHI", "Cincinnati Bengals": "CIN", "Cleveland Browns": "CLE",
    "Dallas Cowboys": "DAL", "Denver Broncos": "DEN", "Detroit Lions": "DET", "Green Bay Packers": "GB",
    "Houston Texans": "HOU", "Indianapolis Colts": "IND", "Jacksonville Jaguars": "JAX", "Kansas City Chiefs": "KC",
    "Las Vegas Raiders": "LV", "Los Angeles Chargers": "LAC", "Los Angeles Rams": "LA", "Miami Dolphins": "MIA",
    "Minnesota Vikings": "MIN", "New England Patriots": "NE", "New Orleans Saints": "NO", "New York Giants": "NYG",
    "New York Jets": "NYJ", "Philadelphia Eagles": "PHI", "Pittsburgh Steelers": "PIT", "San Francisco 49ers": "SF",
    "Seattle Seahawks": "SEA", "Tampa Bay Buccaneers": "TB", "Tennessee Titans": "TEN", "Washington Commanders": "WAS",
}
ABBR_TO_FULL = {v: k for k, v in FULL_TO_ABBR.items()}

# nflverse stadium_id -> (name, latitude, longitude). Used for kickoff weather forecasts.
STADIUMS = {
    "ATL97": ("Mercedes-Benz Stadium", 33.7554, -84.4008), "BAL00": ("M&T Bank Stadium", 39.2780, -76.6227),
    "BOS00": ("Gillette Stadium", 42.0909, -71.2643), "BUF00": ("Highmark Stadium", 42.7738, -78.7870),
    "CAR00": ("Bank of America Stadium", 35.2258, -80.8528), "CHI98": ("Soldier Field", 41.8623, -87.6167),
    "CIN00": ("Paycor Stadium", 39.0954, -84.5160), "CLE00": ("Huntington Bank Field", 41.5061, -81.6995),
    "DAL00": ("AT&T Stadium", 32.7473, -97.0945), "DEN00": ("Empower Field at Mile High", 39.7439, -105.0201),
    "DET00": ("Ford Field", 42.3400, -83.0456), "GNB00": ("Lambeau Field", 44.5013, -88.0622),
    "HOU00": ("NRG Stadium", 29.6847, -95.4107), "IND00": ("Lucas Oil Stadium", 39.7601, -86.1639),
    "JAX00": ("EverBank Stadium", 30.3239, -81.6373), "KAN00": ("Arrowhead Stadium", 39.0489, -94.4839),
    "LAX01": ("SoFi Stadium", 33.9535, -118.3392), "LON00": ("Wembley Stadium", 51.5560, -0.2796),
    "LON02": ("Tottenham Hotspur Stadium", 51.6043, -0.0664), "MAD01": ("Bernabeu", 40.4531, -3.6883),
    "MEL00": ("Melbourne Cricket Ground", -37.8200, 144.9834), "MEX00": ("Estadio Banorte", 19.3029, -99.1505),
    "MIA00": ("Hard Rock Stadium", 25.9580, -80.2389), "MIN01": ("U.S. Bank Stadium", 44.9737, -93.2581),
    "MUN01": ("Allianz Arena", 48.2188, 11.6247), "NAS00": ("Nissan Stadium", 36.1665, -86.7713),
    "NOR00": ("Caesars Superdome", 29.9511, -90.0812), "NYC01": ("MetLife Stadium", 40.8135, -74.0745),
    "PAR00": ("Stade de France", 48.9244, 2.3601), "PHI00": ("Lincoln Financial Field", 39.9008, -75.1675),
    "PHO00": ("State Farm Stadium", 33.5276, -112.2626), "PIT00": ("Acrisure Stadium", 40.4468, -80.0158),
    "RIO00": ("Maracana Stadium", -22.9121, -43.2302), "SEA00": ("Lumen Field", 47.5952, -122.3316),
    "SFO01": ("Levi's Stadium", 37.4030, -121.9700), "TAM00": ("Raymond James Stadium", 27.9759, -82.5033),
    "VEG00": ("Allegiant Stadium", 36.0909, -115.1833), "WAS00": ("Northwest Stadium", 38.9076, -76.8645),
}

# Stadiums with a roof that can open or close (the decision is made close to kickoff)
RETRACTABLE = {"ATL97", "DAL00", "HOU00", "IND00", "PHO00"}
