/* Albert 8 browser logic: calculations, formatting, validation and Dash clientside callbacks.
 * The investment model mirrors compound_funds() in app.py; tests compare both. */
(function (root) {
  "use strict";

  var MAX_LOAN_MONTHS = 1200;
  var PAID_OFF = 0.005;
  var METHOD_LABELS = { annuity: "Annuity", equal: "Equal principal", fixed: "Fixed monthly payment" };
  var missing = {};

  function translator(i18n, language) {
    var english = (i18n && i18n.en) || {};
    var local = (i18n && i18n[language]) || {};
    return function (key, values) {
      var source = Object.prototype.hasOwnProperty.call(english, key) ? english[key] : key;
      var found = Object.prototype.hasOwnProperty.call(local, key);
      if (language !== "en" && !found) missing[language + ": " + key] = true;
      var text = language === "en" || !found ? source : local[key];
      return text.replace(/\{(\w+)\}/g, function (match, name) {
        return values && Object.prototype.hasOwnProperty.call(values, name) ? String(values[name]) : match;
      });
    };
  }

  function groupThousands(digits) {
    return digits.replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  }

  function money(value, currency, language) {
    var parts = Number(value).toFixed(2).split(".");
    var number = groupThousands(parts[0]) + (language === "fi" ? "," : ".") + parts[1];
    return number + " " + currency;
  }

  function general(value) {
    // Python's f"{value:g}" for the value ranges used here (six significant digits).
    return String(Number(Number(value).toPrecision(6)));
  }

  function percent(value, language) {
    var number = general(value);
    return (language === "fi" ? number.replace(".", ",") : number) + "%";
  }

  function stepDecimals(step) {
    var text = general(step);
    return text.indexOf(".") < 0 ? 0 : text.length - text.indexOf(".") - 1;
  }

  function formatPlain(value, step, language) {
    var text = Number(value).toFixed(stepDecimals(step));
    if (text.indexOf(".") >= 0) text = text.replace(/0+$/, "").replace(/\.$/, "");
    return language === "fi" ? text.replace(".", ",") : text;
  }

  function parseNumber(text, language) {
    var value = String(text == null ? "" : text).replace(/[\s\u00a0\u202f]/g, "").replace(/[%€$£¥]/g, "");
    if (language !== "fi" && /^[-+]?\d{1,3}(,\d{3})+(\.\d+)?$/.test(value)) {
      value = value.replace(/,/g, "");
    }
    if (!/^[-+]?(\d+([.,]\d*)?|[.,]\d+)$/.test(value)) return null;
    var number = Number(value.replace(",", "."));
    return isFinite(number) ? number : null;
  }

  function validate(text, spec, language, t) {
    var value = parseNumber(text, language);
    if (value === null) return { ok: false, error: t("Enter a number.") };
    var tolerance = spec.step * 1e-6;
    if (value < spec.min - tolerance || value > spec.max + tolerance) {
      return {
        ok: false,
        error: t("Enter a value from {min} to {max}.", {
          min: formatPlain(spec.min, spec.step, language),
          max: formatPlain(spec.max, spec.step, language),
        }),
      };
    }
    var steps = (value - spec.min) / spec.step;
    if (Math.abs(steps - Math.round(steps)) > 1e-6) {
      return { ok: false, error: t("Use increments of {step}.", { step: formatPlain(spec.step, spec.step, language) }) };
    }
    var aligned = Number((spec.min + Math.round(steps) * spec.step).toFixed(stepDecimals(spec.step)));
    return { ok: true, value: aligned };
  }

  function displayValue(value, spec, language, currency, t) {
    if (spec.kind === "money") return money(value, spec.currency === "select" ? currency : spec.currency, language);
    if (spec.kind === "percent") return percent(value, language);
    return t(value === 1 ? "1 year" : "{years} years", { years: value });
  }

  function markLabels(spec, language, t) {
    var marks = {};
    spec.marks.forEach(function (mark) {
      if (spec.kind === "money") marks[mark] = groupThousands(Number(mark).toFixed(0));
      else if (spec.kind === "percent") marks[mark] = percent(mark, language);
      else marks[mark] = t("year mark", { years: mark });
    });
    return marks;
  }

  function compound(seed, savings, profit, years, expenses, inflation) {
    var monthlyProfit = profit / 12;
    var monthlyExpenses = expenses / 12;
    var monthlyInflation = inflation / 12;
    var c = seed, zero = seed, bank = seed, bankInflation = seed, inflationCompound = seed, zeroInflation = seed;
    var rows = [];
    for (var month = 0; month < 12 * years; month++) {
      zero = zero * (1 + monthlyProfit) + savings;
      c = c * (1 + monthlyProfit - monthlyExpenses) + savings;
      bank = bank + savings;
      zeroInflation = zeroInflation * (1 + monthlyProfit) * (1 - monthlyInflation) + savings;
      inflationCompound = inflationCompound * (1 + monthlyProfit - monthlyExpenses) * (1 - monthlyInflation) + savings;
      bankInflation = bankInflation * (1 - monthlyInflation) + savings;
      if ((month + 1) % 12 === 0) {
        rows.push({
          years_saved: (month + 1) / 12,
          compound: c,
          inflation_compound: inflationCompound,
          zero_expense_compound: zero,
          bank_inflation: bankInflation,
          zero_expense_inflation_compound: zeroInflation,
          bank: bank,
        });
      }
    }
    return rows;
  }

  function round2(value) {
    return Math.round(value * 100) / 100;
  }

  function baseLayout(template, language, xTitle, yTitle) {
    return {
      template: template,
      font: { family: "Inter, Segoe UI, sans-serif", size: 12 },
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "rgba(0,0,0,0)",
      margin: { l: 12, r: 20, t: 20, b: 12 },
      height: 355,
      hovermode: "x unified",
      hoverlabel: { namelength: -1 },
      xaxis: { title: { text: xTitle } },
      yaxis: { title: { text: yTitle }, tickformat: ",.0f", rangemode: "tozero" },
      legend: { orientation: "h", y: -0.25, x: 0, font: { size: 11 } },
      separators: language === "fi" ? ", " : ".,",
    };
  }

  function line(x, values, name, color, dash, currency, language) {
    return {
      type: "scatter",
      x: x,
      y: values.map(round2),
      name: name,
      mode: "lines",
      line: { color: color, width: 3, dash: dash },
      customdata: values.map(function (value) { return money(value, currency, language); }),
      hovertemplate: "%{customdata}<extra>%{fullData.name}</extra>",
    };
  }

  function investmentFigure(rows, currency, template, inflationAdjusted, language, t) {
    var columns = inflationAdjusted
      ? ["zero_expense_inflation_compound", "inflation_compound", "bank_inflation"]
      : ["zero_expense_compound", "compound", "bank"];
    var names = ["Before fees", "After fees", "Contributions only"];
    var colors = ["#3b82f6", "#14b8a6", "#94a3b8"];
    var dashes = ["solid", "solid", "dot"];
    var x = rows.map(function (row) { return row.years_saved; });
    var layout = baseLayout(template, language, t("Years invested"), t("Value") + " (" + currency + ")");
    layout.xaxis.dtick = Math.max(1, Math.floor(x[x.length - 1] / 7));
    layout.uirevision = "growth";
    return {
      data: columns.map(function (column, index) {
        return line(x, rows.map(function (row) { return row[column]; }), t(names[index]), colors[index], dashes[index], currency, language);
      }),
      layout: layout,
    };
  }

  function annuityPayment(principal, monthlyRate, months) {
    if (monthlyRate === 0) return principal / months;
    return principal * monthlyRate / (1 - Math.pow(1 + monthlyRate, -months));
  }

  /* Month-by-month schedule: interest accrues on the opening balance, the regular payment is
   * made at month end, and extras then reduce principal. Extras never change the annuity
   * payment or the equal-principal instalment; the final payment is capped at the debt. */
  function simulateLoan(loan, monthlyExtra, oneOffs) {
    var rate = loan.annualRate / 12;
    var balance = loan.principal;
    var payment = loan.method === "fixed" ? loan.payment : annuityPayment(loan.principal, rate, loan.termMonths);
    var instalment = loan.principal / loan.termMonths;
    var result = { months: 0, interest: 0, balances: [balance], firstInterest: balance * rate, regularPayment: 0 };
    for (var month = 1; month <= MAX_LOAN_MONTHS && balance > PAID_OFF; month++) {
      var interest = balance * rate;
      var due = balance + interest;
      var regular = Math.min(loan.method === "equal" ? instalment + interest : payment, due);
      if (month === 1) result.regularPayment = regular;
      balance = due - regular;
      result.interest += interest;
      balance -= Math.min(balance, (monthlyExtra || 0) + ((oneOffs && oneOffs[month]) || 0));
      if (balance <= PAID_OFF) balance = 0;
      result.balances.push(balance);
      result.months = month;
    }
    result.repaid = balance <= PAID_OFF;
    return result;
  }

  function duration(months, language, t) {
    var years = Math.floor(months / 12);
    var rest = months % 12;
    var parts = [];
    if (years > 0) parts.push(t("{years} yr", { years: years }));
    if (rest > 0 || years === 0) parts.push(t("{months} mo", { months: rest }));
    return parts.join(language === "zh-CN" ? "" : " ");
  }

  function parseOneOffs(months, amounts, language, t) {
    var schedule = {};
    var monthInvalid = [], amountInvalid = [], errors = [];
    months.forEach(function (monthText, index) {
      var month = String(monthText == null ? "" : monthText).trim();
      var amountText = String(amounts[index] == null ? "" : amounts[index]).trim();
      var messages = [];
      var monthNumber = Number(month);
      var badMonth = month !== "" && !(/^\d+$/.test(month) && monthNumber >= 1 && monthNumber <= MAX_LOAN_MONTHS);
      var amount = parseNumber(amountText, language);
      var badAmount = amountText !== "" && (amount === null || amount < 0 || Math.abs(amount * 100 - Math.round(amount * 100)) > 1e-6);
      if (badMonth) messages.push(t("Enter a whole month from 1 to {max}.", { max: MAX_LOAN_MONTHS }));
      if (badAmount) messages.push(t("Enter an amount of 0 or more with at most two decimals."));
      if (messages.length) messages.push(t("This one-off repayment is not included."));
      monthInvalid.push(badMonth);
      amountInvalid.push(badAmount);
      errors.push(messages.join(language === "zh-CN" ? "" : " "));
      if (!messages.length && month !== "" && amountText !== "") {
        schedule[monthNumber] = (schedule[monthNumber] || 0) + amount;
      }
    });
    return { schedule: schedule, monthInvalid: monthInvalid, amountInvalid: amountInvalid, errors: errors };
  }

  function loanResults(inputs, language, t) {
    var loan = {
      principal: inputs.principal,
      annualRate: (inputs.reference + inputs.margin) / 100,
      method: inputs.method,
      termMonths: inputs.term * 12,
      payment: inputs.payment,
    };
    var base = simulateLoan(loan, 0, {});
    var extra = simulateLoan(loan, inputs.monthlyExtra, inputs.oneOffs);
    var years = MAX_LOAN_MONTHS / 12;
    var notRepaid = t("Not repaid within {years} years", { years: years });
    var both = base.repaid && extra.repaid;
    var warnings = [];
    if (loan.method === "fixed" && loan.payment <= base.firstInterest) {
      warnings.push(t("The payment does not cover the first month's interest ({interest}).", { interest: money(base.firstInterest, "€", language) }));
    }
    if (!extra.repaid) warnings.push(t("With these repayments, the loan is not repaid within {years} years.", { years: years }));
    else if (!base.repaid) warnings.push(t("Without extra repayments, the loan is not repaid within {years} years, so savings cannot be calculated.", { years: years }));
    var target = duration(loan.termMonths, language, t) + " · ";
    if (!extra.repaid) target += notRepaid;
    else if (extra.months < loan.termMonths) target += t("{time} ahead of target", { time: duration(loan.termMonths - extra.months, language, t) });
    else if (extra.months > loan.termMonths) target += t("{time} behind target", { time: duration(extra.months - loan.termMonths, language, t) });
    else target += t("On target");
    return {
      base: base,
      extra: extra,
      payoff: extra.repaid ? duration(extra.months, language, t) : notRepaid,
      timeSaved: both ? duration(base.months - extra.months, language, t) : "—",
      interest: extra.repaid ? money(extra.interest, "€", language) : "—",
      interestSaved: both ? money(base.interest - extra.interest, "€", language) : "—",
      rate: t("Interest {rate}", { rate: percent(inputs.reference + inputs.margin, language) }),
      regularPayment: money(base.regularPayment, "€", language) +
        (loan.method === "equal" ? " (" + t("first payment, then decreasing") + ")" : ""),
      payoffBase: base.repaid ? duration(base.months, language, t) : notRepaid,
      interestBase: base.repaid ? money(base.interest, "€", language) : "—",
      target: target,
      targetPayment: money(annuityPayment(loan.principal, loan.annualRate / 12, loan.termMonths), "€", language),
      warnings: warnings,
    };
  }

  function loanFigure(results, template, language, t) {
    function series(balances) {
      return balances.map(function (value, month) { return month / 12; });
    }
    var layout = baseLayout(template, language, t("Years from now"), t("Loan balance") + " (€)");
    layout.xaxis.hoverformat = ".2f";
    layout.uirevision = "loan";
    return {
      data: [
        line(series(results.extra.balances), results.extra.balances, t("With extra repayments"), "#14b8a6", "solid", "€", language),
        line(series(results.base.balances), results.base.balances, t("Without extra repayments"), "#94a3b8", "dot", "€", language),
      ],
      layout: layout,
    };
  }

  function domId(identifier) {
    var sorted = {};
    Object.keys(identifier).sort().forEach(function (key) { sorted[key] = identifier[key]; });
    return JSON.stringify(sorted);
  }

  function later(action) {
    if (typeof window !== "undefined") window.setTimeout(action, 50);
  }

  function context() {
    var clientside = root.dash_clientside || {};
    var triggered = (clientside.callback_context && clientside.callback_context.triggered) || [];
    return { noUpdate: clientside.no_update, triggered: triggered.map(function (item) { return item.prop_id; }).join(" ") };
  }

  function isLoanPath(pathname) {
    return String(pathname || "/").replace(/\/+$/, "") === "/asuntolaina";
  }

  var callbacks = {
    syncControl: function (sliderValue, inputText, language, currency, spec, i18n) {
      var t = translator(i18n, language);
      var ctx = context();
      var value = sliderValue;
      var text = inputText;
      var error = "";
      if (ctx.triggered.indexOf('"role":"input"') >= 0) {
        var entered = validate(inputText, spec, language, t);
        if (entered.ok) {
          value = entered.value;
          text = formatPlain(value, spec.step, language);
        } else {
          error = entered.error;
        }
      } else if (ctx.triggered.indexOf('"role":"slider"') >= 0) {
        text = formatPlain(value, spec.step, language);
      } else {
        var current = validate(inputText, spec, language, t);
        if (current.ok) text = formatPlain(value, spec.step, language);
        else error = current.error;
      }
      if (error) error += (language === "zh-CN" ? "" : " ") + t("The previous value is still used.");
      return [
        value === sliderValue ? ctx.noUpdate : value,
        text,
        Boolean(error),
        error,
        displayValue(value, spec, language, currency, t),
        markLabels(spec, language, t),
      ];
    },

    language: function (language, ids, rowIds, methodOptions, i18n) {
      var t = translator(i18n, language);
      if (typeof document !== "undefined") document.documentElement.lang = language;
      return [
        ids.map(function (id) { return t(id.key); }),
        rowIds.map(function (id) { return t(id.key); }),
        language,
        t("Investment plan inputs"),
        t("Investment projection"),
        t("Loan inputs"),
        t("Loan repayment estimate"),
        t("Main navigation"),
        t("Light theme"),
        methodOptions.map(function (option) {
          return Object.assign({}, option, { label: t(METHOD_LABELS[option.value]) });
        }),
      ];
    },

    route: function (pathname, language, i18n) {
      var t = translator(i18n, language);
      var loan = isLoanPath(pathname);
      if (typeof document !== "undefined") {
        document.title = "Albert 8 | " + t(loan ? "Mortgage repayment calculator" : "Compound interest calculator");
        later(function () {
          [["nav-invest", !loan], ["nav-loan", loan]].forEach(function (item) {
            var link = document.getElementById(item[0]);
            if (!link) return;
            if (item[1]) link.setAttribute("aria-current", "page");
            else link.removeAttribute("aria-current");
          });
          window.dispatchEvent(new Event("resize"));
        });
      }
      return [loan, !loan, loan ? "nav-tab" : "nav-tab active", loan ? "nav-tab active" : "nav-tab"];
    },

    theme: function (light) {
      if (typeof document !== "undefined") {
        var link = document.getElementById("bootswatch-theme");
        if (link) {
          var href = link.getAttribute("href");
          var wanted = href.replace(/bootswatch-(flatly|darkly)/, light ? "bootswatch-flatly" : "bootswatch-darkly");
          if (wanted !== href) link.setAttribute("href", wanted);
        }
      }
      return light ? "light" : "dark";
    },

    investment: function (seed, savings, years, profit, expenses, inflation, currency, light, language, templates, i18n, config) {
      var t = translator(i18n, language);
      var rows = compound(seed, savings, profit / 100, years, expenses / 100, inflation / 100);
      var last = rows[rows.length - 1];
      var template = templates[light ? "flatly" : "darkly"];
      var graphConfig = Object.assign({}, config, { locale: language });
      return [
        investmentFigure(rows, currency, template, false, language, t),
        investmentFigure(rows, currency, template, true, language, t),
        money(last.compound, currency, language),
        money(last.bank, currency, language),
        money(last.zero_expense_compound - last.compound, currency, language),
        t("{years}-year plan", { years: years }),
        graphConfig,
        graphConfig,
      ];
    },

    loanMode: function (method) {
      var hidden = method !== "fixed";
      return [hidden, hidden, hidden];
    },

    oneOffRows: function (addClicks, removeClicks, hidden, months, amounts) {
      var ctx = context();
      hidden = hidden.slice();
      months = months.slice();
      amounts = amounts.slice();
      if (ctx.triggered.indexOf("oneoff-add.n_clicks") >= 0) {
        var index = hidden.indexOf(true);
        if (index >= 0) {
          hidden[index] = false;
          later(function () {
            var field = document.getElementById(domId({ role: "oneoff-month", index: index }));
            if (field) field.focus();
          });
        }
      } else {
        var match = ctx.triggered.match(/(\{[^}]*"role":"oneoff-remove"[^}]*\})\.n_clicks/);
        if (match) {
          var removed = JSON.parse(match[1]).index;
          hidden[removed] = true;
          months[removed] = "";
          amounts[removed] = "";
          later(function () {
            var button = document.getElementById("oneoff-add");
            if (button) button.focus();
          });
        }
      }
      return [hidden, months, amounts, hidden.indexOf(true) < 0];
    },

    loan: function (principal, reference, margin, term, payment, monthlyExtra, method, months, amounts, light, language, templates, i18n, config) {
      var t = translator(i18n, language);
      var oneOffs = parseOneOffs(months, amounts, language, t);
      var results = loanResults({
        principal: principal,
        reference: reference,
        margin: margin,
        term: term,
        payment: payment,
        monthlyExtra: monthlyExtra,
        method: method,
        oneOffs: oneOffs.schedule,
      }, language, t);
      return [
        results.payoff,
        results.timeSaved,
        results.interest,
        results.interestSaved,
        results.rate,
        results.regularPayment,
        results.payoffBase,
        results.interestBase,
        results.target,
        results.targetPayment,
        results.warnings.join(" "),
        results.warnings.length === 0,
        loanFigure(results, templates[light ? "flatly" : "darkly"], language, t),
        Object.assign({}, config, { locale: language }),
        oneOffs.monthInvalid,
        oneOffs.amountInvalid,
        oneOffs.errors,
      ];
    },
  };

  var api = {
    translator: translator,
    money: money,
    percent: percent,
    formatPlain: formatPlain,
    parseNumber: parseNumber,
    validate: validate,
    displayValue: displayValue,
    markLabels: markLabels,
    compound: compound,
    investmentFigure: investmentFigure,
    annuityPayment: annuityPayment,
    simulateLoan: simulateLoan,
    duration: duration,
    parseOneOffs: parseOneOffs,
    loanResults: loanResults,
    callbacks: callbacks,
    missingTranslations: function () { return Object.keys(missing).sort(); },
  };
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    root.Albert8 = api;
    root.dash_clientside = Object.assign({}, root.dash_clientside, { albert8: callbacks });
  }
})(typeof window !== "undefined" ? window : globalThis);
