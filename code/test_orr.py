"""Tests for the comparison with Orr et al. (2005) and for the page's drop-down text.
Run from anywhere: python3 code/test_orr.py   (needs numpy)

  1. Every number in the comparison panel (public/index.html) is what code/compare_orr.py gives:
     the paper's values as the script records them, the model's values as it computes them, and
     the "off by" percentages worked out from both.
  2. The script's model numbers are right: checked against ocean_chem.py for single cells, and
     the "turns corrosive" CO2 really is where the Southern Ocean's average Ω crosses 1.
  3. The paper's values (compare_orr.PAPER) are checked against its text, in
     sources/ocean_acidification_article.pdf (needs pypdf; fails if pypdf is there but the PDF is not).
  4. "Twenty years later": measured CO2 against the IPCC's versions of IS92a, and the year table, match the
     script (and, with IPCC_APPENDIX set to the IPCC's Appendix II PDF, the IS92a values match the IPCC table).
  5. The page: the panel sits left of the calculator on wide screens and after it on narrow
     ones, and every longer text block is inside a closed drop-down with a label.
"""

import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "code"))
import compare_orr as co  # noqa: E402
import ocean_chem as oc  # noqa: E402

page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
m = co.model_numbers()
P = co.PAPER


# ---------------------------------------------------------------- 1. the panel's numbers
class Tables(HTMLParser):
    """Rows of the comparison tables: {row label: [cell texts]}."""
    def __init__(self):
        super().__init__()
        self.rows, self.inside, self.cell, self.row = {}, False, None, None

    def handle_starttag(self, tag, attrs):
        if tag == "table" and ("class", "orr-table") in attrs:
            self.inside = True
        elif self.inside and tag == "tr":
            self.row = []
        elif self.inside and tag in ("th", "td") and self.row is not None:
            self.cell = ""

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append(" ".join(self.cell.split())); self.cell = None
        elif tag == "tr" and self.row:
            self.rows[self.row[0]] = self.row[1:]; self.row = None
        elif tag == "table":
            self.inside = False


tables = Tables()
tables.feed(page)
rows = tables.rows


def pct(model, paper):
    v = round((model - paper) / paper * 100)
    return ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(v)}%"


def pm(pair):
    return f"{pair[0]} ± {pair[1]}"


want = {
    "Tropics, 1994": [str(P["tropics_1994"]), f"{m['tropics_1994']['co3']:.0f}", pct(m["tropics_1994"]["co3"], P["tropics_1994"])],
    "Tropics, 2100": [pm(P["tropics_2100"]), f"{m['tropics_2100']['co3']:.0f}", pct(m["tropics_2100"]["co3"], P["tropics_2100"][0])],
    "Southern Ocean, 1994": [str(P["southern_1994"]), f"{m['southern_1994']['co3']:.0f}", pct(m["southern_1994"]["co3"], P["southern_1994"])],
    "Southern Ocean, 2100": [pm(P["southern_2100"]), f"{m['southern_2100']['co3']:.0f}", pct(m["southern_2100"]["co3"], P["southern_2100"][0])],
}
for band, label in (("tropics", "tropics"), ("southern", "Southern Ocean")):
    drop = m[f"{band}_pre"]["co3"] - m[f"{band}_1994"]["co3"]
    want[f"Drop since preindustrial: {label}"] = [str(P[f"{band}_drop"]), f"{drop:.0f}", pct(drop, P[f"{band}_drop"])]
