"""Tests for ../app.py and ../public/index.html. Run: python3 test_app.py   (needs flask)

Expected pH and aragonite omega values come from PyCO2SYS 1.8.3, an
independent implementation: Lueker 2000 constants, total alkalinity
2300 umol/kg, sulfate and fluoride off, input as dry-air xCO2 in ppm. The API
returns the unrounded values.
"""

import itertools
import math
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Vercel only looks for these at the top level of the repo. If one is moved, the
# website silently stops deploying, so fail here first with a clear message.
for name in ("app.py", "requirements.txt", ".python-version", "public/index.html"):
    assert (ROOT / name).is_file(), f"{name} must stay at the top level of the repo (Vercel looks for it there)"
assert "flask" in (ROOT / "requirements.txt").read_text().lower(), "requirements.txt must list flask"
print("ok  Vercel's files are at the top level: app.py, requirements.txt, .python-version, public/index.html")

sys.path.insert(0, str(ROOT))
import app as web  # noqa: E402

client = web.app.test_client()
TOL = 0.0005          # pH
TOL_OMEGA = 0.001     # aragonite omega (runs from about 0.4 to 5.8 in the allowed box)


def close(a, b, tol, name):
    assert abs(a - b) <= tol, f"{name}: got {a}, expected {b} (tol {tol})"
    print(f"ok  {name}: {a:.4f}")


def get_result(co2, temp, sal):
    response = client.get(f"/api/ph?co2={co2}&temp={temp}&sal={sal}")
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def get_ph(co2, temp, sal):
    return get_result(co2, temp, sal)["pH"]


def get_omega(co2, temp, sal):
    return get_result(co2, temp, sal)["omega"]


def rejects(args, word):
    """read_inputs must raise ValueError and its message must contain word."""
    try:
        web.read_inputs(args)
    except ValueError as err:
        assert word in str(err), f"{args}: message {err!r} lacks {word!r}"
    else:
        raise AssertionError(f"accepted {args}")


GOOD = {"co2": "425", "temp": "15", "sal": "35"}

# 1. read_inputs: ordinary case gives floats
assert web.read_inputs(GOOD) == {"co2": 425.0, "temp": 15.0, "sal": 35.0, "alk": 2300.0}   # alk is optional
assert all(isinstance(v, float) for v in web.read_inputs(GOOD).values())
print("ok  read_inputs: valid input -> floats")

# 2. read_inputs: both edges of every range are allowed, just outside is not
RANGES = {**web.LIMITS, **{name: (low, high) for name, (low, high, _) in web.OPTIONAL.items()}}
assert RANGES["alk"] == (1000, 2700), RANGES
for name, (low, high) in RANGES.items():
    for edge in (low, high):
        assert web.read_inputs({**GOOD, name: str(edge)})[name] == edge
    rejects({**GOOD, name: str(low - 0.01)}, name)
    rejects({**GOOD, name: str(high + 0.01)}, name)
print("ok  read_inputs: edges accepted, just-outside rejected (all 4 inputs)")

# 3. read_inputs: missing, empty, junk, nan and inf are all rejected
for name in RANGES:
    if name in web.LIMITS:
        rejects({k: v for k, v in GOOD.items() if k != name}, name)
    for junk in ("", "abc", "4 2 5", "nan", "inf", "-inf"):
        rejects({**GOOD, name: junk}, name)
print("ok  read_inputs: missing / empty / junk / nan / inf rejected")

# 4. API matches the independent values: default, one slider at a time, all three
close(get_ph(425, 15, 35), 8.0302, TOL, "default (425 ppm, 15 C, 35)")
close(get_ph(280, 15, 35), 8.1824, TOL, "CO2 only (280 ppm)")
close(get_ph(425, -2, 35), 8.0065, TOL, "temperature only (-2 C)")
close(get_ph(425, 15, 30), 8.0457, TOL, "salinity only (30)")
close(get_ph(700, 5, 30), 7.8328, TOL, "all three moved")
close(get_omega(425, 15, 35), 2.3417, TOL_OMEGA, "omega: default (425 ppm, 15 C, 35)")
close(get_omega(280, 15, 35), 3.1089, TOL_OMEGA, "omega: CO2 only (280 ppm)")
close(get_omega(425, -2, 35), 1.2075, TOL_OMEGA, "omega: temperature only (-2 C)")
close(get_omega(425, 15, 30), 2.2306, TOL_OMEGA, "omega: salinity only (30)")
close(get_omega(700, 5, 30), 0.9887, TOL_OMEGA, "omega: all three moved (just corrosive)")

