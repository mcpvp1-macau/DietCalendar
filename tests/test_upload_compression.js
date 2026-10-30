const fs = require('fs'), vm = require('vm'), assert = require('assert');
const source = fs.readFileSync('app/static/app.js', 'utf8');
const fn = source.slice(source.indexOf('async function uploadPhoto('), source.indexOf('function uploadFile('));
(async () => {
  const file = {size: 100}; let args, result = {blob: {size: 60}};
  const context = {compressImage: async (...a) => { args = a; if (result instanceof Error) throw result; return result; }};
  vm.createContext(context); vm.runInContext(fn, context);
  assert.strictEqual(await context.uploadPhoto(file), result.blob);
  assert.strictEqual(args[0], file); assert.strictEqual(args[1], 2048); assert.strictEqual(args[2], 0.85);
  result = {blob: {size: 100}}; assert.strictEqual(await context.uploadPhoto(file), result.blob);
  result = {blob: {size: 101}}; assert.strictEqual(await context.uploadPhoto(file), file);
  result = new Error('decode'); assert.strictEqual(await context.uploadPhoto(file), file);
  const selection = {files: [], mealId: null};
  const prepare = source.slice(source.indexOf('async function preparePhotos('), source.indexOf('function uploadStatusMarkup('));
  const selectedContext = {photoSelection: selection, uploadPhoto: async f => f,
    renderPhotoSelection: () => {}, updatePhotoUploadUI: () => {}, showNotice: () => {}, URL: {createObjectURL: () => 'blob:test'}};
  vm.createContext(selectedContext); vm.runInContext(prepare, selectedContext);
  await selectedContext.preparePhotos([file], selection);
  assert.strictEqual(selection.processing, false); assert.strictEqual(selection.files[0].photo, file);
  console.log('compression size and failure fallback: OK');
})().catch(e => {console.error(e); process.exitCode = 1;});