ph_so_far = sorted(m[f"{b}_pre"]["pH"] - m[f"{b}_today"]["pH"] for b in ("tropics", "southern"))
ph_2100 = sorted(m[f"{b}_today"]["pH"] - m[f"{b}_2100"]["pH"] for b in ("tropics", "southern"))
today = co.PAPER_YEAR
want.update({
    "CO₂ at which the Southern Ocean turns corrosive: equilibrium method (as this model)": [f"{P['equilibrium'][0]} ppm", f"{m['southern_ppm']:.0f} ppm"],
    "CO₂ at which the Southern Ocean turns corrosive: paper's best estimate": [f"{P['best'][0]} ppm", f"{m['southern_ppm']:.0f} ppm"],
    "Southern Ocean Ω in 2100": [f"{P['southern_2100'][0] / P['southern_threshold']:.2f}", f"{m['southern_2100']['omega']:.2f}"],
    f"pH drop, preindustrial to {today}": [f"≈ {P['ph_drop_so_far']}", f"{ph_so_far[0]:.2f}–{ph_so_far[1]:.2f}"],
    f"Further pH drop, {today} to 2100": [f"{P['ph_drop_2100'][0]}–{P['ph_drop_2100'][1]}", f"{ph_2100[0]:.2f}–{ph_2100[1]:.2f}"],
})
tw = co.twenty_years_later()
fmt = lambda y: "after 2100" if y is None else f"{y:.0f}"  # noqa: E731
want["Paper's scenario (IS92a)"] = [str(P["equilibrium"][1]), str(P["best"][1])]
for pid, c in tw["pathways"].items():
    want[pid] = [fmt(c["equilibrium"]), fmt(c["best"])]
body = {k: v for k, v in rows.items() if k not in ("Surface average", "Result", "CO₂ path")}
assert body == want, "\n".join(f"{k}: page {body.get(k)} vs script {want.get(k)}" for k in set(body) | set(want) if body.get(k) != want.get(k))
print(f"ok  all {len(want)} rows of the comparison panel match code/compare_orr.py")

flat = " ".join(page.split())
pre_model, pre_paper = m["tropics_pre"]["co3"], P["tropics_1994"] + P["tropics_drop"]
drop_over = (m["tropics_pre"]["co3"] - m["tropics_1994"]["co3"]) / P["tropics_drop"] - 1
assert 0.2 < drop_over < 0.3 and "overstates its drop since preindustrial times by about a quarter" in flat, drop_over
assert f"model's preindustrial tropical carbonate is {pre_model:.0f}, the paper's {pre_paper}" in flat
assert P["equilibrium"][0] < m["southern_ppm"] < P["best"][0]
assert (f"turns corrosive at {m['southern_ppm']:.0f} ppm: close to the paper's own equilibrium figure ({P['equilibrium'][0]}), "
        f"well before its best estimate ({P['best'][0]})") in flat
assert "8–10% low" in flat and {round(100 * (1 - m[f"southern_{w}"]["co3"] / v)) for w, v in
                                (("1994", P["southern_1994"]), ("2100", P["southern_2100"][0]))} == {8, 10}   # to the nearest 5
assert "30°S–30°N (20°S–20°N changes the model's values by 6 µmol/kg or less)" in flat
alt = co.model_numbers(tropics=(-20, 20))
shift = max(abs(alt[f"tropics_{w}"]["co3"] - m[f"tropics_{w}"]["co3"]) for w in ("1994", "2100"))
assert 5 < shift <= 6.5, shift
assert f"{m['co2_1994']:.0f} ppm (1994), {m['co2_today']:.0f} ppm ({today}" in flat and m["co2_1994"] == 358.75
assert '<h2 id="orr-title">How does this compare to published research?</h2>' in page
link = re.search(r'<a href="https://doi\.org/(10\.1038/nature\d+)" target="_blank" rel="noopener">Orr et al\. \(2005\)</a>', page)
assert link, "the panel links to the paper by its DOI"
# What "too low" and "too high" mean, and that the summary draws the right conclusion from the signs
assert m["southern_1994"]["co3"] < P["southern_1994"] and m["southern_2100"]["co3"] < P["southern_2100"][0]
assert ("less carbonate than the paper (−) means the model makes the water look more corrosive to shells than it is; "
        "more (+) means less corrosive. In the drop rows, + means it exaggerates the acidification so far.") in re.sub(r"<[^>]+>", "", flat)
