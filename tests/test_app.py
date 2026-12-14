import json
import shutil
import struct
import subprocess
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

import numpy as np
import plotly.io as pio

from app import GRAPH_CONFIG, LOAN_PATH, SLIDERS, app, compound_funds, money, percent, serve_layout
from translations import TRANSLATIONS, translate

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
TEMPLATES = {name: pio.templates[name].to_plotly_json() for name in ("flatly", "darkly")}
NO_UPDATE = {"no_update": True}


def run_js(calls):
    """Run assets/albert8.js functions in Node and return their results."""
    request = {"i18n": TRANSLATIONS, "templates": TEMPLATES, "calls": calls}
    completed = subprocess.run(
        [NODE, str(ROOT / "tests" / "js_harness.js")],
        input=json.dumps(request),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    output = json.loads(completed.stdout)
    return output["results"], output["missing"]


def spec(name):
    return {**SLIDERS[name], "name": name}


def control_trigger(role, name):
    return json.dumps({"name": name, "role": role}, separators=(",", ":")) + ".value"


def investment_call(values, currency="€", light=True, language="en"):
    return {"callback": "investment", "args": [*values, currency, light, language, "$templates", "$i18n", GRAPH_CONFIG]}


def loan_call(principal=200000, reference=2.2, margin=0.6, term=25, payment=1000, extra=100, method="annuity", months=None, amounts=None, language="en"):
    months = months or [""] * 12
    amounts = amounts or [""] * 12
    return {
        "callback": "loan",
        "args": [principal, reference, margin, term, payment, extra, method, months, amounts, True, language, "$templates", "$i18n", GRAPH_CONFIG],
    }


class CalculationTests(unittest.TestCase):
    def test_zero_rates_equal_contributions(self):
        frame = compound_funds(1000, 15, 0, 5, 0, 0)
        expected = 1000 + np.arange(1, 6) * 12 * 15
        for column in frame.columns.drop("years_saved"):
            np.testing.assert_array_equal(frame[column], expected)

    def test_monthly_growth_without_contributions(self):
        frame = compound_funds(1000, 0, 0.12, 1, 0.024, 0.06)
        last = frame.iloc[-1]
        self.assertAlmostEqual(last.zero_expense_compound, 1000 * 1.01**12)
        self.assertAlmostEqual(last.compound, 1000 * 1.008**12)
        self.assertAlmostEqual(last.inflation_compound, 1000 * (1.008 * 0.995)**12)
        self.assertAlmostEqual(last.zero_expense_inflation_compound, 1000 * (1.01 * 0.995)**12)
        self.assertAlmostEqual(last.bank_inflation, 1000 * 0.995**12)

    def test_end_of_month_contributions(self):
        frame = compound_funds(0, 100, 0.12, 1, 0, 0)
        self.assertAlmostEqual(frame.iloc[-1].compound, 100 * sum(1.01**i for i in range(12)))

    def test_defaults_and_limits_are_finite(self):
        for arguments in [(1000, 15, 0.099, 5, 0.002, 0.02), (100000, 2000, 1, 70, 0.05, 0.1), (0, 0, 0, 1, 0.05, 0.1)]:
            with self.subTest(arguments=arguments):
                frame = compound_funds(*arguments)
                self.assertEqual(len(frame), arguments[3])
                self.assertTrue(np.isfinite(frame.to_numpy()).all())

    def test_original_slider_limits_steps_and_defaults_are_kept(self):
        original = {
            "seed": (0, 100000, 1, 1000),
            "savings": (0, 2000, 1, 15),
            "years": (1, 70, 1, 5),
            "profit": (0, 100, 0.1, 9.9),
            "expenses": (0, 5, 0.01, 0.2),
            "inflation": (0, 10, 0.1, 2),
        }
        for name, values in original.items():
            self.assertEqual(tuple(SLIDERS[name][key] for key in ("min", "max", "step", "value")), values)


@unittest.skipUnless(NODE, "Node.js is required to run the browser calculation tests")
class BrowserInvestmentTests(unittest.TestCase):
    CASES = [
        (1000, 15, 5, 9.9, 0.2, 2),
        (100000, 2000, 70, 100, 5, 10),
        (0, 0, 1, 0, 5, 10),
        (2500, 120, 12, 6, 0.4, 2),
        (0, 100, 1, 12, 0, 0),
    ]

    def test_browser_model_matches_python_reference(self):
        calls = [{"fn": "compound", "args": [s, m, p / 100, y, e / 100, i / 100]} for s, m, y, p, e, i in self.CASES]
        results, _ = run_js(calls)
        for (seed, savings, years, profit, expenses, inflation), rows in zip(self.CASES, results):
            with self.subTest(case=(seed, savings, years, profit, expenses, inflation)):
                frame = compound_funds(seed, savings, profit / 100, years, expenses / 100, inflation / 100)
                self.assertEqual(len(rows), len(frame))
                for column in frame.columns:
                    np.testing.assert_allclose(np.array([row[column] for row in rows], dtype=float), frame[column].astype(float), rtol=1e-12)

    def test_formatting_matches_python(self):
        values = [0, 1234.5, 2773.3956, 1900, 22.2649, 99999999.999, 0.5]
        calls = [{"fn": "money", "args": [value, currency, language]} for value in values for currency in ["€", "¥"] for language in TRANSLATIONS]
        calls += [{"fn": "percent", "args": [value, language]} for value in [0, 2.5, 9.9, 0.2, 100, 0.001, 2.8000000000000003] for language in TRANSLATIONS]
        results, _ = run_js(calls)
        expected = [money(value, currency, language) for value in values for currency in ["€", "¥"] for language in TRANSLATIONS]
        expected += [percent(round(value, 10), language) for value in [0, 2.5, 9.9, 0.2, 100, 0.001, 2.8000000000000003] for language in TRANSLATIONS]
        self.assertEqual(results, expected)
        self.assertIn("1 234,50 €", results)

    def test_projection_themes_currencies_and_languages(self):
        calls, keys = [], []
        for language in TRANSLATIONS:
            for light in [True, False]:
                for currency in ["€", "$", "£", "¥"]:
                    calls.append(investment_call((1000, 15, 5, 9.9, 0.2, 2), currency, light, language))
                    keys.append((language, light, currency))
        calls.append(investment_call((0, 0, 1, 0, 0, 0), "€", True, "fi"))
        results, missing = run_js(calls)
        frame = compound_funds(1000, 15, 0.099, 5, 0.002, 0.02)
        reference = results[0]
        for (language, light, currency), result in zip(keys, results):
            with self.subTest(language=language, light=light, currency=currency):
                self.assertEqual(result[2], money(frame.iloc[-1].compound, currency, language))
                self.assertEqual(result[3], money(1900, currency, language))
                self.assertEqual(result[4], money(frame.iloc[-1].zero_expense_compound - frame.iloc[-1].compound, currency, language))
                self.assertEqual(result[5], translate("{years}-year plan", language, years=5))
                for figure, original, columns in zip(result[:2], reference[:2], [("zero_expense_compound", "compound", "bank"), ("zero_expense_inflation_compound", "inflation_compound", "bank_inflation")]):
                    self.assertEqual(len(figure["data"]), 3)
                    self.assertEqual(figure["data"][0]["x"], [1, 2, 3, 4, 5])
                    for trace, column in zip(figure["data"], columns):
                        np.testing.assert_allclose(trace["y"], np.round(frame[column], 2), atol=0.005)
                    for trace, original_trace in zip(figure["data"], original["data"]):
                        self.assertEqual(trace["y"], original_trace["y"])
                    self.assertEqual(figure["data"][0]["name"], translate("Before fees", language))
                    self.assertEqual(figure["layout"]["xaxis"]["title"]["text"], translate("Years invested", language))
                    self.assertEqual(figure["layout"]["yaxis"]["title"]["text"], f"{translate('Value', language)} ({currency})")
                    self.assertTrue(all(currency in value for value in figure["data"][0]["customdata"]))
                    self.assertEqual(figure["layout"]["template"], TEMPLATES["flatly" if light else "darkly"])
                self.assertEqual(result[6]["locale"], language)
                self.assertEqual(result[7]["locale"], language)
                self.assertEqual(result[6]["locales"], GRAPH_CONFIG["locales"])
        self.assertEqual(results[-1][2], "0,00 €")
        self.assertEqual(missing, [])


@unittest.skipUnless(NODE, "Node.js is required to run the browser input tests")
class BrowserInputTests(unittest.TestCase):
    def sync(self, name, slider, text, language="en", triggered=None, currency="€"):
        return {"callback": "syncControl", "triggered": triggered or ".", "args": [slider, text, language, currency, spec(name), "$i18n"]}

    def test_text_input_slider_and_display_stay_in_sync(self):
        calls = [
            self.sync("profit", 9.9, "7,5", "fi", control_trigger("input", "profit")),
            self.sync("seed", 1000, "2,500", "en", control_trigger("input", "seed"), "$"),
            self.sync("seed", 1000, " 25 000 ", "fi", control_trigger("input", "seed")),
            self.sync("expenses", 0.2, "5", "en", control_trigger("input", "expenses")),
            self.sync("years", 5, "1", "en", control_trigger("input", "years")),
            self.sync("seed", 41, "1000", "en", control_trigger("slider", "seed")),
            self.sync("profit", 9.9, "9.9", "fi", "language.value"),
            self.sync("loan-reference", 2.2, "3,125", "fi", control_trigger("input", "loan-reference")),
        ]
        results, _ = run_js(calls)
        self.assertEqual(results[0][:5], [7.5, "7,5", False, "", "7,5%"])
        self.assertEqual(results[1][:5], [2500, "2500", False, "", "2 500.00 $"])
        self.assertEqual(results[2][:5], [25000, "25000", False, "", "25 000,00 €"])
        self.assertEqual(results[3][:5], [5, "5", False, "", "5%"])
        self.assertEqual(results[4][:5], [1, "1", False, "", "1 year"])
        self.assertEqual(results[5][:5], [NO_UPDATE, "41", False, "", "41.00 €"])
        self.assertEqual(results[6][:5], [NO_UPDATE, "9,9", False, "", "9,9%"])
        self.assertEqual(results[6][5], {"0": "0%", "50": "50%", "100": "100%"})
        self.assertEqual(results[7][:5], [3.125, "3,125", False, "", "3,125%"])

    def test_invalid_input_keeps_previous_value_and_shows_error(self):
        calls = [
            self.sync("profit", 9.9, "abc", "en", control_trigger("input", "profit")),
            self.sync("profit", 9.9, "100,5", "fi", control_trigger("input", "profit")),
            self.sync("expenses", 0.2, "0.123", "en", control_trigger("input", "expenses")),
            self.sync("years", 5, "2.5", "zh-CN", control_trigger("input", "years")),
            self.sync("seed", 1000, "", "en", control_trigger("input", "seed")),
            self.sync("profit", 9.9, "abc", "fi", "language.value"),
        ]
        results, missing = run_js(calls)
        for result in results:
            self.assertEqual(result[0], NO_UPDATE)
            self.assertTrue(result[2])
        self.assertEqual(results[0][1], "abc")
        self.assertEqual(results[0][3], "Enter a number. The previous value is still used.")
        self.assertEqual(results[0][4], "9.9%")
        self.assertEqual(results[1][3], "Syötä arvo väliltä 0–100. Edellinen arvo on yhä käytössä.")
        self.assertEqual(results[2][3], "Use increments of 0.01. The previous value is still used.")
        self.assertEqual(results[3][3], "数值精度为1。仍沿用之前的数值。")
        self.assertEqual(results[5][3], "Syötä luku. Edellinen arvo on yhä käytössä.")
        self.assertEqual(missing, [])


@unittest.skipUnless(NODE, "Node.js is required to run the loan calculation tests")
class LoanTests(unittest.TestCase):
    def loan(self, method="annuity", principal=120000, rate=0.0, term_months=120, payment=0, extra=0, one_offs=None):
        return {
            "fn": "simulateLoan",
            "args": [{"principal": principal, "annualRate": rate, "method": method, "termMonths": term_months, "payment": payment}, extra, one_offs or {}],
        }

    def test_known_schedules(self):
        results, _ = run_js(
            [
                self.loan(),
                self.loan(extra=1000),
                self.loan(principal=100000, rate=0.06),
                self.loan(method="equal", rate=0.12),
                self.loan(method="fixed", principal=1000, payment=300),
                self.loan(principal=12000, term_months=12, one_offs={"1": 5000}),
                self.loan(method="equal", principal=12000, term_months=12, rate=0.12, extra=500, one_offs={"3": 2000}),
            ]
        )
        zero, zero_extra, annuity, equal, fixed, one_off, equal_extras = results
        self.assertEqual((zero["months"], zero["interest"], zero["regularPayment"], zero["repaid"]), (120, 0, 1000, True))
        self.assertEqual(zero_extra["months"], 60)
        payment = 100000 * 0.005 / (1 - 1.005**-120)
        self.assertAlmostEqual(annuity["regularPayment"], payment)
        self.assertEqual(annuity["months"], 120)
        self.assertAlmostEqual(annuity["interest"], payment * 120 - 100000, places=6)
        self.assertEqual(equal["months"], 120)
        self.assertAlmostEqual(equal["regularPayment"], 1000 + 1200)
        self.assertAlmostEqual(equal["interest"], 0.01 * 1000 * sum(range(1, 121)), places=6)
        # The final payment is limited to the remaining debt.
        self.assertEqual(fixed["balances"], [1000, 700, 400, 100, 0])
        self.assertEqual(one_off["months"], 7)
        self.assertEqual(one_off["balances"][:3], [12000, 6000, 5000])
        # Extras keep the equal-principal instalment (1000) and shorten the schedule.
        balance, interest, months = 12000, 0, 0
        while balance > 0.005:
            months += 1
            interest += balance * 0.01
            balance -= min(1000, balance) + min(balance - min(1000, balance), 500 + (2000 if months == 3 else 0))
        self.assertEqual(equal_extras["months"], months)
        self.assertAlmostEqual(equal_extras["interest"], interest)

    def test_loan_outputs_and_unpaid_scenarios(self):
        results, missing = run_js(
            [
                loan_call(),
                loan_call(extra=0),
                loan_call(principal=120000, reference=0, margin=0, term=10, extra=1000),
                loan_call(method="fixed", principal=100000, reference=2.5, margin=0.5, payment=100, extra=0),
                loan_call(method="fixed", principal=100000, reference=2.5, margin=0.5, payment=100, extra=2000),
                loan_call(method="fixed", principal=120000, reference=0, margin=0, term=10, payment=1000, extra=0, language="fi"),
                loan_call(method="fixed", principal=120000, reference=0, margin=0, term=10, payment=2000, extra=0, language="zh-CN"),
                loan_call(method="equal", language="fi"),
                loan_call(months=["1", "0", "abc", "", "5"] + [""] * 7, amounts=["10000", "100", "5", "200", "-1"] + [""] * 7),
                loan_call(principal=120000, reference=0, margin=0, term=10, extra=0, months=["1"] + [""] * 11, amounts=["1,234"] + [""] * 11, language="fi"),
                loan_call(principal=120000, reference=0, margin=0, term=10, extra=0, months=["1"] + [""] * 11, amounts=["1,234"] + [""] * 11),
            ]
        )
        default, no_extra, zero_rate, unpaid, extras_only, on_target, ahead, equal, one_offs, fi_amount, en_amount = results
        self.assertEqual(default[0], "21 yr 8 mo")
        self.assertEqual(default[1], "3 yr 4 mo")
        self.assertEqual(default[4], "Interest 2.8%")
        self.assertEqual(default[6], "25 yr")
        self.assertTrue(default[11])
        self.assertEqual([trace["name"] for trace in default[12]["data"]], ["With extra repayments", "Without extra repayments"])
        self.assertEqual(default[12]["data"][0]["y"][-1], 0)
        self.assertEqual(no_extra[1], "0 mo")
        self.assertEqual(no_extra[3], "0.00 €")
        self.assertEqual((zero_rate[0], zero_rate[1], zero_rate[2], zero_rate[3], zero_rate[5]), ("5 yr", "5 yr", "0.00 €", "0.00 €", "1 000.00 €"))
        self.assertEqual((unpaid[0], unpaid[1], unpaid[2], unpaid[3]), ("Not repaid within 100 years", "—", "—", "—"))
        self.assertFalse(unpaid[11])
        self.assertIn("does not cover the first month's interest (250.00 €)", unpaid[10])
        self.assertIn("not repaid within 100 years", unpaid[10])
        self.assertEqual((extras_only[1], extras_only[3]), ("—", "—"))
        self.assertNotEqual(extras_only[0], "Not repaid within 100 years")
        self.assertIn("savings cannot be calculated", extras_only[10])
        self.assertEqual(on_target[8], "10 v · Tavoiteajassa")
        self.assertEqual(on_target[9], "1 000,00 €")
        self.assertEqual(ahead[8], "10年 · 比目标提前5年")
        self.assertIn("ensimmäinen erä, sen jälkeen pienenee", equal[5])
        self.assertEqual(one_offs[14][:5], [False, True, True, False, False])
        self.assertEqual(one_offs[15][:5], [False, False, False, False, True])
        self.assertEqual(one_offs[16][3], "")
        self.assertIn("Enter a whole month from 1 to 1200.", one_offs[16][1])
        self.assertIn("This one-off repayment is not included.", one_offs[16][4])
        self.assertNotEqual(one_offs[0], default[0])
        self.assertTrue(fi_amount[15][0])
        self.assertFalse(en_amount[15][0])
        self.assertEqual(en_amount[0], "9 yr 11 mo")
        self.assertEqual(missing, [])


class DashboardTests(unittest.TestCase):
    def test_sharing_metadata_and_images_without_javascript(self):
        class MetaParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.metadata = {}
                self.resources = []

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == "meta":
                    self.metadata[attrs.get("property", attrs.get("name"))] = attrs.get("content")
                if tag in ("link", "script") and (attrs.get("href") or attrs.get("src")):
                    self.resources.append(attrs.get("href") or attrs.get("src"))

        client = app.server.test_client()
        for path, title in [("/", "Compound interest calculator"), (LOAN_PATH, "Mortgage repayment calculator")]:
            for configured in [None, "https://albert.example"]:
                with self.subTest(path=path, public_url=configured):
                    environment = {} if configured is None else {"PUBLIC_URL": configured}
                    with patch.dict("os.environ", environment):
                        if configured is None:
                            with patch.dict("os.environ") as env:
                                env.pop("PUBLIC_URL", None)
                                response = client.get(path, base_url="https://request.example")
                        else:
                            response = client.get(path, base_url="https://request.example")
                    self.assertEqual(response.status_code, 200)
                    html_text = response.get_data(as_text=True)
                    parser = MetaParser()
                    parser.feed(html_text)
                    base = configured or "https://request.example"
                    self.assertEqual(parser.metadata["og:image"], base + "/assets/social-preview.png")
                    self.assertEqual(parser.metadata["twitter:image"], parser.metadata["og:image"])
                    self.assertEqual(parser.metadata["og:url"], base + path)
                    self.assertEqual(parser.metadata["twitter:card"], "summary_large_image")
                    self.assertEqual(parser.metadata["og:title"], f"Albert 8 | {title}")
                    self.assertIn(f"<title>Albert 8 | {title}</title>", html_text)
                    self.assertIn("/assets/icon.png", html_text)
                    self.assertIn('<link rel="manifest" href="/manifest.webmanifest">', html_text)
                    # Offline support: every stylesheet and script comes from the app's own origin.
                    self.assertTrue(parser.resources)
                    self.assertTrue(all(resource.startswith("/") and not resource.startswith("//") for resource in parser.resources), parser.resources)
        for filename, dimensions in [("social-preview.png", (1200, 630)), ("icon.png", (192, 192)), ("icon-512.png", (512, 512)), ("icon-maskable-512.png", (512, 512))]:
            with client.get(f"/assets/{filename}") as response:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, "image/png")
                image = response.get_data()
                self.assertEqual(image[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", image[16:24]), dimensions)

    def test_http_routes_and_offline_resources(self):
        client = app.server.test_client()
        for route in [
            "/",
            LOAN_PATH,
            "/_dash-layout",
            "/assets/main.css",
            "/assets/albert8.js",
            "/assets/pwa.js",
            "/assets/vendor/bootswatch-flatly.min.css",
            "/assets/vendor/bootswatch-darkly.min.css",
            "/assets/vendor/plotly-locale-fi.js",
            "/assets/vendor/plotly-locale-zh-cn.js",
        ]:
            with self.subTest(route=route):
                with client.get(route) as response:
                    self.assertEqual(response.status_code, 200)
                    if route.endswith(".css"):
                        self.assertNotIn("googleapis", response.get_data(as_text=True))
        with client.get("/_dash-dependencies") as response:
            dependencies = response.get_json()
        self.assertGreater(len(dependencies), 5)
        # No server round trips: calculations, language, theme and navigation all run in the browser.
        # (dash_bootstrap_templates registers inert ThemeChangerAIO callbacks on import; no such components exist.)
        own = [item for item in dependencies if "aio_id" not in item["output"]]
        self.assertEqual(len(own), 8)
        self.assertTrue(all(item.get("clientside_function") for item in own))
        with client.get("/sw.js") as response:
            self.assertEqual(response.mimetype, "application/javascript")
            self.assertEqual(response.headers["Cache-Control"], "no-cache")
            worker = response.get_data(as_text=True)
        self.assertNotIn("__VERSION__", worker)
        for url in ["/", LOAN_PATH, "/_dash-layout", "/_dash-dependencies", "/assets/vendor/bootswatch-darkly.min.css", "/assets/icon-512.png"]:
            self.assertIn(json.dumps(url), worker)
        with client.get("/manifest.webmanifest") as response:
            manifest = response.get_json()
        self.assertEqual((manifest["start_url"], manifest["scope"], manifest["display"]), ("/", "/", "standalone"))
        self.assertEqual({icon["sizes"] for icon in manifest["icons"]}, {"192x192", "512x512"})
        self.assertIn("maskable", {icon["purpose"] for icon in manifest["icons"]})

    def test_all_layout_text_has_complete_translations(self):
        keys = []
        ids = set()

        def walk(component):
            identifier = getattr(component, "id", None)
            if identifier is not None:
                key = json.dumps(identifier, sort_keys=True)
                self.assertNotIn(key, ids)
                ids.add(key)
            if isinstance(identifier, dict) and identifier.get("type") in ("translation", "row-translation"):
                keys.append(identifier["key"])
            children = getattr(component, "children", [])
            for child in children if isinstance(children, (list, tuple)) else [children]:
                if hasattr(child, "to_plotly_json"):
                    walk(child)

        walk(serve_layout())
        self.assertGreater(len(keys), 60)
        self.assertEqual(set(TRANSLATIONS["fi"]), set(TRANSLATIONS["zh-CN"]))
        for language in ("fi", "zh-CN"):
            self.assertFalse(set(keys) - set(TRANSLATIONS[language]))
        for spec_ in SLIDERS.values():
            self.assertIn(spec_["label"], keys)


if __name__ == "__main__":
    unittest.main()
