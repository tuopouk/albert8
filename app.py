"""Albert 8: an installable investment and mortgage repayment calculator.

Every interactive update (language, theme, navigation, inputs and results) runs in the
browser through clientside callbacks in ``assets/albert8.js``, so the installed app keeps
working offline. ``compound_funds``, ``money`` and ``percent`` remain as the Python
reference implementation that the browser calculation is tested against.
"""

import hashlib
import json
import os
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

import dash
import dash_bootstrap_components as dbc
import pandas as pd
import plotly
import plotly.io as pio
from dash import ALL, MATCH, ClientsideFunction, Dash, Input, Output, State, dcc, html
from dash_bootstrap_templates import load_figure_template
from flask import Flask, Response, request
from translations import PLOTLY_LOCALES, TRANSLATIONS, translate


BASE_DIR = Path(__file__).resolve().parent
LOAN_PATH = "/asuntolaina"
THEME_URLS = ["/assets/vendor/bootswatch-flatly.min.css", "/assets/vendor/bootswatch-darkly.min.css"]
ICONS = [
    ("/assets/icon.png", "192x192", "any"),
    ("/assets/icon-512.png", "512x512", "any"),
    ("/assets/icon-maskable-512.png", "512x512", "maskable"),
]
SOCIAL_ALT = "Albert 8: compound interest calculator with the a8 logo and a growth chart."
PAGES = {
    "/": {
        "title": "Albert 8 | Compound interest calculator",
        "description": (
            "Explore how regular savings, investment returns, fees, and inflation "
            "shape your future. Available in English, Finnish, and Chinese."
        ),
    },
    LOAN_PATH: {
        "title": "Albert 8 | Mortgage repayment calculator",
        "description": (
            "Estimate when your mortgage will be paid off with monthly and one-off extra "
            "repayments. Available in English, Finnish, and Chinese."
        ),
    },
}
load_figure_template(["flatly", "darkly"])


def _asset_version():
    digest = hashlib.sha256()
    for version in (dash.__version__, dbc.__version__, plotly.__version__):
        digest.update(version.encode())
    files = [BASE_DIR / "app.py", BASE_DIR / "translations.py", BASE_DIR / "pwa" / "service-worker.js"]
    files += sorted(path for path in (BASE_DIR / "assets").rglob("*") if path.is_file())
    for path in files:
        digest.update(path.relative_to(BASE_DIR).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


ASSET_VERSION = _asset_version()
SERVICE_WORKER = (BASE_DIR / "pwa" / "service-worker.js").read_text(encoding="utf-8")


class SharingDash(Dash):
    def interpolate_index(self, **kwargs):
        # Render sharing metadata on the server: link crawlers do not run Dash callbacks.
        public_url = os.environ.get("PUBLIC_URL", request.url_root).rstrip("/")
        parsed = urlsplit(public_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.query or parsed.fragment:
            raise ValueError("PUBLIC_URL must be an absolute HTTP(S) app URL without a query or fragment.")
        path = request.path.rstrip("/") or "/"
        path = path if path in PAGES else "/"
        page = PAGES[path]
        image_url = f"{public_url}/assets/social-preview.png"
        metadata = [
            ("name", "description", page["description"]),
            ("name", "theme-color", "#0f766e"),
            ("property", "og:type", "website"),
            ("property", "og:site_name", "Albert 8"),
            ("property", "og:title", page["title"]),
            ("property", "og:description", page["description"]),
            ("property", "og:url", public_url + path),
            ("property", "og:image", image_url),
            ("property", "og:image:type", "image/png"),
            ("property", "og:image:width", "1200"),
            ("property", "og:image:height", "630"),
            ("property", "og:image:alt", SOCIAL_ALT),
            ("name", "twitter:card", "summary_large_image"),
            ("name", "twitter:title", page["title"]),
            ("name", "twitter:description", page["description"]),
            ("name", "twitter:image", image_url),
            ("name", "twitter:image:alt", SOCIAL_ALT),
        ]
        kwargs["title"] = escape(page["title"])
        kwargs["metas"] += "\n" + "\n".join(
            f'<meta {attribute}="{key}" content="{escape(value, quote=True)}">'
            for attribute, key, value in metadata
        )
        kwargs["favicon"] = (
            f'<link rel="icon" type="image/png" href="{escape(self.get_asset_url("icon.png"), quote=True)}">'
            f'\n<link rel="apple-touch-icon" href="{escape(self.get_asset_url("icon.png"), quote=True)}">'
            '\n<link rel="manifest" href="/manifest.webmanifest">'
        )
        return super().interpolate_index(**kwargs)


server = Flask(__name__)
server.secret_key = os.environ.get("secret_key") or os.urandom(32)
app = SharingDash(
    __name__,
    server=server,
    external_stylesheets=[{"href": THEME_URLS[0], "rel": "stylesheet", "id": "bootswatch-theme"}],
    assets_ignore=r"bootswatch-.*\.css",
    update_title=None,
    meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}],
)
app.title = PAGES["/"]["title"]


