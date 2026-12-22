/**
 * Monthly Hamburg rail report.
 *
 * Reads monthly_summary.csv from the public GitHub repository, writes it into the sheet
 * "monthly_summary", and emails a short HTML comparison of the latest month with the month
 * before. Settings live in Script Properties, never in this code:
 *
 *   CSV_URL          raw GitHub URL of data/aggregates/monthly_summary.csv
 *   RECIPIENT_EMAIL  the only address that receives the report
 *   LAST_SENT_MONTH  written by the script; stops the same month from being sent twice
 *
 * See SETUP.md for a step-by-step guide.
 */

const SHEET_NAME = 'monthly_summary';
const REQUIRED_COLUMNS = [
  'month', 'planned_stops', 'cancelled_stops', 'cancellation_rate', 'punctuality_stops',
  'punctuality_rate', 'avg_arrival_delay_min', 'worst_station', 'worst_station_punctuality_rate',
  'worst_line', 'worst_line_punctuality_rate', 'detected_missing_hours',
];

/** Entry point for the monthly trigger. */
function runMonthlyReport() {
  sendReport_({ test: false });
}

/** Run this by hand to receive a test email. It ignores LAST_SENT_MONTH and changes nothing. */
function sendTestEmail() {
  sendReport_({ test: true });
}

/** Creates one monthly trigger (day 5, around 08:00) and removes old ones for this report. */
function setupMonthlyTrigger() {
  ScriptApp.getProjectTriggers()
    .filter((t) => t.getHandlerFunction() === 'runMonthlyReport')
    .forEach((t) => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('runMonthlyReport').timeBased().onMonthDay(5).atHour(8).create();
  Logger.log('Monthly trigger created: day 5, 08:00-09:00 script time zone.');
}

function sendReport_(options) {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(30 * 1000)) {
    Logger.log('Another run is in progress; skipped.');
    return;
  }
  const props = PropertiesService.getScriptProperties();
  const recipient = requireProperty_(props, 'RECIPIENT_EMAIL');
  try {
    const rows = fetchSummary_(requireProperty_(props, 'CSV_URL'));
    writeSheet_(rows);
    const latest = rows[rows.length - 1];
    const previous = rows.length > 1 ? rows[rows.length - 2] : null;

    if (!options.test && props.getProperty('LAST_SENT_MONTH') === latest.month) {
      Logger.log('Report for ' + latest.month + ' was already sent; nothing to do.');
      return;
    }
    const prefix = options.test ? '[TEST] ' : '';
    MailApp.sendEmail({
      to: recipient,
      subject: prefix + 'Hamburg rail report ' + latest.month,
      htmlBody: buildHtml(latest, previous),
    });
    if (!options.test) {
      props.setProperty('LAST_SENT_MONTH', latest.month);
    }
    Logger.log('Sent report for ' + latest.month + (options.test ? ' (test)' : ''));
  } catch (error) {
    // Tell the owner, then fail loudly so the trigger also reports the failure.
    MailApp.sendEmail({
      to: recipient,
      subject: 'Hamburg rail report FAILED',
      body: 'The monthly report could not be built.\n\n' + error.message,
    });
    throw error;
  } finally {
    lock.releaseLock();
  }
}

function requireProperty_(props, name) {
  const value = props.getProperty(name);
  if (!value) {
    throw new Error('Script Property ' + name + ' is not set. See SETUP.md.');
  }
  return value;
}

function fetchSummary_(url) {
  const response = UrlFetchApp.fetch(url, { muteHttpExceptions: true });
  if (response.getResponseCode() !== 200) {
    throw new Error('Download failed with HTTP ' + response.getResponseCode() + ' from ' + url);
  }
  return parseSummary(Utilities.parseCsv(response.getContentText()));
}

/** Turns parsed CSV rows (header first) into objects, oldest month first. */
function parseSummary(table) {
  if (!table || table.length < 2) {
    throw new Error('The summary CSV has no data rows.');
  }
  const header = table[0].map((h) => h.trim());
  const missing = REQUIRED_COLUMNS.filter((c) => header.indexOf(c) === -1);
  if (missing.length) {
    throw new Error('The summary CSV is missing columns: ' + missing.join(', '));
  }
  const rows = table.slice(1).filter((r) => r.length === header.length && r[0]);
  return rows
    .map((r) => {
      const row = {};
      header.forEach((name, i) => {
        const text = r[i];
        const isText = name === 'month' || (name.indexOf('worst_') === 0 && name.indexOf('rate') === -1);
        if (isText) {
          row[name] = text;
        } else {
          row[name] = text === '' ? null : Number(text);
        }
      });
      return row;
    })
    .sort((a, b) => (a.month < b.month ? -1 : 1));
}

