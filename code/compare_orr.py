"""Compare this project's model with Orr et al. (2005), the paper it is based on, and check the
paper's CO2 scenario against what has happened since.

Orr, J. C. et al. Anthropogenic ocean acidification over the twenty-first century and its impact
on calcifying organisms. Nature 437, 681-686 (2005). Their surface values come from measured
alkalinity and carbon (GLODAP, centred on 1994) plus 13 ocean models for the future, under the
IPCC IS92a scenario (788 ppm CO2 in 2100). Ours come from the website's model: the surface in
equilibrium with the air, World Ocean Atlas temperature and salinity, alkalinity fixed at 2300.

Averages are by area (cosine of latitude) over the cells the globe gives an Ω (salinity 20 or
more). "Tropics" is taken as 30°S-30°N (the paper's main text does not define it; 20°S-20°N
changes our tropical numbers by 6 µmol/kg or less); the Southern Ocean is everything south of
60°S, as in the paper.

Twenty years later: measured CO2 (Mauna Loa) against IS92a as the IPCC tabulated it, and the
year each modern pathway (SSP baselines, public/data/ssp_co2.json) reaches the CO2 levels at
which the paper puts the Southern Ocean's turn to corrosive.

The website's comparison panel (public/index.html) shows these numbers; code/test_orr.py checks
that they match. Run from the project root: python3 code/compare_orr.py
"""

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ocean_chem as oc  # noqa: E402

# What the paper reports (page numbers in Nature 437). Carbonate ion in µmol/kg.
PAPER = {
    "tropics_1994": 240,              # p. 681, modern surface average (from data)
    "southern_1994": 105,             # p. 681
    "tropics_drop": 29,               # p. 681, preindustrial to modern
    "southern_drop": 18,              # p. 681
    "tropics_2100": (149, 14),        # p. 682, IS92a, median ± 2 sigma
    "southern_2100": (55, 5),         # p. 682
    "southern_threshold": 66,         # p. 682, carbonate ion at which aragonite is just saturated
    # p. 684: when the Southern Ocean's average surface water turns corrosive, under IS92a
    "equilibrium": (550, 2050),       # the equilibrium approach (the same method as this model): ppm, year
    "best": (635, 2070),              # the paper's models plus data
    "ph_drop_so_far": 0.1,            # p. 681, "already", i.e. present day, global (from its refs 1 and 2)
    "ph_drop_2100": (0.3, 0.4),       # p. 681, further drop by 2100 under IS92a
    "is92a_2100": 788,                # p. 682
}
PAPER_YEAR = 2005                     # "present day" for the paper
CO2 = {"preindustrial": 280.0, "2100": float(PAPER["is92a_2100"])}

# IS92a CO2 (ppm) as the IPCC tabulated it: Climate Change 2001 (TAR), Working Group I, Appendix II,
# Table II.2.1. Three versions of the same scenario: the 2001 report's two carbon-cycle models (reference
# settings, column "IS92a"; they start the scenario's emissions in 2000, so 1990 and 2000 are history), and
# the values from the 1996 report (column "IS92a/SAR", ISAM table; emissions from 1990).
IS92A_IPCC = {
    "ISAM (2001)": {1990: 353, 2000: 369, 2010: 390, 2020: 415, 2030: 444, 2040: 475, 2050: 508,
                    2060: 543, 2070: 582, 2080: 623, 2090: 670, 2100: 723},
    "Bern-CC (2001)": {1990: 352, 2000: 367, 2010: 387, 2020: 413, 2030: 439, 2040: 468, 2050: 499,
                       2060: 533, 2070: 568, 2080: 607, 2090: 653, 2100: 703},
    "1996 report": {1990: 354, 2000: 372, 2010: 393, 2020: 418, 2030: 446, 2040: 476, 2050: 509,
                    2060: 544, 2070: 580, 2080: 620, 2090: 664, 2100: 715},
}
CHECK_YEARS = (2010, 2020)            # years the scenario projected (after its emissions start) that have measurements