@server.route("/sw.js")
def service_worker():
    precache = ["/", LOAN_PATH, "/_dash-layout", "/_dash-dependencies", "/manifest.webmanifest"]
    precache += THEME_URLS + [icon[0] for icon in ICONS]
    source = SERVICE_WORKER.replace("__VERSION__", ASSET_VERSION).replace("__PRECACHE__", json.dumps(precache))
    return Response(source, mimetype="application/javascript", headers={"Cache-Control": "no-cache"})


@server.route("/manifest.webmanifest")
def manifest():
    body = {
        "id": "/",
        "name": "Albert 8",
        "short_name": "Albert 8",
        "description": "Investment and mortgage repayment calculators that also work offline.",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#f3f6fa",
        "theme_color": "#0f766e",
        "icons": [{"src": src, "sizes": sizes, "type": "image/png", "purpose": purpose} for src, sizes, purpose in ICONS],
    }
    return Response(json.dumps(body), mimetype="application/manifest+json", headers={"Cache-Control": "no-cache"})


def compound_funds(
    seed_capital=100,
    monthly_savings=100,
    expected_yearly_profit=0.06,
    saving_years=5,
    yearly_expenses=0.02,
    inflation=0.02,
):
    """Keep the original monthly growth and end-of-month contribution model."""
    monthly_profit = expected_yearly_profit / 12
    monthly_expenses = yearly_expenses / 12
    monthly_inflation = inflation / 12
    compound = zero_expense_compound = bank = seed_capital
    bank_inflation = inflation_compound = zero_expense_inflation_compound = seed_capital
    compound_list = []

    for month in range(12 * saving_years):
        zero_expense_compound = zero_expense_compound * (1 + monthly_profit)
        zero_expense_compound = zero_expense_compound + monthly_savings
        compound = compound * (1 + monthly_profit - monthly_expenses)
        compound = compound + monthly_savings
        bank = bank + monthly_savings
        zero_expense_inflation_compound = zero_expense_inflation_compound * (1 + monthly_profit)
        zero_expense_inflation_compound = zero_expense_inflation_compound * (1 - monthly_inflation)
        zero_expense_inflation_compound = zero_expense_inflation_compound + monthly_savings
        inflation_compound = inflation_compound * (1 + monthly_profit - monthly_expenses)
        inflation_compound = inflation_compound * (1 - monthly_inflation)
        inflation_compound = inflation_compound + monthly_savings
        bank_inflation = bank_inflation * (1 - monthly_inflation)
        bank_inflation = bank_inflation + monthly_savings
        if (month + 1) % 12 == 0:
            compound_list.append(
                {
                    "years_saved": (month + 1) // 12,
                    "compound": compound,
                    "inflation_compound": inflation_compound,
                    "zero_expense_compound": zero_expense_compound,
                    "bank_inflation": bank_inflation,
                    "zero_expense_inflation_compound": zero_expense_inflation_compound,
                    "bank": bank,
                }
            )
    return pd.DataFrame(compound_list)


def money(value, currency, language="en"):
    number = f"{value:,.2f}".replace(",", " ")
    if language == "fi":
        number = number.replace(".", ",")
    return number + f" {currency}"


def percent(value, language):
    number = f"{value:g}"
    return (number.replace(".", ",") if language == "fi" else number) + "%"


