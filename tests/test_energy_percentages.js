const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const script = fs.readFileSync('app/static/app.js', 'utf8');
const fn = script.slice(script.indexOf('function energyPercentages('), script.indexOf('function compositionCard('));
const percentages = vm.runInNewContext(fn + '\nenergyPercentages([10,10,10])');
assert.deepStrictEqual(Array.from(percentages), [24, 53, 23]);
assert.strictEqual(percentages.reduce((a, b) => a + b, 0), 100);