assert "8–10% low, so it makes that water look more corrosive than it is" in flat
assert m["tropics_pre"]["co3"] - m["tropics_1994"]["co3"] > P["tropics_drop"]
assert "by about a quarter, so it exaggerates how much acidification has already happened" in flat
assert m["southern_ppm"] < P["best"][0] and "near Antarctica the model leans pessimistic" in flat
print("ok  the summaries (a quarter too big a drop, 8–10% low, between the paper's 550 and 635 ppm), what too low or too "
      "high carbonate means, the title and the link to the paper match the script")

# ---------------------------------------------------------------- 2. the script's model numbers
T, S = co.load()
mask, weight = co.band_mask(T, S, -90, -60)
assert mask.sum() > 3000 and np.all(S[mask] >= 20)
r = oc.carbonate_system(788.0, T[mask], S[mask])
assert abs(np.sum(r["co3"] * weight[mask]) / weight[mask].sum() * 1e6 - m["southern_2100"]["co3"]) < 1e-9
one = co.band_average(400.0, np.full((180, 360), 10.0), np.full((180, 360), 35.0), np.ones((180, 360), bool), np.ones((180, 360)))
assert abs(one["co3"] - float(oc.carbonate_system(400, 10, 35)["co3"]) * 1e6) < 1e-9, "the average of a uniform ocean is its value"
below, above = (co.band_average(m["southern_ppm"] + d, T, S, mask, weight)["omega"] for d in (-0.5, 0.5))
assert below > 1 > above, (below, above)
print(f"ok  the script's averages match ocean_chem.py, and the Southern Ocean's average Ω crosses 1 at {m['southern_ppm']:.1f} ppm")

# ---------------------------------------------------------------- 3. the paper's values, from its text
try:
    import pypdf
except ImportError:
    pypdf = None
if pypdf is None:
    print("skip  checking the paper's values against its PDF (needs pypdf: pip install pypdf)")
else:
    pdf = ROOT / "sources" / "ocean_acidification_article.pdf"
    assert pdf.is_file() and pdf.stat().st_size > 100000, f"{pdf} is missing or a stub; the paper's values can't be checked"
    text = " ".join("".join(pg.extract_text() for pg in pypdf.PdfReader(str(pdf)).pages).split())
    for phrase in (f"Southern Ocean of {P['southern_1994']}", f"tropical waters of {P['tropics_1994']}",
                   f"{P['tropics_drop']} mmol kg21 in the tropics and {P['southern_drop']} mmol kg21 in the Southern Ocean",
                   f"declines to {P['tropics_2100'][0]} ^ {P['tropics_2100'][1]}", f"dip to {P['southern_2100'][0]} ^ {P['southern_2100'][1]}",
                   f"undersaturated ({P['southern_threshold']}", f"already {P['ph_drop_so_far']} unit lower",
                   f"another {P['ph_drop_2100'][0]}–{P['ph_drop_2100'][1]} units lower", f"({P['is92a_2100']} p.p.m.v. in the year 2100)",
                   f"with the equilibrium approach, we predict that average surface waters in the Southern Ocean become undersaturated "
                   f"when atmospheric CO2 is {P['equilibrium'][0]} p.p.m.v. (in the year {P['equilibrium'][1]} under IS92a)",
                   f"undersaturation will occur at {P['best'][0]} p.p.m.v. (in the year {P['best'][1]})", "south of 60 8 S"):
        assert phrase in text, phrase
    doi = re.search(r"doi:(10\.1038/nature\d+)", text)
    assert doi and doi.group(1) == link.group(1), (doi and doi.group(1), link.group(1))
    print(f"ok  every value in compare_orr.PAPER is in the paper's text ({pdf.name}), and the link's DOI is the paper's")