# 5. Every corner of the allowed box: (pH, omega)
corners = {
    (250, -2, 20): (8.2705, 1.4658), (250, -2, 42): (8.2041, 1.9743),
    (250, 35, 20): (8.2887, 5.7712), (250, 35, 42): (8.1758, 5.7623),
    (1100, -2, 20): (7.6610, 0.3894), (1100, -2, 42): (7.6135, 0.5722),
    (1100, 35, 20): (7.7558, 2.1826), (1100, 35, 42): (7.6752, 2.5276),
}
# The old 1000 ppm corners, checked before the limit was raised to 1100 (SSP5 reaches 1,089 ppm by 2100)
for point, (ph, omega) in {(1000, -2, 20): (7.7012, 0.4262), (1000, -2, 42): (7.6530, 0.6241),
                           (1000, 35, 20): (7.7926, 2.3507), (1000, 35, 42): (7.7102, 2.6995)}.items():
    close(get_ph(*point), ph, TOL, f"{point} pH")
    close(get_omega(*point), omega, TOL_OMEGA, f"{point} omega")
assert set(corners) == set(itertools.product(*[(lo, hi) for lo, hi in web.LIMITS.values()]))
for point, (ph, omega) in corners.items():
    close(get_ph(*point), ph, TOL, f"corner {point} pH")
    close(get_omega(*point), omega, TOL_OMEGA, f"corner {point} omega")

# 6. Physics direction: more CO2 -> strictly lower pH and omega;
#    warmer water (same CO2 and salinity) -> strictly higher omega
phs = [get_ph(x, 15, 35) for x in (250, 425, 700, 1000)]
assert all(a > b for a, b in zip(phs, phs[1:])), phs
print(f"ok  more CO2 -> lower pH: {[round(p, 3) for p in phs]}")
omegas = [get_omega(x, 15, 35) for x in (250, 425, 700, 1000)]
assert all(a > b for a, b in zip(omegas, omegas[1:])), omegas
print(f"ok  more CO2 -> lower omega: {[round(o, 3) for o in omegas]}")
warm = [get_omega(425, t, 35) for t in (-2, 5, 15, 25, 35)]
assert all(a < b for a, b in zip(warm, warm[1:])), warm
print(f"ok  warmer -> higher omega: {[round(o, 3) for o in warm]}")

# 7. The response has pH and omega and echoes the inputs it used
data = client.get("/api/ph?co2=700&temp=5&sal=30").get_json()
assert set(data) == {"pH", "omega", "co2", "temp", "sal", "alk", "ca", "co3", "ksp",
                     "fco2", "k0", "co2aq", "k1", "hco3", "k2", "dic", "h"}, data
assert (data["co2"], data["temp"], data["sal"], data["alk"]) == (700.0, 5.0, 30.0, 2300.0), data
print("ok  response has pH, omega and echoes co2, temp, sal, alk")

# 7a. The parts of omega = [Ca] x [CO3] / Ksp that the page shows: they really multiply out to omega,
#     calcium follows salinity, Ksp follows temperature, and CO2 changes only the carbonate
import ocean_chem as oc  # noqa: E402
for co2, temp, sal in [(700, 5, 30), (425, 15, 35), (280, -2, 34), (1100, 30, 38)]:
    d = client.get(f"/api/ph?co2={co2}&temp={temp}&sal={sal}").get_json()
    assert abs(d["ca"] * d["co3"] / d["ksp"] - d["omega"]) < 1e-12 * d["omega"], d
    assert d["ca"] == float(oc.calcium(sal)) and d["ksp"] == float(oc.ksp_aragonite(temp, sal)), d
    assert d["co3"] == float(oc.carbonate_system(co2, temp, sal)["co3"]), d