# Each slider's label, limits, step, default and marks are defined only here; the browser
# reads the same specification for validation and formatting.
SLIDERS = {
    "seed": {"label": "Starting capital", "min": 0, "max": 100000, "step": 1, "value": 1000, "marks": [0, 50000, 100000], "kind": "money", "currency": "select"},
    "savings": {"label": "Monthly contribution", "min": 0, "max": 2000, "step": 1, "value": 15, "marks": [0, 1000, 2000], "kind": "money", "currency": "select"},
    "years": {"label": "Investment horizon", "min": 1, "max": 70, "step": 1, "value": 5, "marks": [1, 35, 70], "kind": "years"},
    "profit": {"label": "Annual return", "min": 0, "max": 100, "step": 0.1, "value": 9.9, "marks": [0, 50, 100], "kind": "percent"},
    "expenses": {"label": "Annual fees", "min": 0, "max": 5, "step": 0.01, "value": 0.2, "marks": [0, 2.5, 5], "kind": "percent"},
    "inflation": {"label": "Annual inflation", "min": 0, "max": 10, "step": 0.1, "value": 2, "marks": [0, 5, 10], "kind": "percent"},
    "loan-principal": {"label": "Remaining principal", "min": 1000, "max": 1000000, "step": 1, "value": 200000, "marks": [1000, 500000, 1000000], "kind": "money", "currency": "€"},
    "loan-reference": {"label": "Reference rate (e.g. 12-month Euribor)", "min": 0, "max": 10, "step": 0.001, "value": 2.2, "marks": [0, 5, 10], "kind": "percent"},
    "loan-margin": {"label": "Loan margin", "min": 0, "max": 5, "step": 0.01, "value": 0.6, "marks": [0, 2.5, 5], "kind": "percent"},
    "loan-term": {"label": "Remaining term", "min": 1, "max": 40, "step": 1, "value": 25, "marks": [1, 20, 40], "kind": "years"},
    "loan-payment": {"label": "Monthly payment (principal + interest)", "min": 0, "max": 10000, "step": 1, "value": 1000, "marks": [0, 5000, 10000], "kind": "money", "currency": "€"},
    "loan-extra": {"label": "Monthly extra repayment", "min": 0, "max": 5000, "step": 1, "value": 100, "marks": [0, 2500, 5000], "kind": "money", "currency": "€"},
}
ONE_OFF_ROWS = 12
MAX_LOAN_MONTHS = 1200


def control_id(role, name):
    return {"role": role, "name": name}


def dom_id(identifier):
    """Return the DOM id Dash renders for a dictionary id (sorted keys, compact JSON)."""
    return json.dumps(identifier, sort_keys=True, separators=(",", ":"))


def mark_label(spec, value, language="en"):
    if spec["kind"] == "money":
        return f"{value:,.0f}".replace(",", " ")
    if spec["kind"] == "percent":
        return percent(value, language)
    return translate("year mark", language, years=value)


def plain_number(value, step):
    decimals = len(f"{step:g}".partition(".")[2])
    text = f"{value:.{decimals}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def text(key):
    return html.Span(translate(key), id={"type": "translation", "key": key})


def row_text(key, index):
    return html.Span(translate(key), id={"type": "row-translation", "key": key, "index": index})


def slider_control(name):
    spec = SLIDERS[name]
    input_id = control_id("input", name)
    return html.Fieldset(
        [
            html.Legend(
                [
                    html.Label(text(spec["label"]), htmlFor=dom_id(input_id), className="control-label"),
                    html.Output(id=control_id("display", name), className="control-value"),
                ],
                className="control-heading",
            ),
            html.Div(
                [
                    dcc.Slider(
                        id=control_id("slider", name),
                        min=spec["min"],
                        max=spec["max"],
                        value=spec["value"],
                        step=spec["step"],
                        marks={mark: mark_label(spec, mark) for mark in spec["marks"]},
                        allow_direct_input=False,
                        tooltip={"placement": "bottom", "always_visible": False},
                        className="control-slider",
                    ),
                    dbc.Input(
                        id=input_id,
                        type="text",
                        inputmode="numeric" if spec["step"] == 1 else "decimal",
                        value=plain_number(spec["value"], spec["step"]),
                        debounce=True,
                        autocomplete="off",
                        class_name="control-input",
                    ),
                ],
                className="control-row",
            ),
            html.Div(id=control_id("error", name), className="field-error", **{"aria-live": "polite"}),
            dcc.Store(id=control_id("spec", name), data={**spec, "name": name}),
        ],
        className="slider-control",
    )