# ---------------------------------------------------------------- 4. twenty years later
ms, rg = tw["measured"], tw["range"]
assert all(rg[y][0] <= ms[y] <= rg[y][1] for y in co.CHECK_YEARS), (ms, rg)                          # "inside the range"
assert all(ms[y] - rg[y][0] < (rg[y][1] - rg[y][0]) / 2 for y in co.CHECK_YEARS)                     # "near the low end"
assert tw["measured_rate"] < tw["is92a_rates"][0], "a little slower"
y0, y1 = co.CHECK_YEARS
assert (f"Measured CO₂ ({ms[y0]:.0f} ppm in {y0}, {ms[y1]:.0f} in {y1}) is inside the range of the IPCC's versions of the "
        f"paper's scenario ({rg[y0][0]}–{rg[y0][1]} and {rg[y1][0]}–{rg[y1][1]})") in flat
assert f"They give {rg[y0][0]}–{rg[y0][1]} ppm for {y0}, {rg[y1][0]}–{rg[y1][1]} for {y1}, {rg[2050][0]}–{rg[2050][1]} for 2050" in flat
assert f"rose {tw['measured_rate']:.1f} ppm a year in the 2010s against their {tw['is92a_rates'][0]:.1f}–{tw['is92a_rates'][1]:.1f}" in flat
assert f"{P['equilibrium'][0]} ppm by 2050, where the IPCC's versions reach {rg[2050][0]}–{rg[2050][1]}" in flat
assert f"{rg[2100][0]}–{rg[2100][1]} for 2100" in flat and f"{P['equilibrium'][0]} ppm in {P['equilibrium'][1]} and {P['is92a_2100']} in 2100" in flat
ipcc = os.environ.get("IPCC_APPENDIX")         # the IPCC's Appendix II PDF, if you have it: check every value typed in
if ipcc and pypdf:
    pages = [pg.extract_text() for pg in pypdf.PdfReader(ipcc).pages]
    def column(model, col):
        page = next(x for x in pages if f"{model} model (reference)" in x)
        block = page[page.index(f"{model} model (reference)"):]
        return {int(line.split()[0]): int(line.split()[col]) for line in block.splitlines()
                if line[:4].isdigit() and len(line.split()) == 13}
    for name, (model, col) in {"ISAM (2001)": ("ISAM", 11), "Bern-CC (2001)": ("Bern−CC", 11), "1996 report": ("ISAM", 12)}.items():
        got = column(model, col)
        assert {y: got[y] for y in co.IS92A_IPCC[name]} == co.IS92A_IPCC[name], name
    print("ok  every IS92a value in compare_orr.py matches the IPCC table")
else:
    print("skip  checking the IS92a values against the IPCC table (set IPCC_APPENDIX to its PDF)")
by_2050 = [pid for pid, c in tw["pathways"].items() if c["equilibrium"] is not None and c["equilibrium"] <= P["equilibrium"][1]]
assert by_2050 == ["SSP5"] and "Only the highest modern pathway, SSP5, gets to 550 that soon" in flat, by_2050
assert all(c["equilibrium"] is not None for c in tw["pathways"].values()), "every baseline crosses 550 this century"
assert f"crosses its best estimate in {fmt(tw['pathways']['SSP2']['best'])}, a few years later than the paper's {P['best'][1]}" in flat
assert f"SSP5 crosses it in {fmt(tw['pathways']['SSP5']['best'])}, a decade before the paper's {P['best'][1]}" in flat
assert 5 <= tw["pathways"]["SSP2"]["best"] - P["best"][1] <= 8 and 8 <= P["best"][1] - tw["pathways"]["SSP5"]["best"] <= 12
assert co.crossing_year([2000, 2010], [400, 500], 450) == 2005 and co.crossing_year([2000, 2010], [400, 500], 600) is None
print("ok  twenty years later: measured CO2 is inside the IPCC's IS92a range, near its low end, and grew a little slower; the year table and notes match")

# ---------------------------------------------------------------- 5. the page
intro = page[page.index('<div class="intro">'):page.index('<div class="explore">')]
assert intro.index('id="calculator"') < intro.index('class="card orr-card"'), "on a phone the calculator comes first"
wide = re.search(r"@media \(min-width: [\d.]+rem\) \{(.*?)\n    \}", page, re.S).group(1)
assert 'grid-template-areas: "orr calc"' in wide and ".intro { grid-template-areas: \"calc\" \"orr\"; }" in page
print("ok  the comparison sits left of the calculator on wide screens, and below it on narrow ones")


