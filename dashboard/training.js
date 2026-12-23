// Read-only view of the signal-model project (a separate folder on this computer) for the Training Model tab.
// It only reads that project's saved results. Nothing here runs the model or touches orders or settings.
const fs = require('node:fs');
const path = require('node:path');

const REPO = 'https://github.com/streetsmartops/India-Kite-signal-model';
const DAY = /^\d{4}-\d{2}-\d{2}\.json$/;
const newest = dir => { try { return fs.readdirSync(dir).filter(f => DAY.test(f)).sort().pop() || null; } catch { return null; } };
const readJson = f => JSON.parse(fs.readFileSync(f, 'utf8'));

function tail(file, lines, max = 200_000) {  // the last lines of a file that keeps growing
  let fd;
  try { fd = fs.openSync(file, 'r'); } catch { return []; }
  try {
    const size = fs.fstatSync(fd).size, n = Math.min(size, max), b = Buffer.alloc(n);
    fs.readSync(fd, b, 0, n, size - n);
    const all = b.toString('utf8').split('\n').filter(Boolean);
    return (n < size ? all.slice(1) : all).slice(-lines);
  } finally { fs.closeSync(fd); }
}

function addDays(iso, n) {
  const d = new Date(iso + 'T00:00:00Z');
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

// One account's gain between the closes of two days, leaving out money added or withdrawn.
// points: [{ ts, equity, capital }], oldest first. null if there is no value for both days.
function gain(points, from, to) {
  const at = d => points.filter(p => p.ts.slice(0, 10) <= d && p.capital != null).pop();
  const a = at(from), b = at(to);
  if (!a || !b) return null;
  const profit = (b.equity - b.capital) - (a.equity - a.capital);
  return { value: b.equity, capital: b.capital, profit, pct: profit / b.capital * 100 };
}

// due: the last trading day whose results should be there by now (YYYY-MM-DD)
function trainingView(dir, due) {
  if (!fs.existsSync(path.join(dir, 'sigmodel'))) return { ok: false, error: 'The signal-model project was not found on this computer.' };
  try {
    const mf = newest(path.join(dir, 'models')), df = newest(path.join(dir, 'data', 'daily'));
    const m = mf && readJson(path.join(dir, 'models', mf)), d = df && readJson(path.join(dir, 'data', 'daily', df));
    const every = readJson(path.join(dir, 'config.json')).retrain_every_days;
    let version = '';
    try { version = fs.readFileSync(path.join(dir, 'VERSION'), 'utf8').trim(); } catch {}
    let account = null;
    try { account = readJson(path.join(dir, 'data', 'account.json')); } catch (e) { if (e.code !== 'ENOENT') throw e; }
    const forecasts = tail(path.join(dir, 'data', 'forecasts.jsonl'), 40).flatMap(l => { try { return [JSON.parse(l)]; } catch { return []; } });
    return {
      ok: true, repo: REPO, account, version, due, late: !d || d.day < due,
      day: d && { day: d.day, lastSession: d.last_session, signals: d.new_signals.length, failed: d.failed.length, record: d.track_record },
      model: m && { trained: m.trained, next: addDays(m.trained, every), every, rows: m.rows, from: m.data_from, to: m.data_to,
                    rules: m.rules, beats: m.clearly_beats, features: m.top_features },
      forecasts: forecasts.reverse(), log: tail(path.join(dir, 'logs', 'daily.log'), 8).reverse(),
    };
  } catch (e) {
    return { ok: false, error: 'The signal-model results could not be read (' + (e.code || e.name) + ').' };
  }
}
module.exports = { trainingView, gain };
