// Runs functions from assets/albert8.js for tests/test_app.py. Reads a JSON request on stdin.
const albert8 = require("../assets/albert8.js");

let input = "";
process.stdin.on("data", (chunk) => { input += chunk; });
process.stdin.on("end", () => {
  const request = JSON.parse(input);
  const resolve = (value) => {
    if (value === "$i18n") return request.i18n;
    if (value === "$templates") return request.templates;
    return value;
  };
  const results = request.calls.map((call) => {
    const args = call.args.map(resolve);
    if (call.callback) {
      globalThis.dash_clientside = {
        no_update: { no_update: true },
        callback_context: { triggered: [{ prop_id: call.triggered || "." }] },
      };
      return albert8.callbacks[call.callback](...args);
    }
    if (call.t) args.push(albert8.translator(request.i18n, call.t));
    return albert8[call.fn](...args);
  });
  process.stdout.write(JSON.stringify({ results, missing: albert8.missingTranslations() }));
});
