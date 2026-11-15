const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

const source = fs.readFileSync('app/static/app.js', 'utf8');
const start = source.indexOf('const slotBoundaries');
const end = source.indexOf('const methods', start);
assert(start >= 0 && end > start, 'slotForTime source not found');

const cases = {
  '00:00': 'snack',
  '04:59': 'snack',
  '05:00': 'breakfast',
  '10:29': 'breakfast',
  '10:30': 'lunch',
  '14:59': 'lunch',
  '15:00': 'dinner',
  '21:29': 'dinner',
  '21:30': 'snack',
  '23:59': 'snack',
};

for (const [time, expected] of Object.entries(cases)) {
  const actual = vm.runInNewContext(`${source.slice(start, end)}\nslotForTime(${JSON.stringify(time)})`);
  assert.strictEqual(actual, expected, `${time}: expected ${expected}, got ${actual}`);
}
