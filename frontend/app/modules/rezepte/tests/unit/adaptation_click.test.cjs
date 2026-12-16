const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

test('loads source water and calculates without submitting the form', async () => {
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id, {
      dataset: {}, value: '', textContent: '', disabled: false,
      classList: {add() {}, remove() {}}, listeners: {},
      addEventListener(type, handler) { this.listeners[type] = handler; },
      replaceChildren() {}, selectedOptions: []
    });
    return elements.get(id);
  };
  element('adapt').dataset.recipeId = '7';
  element('version').value = '2';
  element('version').selectedOptions = [{dataset: {mash: '20', sparge: '10'}}];
  element('system').value = '3';
  element('system').selectedOptions = [{dataset: {water: '60'}}];
  element('water-limit').value = '';
  const calls = [];
  const context = {
    document: {getElementById: element},
    fetch: async (url, options) => {
      calls.push({url, options});
      return {ok: false, json: async () => ({error: 'Prüfungsfehler'})};
    },
    window: {location: {assign() {}}},
    console
  };
  const source = fs.readFileSync(path.join(__dirname, '../../static/js/adapt.js'), 'utf8');
  vm.runInNewContext(source, context);
  assert.equal(element('source-mash').value, '20');
  assert.equal(element('source-sparge').value, '10');
  assert.match(element('system-water').textContent, /60/);
  assert.equal(typeof element('calculate-adaptation').listeners.click, 'function');
  let prevented = false;
  await element('calculate-adaptation').listeners.click({preventDefault() { prevented = true; }});
  assert.equal(prevented, true);
  assert.equal(calls.find(call => call.url.endsWith('/preview')).options.method, 'POST');
  assert.equal(element('status').textContent, 'Prüfungsfehler');
});
