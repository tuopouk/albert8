# Albert 8

A responsive, installable Dash app with two calculators:

- **`/` – compound-interest calculator** with light/dark themes, matching Plotly
  templates, and comparisons before fees, after fees, and against contributions
  alone. The second chart applies inflation using the original model.
- **`/asuntolaina` – mortgage repayment calculator** that estimates when a loan is
  paid off with monthly and one-off extra repayments.

The header navigation switches pages in the browser; direct links, browser
back/forward and the highlighted current page all work. Inputs on both pages are
kept while you move between them in the same browser tab, and the language and
theme are shared. Loan details are never stored.

Every slider has a labelled number field next to it. Typing a value and pressing
Enter (or leaving the field) moves the slider, the value shown above it and the
results; moving the slider, also with the keyboard, updates the field. Finnish
decimal commas are accepted (`2,5`), as are English thousands separators (`2,500`).
Invalid, out-of-range or too precise values show a message beside the field and
are not applied or rounded: the previous value keeps being used.

## Run locally

Use Python 3.12. On Windows:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open <http://127.0.0.1:8050>. On macOS/Linux, use `python3.12` to create the
environment and `.venv/bin/python` for subsequent commands.

The light/dark switch swaps between the Bootswatch Flatly and Darkly themes and
changes the interface and all charts without resetting the plan. The themes and
Plotly's Finnish and Chinese locale bundles are served from `assets/vendor/`
(see its README), so no CDN or internet access is needed after the first visit.
Inputs retain their original defaults and ranges. Currency selection changes
labels only; it does not convert values.

## Install and offline use

Albert 8 is a progressive web app: `/manifest.webmanifest` describes it and
`/sw.js` (a service worker served from the site root, generated from
`pwa/service-worker.js`) caches it. Browsers only enable this on **HTTPS** or on
`http://localhost` / `http://127.0.0.1`, so production must be served over HTTPS
(Heroku's `*.herokuapp.com` and custom domains with ACM are).

1. Open the app once while online (either page). The service worker caches the app
   shell, both pages and every script, style, theme and icon they need, so the other
   page does not have to be opened first.
2. Install it from the browser's install button or menu (for example *Install
   Albert 8* in Edge/Chrome, or *Share → Add to Home Screen* on iOS Safari).
3. Offline, both pages open, reload and recalculate: language, theme, navigation,
   inputs and results all run in the browser without server calls.

Only the application files are cached, never calculations or what you type. The
cache is versioned from the app's files and dependency versions: after a deploy,
the next online visit installs the new version and removes the old cache.

## Mortgage repayment calculator / Asuntolainalaskuri / 房贷还款计算器

Inputs: remaining principal (EUR), reference rate (for example 12-month Euribor,
entered manually), loan margin, repayment method, remaining term, a monthly extra
repayment, and up to 12 one-off extra repayments by payment month (month 1 is the
next payment). Methods:

- **Annuity:** the monthly payment is calculated from the term.
- **Equal principal:** a constant principal instalment plus interest on the
  remaining balance, so payments decrease.
- **Fixed monthly payment:** you enter the payment; the term becomes a target, and
  the result shows how far ahead or behind it you are and the payment needed to
  reach it.

The rate (reference + margin) is constant and applied monthly (/12) to the balance
at the start of each month; the payment is made at the end of the month and extras
after it. Extras reduce principal but do not change the agreed annuity payment or
equal-principal instalment, so the loan ends sooner. The last payment is limited to
the remaining debt with interest. Results show the estimated payoff time, time and
interest saved compared with no extra repayments, interest paid, and both balance
curves. Zero interest is supported. If the payment does not cover the interest or
the loan is not repaid within 100 years, the app says so instead of showing a
payoff time or savings. This is a monthly, constant-rate estimate without bank fees,
rate resets or contract-specific terms; it is not financial advice.

Suomi: Syötä jäljellä oleva lainapääoma, viitekorko (esim. 12 kk euribor) ja
marginaali, lyhennystapa (annuiteetti, tasalyhennys tai kiinteä tasaerä), jäljellä
oleva laina-aika sekä kuukausittainen lisälyhennys ja enintään 12 kertalyhennystä
maksukuukauden mukaan. Kiinteässä tasaerässä laina-aika on tavoite. Korko pysyy
vakiona; lisälyhennykset lyhentävät laina-aikaa muuttamatta sovittua maksuerää.
Laskelma on kuukausittainen arvio ilman pankin maksuja tai sopimuskohtaisia ehtoja.

