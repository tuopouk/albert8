"""Real-browser checks (opt-in): set ALBERT8_BROWSER_TESTS=1 and install Playwright.

    pip install playwright && python -m playwright install chromium
    set ALBERT8_BROWSER_TESTS=1   (optionally ALBERT8_BROWSER_CHANNEL=msedge or chrome)
"""

import json
import os
import re
import tempfile
import threading
import unittest

from app import LOAN_PATH, app

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:  # pragma: no cover - optional dependency
    sync_playwright = None

ENABLED = os.environ.get("ALBERT8_BROWSER_TESTS") == "1" and sync_playwright is not None


def field(role, name):
    return "#" + re.sub(r'([{}":,])', r"\\\1", json.dumps({"name": name, "role": role}, separators=(",", ":")))


CACHE_READY = """async () => {
    const name = (await caches.keys()).find((key) => key.startsWith("albert8-"));
    if (!name || !navigator.serviceWorker.controller) return false;
    const cache = await caches.open(name);
    const urls = performance.getEntriesByType("resource").map((entry) => entry.name).filter((href) => {
        const url = new URL(href);
        return url.origin === location.origin && /^\\/(assets|_dash-component-suites)\\//.test(url.pathname);
    });
    for (const url of urls.concat(["/", "/asuntolaina", "/_dash-layout", "/_dash-dependencies"])) {
        if (!(await cache.match(url))) return false;
    }
    return urls.length > 0;
}"""