def metric(label, identifier, detail, featured=False):
    return html.Div(
        [
            html.P(text(label), className="metric-label"),
            html.H2(id=identifier, className="metric-value"),
            html.P(text(detail), className="metric-detail"),
        ],
        className="metric-card featured" if featured else "metric-card",
    )


def summary_row(label, identifier, row_id=None):
    return html.Div(
        [html.Dt(text(label)), html.Dd(id=identifier)],
        className="summary-row",
        **({"id": row_id, "hidden": True} if row_id else {}),
    )


def one_off_row(index):
    month_id = {"role": "oneoff-month", "index": index}
    amount_id = {"role": "oneoff-amount", "index": index}
    return html.Div(
        [
            html.Div(
                [
                    html.Label(row_text("Payment month", index), htmlFor=dom_id(month_id)),
                    dbc.Input(id=month_id, type="text", inputmode="numeric", value="", debounce=True, autocomplete="off"),
                ],
                className="oneoff-field",
            ),
            html.Div(
                [
                    html.Label(row_text("Amount (€)", index), htmlFor=dom_id(amount_id)),
                    dbc.Input(id=amount_id, type="text", inputmode="decimal", value="", debounce=True, autocomplete="off"),
                ],
                className="oneoff-field",
            ),
            dbc.Button(
                row_text("Remove", index),
                id={"role": "oneoff-remove", "index": index},
                n_clicks=0,
                color="link",
                class_name="oneoff-remove",
            ),
            html.Div(id={"role": "oneoff-error", "index": index}, className="field-error oneoff-error", **{"aria-live": "polite"}),
        ],
        id={"role": "oneoff-row", "index": index},
        className="oneoff-row",
        hidden=True,
    )


GRAPH_CONFIG = {
    "displaylogo": False,
    "responsive": True,
    "modeBarButtonsToRemove": ["lasso2d", "select2d", "sendChartToCloud"],
    "locales": PLOTLY_LOCALES,
}


def graph(identifier):
    return dcc.Loading(dcc.Graph(id=identifier, config=GRAPH_CONFIG), color="#14b8a6")


def investment_page():
    return html.Div(
        [
            html.Section(
                [
                    html.Div(text("A LITTLE TODAY. MORE TOMORROW."), className="eyebrow"),
                    html.H1([text("Give your savings "), html.Span(text("a clearer future."), className="hero-accent")]),
                    html.P(text("See how time, regular investing, and small fees shape your wealth."), className="hero-description"),
                ],
                className="hero",
            ),
            html.Div(
                [
                    html.Aside(
                        [
                            html.Div(text("YOUR PLAN"), className="eyebrow"),
                            html.H2(text("Make it your own"), className="section-title"),
                            html.P(text("Adjust the assumptions to explore what is possible."), className="muted"),
                            html.Fieldset(
                                [
                                    html.Legend(text("Currency"), className="currency-label"),
                                    dbc.RadioItems(
                                        id="currency",
                                        options=[{"label": item, "value": item} for item in ["€", "$", "£", "¥"]],
                                        value="€",
                                        inline=True,
                                        className="currency-picker",
                                    ),
                                ]
                            ),
                            slider_control("seed"),
                            slider_control("savings"),
                            slider_control("years"),
                            html.Hr(),
                            html.H3(text("Market assumptions"), className="assumptions-title"),
                            slider_control("profit"),
                            slider_control("expenses"),
                            slider_control("inflation"),
                            html.P(text("Currency changes the display only; no exchange rates are applied."), className="input-note"),
                        ],
                        className="plan-panel",
                        id="plan-panel",
                        **{"aria-label": translate("Investment plan inputs")},
                    ),
                    html.Section(
                        [
                            html.Div(
                                [
                                    html.Div([html.Div(text("THE BIG PICTURE"), className="eyebrow"), html.H2(text("Your growth outlook"), className="section-title")]),
                                    html.Span(id="horizon-badge", className="horizon-badge"),
                                ],
                                className="results-heading",
                            ),
                            html.Div(
                                [
                                    metric("Projected balance", "balance", "After investment fees", featured=True),
                                    metric("Total contributed", "contributed", "Starting capital + monthly savings"),
                                    metric("Impact of fees", "fee-impact", "Compared with a fee-free investment"),
                                ],
                                className="metrics",
                                **{"aria-live": "polite"},
                            ),
                            html.Div(
                                [
                                    html.H3(text("Watch your money grow"), className="chart-title"),
                                    html.P(text("Compare investment growth with your contributions over time."), className="muted"),
                                    graph("nominal-graph"),
                                ],
                                className="chart-card",
                            ),
                            html.Div(
                                [
                                    html.Div(
                                        [
                                            html.H3(text("What about purchasing power?"), className="chart-title"),
                                            html.Span(text("INFLATION ADJUSTED"), className="chart-tag"),
                                        ],
                                        className="chart-heading",
                                    ),
                                    html.P(text("The same plan, with the effect of inflation applied each month."), className="muted"),
                                    graph("real-graph"),
                                ],
                                className="chart-card",
                            ),
                            html.Details([html.Summary(text("How this projection works")), html.P(text("methodology"))], className="methodology"),
                        ],
                        className="results",
                        id="results",
                        **{"aria-label": translate("Investment projection")},
                    ),
                ],
                className="dashboard",
            ),
        ],
        id="page-invest",
        hidden=True,
    )