中文：输入剩余本金、参考利率（如12个月Euribor）、利差、还款方式（等额本息、等额本金或
固定月供）、剩余期限，以及每月额外还款和最多12笔按还款月份的一次性还款。固定月供模式下，
期限作为目标。利率保持不变；额外还款缩短期限，不改变约定月供。本估算按月计算，不含银行费用
及合同特定条款。

## Shared-link previews / Linkin esikatselu / 链接预览

The initial server-rendered HTML includes Open Graph and Twitter card metadata,
a 1200 x 630 PNG sharing image, and a matching app icon. Crawlers do not need
JavaScript. `/` and `/asuntolaina` each get their own title, description and URL.
Sharing copy is in English regardless of the browser's saved language.
Set `PUBLIC_URL` to the public HTTPS app root (for example
`https://your-app.example`) in the hosting environment, especially behind an
HTTPS-terminating reverse proxy. Without it, URLs use the incoming request's
scheme and host. Do not set it to localhost in production.

Suomi: Linkin mukana näytetään Albert 8:n esikatselukuva, nimi ja kuvaus.
Aseta palvelimen `PUBLIC_URL`-ympäristömuuttujaan sovelluksen julkinen HTTPS-osoite.
Esikatselu toimii vasta, kun muutokset ja kuva ovat julkisesti saatavilla.
Jakopalvelut voivat säilyttää vanhan esikatselun välimuistissaan; päivitys voi
vaatia palvelun oman linkkitarkistimen käyttöä. Selainkohtainen kielivalinta
ei vaikuta englanninkieliseen esikatseluun.

中文：分享链接包含 Albert 8 的预览图片、标题和说明。请将服务器环境变量
`PUBLIC_URL` 设为应用的公开 HTTPS 地址。部署后图片必须可公开访问；
分享平台可能缓存旧预览，需要使用该平台的链接检查工具刷新。
预览文案使用英语，不受浏览器语言选项影响。

## Languages / Kielet / 语言

Choose **English**, **中文（简体）** (Simplified Chinese), or **Suomi** (Finnish)
in the labelled header selector. The choice is saved in this browser. Switching
language updates interface copy, accessible labels, the page title and document
language, year labels, chart legends, axes, hover text, and Plotly controls without
resetting the plan, currency, or light/dark theme. Finnish uses decimal commas.
Plotly's Finnish and Chinese locale bundles are served by the app itself.
Invalid number-field entries show a translated message next to the field.

Translations live in `translations.py`; calculation functions do not depend on
the selected language. The browser reads the same translations. The tests check
translation coverage (including messages built in the browser) and verify
identical chart values across all three languages, both themes, and all four
currencies.

### Suomi

Valitse yläreunan **Kieli**-valikosta **Suomi**, **English** tai **中文（简体）**.
Valinta tallennetaan selaimeen. Kielen vaihtaminen ei nollaa suunnitelmaa,
valuuttaa eikä vaaleaa tai tummaa teemaa. Käyttöliittymä, saavutettavat nimet,
sivun otsikko ja kuvaajat päivittyvät valitulle kielelle. Suomenkielisessä
esityksessä käytetään desimaalipilkkua. Valuutta muuttaa vain symbolia, ei arvoja.

Käynnistä Python 3.12 -ympäristössä yllä olevan ohjeen komennoilla ja avaa
<http://127.0.0.1:8050>. Teemat, kuvakkeet ja kuvaajien kielitiedostot tulevat
sovelluksesta itsestään. Sovelluksen voi asentaa selaimen asennuspainikkeella;
asennus ja offline-käyttö vaativat HTTPS-yhteyden (tai localhostin). Kun sovellus on
avattu kerran verkossa, molemmat sivut toimivat myös ilman yhteyttä. Jokaisen
liukusäätimen vieressä on numerokenttä, johon voi syöttää tarkan arvon
(desimaalipilkku käy); virheellistä arvoa ei käytetä. Vuotuinen tuotto ja kulut jaetaan 12:lla; kuukausisäästö lisätään
kuukauden lopussa. Inflaatiokuvaaja pienentää saldoa lisäksi vuotuisen inflaation
kahdestoistaosalla ennen säästön lisäämistä. Kuukausisäästö pysyy vakiona.
Arvot esitetään vuoden lopussa. Vertailutilille ei makseta korkoa. Veroja ja
markkinoiden vaihtelua ei huomioida. Laskelmat eivät ole sijoitusneuvontaa.