@unittest.skipUnless(ENABLED, "set ALBERT8_BROWSER_TESTS=1 and install Playwright to run browser tests")
class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from werkzeug.serving import make_server

        cls.server = make_server("127.0.0.1", 0, app.server, threaded=True)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(channel=os.environ.get("ALBERT8_BROWSER_CHANNEL") or None)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.shutdown()

    def setUp(self):
        self.context = self.browser.new_context(viewport={"width": 1280, "height": 1000})
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))

    def tearDown(self):
        self.context.close()
        self.assertEqual(self.errors, [])

    def enter(self, role_name, value):
        locator = self.page.locator(field("input", role_name))
        locator.fill(value)
        locator.press("Enter")
        return locator

    def test_inputs_slider_and_display_stay_in_sync(self):
        page = self.page
        page.goto(self.base + "/")
        expect(page.locator("#balance")).to_have_text("2 773.40 €")
        self.enter("seed", "25000")
        expect(page.locator(field("display", "seed"))).to_have_text("25 000.00 €")
        expect(page.locator(field("slider", "seed") + " [role=slider]")).to_have_attribute("aria-valuenow", "25000")
        expect(page.locator("#balance")).not_to_have_text("2 773.40 €")
        thumb = page.locator(field("slider", "seed") + " [role=slider]")
        thumb.focus()
        thumb.press("ArrowRight")
        expect(page.locator(field("input", "seed"))).to_have_value("25001")
        expect(page.locator(field("display", "seed"))).to_have_text("25 001.00 €")
        thumb.press("End")
        expect(page.locator(field("input", "seed"))).to_have_value("100000")
        thumb.press("Home")
        expect(page.locator(field("input", "seed"))).to_have_value("0")
        balance = page.locator("#balance").inner_text()
        for invalid, message in [("abc", "Enter a number."), ("101", "Enter a value from 0 to 100."), ("9.95", "Use increments of 0.1.")]:
            box = self.enter("profit", invalid)
            expect(page.locator(field("error", "profit"))).to_contain_text(message)
            expect(box).to_have_class(re.compile("is-invalid"))
            expect(page.locator(field("display", "profit"))).to_have_text("9.9%")
            expect(page.locator("#balance")).to_have_text(balance)
        self.enter("profit", "100")
        expect(page.locator(field("display", "profit"))).to_have_text("100%")
        expect(page.locator(field("error", "profit"))).to_be_empty()
        page.select_option("#language", "fi")
        expect(page.locator(field("input", "expenses"))).to_have_value("0,2")
        self.enter("expenses", "1,25")
        expect(page.locator(field("display", "expenses"))).to_have_text("1,25%")
        expect(page.locator(field("slider", "expenses") + " [role=slider]")).to_have_attribute("aria-valuenow", "1.25")
        expect(page.get_by_label("Vuotuiset kulut", exact=True)).to_have_value("1,25")

    def test_navigation_language_theme_and_shared_inputs(self):
        page = self.page
        page.goto(self.base + "/")
        self.enter("seed", "5000")
        expect(page.locator(field("display", "seed"))).to_have_text("5 000.00 €")
        page.click("#nav-loan")
        expect(page).to_have_url(self.base + LOAN_PATH)
        expect(page.locator("#page-loan")).to_be_visible()
        expect(page.locator("#page-invest")).to_be_hidden()
        expect(page.locator("#nav-loan")).to_have_attribute("aria-current", "page")
        expect(page).to_have_title("Albert 8 | Mortgage repayment calculator")
        self.enter("loan-principal", "150000")
        expect(page.locator(field("display", "loan-principal"))).to_have_text("150 000.00 €")
        page.go_back()
        expect(page.locator("#page-invest")).to_be_visible()
        expect(page.locator(field("input", "seed"))).to_have_value("5000")
        page.go_forward()
        expect(page.locator(field("input", "loan-principal"))).to_have_value("150000")
        page.select_option("#language", "fi")
        expect(page.locator("#nav-invest")).to_have_text("Sijoitukset")
        expect(page).to_have_title("Albert 8 | Asuntolainan lyhennyslaskuri")
        page.click("#theme-switch")
        expect(page.locator("#app-shell")).to_have_attribute("data-bs-theme", "dark")
        expect(page.locator("#bootswatch-theme")).to_have_attribute("href", re.compile("darkly"))
        page.click("#nav-invest")
        expect(page.locator("#app-shell")).to_have_attribute("data-bs-theme", "dark")
        expect(page.locator("#app-shell")).to_have_attribute("lang", "fi")
        expect(page.locator(field("display", "seed"))).to_have_text("5 000,00 €")
        page.goto(self.base + LOAN_PATH)
        expect(page.locator("#page-loan")).to_be_visible()
        expect(page.locator("#language")).to_have_value("fi")

    def test_loan_methods_and_extra_repayments(self):
        page = self.page
        page.goto(self.base + LOAN_PATH)
        payoff = page.locator("#loan-payoff")
        expect(payoff).to_have_text("21 yr 8 mo")
        expect(page.locator("#loan-payment-wrap")).to_be_hidden()
        page.get_by_label("Equal principal").check()
        expect(payoff).not_to_have_text("21 yr 8 mo")
        page.get_by_label("Fixed monthly payment").check()
        expect(page.locator("#loan-payment-wrap")).to_be_visible()
        expect(page.locator("#loan-target-row")).to_be_visible()
        self.enter("loan-payment", "400")
        expect(page.locator("#loan-warning")).to_contain_text("does not cover the first month's interest")
        self.enter("loan-payment", "1500")
        expect(page.locator("#loan-warning")).to_be_hidden()
        before = payoff.inner_text()
        page.click("#oneoff-add")
        month = page.locator('[id=\'{"index":0,"role":"oneoff-month"}\']')
        expect(month).to_be_focused()
        month.fill("12")
        amount = page.locator('[id=\'{"index":0,"role":"oneoff-amount"}\']')
        amount.fill("20000")
        amount.press("Enter")
        expect(payoff).not_to_have_text(before)
        month.fill("0")
        month.press("Enter")
        expect(page.locator('[id=\'{"index":0,"role":"oneoff-error"}\']')).to_contain_text("Enter a whole month from 1 to 1200.")
        expect(payoff).to_have_text(before)
        page.locator('[id=\'{"index":0,"role":"oneoff-remove"}\']').click()
        expect(page.locator('[id=\'{"index":0,"role":"oneoff-row"}\']')).to_be_hidden()
        expect(payoff).to_have_text(before)

    def test_installable_and_both_pages_work_offline(self):
        # Installability is only reported outside incognito, so use a persistent profile.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
            context = self.playwright.chromium.launch_persistent_context(
                profile, channel=os.environ.get("ALBERT8_BROWSER_CHANNEL") or None, viewport={"width": 1280, "height": 1000}
            )
            try:
                self.page = context.pages[0] if context.pages else context.new_page()
                self.page.on("pageerror", lambda error: self.errors.append(str(error)))
                self.check_offline(context)
            finally:
                context.close()

    def check_offline(self, context):
        page = self.page
        page.goto(self.base + "/")
        expect(page.locator("#balance")).to_have_text("2 773.40 €")
        page.wait_for_function(CACHE_READY, polling=500, timeout=30000)
        cdp = context.new_cdp_session(page)
        self.assertEqual(cdp.send("Page.getInstallabilityErrors")["installabilityErrors"], [])
        context.set_offline(True)
        self.assertEqual(page.evaluate("fetch('/sw.js?probe=' + Date.now()).then(() => 'online', () => 'offline')"), "offline")
        # The loan page was never opened while online.
        page.goto(self.base + LOAN_PATH)
        expect(page.locator("#page-loan")).to_be_visible()
        expect(page.locator("#loan-payoff")).to_have_text("21 yr 8 mo")
        self.enter("loan-extra", "500")
        expect(page.locator("#loan-payoff")).not_to_have_text("21 yr 8 mo")
        expect(page.locator("#loan-graph .main-svg").first).to_be_visible()
        page.select_option("#language", "zh-CN")
        expect(page.locator("#nav-loan")).to_have_text("房贷")
        page.reload()
        expect(page.locator("#page-loan")).to_be_visible()
        page.click("#nav-invest")
        self.enter("seed", "2000")
        expect(page.locator("#balance")).not_to_have_text("2 773.40 €")
        page.goto(self.base + "/")
        expect(page.locator("#page-invest")).to_be_visible()
        expect(page.locator("#nominal-graph .main-svg").first).to_be_visible()
        self.enter("years", "10")
        expect(page.locator("#horizon-badge")).to_have_text("10年计划")


if __name__ == "__main__":
    unittest.main()