def loan_page():
    return html.Div(
        [
            html.Section(
                [
                    html.Div(text("PAY IT OFF SOONER."), className="eyebrow"),
                    html.H1([text("When will your mortgage "), html.Span(text("be paid off?"), className="hero-accent")]),
                    html.P(text("Estimate how extra repayments shorten your loan and cut interest costs."), className="hero-description"),
                ],
                className="hero",
            ),
            html.Div(
                [
                    html.Aside(
                        [
                            html.Div(text("YOUR LOAN"), className="eyebrow"),
                            html.H2(text("Loan details"), className="section-title"),
                            html.P(text("Enter the remaining loan and its current terms."), className="muted"),
                            slider_control("loan-principal"),
                            slider_control("loan-reference"),
                            slider_control("loan-margin"),
                            html.Fieldset(
                                [
                                    html.Legend(text("Repayment method"), className="currency-label"),
                                    dbc.RadioItems(
                                        id="loan-method",
                                        options=[
                                            {"label": translate("Annuity"), "value": "annuity"},
                                            {"label": translate("Equal principal"), "value": "equal"},
                                            {"label": translate("Fixed monthly payment"), "value": "fixed"},
                                        ],
                                        value="annuity",
                                        className="method-picker",
                                    ),
                                    html.P(text("method help"), className="input-note method-help"),
                                ],
                                className="method-control",
                            ),
                            slider_control("loan-term"),
                            html.Div(slider_control("loan-payment"), id="loan-payment-wrap", hidden=True),
                            html.Hr(),
                            html.H3(text("Extra repayments"), className="assumptions-title"),
                            slider_control("loan-extra"),
                            html.Fieldset(
                                [
                                    html.Legend(text("One-off extra repayments"), className="currency-label"),
                                    html.P(text("one-off help"), className="input-note"),
                                    html.Div([one_off_row(index) for index in range(ONE_OFF_ROWS)], className="oneoff-list"),
                                    dbc.Button(
                                        text("Add one-off repayment"),
                                        id="oneoff-add",
                                        n_clicks=0,
                                        color="secondary",
                                        outline=True,
                                        size="sm",
                                        class_name="oneoff-add",
                                    ),
                                ],
                                className="oneoff-control",
                            ),
                            html.P(text("loan note"), className="input-note"),
                        ],
                        className="plan-panel",
                        id="loan-panel",
                        **{"aria-label": translate("Loan inputs")},
                    ),
                    html.Section(
                        [
                            html.Div(
                                [
                                    html.Div([html.Div(text("THE PAYOFF PLAN"), className="eyebrow"), html.H2(text("Your repayment outlook"), className="section-title")]),
                                    html.Span(id="loan-rate-badge", className="horizon-badge"),
                                ],
                                className="results-heading",
                            ),
                            html.Div(
                                [
                                    metric("Estimated payoff time", "loan-payoff", "With extra repayments", featured=True),
                                    metric("Time saved", "loan-time-saved", "Compared with no extra repayments"),
                                    metric("Interest paid", "loan-interest", "Total over the loan, with extras"),
                                    metric("Interest saved", "loan-interest-saved", "Versus the plan without extras"),
                                ],
                                className="metrics metrics-four",
                                **{"aria-live": "polite"},
                            ),
                            html.Div(id="loan-warning", className="loan-warning", role="status", hidden=True),
                            html.Dl(
                                [
                                    summary_row("Regular monthly payment", "loan-regular-payment"),
                                    summary_row("Payoff time without extras", "loan-payoff-base"),
                                    summary_row("Interest without extras", "loan-interest-base"),
                                    summary_row("Target term", "loan-target-status", "loan-target-row"),
                                    summary_row("Payment needed for the target term", "loan-target-payment", "loan-target-payment-row"),
                                ],
                                className="loan-summary",
                            ),
                            html.Div(
                                [
                                    html.H3(text("Loan balance over time"), className="chart-title"),
                                    html.P(text("Remaining debt with and without extra repayments."), className="muted"),
                                    graph("loan-graph"),
                                ],
                                className="chart-card",
                            ),
                            html.Details([html.Summary(text("How this estimate works")), html.P(text("loan methodology"))], className="methodology"),
                        ],
                        className="results",
                        id="loan-results",
                        **{"aria-label": translate("Loan repayment estimate")},
                    ),
                ],
                className="dashboard",
            ),
        ],
        id="page-loan",
        hidden=True,
    )