assert abs(client.get("/api/ph?co2=425&temp=15&sal=35").get_json()["ca"] * 1e3 - 10.28) < 0.01
lo, hi = (client.get(f"/api/ph?co2={c}&temp=15&sal=35").get_json() for c in (280, 1000))
assert lo["ca"] == hi["ca"] and lo["ksp"] == hi["ksp"] and hi["co3"] < lo["co3"], "CO2 lowers only the carbonate"
cold, warm = (client.get(f"/api/ph?co2=425&temp={t_}&sal=35").get_json() for t_ in (0, 30))
assert 0.68 < cold["ksp"] * 1e6 < 0.69 and 0.63 < warm["ksp"] * 1e6 < 0.64, (cold["ksp"], warm["ksp"])   # the page quotes these
assert cold["co3"] < 0.6 * warm["co3"], "cold water's low omega comes mostly from its low carbonate"
# 7b'. The steps from air to carbonate the page shows: each equilibrium holds, carbon adds up, and the
#      [H+] found really balances the alkalinity
for co2, temp, sal, alk in [(425, 15, 35, 2300), (700, 5, 30, 2300), (280, 28, 36, 2350), (1100, -1, 34, 2150)]:
    d = client.get(f"/api/ph?co2={co2}&temp={temp}&sal={sal}&alk={alk}").get_json()
    assert abs(d["co2aq"] - d["k0"] * d["fco2"]) < 1e-15, d                                  # step 1
    assert abs(d["h"] * d["hco3"] / d["co2aq"] / d["k1"] - 1) < 1e-9, d                      # step 2
    assert abs(d["h"] * d["co3"] / d["hco3"] / d["k2"] - 1) < 1e-9, d                        # step 3
    assert abs(d["co2aq"] + d["hco3"] + d["co3"] - d["dic"]) < 1e-15, d                     # carbon adds up
    assert abs(-math.log10(d["h"]) - d["pH"]) < 1e-12, d
    s, t_ = sal, temp
    kb, kw, bt = oc.kb(t_, s), oc.kw(t_, s), oc.total_boron(s)
    balance = d["hco3"] + 2 * d["co3"] + bt * kb / (kb + d["h"]) + kw / d["h"] - d["h"]
    assert abs(balance * 1e6 - alk) < 1e-6, (balance * 1e6, alk)                              # the alkalinity balance
    assert d["hco3"] > 0.5 * d["dic"] and d["hco3"] > 5 * d["co3"], ("mostly bicarbonate", d["hco3"] / d["dic"])
    assert d["fco2"] < co2 * 1e-6, "fugacity is a little below the dry-air mole fraction (water vapor, non-ideal gas)"
lo, hi = (client.get(f"/api/ph?co2={c}&temp=15&sal=35").get_json() for c in (425, 850))
assert hi["h"] > lo["h"] and hi["hco3"] > lo["hco3"] and hi["co3"] < lo["co3"], "more CO2: more H+ and HCO3, less CO3"
print("ok  the air-to-carbonate steps hold (K0, K1, K2), carbon adds up to DIC, the [H+] balances the alkalinity, "
      "and doubling CO2 raises H+ and bicarbonate while carbonate falls")
print("ok  ca x co3 / ksp = omega exactly; calcium follows salinity (10.28 mmol/kg at 35), Ksp only temperature and "
      "salinity (0.68 at 0 C, 0.63 at 30 C), and CO2 lowers only the carbonate")

# 7b. Local alkalinity: alk=2300 is exactly the default; more alkalinity -> higher pH and omega; and the
#     pH returned really does give the requested alkalinity (worked back with the alkalinity equation)
import ocean_chem as oc  # noqa: E402
assert client.get("/api/ph?co2=425&temp=15&sal=35&alk=2300").get_json() == get_result(425, 15, 35)
by_alk = [client.get(f"/api/ph?co2=425&temp=5&sal=33&alk={a}").get_json() for a in (1000, 1800, 2150, 2300, 2450, 2700)]
assert all(a["pH"] < b["pH"] and a["omega"] < b["omega"] for a, b in zip(by_alk, by_alk[1:])), by_alk
for d in by_alk:
    h = 10 ** -d["pH"]
    co2 = oc.k0(5, 33) * oc.xco2_to_fco2(425, 5, 33)
    K1, K2, KB = oc.k1(5, 33), oc.k2(5, 33), oc.kb(5, 33)
    alk = K1 * co2 / h + 2 * K1 * K2 * co2 / h**2 + oc.total_boron(33) * KB / (KB + h) + oc.kw(5, 33) / h - h
    assert abs(alk * 1e6 - d["alk"]) < 1e-6, (alk * 1e6, d)