Suorita tarkistukset alla olevan **Checks**-kohdan komennoilla. Käyttöympäristö on
Python 3.12 (`.python-version`). Linuxissa/Herokussa `Procfile` käyttää Gunicornia;
Gunicorn ei ole Windows-palvelin. Riippuvuudet ovat `requirements.txt`-tiedostossa
ja käännökset `translations.py`-tiedostossa.

### 中文（简体）

在页首的**语言**菜单中选择 **中文（简体）**、**English** 或 **Suomi**。
浏览器会保存您的选择。切换语言不会重置投资计划、货币或浅色/深色主题。
界面文字、无障碍标签、页面标题和图表会随语言更新。芬兰语使用逗号作为小数分隔符。
货币选项仅更改显示符号，不进行汇率换算。

使用 Python 3.12，按上方命令创建虚拟环境、安装依赖并运行应用，然后打开
<http://127.0.0.1:8050>。主题、图标和图表语言文件均由应用自身提供。可通过浏览器的安装按钮安装本应用；
安装和离线使用需要 HTTPS（或 localhost）。联网打开一次后，两个页面均可离线使用。
每个滑块旁都有数字输入框，可输入精确数值；无效数值不会被采用。
年收益率和年费率除以12，按月计算；每月投入在月末加入。
通胀图表还会在加入当月投入前，按年通胀率的十二分之一扣减余额。
每月投入保持不变，图表显示年末数值。对照账户不计利息，也不包含税费和市场波动。
测算仅供参考，不构成投资建议。

使用下方 **Checks** 中的命令运行测试。`.python-version` 指定 Python 3.12。
Linux/Heroku 上的 `Procfile` 使用 Gunicorn；Gunicorn 不适用于 Windows。
依赖版本列在 `requirements.txt` 中，翻译位于 `translations.py` 中。

## Calculation model

Annual returns and annual fees are divided by 12. Each month, the balance grows
by the monthly return less monthly fees, then the monthly contribution is added.
The fee-free comparison omits fees. The inflation-adjusted series additionally
multiply the monthly balance by `1 - annual_inflation / 12` before the contribution
is added. Contributions are fixed, not inflation-indexed. Charts show year-end
values. Taxes, market volatility, and interest on the bank comparison are excluded.
These are illustrative projections, not financial advice.

## Runtime and dependencies

`.python-version` selects Python **3.12**, allowing the hosting platform to apply
the latest available 3.12 security patch. It replaces Heroku's deprecated
`runtime.txt`. The existing `Procfile` still exposes `app:server` with Gunicorn
on Linux/Heroku; Gunicorn is not a Windows server. Set `secret_key` to a stable
random secret in hosting configuration if Flask sessions are needed.

Direct dependencies are pinned to the latest stable PyPI releases checked on
2026-11-10, compatible with Python 3.12. Obsolete standalone
`dash-core-components`, `dash-html-components`, and `dash-table` packages have
been removed; Dash now bundles these components. Transitive dependencies are
resolved by pip rather than retaining obsolete Python 3.9-era pins.

## Checks

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
```

Tests cover monthly compounding, fees, inflation, original defaults and limits,
currencies, Plotly templates, layout, metadata for both pages, the manifest and
service worker, and that every app callback runs in the browser. The browser
calculations in `assets/albert8.js` are run with Node.js (`node` on `PATH`; these
tests are skipped without it) and compared with the Python reference model in
`app.py`, together with number-field validation and known mortgage schedules (zero
interest, both extra-repayment types, final-payment cap, insufficient payment).

Optional real-browser checks (`tests/test_browser.py`) use Playwright to exercise
slider/field sync with the keyboard, invalid values and decimal commas, navigation
and back/forward, both pages, installability, and offline reload and recalculation
of a page that was never opened online:

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m playwright install chromium
$env:ALBERT8_BROWSER_TESTS = "1"   # optionally $env:ALBERT8_BROWSER_CHANNEL = "msedge"
.\.venv\Scripts\python.exe -m unittest tests.test_browser -v
```