def load():
    data = json.loads((ROOT / "public/data/surface_1deg.json").read_text(encoding="utf-8"))
    grid = lambda key: np.array([np.nan if v is None else v * data["scale"] for v in data[key]]).reshape(180, 360)  # noqa: E731
    return grid("temperature_c"), grid("salinity_psu")


def mauna_loa():
    co2 = json.loads((ROOT / "public/data/co2_yearly.json").read_text(encoding="utf-8"))
    return dict(zip(co2["years"], co2["ppm"]))


def band_mask(T, S, lat_lo, lat_hi):
    lat = np.repeat(np.arange(-89.5, 90)[:, None], 360, axis=1)
    return ~np.isnan(T) & ~np.isnan(S) & (S >= 20) & (lat >= lat_lo) & (lat <= lat_hi), np.cos(np.radians(lat))


def band_average(xco2, T, S, mask, weight):
    """Area-weighted average carbonate ion (µmol/kg), pH and Ω over the cells in mask."""
    r = oc.carbonate_system(xco2, T[mask], S[mask])
    w = weight[mask]
    return {"co3": float(np.sum(r["co3"] * w) / w.sum() * 1e6), "pH": float(np.sum(r["pH"] * w) / w.sum()),
            "omega": float(np.sum(r["omega"] * w) / w.sum())}


def undersaturation_ppm(T, S, mask, weight):
    """The CO2 (ppm) at which the band's average Ω reaches 1, by bisection."""
    lo, hi = 280.0, 3000.0
    for _ in range(50):
        mid = (lo + hi) / 2
        if band_average(mid, T, S, mask, weight)["omega"] > 1:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def crossing_year(years, ppm, level):
    """The first year a series reaches `level`, on straight lines between its points; None if it never does."""
    for (y0, p0), (y1, p1) in zip(zip(years, ppm), zip(years[1:], ppm[1:])):
        if p0 < level <= p1:
            return y0 + (level - p0) / (p1 - p0) * (y1 - y0)
    return None


def model_numbers(tropics=(-30, 30)):
    T, S = load()
    ml = mauna_loa()
    out = {"co2_1994": ml[1994], "co2_today": ml[PAPER_YEAR]}
    for name, (lo, hi) in (("tropics", tropics), ("southern", (-90, -60))):
        mask, weight = band_mask(T, S, lo, hi)
        for when, xco2 in (("pre", CO2["preindustrial"]), ("1994", ml[1994]), ("today", ml[PAPER_YEAR]), ("2100", CO2["2100"])):
            out[f"{name}_{when}"] = band_average(xco2, T, S, mask, weight)
        out[f"{name}_ppm"] = undersaturation_ppm(T, S, mask, weight)
    return out


def twenty_years_later():
    """Measured CO2 against the IPCC's versions of IS92a, and when each SSP baseline reaches the paper's
    two corrosive levels."""
    ml = mauna_loa()
    ssp = json.loads((ROOT / "public/data/ssp_co2.json").read_text(encoding="utf-8"))
    y0, y1 = CHECK_YEARS
    span = lambda year: (min(v[year] for v in IS92A_IPCC.values()), max(v[year] for v in IS92A_IPCC.values()))  # noqa: E731
    rates = [(v[y1] - v[y0]) / (y1 - y0) for v in IS92A_IPCC.values()]
    return {
        "measured": {y: ml[y] for y in CHECK_YEARS},
        "range": {y: span(y) for y in CHECK_YEARS + (2050, 2100)},
        "measured_rate": (ml[y1] - ml[y0]) / (y1 - y0),
        "is92a_rates": (min(rates), max(rates)),
        "pathways": {p["id"]: {k: crossing_year(p["years"], p["ppm"], PAPER[k][0]) for k in ("equilibrium", "best")}
                     for p in ssp["pathways"]},
    }