function writeSheet_(rows) {
  const spreadsheet = SpreadsheetApp.getActiveSpreadsheet();
  const sheet = spreadsheet.getSheetByName(SHEET_NAME) || spreadsheet.insertSheet(SHEET_NAME);
  const header = Object.keys(rows[0]);
  const values = [header].concat(rows.map((row) => header.map((h) => row[h])));
  sheet.clearContents();
  sheet.getRange(1, 1, values.length, header.length).setValues(values);
  sheet.setFrozenRows(1);
}

function pct_(value) {
  return value === null ? '–' : (100 * value).toFixed(1) + '%';
}

function int_(value) {
  return value === null ? '–' : Math.round(value).toLocaleString('en-US');
}

/** Change in percentage points, with a word so it never depends on colour. */
function changePp_(now, before, higherIsBetter) {
  if (now === null || before === null) {
    return '';
  }
  const pp = 100 * (now - before);
  if (Math.abs(pp) < 0.05) {
    return 'no change';
  }
  const better = higherIsBetter ? pp > 0 : pp < 0;
  return (pp > 0 ? '+' : '') + pp.toFixed(1) + ' pp (' + (better ? 'better' : 'worse') + ')';
}

function changeMin_(now, before) {
  if (now === null || before === null) {
    return '';
  }
  const diff = now - before;
  if (Math.abs(diff) < 0.005) {
    return 'no change';
  }
  return (diff > 0 ? '+' : '') + diff.toFixed(2) + ' min (' + (diff < 0 ? 'better' : 'worse') + ')';
}

function escape_(text) {
  return String(text === null ? '–' : text)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

/** Builds the email body. Pure function, so it can be tested outside Apps Script. */
function buildHtml(latest, previous) {
  const p = previous || {};
  const row = (label, value, change) =>
    '<tr><td style="padding:4px 12px 4px 0">' + label + '</td>' +
    '<td style="padding:4px 12px 4px 0;text-align:right"><b>' + value + '</b></td>' +
    '<td style="padding:4px 0;color:#555">' + change + '</td></tr>';

  const lines = [
    '<div style="font-family:Arial,sans-serif;font-size:14px;color:#191919;max-width:560px">',
    '<h2 style="margin:0 0 4px">Hamburg rail report ' + escape_(latest.month) + '</h2>',
    '<p style="margin:0 0 12px;color:#555">' +
      (previous ? 'Compared with ' + escape_(previous.month) + '.' : 'No previous month.') +
      '</p>',
    '<table style="border-collapse:collapse">',
    row('Arrivals on time', pct_(latest.punctuality_rate),
      changePp_(latest.punctuality_rate, previous ? p.punctuality_rate : null, true)),
    row('Stops cancelled', pct_(latest.cancellation_rate),
      changePp_(latest.cancellation_rate, previous ? p.cancellation_rate : null, false)),
    row('Avg arrival delay', latest.avg_arrival_delay_min === null ? '–'
      : latest.avg_arrival_delay_min.toFixed(2) + ' min',
      changeMin_(latest.avg_arrival_delay_min, previous ? p.avg_arrival_delay_min : null)),
    row('Planned stops', int_(latest.planned_stops), ''),
    '</table>',
    '<p>Weakest station: <b>' + escape_(latest.worst_station) + '</b> (' +
      pct_(latest.worst_station_punctuality_rate) + ' on time). Weakest line: <b>' +
      escape_(latest.worst_line) + '</b> (' + pct_(latest.worst_line_punctuality_rate) + ').</p>',
  ];
  if (latest.detected_missing_hours > 0) {
    lines.push('<p style="color:#555">Note: ' + int_(latest.detected_missing_hours) +
      ' hours of source data look missing this month, so stop counts are lower than usual.</p>');
  }
  lines.push(
    '<p style="font-size:12px;color:#666">On time: arrival less than 6 minutes late. ' +
      'The data contains no reasons for delays. Independent student project, not affiliated ' +
      'with Deutsche Bahn. Data: Deutsche Bahn via piebro/deutsche-bahn-data, CC BY 4.0, ' +
      'filtered to Hamburg stations and aggregated.</p>',
    '</div>'
  );
  return lines.join('\n');
}

// Lets Node load this file for tests; Apps Script ignores it.
if (typeof module !== 'undefined') {
  module.exports = { parseSummary, buildHtml };
}