class Blocks(HTMLParser):
    """Find every .note and long .hint paragraph, and whether it is inside a <details>."""
    def __init__(self):
        super().__init__()
        self.depth, self.noscript, self.found, self.details, self.text, self.cls = 0, 0, [], [], None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "details":
            self.depth += 1; self.details.append(a)
        if tag == "noscript":
            self.noscript += 1
        if tag == "p" and {"note", "hint"} & set((a.get("class") or "").split()):
            self.text, self.cls = "", a.get("class")

    def handle_data(self, data):
        if self.text is not None:
            self.text += data

    def handle_endtag(self, tag):
        if tag == "details":
            self.depth -= 1
        if tag == "noscript":
            self.noscript -= 1
        if tag == "p" and self.text is not None:
            self.found.append((" ".join(self.text.split()), self.cls, self.depth > 0, self.noscript > 0)); self.text = None


blocks = Blocks()
blocks.feed(page)
loose = [(t[:60], c) for t, c, inside, nos in blocks.found if not inside and not nos and (c == "note" or len(t) > 160)]
assert loose == [], loose
assert all("open" not in d for d in blocks.details), "drop-downs start closed"
summaries = re.findall(r"<details class=\"more\">\s*<summary>([^<]+)</summary>", page)
assert len(summaries) == len(blocks.details) == page.count("<details") == 9, summaries
hidden = [t for t, c, inside, _ in blocks.found if inside]
assert len(hidden) >= 10 and any(t.startswith("Assumes surface water") for t in hidden)
assert 'aria-describedby="alk-hint"' in page and 'aria-describedby="globe-description"' in page
print(f"ok  every note and long hint ({len(hidden)}) is in one of {len(summaries)} closed drop-downs: {', '.join(summaries)}")

# The two parts of the panel are tabs (public/tabs.js). Without JavaScript the tab row stays hidden and
# both parts show; with it, one part shows at a time.
tablist = re.search(r'<div class="tabs" role="tablist" aria-label="(Comparison with the paper)" hidden>(.*?)</div>', page, re.S)
assert tablist, "the tab row starts hidden, so a page without JavaScript shows both parts"
tabs = re.findall(r'<button type="button" role="tab" id="([^"]+)" aria-controls="([^"]+)">([^<]+)</button>', tablist.group(2))
assert [(c, label) for _, c, label in tabs] == [("orr-panel-model", "Model vs paper"), ("orr-panel-later", "20 years later")], tabs
for tab_id, panel_id, _ in tabs:
    tag = re.search(rf'<div role="tabpanel" id="{panel_id}"[^>]*>', page).group(0)
    assert f'aria-labelledby="{tab_id}"' in tag and "hidden" not in tag, tag
model_panel = page[page.index('id="orr-panel-model"'):page.index('id="orr-panel-later"')]
later_panel = page[page.index('id="orr-panel-later"'):page.index("</section>", page.index('id="orr-panel-later"'))]
assert "Carbonate ion, the building block of shells" in model_panel and "Why the differences" in model_panel
assert "Twenty years later" in later_panel and "About this check" in later_panel and "Carbonate ion" not in later_panel
assert page.index('src="/tabs.js" defer') > page.index('id="orr-panel-later"')

import shutil, subprocess, json  # noqa: E401,E402
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
runner = shutil.which("node") or (JSC if Path(JSC).exists() else None)
if runner is None:
    print("skip  running tabs.js: no node or jsc found")