def serve_layout():
    return html.Div(
        [
            dcc.Location(id="url"),
            dcc.Store(id="i18n", data=TRANSLATIONS),
            dcc.Store(id="figure-templates", data={name: pio.templates[name].to_plotly_json() for name in ("flatly", "darkly")}),
            html.Header(
                [
                    dcc.Link([html.Span("a8", className="brand-mark"), html.Span("Albert 8")], href="/", className="brand"),
                    html.Nav(
                        [
                            dcc.Link(text("Investments"), href="/", id="nav-invest", className="nav-tab"),
                            dcc.Link(text("Mortgage"), href=LOAN_PATH, id="nav-loan", className="nav-tab"),
                        ],
                        id="main-nav",
                        className="main-nav",
                        **{"aria-label": translate("Main navigation")},
                    ),
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Label(text("Language"), htmlFor="language", className="language-label"),
                                    dbc.Select(
                                        id="language",
                                        options=[
                                            {"label": "English", "value": "en"},
                                            {"label": "中文（简体）", "value": "zh-CN"},
                                            {"label": "Suomi", "value": "fi"},
                                        ],
                                        value="en",
                                        persistence=True,
                                        persistence_type="local",
                                    ),
                                ],
                                className="language-control",
                            ),
                            html.Span(text("Light / dark"), className="theme-label"),
                            html.Span(
                                [
                                    html.Span("☾", className="theme-icon", **{"aria-hidden": "true"}),
                                    dbc.Switch(
                                        id="theme-switch",
                                        value=True,
                                        label=translate("Light theme"),
                                        label_class_name="visually-hidden",
                                        class_name="d-inline-block ms-1",
                                    ),
                                    html.Span("☀", className="theme-icon", **{"aria-hidden": "true"}),
                                ],
                                className="theme-switch",
                            ),
                        ],
                        className="theme-control",
                    ),
                ],
                className="app-header",
            ),
            html.Main(
                [
                    investment_page(),
                    loan_page(),
                    html.Footer(
                        [
                            html.Span("Albert 8", className="footer-brand"),
                            text("Built for perspective, not prediction. Illustrative projections only; not financial advice."),
                        ],
                        className="app-footer",
                    ),
                ],
                className="app-main",
            ),
        ],
        id="app-shell",
        className="app-shell",
        **{"data-bs-theme": "light", "lang": "en"},
    )


app.layout = serve_layout


def clientside(name, *dependencies):
    app.clientside_callback(ClientsideFunction(namespace="albert8", function_name=name), *dependencies)


