const fs = require('fs'), vm = require('vm'), assert = require('assert');
const source = fs.readFileSync('app/static/app.js','utf8');
const match = source.match(/function totalUploadPercent\([^\n]+/);
const calc = vm.runInNewContext(`(${match[0]})`);
let value = 0; const samples = [];
for (const [index, fraction] of [[0,0],[0,.4],[0,1],[1,0],[1,.45],[1,1],[2,0],[2,.4],[2,1]]) {
  value = calc(value,index,3,fraction); samples.push(value);
}
assert.deepStrictEqual(samples,[0,13,33,33,48,67,67,80,100]);
assert.strictEqual(calc(67,1,3,0),67);
console.log('模拟总进度:',samples.join(','));