assert 0.1 < by_alk[0]["omega"] < 1 < by_alk[-1]["omega"], by_alk     # 1000 is corrosive, 2700 is not
for query in ("alk=999", "alk=2701", "alk=abc", "alk="):
    response = client.get("/api/ph?co2=425&temp=15&sal=35&" + query)
    assert response.status_code == 400 and "alk" in response.get_json()["error"], (query, response.get_json())
print("ok  alk: 2300 = the default, more alkalinity -> higher pH and omega, the pH solves the alkalinity "
      "equation for the alk given, and values outside 1000-2700 are refused")

# 8. Bad requests get a 400 with a JSON error, not a crash
for query, word in [("", "co2"), ("co2=425&temp=15", "sal"), ("co2=abc&temp=15&sal=35", "co2"),
                    ("co2=425&temp=99&sal=35", "temp"), ("co2=425&temp=15&sal=nan", "sal")]:
    response = client.get("/api/ph?" + query)
    assert response.status_code == 400, (query, response.status_code)
    assert word in response.get_json()["error"], (query, response.get_json())
assert client.post("/api/ph?" + "co2=425&temp=15&sal=35").status_code == 405
print("ok  bad input -> 400 with message; POST -> 405")

# 9. Only the page, the API and the files in public/ are served: no repo files leak,
#    and no path can climb out of public/
for path in ("/app.py", "/code/ocean_chem.py", "/requirements.txt", "/journal/x.jsonl",
             "/sources/mauna_loa_co2.csv", "/static/index.html", "/public/index.html",
             "/../app.py", "/data/../../app.py", "/%2e%2e/app.py", "/data/%2e%2e/%2e%2e/app.py",
             "/data/", "/data/nope.json"):
    response = client.get(path)
    assert response.status_code == 404, (path, response.status_code)
    response.close()
print("ok  repo files are not served; paths that climb out of public/ are refused")

# 9b. Like Vercel, locally the files in public/ are served from the site root (the globe needs these)
for path, kind in (("/globe.js", "javascript"), ("/data/surface_1deg.json", "json"), ("/data/alkalinity_1deg.json", "json")):
    response = client.get(path)
    assert response.status_code == 200 and kind in response.headers["Content-Type"], (path, response.headers)
    assert len(response.get_data()) > 1000, path
    response.close()
print("ok  /globe.js, /data/surface_1deg.json and /data/alkalinity_1deg.json are served")

# 10. The home page is served and has the three sliders and the assumption note
home = client.get("/")
page = home.get_data(as_text=True)
home.close()
assert home.status_code == 200 and '<input id="co2"' in page and "2300" in page
assert 'id="ph"' in page and 'id="omega"' in page and 'id="saturation"' in page
assert "data.omega" in page          # the script shows the omega the API returns
print("ok  home page served, with pH and omega readouts")