clientside(
    "syncControl",
    Output(control_id("slider", MATCH), "value"),
    Output(control_id("input", MATCH), "value"),
    Output(control_id("input", MATCH), "invalid"),
    Output(control_id("error", MATCH), "children"),
    Output(control_id("display", MATCH), "children"),
    Output(control_id("slider", MATCH), "marks"),
    Input(control_id("slider", MATCH), "value"),
    Input(control_id("input", MATCH), "value"),
    Input("language", "value"),
    Input("currency", "value"),
    State(control_id("spec", MATCH), "data"),
    State("i18n", "data"),
)
clientside(
    "language",
    Output({"type": "translation", "key": ALL}, "children"),
    Output({"type": "row-translation", "key": ALL, "index": ALL}, "children"),
    Output("app-shell", "lang"),
    Output("plan-panel", "aria-label"),
    Output("results", "aria-label"),
    Output("loan-panel", "aria-label"),
    Output("loan-results", "aria-label"),
    Output("main-nav", "aria-label"),
    Output("theme-switch", "label"),
    Output("loan-method", "options"),
    Input("language", "value"),
    State({"type": "translation", "key": ALL}, "id"),
    State({"type": "row-translation", "key": ALL, "index": ALL}, "id"),
    State("loan-method", "options"),
    State("i18n", "data"),
)
clientside(
    "route",
    Output("page-invest", "hidden"),
    Output("page-loan", "hidden"),
    Output("nav-invest", "className"),
    Output("nav-loan", "className"),
    Input("url", "pathname"),
    Input("language", "value"),
    State("i18n", "data"),
)
clientside("theme", Output("app-shell", "data-bs-theme"), Input("theme-switch", "value"))
clientside(
    "investment",
    Output("nominal-graph", "figure"),
    Output("real-graph", "figure"),
    Output("balance", "children"),
    Output("contributed", "children"),
    Output("fee-impact", "children"),
    Output("horizon-badge", "children"),
    Output("nominal-graph", "config"),
    Output("real-graph", "config"),
    *[Input(control_id("slider", name), "value") for name in ("seed", "savings", "years", "profit", "expenses", "inflation")],
    Input("currency", "value"),
    Input("theme-switch", "value"),
    Input("language", "value"),
    State("figure-templates", "data"),
    State("i18n", "data"),
    State("nominal-graph", "config"),
)
clientside(
    "loanMode",
    Output("loan-payment-wrap", "hidden"),
    Output("loan-target-row", "hidden"),
    Output("loan-target-payment-row", "hidden"),
    Input("loan-method", "value"),
)
clientside(
    "oneOffRows",
    Output({"role": "oneoff-row", "index": ALL}, "hidden"),
    Output({"role": "oneoff-month", "index": ALL}, "value"),
    Output({"role": "oneoff-amount", "index": ALL}, "value"),
    Output("oneoff-add", "disabled"),
    Input("oneoff-add", "n_clicks"),
    Input({"role": "oneoff-remove", "index": ALL}, "n_clicks"),
    State({"role": "oneoff-row", "index": ALL}, "hidden"),
    State({"role": "oneoff-month", "index": ALL}, "value"),
    State({"role": "oneoff-amount", "index": ALL}, "value"),
)
clientside(
    "loan",
    Output("loan-payoff", "children"),
    Output("loan-time-saved", "children"),
    Output("loan-interest", "children"),
    Output("loan-interest-saved", "children"),
    Output("loan-rate-badge", "children"),
    Output("loan-regular-payment", "children"),
    Output("loan-payoff-base", "children"),
    Output("loan-interest-base", "children"),
    Output("loan-target-status", "children"),
    Output("loan-target-payment", "children"),
    Output("loan-warning", "children"),
    Output("loan-warning", "hidden"),
    Output("loan-graph", "figure"),
    Output("loan-graph", "config"),
    Output({"role": "oneoff-month", "index": ALL}, "invalid"),
    Output({"role": "oneoff-amount", "index": ALL}, "invalid"),
    Output({"role": "oneoff-error", "index": ALL}, "children"),
    *[Input(control_id("slider", name), "value") for name in ("loan-principal", "loan-reference", "loan-margin", "loan-term", "loan-payment", "loan-extra")],
    Input("loan-method", "value"),
    Input({"role": "oneoff-month", "index": ALL}, "value"),
    Input({"role": "oneoff-amount", "index": ALL}, "value"),
    Input("theme-switch", "value"),
    Input("language", "value"),
    State("figure-templates", "data"),
    State("i18n", "data"),
    State("loan-graph", "config"),
)


if __name__ == "__main__":
    app.run(debug=False, host="127.0.0.1", port=int(os.environ.get("PORT", "8050")))