else:
    harness = r"""
      function El(id, attrs) { this.id = id; this.attrs = attrs || {}; this.hidden = "hidden" in this.attrs; this.tabIndex = 0;
        this.listeners = {}; this.focused = false; }
      El.prototype.getAttribute = function (k) { return k in this.attrs ? this.attrs[k] : null; };
      El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
      El.prototype.addEventListener = function (t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); };
      El.prototype.focus = function () { doc.active = this; };
      El.prototype.fire = function (t, ev) { ev = ev || {}; ev.prevented = false; ev.preventDefault = function () { ev.prevented = true; };
        (this.listeners[t] || []).forEach(function (f) { f(ev); }); return ev; };
      var byId = {};
      function mk(id, attrs) { var e = new El(id, attrs); byId[id] = e; return e; }
      var tabA = mk("orr-tab-model", { role: "tab", "aria-controls": "orr-panel-model" }),
          tabB = mk("orr-tab-later", { role: "tab", "aria-controls": "orr-panel-later" });
      mk("orr-panel-model", { role: "tabpanel" }); mk("orr-panel-later", { role: "tabpanel" });
      var list = mk("list", { role: "tablist", hidden: "" });
      list.querySelectorAll = function () { return [tabA, tabB]; };
      var broken = mk("broken", { role: "tablist", hidden: "" }), lone = mk("lone", { role: "tab", "aria-controls": "missing" });
      broken.querySelectorAll = function () { return [lone]; };
      var doc = { active: null, getElementById: function (id) { return byId[id] || null; },
                  querySelectorAll: function () { return [list, broken]; } };
      function state() { return { list: list.hidden, sel: [tabA.attrs["aria-selected"], tabB.attrs["aria-selected"]],
        idx: [tabA.tabIndex, tabB.tabIndex], hid: [byId["orr-panel-model"].hidden, byId["orr-panel-later"].hidden],
        focus: doc.active && doc.active.id, broken: broken.hidden }; }
      var out = {}, made = Tabs.start(doc);
      out.made = made.map(function (m) { return m !== null; });
      out.start = state();
      tabB.fire("click"); out.click = state();
      out.right = tabB.fire("keydown", { key: "ArrowRight" }).prevented; out.wrap = state();
      tabA.fire("keydown", { key: "End" }); out.end = state();
      tabB.fire("keydown", { key: "Home" }); out.home = state();
      out.other = tabA.fire("keydown", { key: "a" }).prevented; out.afterOther = state();
      tabA.fire("keydown", { key: "ArrowLeft" }); out.left = state();
    """
    src = (ROOT / "public" / "tabs.js").read_text(encoding="utf-8")
    body = src + "\n" + harness + "\n(typeof print === 'function' ? print : console.log)(JSON.stringify(out));"
    done = subprocess.run([runner, "-e", body], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    T = json.loads(done.stdout.strip().splitlines()[-1])
    a_on = {"list": False, "sel": ["true", "false"], "idx": [0, -1], "hid": [False, True], "broken": True}
    b_on = {"list": False, "sel": ["false", "true"], "idx": [-1, 0], "hid": [True, False], "broken": True}
    strip = lambda s: {k: v for k, v in s.items() if k != "focus"}  # noqa: E731
    assert T["made"] == [True, False], "a tab list whose panel is missing is left alone (everything shows)"
    assert strip(T["start"]) == a_on and T["start"]["focus"] is None, T["start"]         # first tab shown; focus not stolen
    assert strip(T["click"]) == b_on, T["click"]
    assert T["right"] is True and strip(T["wrap"]) == a_on and T["wrap"]["focus"] == "orr-tab-model", T["wrap"]   # wraps round
    assert strip(T["end"]) == b_on and T["end"]["focus"] == "orr-tab-later"
    assert strip(T["home"]) == a_on and T["home"]["focus"] == "orr-tab-model"
    assert T["other"] is False and strip(T["afterOther"]) == a_on, "other keys do nothing"
    assert strip(T["left"]) == b_on and T["left"]["focus"] == "orr-tab-later"
    print("ok  tabs: the first part shows, clicking or the arrow, Home and End keys switch parts (moving focus with "
          "the keys), and without JavaScript both parts show")

print("\nAll tests passed.")
