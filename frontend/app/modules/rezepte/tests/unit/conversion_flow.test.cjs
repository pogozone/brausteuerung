const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('frontend/app/modules/rezepte/static/js/recipe_conversion.js', 'utf8');

function setup({dirty = false, approve = true, conversionOk = true,
                summaryComplete = true, conversionJson = true, networkFailure = false} = {}) {
    const calls = [], logs = [];
    const button = {disabled: false, addEventListener(_, fn) { this.click = fn; }};
    const status = {setAttribute() {}, className: '', textContent: ''};
    const editor = {hasUnsavedChanges: () => dirty, importRecipe(value) { this.imported = value; }};
    const view = {click() { this.clicked = true; }};
    const root = {dataset: {url: '/convert', eventUrl: '/event'}, querySelector(name) {
        return {'[data-convert]': button, '[data-conversion-status]': status,
                '[data-conversion-modal]': null}[name];
    }};
    const chat = {dataset: {url: '/chat'}, querySelector: () => ({disabled: false})};
    const state = {conversationId: 'abc', roleId: 7, roleEnabled: true,
        history: [{role: 'user', content: 'Erst Pils'}, {role: 'assistant', content: 'Pils'},
                  {role: 'user', content: 'Korrektur: Pale Ale'},
                  {role: 'assistant', content: 'Dann Pale Ale'}]};
    let release;
    const holdConversion = new Promise(resolve => { release = resolve; });
    const events = 'event: request\ndata: {"payload":{"model":"test"}}\n\n'
        + 'data: {"choices":[{"delta":{"content":"Pale Ale zusammengefasst"}}]}\n\n'
        + (summaryComplete ? 'data: [DONE]\n\n' : '');
    const fetch = async (url, options) => {
        if (url === '/event') return new Response('{"logged":true}', {headers: {'Content-Type': 'application/json'}});
        calls.push({url, body: JSON.parse(options.body)});
        if (url === '/chat') {
            if (networkFailure) throw new Error('Verbindung unterbrochen');
            return new Response(events, {headers: {'Content-Type': 'text/event-stream'}});
        }
        await holdConversion;
        return new Response(conversionJson ? JSON.stringify(conversionOk
            ? {recipe: {name: 'Pale Ale'}, requests: [{payload: {model: 'test'}}]}
            : {error: 'Schemafehler', requests: [{payload: {model: 'test'}}]}) : '<bad json>',
            {status: conversionOk ? 200 : 422, headers: {'Content-Type': 'application/json'}});
    };
    const context = {window: {confirm: () => approve, RecipeAiConsole: {add: (...args) => logs.push(args)}},
        document: {querySelector: name => ({'[data-recipe-conversion]': root,
            '[data-brauknecht]': chat, '[data-recipe-editor]': editor,
            '[data-view="split"]': view})[name]},
        localStorage: {getItem: () => JSON.stringify(state)}, fetch, Response, TextDecoder,
        crypto: {randomUUID: () => 'workflow-id'}, structuredClone, console};
    vm.runInNewContext(source, context);
    return {button, editor, view, status, calls, logs, release, state};
}

test('one click summarizes full chat, converts exact result and opens split view', async () => {
    const t = setup();
    const pending = t.button.click();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(t.button.disabled, true);
    await t.button.click();
    t.release(); await pending;
    assert.deepEqual(t.calls.map(call => call.url), ['/chat', '/convert']);
    assert.equal(t.calls[0].body.messages[2].content, 'Korrektur: Pale Ale');
    assert.equal(t.calls[1].body.summary, 'Pale Ale zusammengefasst');
    assert.equal(t.calls[0].body.workflow_id, t.calls[1].body.workflow_id);
    assert.equal(t.editor.imported.name, 'Pale Ale');
    assert.equal(t.view.clicked, true);
    assert.equal(t.state.history.length, 4);
    assert.equal(t.logs.length, 2);
});

test('cancelled replacement keeps editor and view', async () => {
    const t = setup({dirty: true, approve: false});
    const pending = t.button.click(); t.release(); await pending;
    assert.equal(t.editor.imported, undefined);
    assert.equal(t.view.clicked, undefined);
    assert.equal(t.button.disabled, false);
});

test('conversion error preserves editor and permits retry', async () => {
    const t = setup({conversionOk: false});
    let pending = t.button.click(); t.release(); await pending;
    assert.equal(t.editor.imported, undefined);
    assert.match(t.status.textContent, /Umwandlung: Schemafehler/);
    assert.equal(t.button.disabled, false);
    pending = t.button.click(); await pending;
    assert.equal(t.calls.length, 4);
});

for (const options of [{summaryComplete: false}, {networkFailure: true},
                       {conversionJson: false}]) {
    test(`failure ${JSON.stringify(options)} leaves editor unchanged`, async () => {
        const t = setup(options);
        const pending = t.button.click(); t.release(); await pending;
        assert.equal(t.editor.imported, undefined);
        assert.equal(t.view.clicked, undefined);
        assert.equal(t.button.disabled, false);
        assert.match(t.status.textContent, /fehlgeschlagen|unvollständig|unterbrochen|kein gültiges Rezept/i);
    });
}