class SliderFinder(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sliders = {}
        self.checkboxes = {}
        self.label_for = set()   # ids that a <label for=...> points at
        self.in_label = 0
        self.nested = []         # form controls found inside a <label> (invalid HTML)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "label":
            self.in_label += 1
            self.label_for.add(attrs.get("for"))
        elif self.in_label and tag in ("input", "output", "select", "textarea", "button"):
            self.nested.append(tag)
        if tag == "input" and attrs.get("type") == "range":
            self.sliders[attrs["id"]] = attrs
        if tag == "input" and attrs.get("type") == "checkbox":
            self.checkboxes[attrs["id"]] = attrs

    def handle_endtag(self, tag):
        if tag == "label":
            self.in_label -= 1


finder = SliderFinder()
finder.feed((ROOT / "public" / "index.html").read_text(encoding="utf-8"))

# 11. Page sliders and API limits agree (a slider must never offer a value the API refuses)
# The calculator's sliders (the CO2 graph's year picker is a slider too, but not a calculator input)
assert set(finder.sliders) == set(RANGES) | {"co2-year"}, finder.sliders.keys()
for name, (low, high) in RANGES.items():
    s = finder.sliders[name]
    assert (float(s["min"]), float(s["max"])) == (low, high), (name, s)
    assert low <= float(s["value"]) <= high and float(s["step"]) > 0, (name, s)
print("ok  slider min/max match API limits")

# 12. Page defaults give the default pH shown in test 4; the alkalinity slider starts off, at the fixed 2300
defaults = {name: s["value"] for name, s in finder.sliders.items() if name in RANGES}
assert defaults == {"co2": "425", "temp": "15", "sal": "35", "alk": "2300"}, defaults
assert "disabled" in finder.sliders["alk"] and finder.checkboxes.get("use-alk") is not None, finder.checkboxes
assert "checked" not in finder.checkboxes["use-alk"] and finder.checkboxes["use-alk"].get("autocomplete") == "off"
assert 'if (name !== "alk" || useAlk.checked) query.set(name, el.value);' in page, "alk is sent only when the box is ticked"
print("ok  slider defaults are 425 ppm, 15 C, salinity 35; alkalinity starts unticked and fixed at 2300")

# 13. Valid label markup: every slider has a label, and no form control sits inside a label
assert set(finder.sliders) | set(finder.checkboxes) <= finder.label_for, (finder.sliders.keys(), finder.label_for)
assert finder.nested == [], finder.nested
print("ok  every slider has a label; no form control nested inside a label")

# 14. A favicon is declared, so browsers don't request /favicon.ico from the Python function
assert 'rel="icon"' in page
print("ok  favicon declared")

# 15. The equation under the result: run the page's own script with a pretend page and server answer
import json  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
runner = shutil.which("node") or (JSC if Path(JSC).exists() else None)
assert re.search(r'<p class="equation"[^>]*>Ω = \[Ca²⁺\] × \[CO₃²⁻\] ÷ K<sub>sp</sub>\s*= <span id="eq-ca">–</span> × '
                 r'<span id="eq-co3">–</span> ÷ <span id="eq-ksp">–</span> = <span id="eq-omega">–</span></p>', page)
assert page.index('id="eq-omega"') > page.index('</div>', page.index('id="saturation"')), "outside the live region"
if runner is None:
    print("skip  running the page's script: no node or jsc found")
else:
    inline = re.search(r"<script>\n(.*?)</script>", page, re.S).group(1)
    answer = client.get("/api/ph?co2=425&temp=15&sal=35").get_json()
    stub = """
      var els = {}, printed = false, mode = "ok";
      function el(id) { var e = { id: id, value: "", disabled: false, checked: false, textContent: "", className: "", attrs: {},
        listeners: {}, addEventListener: function (t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); },
        setAttribute: function (k, v) { this.attrs[k] = v; } }; els[id] = e; return e; }
      el("co2").value = "425"; el("temp").value = "15"; el("sal").value = "35"; el("alk").value = "2300"; el("use-alk");
      ["co2-out", "temp-out", "sal-out", "alk-out", "ph", "omega", "saturation", "error", "eq-ca", "eq-co3", "eq-ksp", "eq-omega"].forEach(el);
      var say = typeof print === "function" ? print : console.log;
      var CHAIN = ["k0", "co2aq", "k1", "hco3", "k2", "co3", "alk", "h", "ph", "dic", "fco2"].map(function (n) { return "chain-" + n; });
      CHAIN.forEach(el);
      function snap() { return ["eq-ca", "eq-co3", "eq-ksp", "eq-omega"].concat(CHAIN).map(function (id) { return els[id].textContent; }); }
      var shots = [];
      var document = { getElementById: function (id) { return els[id] || null; } };
      var window = { dispatchEvent: function (e) {
        if (e.detail && e.detail.error) {                  // the page resets the equation just after announcing an error
          Promise.resolve().then(function () { shots.push(snap()); say(JSON.stringify(shots)); });
        } else {                                           // a good answer: look now, then make the next (failing) request
          shots.push(snap()); pending.splice(0).forEach(function (f) { f(); });
        } } };
      function CustomEvent(type, init) { this.type = type; this.detail = init && init.detail; }
      function AbortController() { this.signal = {}; this.abort = function () {}; }
      function URLSearchParams() { var p = []; this.set = function (k, v) { p.push(k + "=" + v); }; this.toString = function () { return p.join("&"); }; }
      var ANSWER = %s, calls = 0;
      function fetch() { calls++;
        if (calls === 1) return Promise.resolve({ ok: true, json: function () { return Promise.resolve(ANSWER); } });
        return Promise.reject(new Error("offline")); }
      var pending = [];
      function setTimeout(f) { pending.push(f); return 1; } function clearTimeout() {}
    """ % json.dumps(answer)
    script = stub + inline + "\nels.temp.listeners.input[0]();   // someone moves a slider: a second request waits its turn"
    done = subprocess.run([runner, "-e", script], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    shots = json.loads(done.stdout.strip().splitlines()[-1])
    want = [f"{answer['ca'] * 1e3:#.4g}", f"{answer['co3'] * 1e3:#.4g}", f"{answer['ksp'] * 1e6:#.4g}", f"{answer['omega']:.2f}"]
    assert shots[0][:4] == want == ["10.28", "0.1530", "0.6719", "2.34"], (shots, want)
    assert shots[0][4:] == ["0.0375", "15.6", "1.15 × 10⁻⁶", "1920", "7.43 × 10⁻¹⁰", "153", "2300", "9.33", "8.030", "2089", "416.5"], shots[0][4:]
    shown = [float(x) for x in want]
    assert abs(shown[0] * shown[1] / shown[2] - shown[3]) < 0.005, "the rounded numbers still multiply out to the Ω shown"
    assert shots[1] == ["–"] * 15, "after a failed request the equation and the chain go back to dashes"
    print(f"ok  the equation under the result shows Ω = {want[0]} × {want[1]} ÷ {want[2]} = {want[3]}, the CO₂-to-carbonate "
          "tab shows K₀, K₁ (1.15 × 10⁻⁶), K₂ and each result, and both go back to dashes after an error")
    tabs = re.search(r'<div class="tabs" role="tablist" aria-label="How the result is worked out" hidden>(.*?)</div>', page, re.S)
    assert tabs and re.findall(r'aria-controls="([^"]+)">([^<]+)<', tabs.group(1)) == [
        ("calc-panel-omega", "Ω equation"), ("calc-panel-chain", "How CO₂ lowers carbonate")], tabs and tabs.group(1)
    omega_panel = page[page.index('id="calc-panel-omega"'):page.index('id="calc-panel-chain"')]
    chain_panel = page[page.index('id="calc-panel-chain"'):page.index('id="error"')]
    assert 'id="eq-omega"' in omega_panel and "What goes into Ω" in omega_panel and 'id="chain-co3"' in chain_panel
    assert page.index('id="calc-panel-chain"') > page.index('id="saturation"') and page.index('src="/tabs.js"') > page.index('id="calc-panel-chain"')
    print("ok  the two tabs under the result: Ω equation first, How CO₂ lowers carbonate second; tabs.js loads after both")

# 16. The demonstration video link sits at the bottom of the page, after the CO2 graph and its future pathways
foot = re.search(r'<footer class="site-footer">\s*<a href="(https://www\.youtube\.com/watch\?v=VIl_KQr4yT8)" '
                 r'target="_blank" rel="noopener">Demonstration Video</a>\s*</footer>', page)
assert foot and page.index('id="co2-ssp"') < foot.start() < page.index("</main>"), "video link at the bottom"
assert page.index("</section>", page.index('id="co2-ssp"')) < foot.start(), "after the CO2 card"
print("ok  'Demonstration Video' links to the YouTube video at the bottom of the page, under the future pathways")

print("\nAll tests passed.")