def main():
    m = model_numbers()
    alt = model_numbers(tropics=(-20, 20))
    P = PAPER
    print(f"Model at 280 ppm (preindustrial), {m['co2_1994']} ppm (1994), {m['co2_today']} ppm ({PAPER_YEAR}) "
          f"and {CO2['2100']:.0f} ppm (2100, IS92a; all Mauna Loa yearly averages except the first and last)\n")
    print(f"{'Carbonate ion, µmol/kg':42} {'paper':>9} {'model':>7}")
    rows = [("Tropics, 1994", P["tropics_1994"], m["tropics_1994"]["co3"]),
            ("Tropics, 2100", f"{P['tropics_2100'][0]}±{P['tropics_2100'][1]}", m["tropics_2100"]["co3"]),
            ("Southern Ocean, 1994", P["southern_1994"], m["southern_1994"]["co3"]),
            ("Southern Ocean, 2100", f"{P['southern_2100'][0]}±{P['southern_2100'][1]}", m["southern_2100"]["co3"]),
            ("Tropics, preindustrial", P["tropics_1994"] + P["tropics_drop"], m["tropics_pre"]["co3"]),
            ("Tropics, drop preindustrial to 1994", P["tropics_drop"], m["tropics_pre"]["co3"] - m["tropics_1994"]["co3"]),
            ("Southern Ocean, drop preindustrial to 1994", P["southern_drop"], m["southern_pre"]["co3"] - m["southern_1994"]["co3"])]
    for name, paper, model in rows:
        print(f"{name:42} {paper!s:>9} {model:7.0f}")
    print(f"\nSouthern Ocean average turns corrosive (Ω < 1): model {m['southern_ppm']:.0f} ppm; paper "
          f"{P['equilibrium'][0]} ppm with the same equilibrium method, {P['best'][0]} ppm with its models plus data")
    print(f"Southern Ocean average Ω in 2100: paper {P['southern_2100'][0] / P['southern_threshold']:.2f}, model {m['southern_2100']['omega']:.2f}")
    for name in ("tropics", "southern"):
        print(f"pH, {name}: preindustrial to {PAPER_YEAR} {m[name + '_pre']['pH'] - m[name + '_today']['pH']:.3f} "
              f"(paper about {P['ph_drop_so_far']}, global), {PAPER_YEAR} to 2100 {m[name + '_today']['pH'] - m[name + '_2100']['pH']:.3f} "
              f"(paper {P['ph_drop_2100'][0]}-{P['ph_drop_2100'][1]})")
    print(f"With 'tropics' as 20°S-20°N instead: 1994 {alt['tropics_1994']['co3']:.0f}, 2100 {alt['tropics_2100']['co3']:.0f}")

    t = twenty_years_later()
    print("\nTwenty years later. Measured (Mauna Loa) vs the IPCC's versions of IS92a:")
    for y in CHECK_YEARS:
        print(f"  {y}: measured {t['measured'][y]:.1f}, IS92a {t['range'][y][0]}-{t['range'][y][1]}")
    print(f"  growth {CHECK_YEARS[0]}-{CHECK_YEARS[1]}: measured {t['measured_rate']:.2f} ppm/yr; IS92a {t['is92a_rates'][0]:.1f}-{t['is92a_rates'][1]:.1f}")
    print(f"  2050: the paper's IS92a {P['equilibrium'][0]} ppm, the IPCC's {t['range'][2050][0]}-{t['range'][2050][1]}; "
          f"2100: paper {P['is92a_2100']}, IPCC {t['range'][2100][0]}-{t['range'][2100][1]}")
    print(f"Year the Southern Ocean turns corrosive: paper's scenario {P['equilibrium'][1]} (equilibrium, {P['equilibrium'][0]} ppm), "
          f"{P['best'][1]} (best estimate, {P['best'][0]} ppm)")
    for pid, c in t["pathways"].items():
        fmt = lambda y: "after 2100" if y is None else f"{y:.0f}"  # noqa: E731
        print(f"  {pid}: {fmt(c['equilibrium'])} / {fmt(c['best'])}")


if __name__ == "__main__":
    main()
