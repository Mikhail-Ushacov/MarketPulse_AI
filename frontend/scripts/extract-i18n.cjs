// Collects t("key", "English default") calls into src/i18n/en.json (sorted, nested by dot path is NOT used: flat keys).
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..", "src");
const re = /\bt\(\s*(["`])([\w.\-]+)\1\s*,\s*(["`])((?:\\.|(?!\3)[^\\])*)\3/g;
const out = {};

function walk(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(p);
    else if (/\.tsx?$/.test(entry.name) && !/\.test\./.test(entry.name)) {
      const src = fs.readFileSync(p, "utf8");
      for (const m of src.matchAll(re)) out[m[2]] ??= m[4].replace(/\\(["'`])/g, "$1");
    }
  }
}
// Keys built at runtime (t(`status.${x}`)) cannot be found by the regex above.
const DYNAMIC = {
  "severity.LOW": "low", "severity.MEDIUM": "medium", "severity.HIGH": "high", "severity.CRITICAL": "critical", 
  "run.QUEUED": "queued", "run.RUNNING": "running", "run.SUCCESS": "success", "run.SELECTOR_BROKEN": "selector broken",
  "run.FAILED": "failed", "run.CIRCUIT_OPEN": "circuit open", "run.QUARANTINED": "held",
  "circuit.CLOSED": "closed", "circuit.OPEN": "open", "circuit.HALF_OPEN": "half-open",
  "change.PENDING_APPROVAL": "pending", "change.APPLIED": "applied", "change.REJECTED": "rejected", "change.ROLLED_BACK": "rolled back",
  "status.NEW": "new", "status.INVESTIGATING": "investigating", "status.ACTION_TAKEN": "action taken", "status.DISMISSED": "dismissed",
  "incidentType.PRICE_DROP": "price drop", "incidentType.OUT_OF_STOCK": "out of stock", "incidentType.NEGATIVE_REVIEWS": "negative reviews",
  "incidentType.SELECTOR_BROKEN": "selector broken", "incidentType.PROMO_STARTED": "promo started", "incidentType.LAYOUT_DRIFT": "layout drift",
  "incidents.view.board": "board", "incidents.view.table": "table",
  "status.overall.operational": "All systems operational", "status.overall.degraded": "Some sources are degraded", "status.overall.major_outage": "Major outage",
  "rules.strategy.BEAT_LOWEST_PCT": "Undercut the cheapest by %", "rules.strategy.MATCH_LOWEST": "Match the cheapest", "rules.strategy.STAY_ABOVE_FLOOR": "Margin floor plus %",
};
for (const [k, v] of Object.entries(DYNAMIC)) out[k] = v;
walk(root);
const sorted = Object.fromEntries(Object.entries(out).sort(([a], [b]) => a.localeCompare(b)));
fs.writeFileSync(path.join(root, "i18n", "en.json"), JSON.stringify(sorted, null, 2) + "\n");
console.log(Object.keys(sorted).length, "keys");
