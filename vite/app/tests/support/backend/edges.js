// -----------------------------------------------------------
//  [*] Test support — the research studies behind the edges
//
//  What the edges API serves once the research is loaded: the
//  study list, each study's findings with the list of its
//  result tables, and the tables themselves — the rows the
//  research pages draw their charts and tables from. The
//  studies are the six the GUI has pages for (calibration,
//  crypto_updown with its updown_identify companion, skill,
//  signals, traders); a table's columns are the real ones of
//  research/<study>/results/<name>.csv, its rows a handful of
//  values in their range, so a section renders the way it
//  does on real data.
//
//  RESULT_TABLES is the registry the default handler answers
//  GET /edges/{study}/results/{name} from, gathered from one
//  module per study in edges/; a table that is not in it is
//  the API's 404 "no result table", which is how the pages
//  see a study published without that table.
//
//  Used by:
//    - handlers.js — the /edges routes
//    - the edges page tests — the values they assert on
// -----------------------------------------------------------

import { at } from './fixtures';
import { TABLES as CALIBRATION } from './edges/calibration';
import { TABLES as CRYPTO_UPDOWN } from './edges/crypto_updown';
import { TABLES as UPDOWN_IDENTIFY } from './edges/updown_identify';
import { TABLES as SKILL } from './edges/skill';
import { TABLES as SIGNALS } from './edges/signals';
import { TABLES as TRADERS } from './edges/traders';


// The studies the GUI has pages for, in the order the API
// lists them, with their findings' titles
const STUDIES = [
  ['calibration', "Calibration — is Polymarket's price a calibrated probability, and where is it systematically wrong?"],
  ['crypto_updown', 'crypto_updown — are Polymarket\'s short "Up or Down" crypto markets efficient?'],
  ['updown_identify', 'updown_identify — asset and window of chain-only crypto "Up or Down" markets'],
  ['skill', 'Skill on Polymarket — is it real, does it persist, how to measure it at decision time'],
  ['signals', 'Signals — does skilled / informed wallet flow predict outcomes beyond the price?'],
  ['traders', 'traders — Who trades on Polymarket?'],
];

// When the research was last loaded (the load_research job)
const LOADED_AT = at(-2 * 86400);







// -----------------------------------------------------------
// RESULT_TABLES
// -----------------------------------------------------------
//
// Every result table the double serves, keyed
// "<study>/<name>", gathered from the per-study modules in
// edges/ — one file per study, so the tests of different
// research pages never edit the same one.
//
// Used by:
//   - handlers.js — /edges/:study/results/:name
//   - studyDoc (below) — each study's table list
// -----------------------------------------------------------

export const RESULT_TABLES = Object.fromEntries(Object.entries({
  calibration: CALIBRATION,
  crypto_updown: CRYPTO_UPDOWN,
  updown_identify: UPDOWN_IDENTIFY,
  skill: SKILL,
  signals: SIGNALS,
  traders: TRADERS,
}).flatMap(([study, specs]) => specs.map(([name, columns, rows]) => [`${study}/${name}`, table(study, name, columns, rows)])));







// -----------------------------------------------------------
// table
// -----------------------------------------------------------
//
// A result table as GET /edges/{study}/results/{name} answers
// it: the columns of its CSV, its rows as arrays in column
// order (numbers stay numbers, empty cells null), never cut
// short, under the path load_research records for it — the
// CSV's place in the study's results folder.
//
// Used by:
//   - RESULT_TABLES (below)
//   - edges page tests — a table of their own for given.json
// -----------------------------------------------------------

export function table(study, name, columns, rows) {
  return { study, name, columns, rows, truncated: false, file: `${study}/results/${name}.csv`, loaded_at: LOADED_AT };
}







// -----------------------------------------------------------
// edgesList
// -----------------------------------------------------------
//
// GET /edges: every loaded study with its title, the
// executive summary of its findings and how many result
// tables it has.
//
// Used by:
//   - handlers.js — /edges
//   - the edges home and overview tests
// -----------------------------------------------------------

export function edgesList() {
  return {
    studies: STUDIES.map(([study, title]) => ({
      study, title, summary_md: summaryOf(study), results: tablesOf(study).length, loaded_at: LOADED_AT,
    })),
  };
}







// -----------------------------------------------------------
// studyDoc
// -----------------------------------------------------------
//
// GET /edges/{study}: the study's findings — the executive
// summary on its own and the whole FINDINGS.md — with the list
// of its result tables (name, columns, row count). Null for a
// study the double does not hold, which the handler answers
// with the API's 404.
//
// Used by:
//   - handlers.js — /edges/:study
//   - the edges page tests
// -----------------------------------------------------------

export function studyDoc(study) {
  const entry = STUDIES.find(([name]) => name === study);
  if (!entry) return null;
  return {
    study,
    title: entry[1],
    summary_md: summaryOf(study),
    findings_md: `# ${entry[1]}\n\n## Executive summary\n\n${summaryOf(study)}\n\n## Methods\n\nOut-of-sample tests with event-clustered confidence intervals.\n`,
    loaded_at: LOADED_AT,
    results: tablesOf(study).map((t) => ({ name: t.name, columns: t.columns, rows: t.rows.length, truncated: false, file: t.file })),
  };
}







// -----------------------------------------------------------
// summaryOf
// -----------------------------------------------------------
//
// The executive summary a study's findings open with — a
// verdict line and a bullet, enough for the markdown renderer
// to show a paragraph and a list.
//
// Used by:
//   - edgesList, studyDoc (above)
// -----------------------------------------------------------

function summaryOf(study) {
  return `**Verdict (${study}):** no automated strategy survived costs out of sample.\n\n- The measured effects are real but smaller than the spread.`;
}







// -----------------------------------------------------------
// tablesOf
// -----------------------------------------------------------
//
// The result tables RESULT_TABLES holds for one study.
//
// Used by:
//   - edgesList, studyDoc (above)
// -----------------------------------------------------------

function tablesOf(study) {
  return Object.values(RESULT_TABLES).filter((t) => t.study === study);
}
