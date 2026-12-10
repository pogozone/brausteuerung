const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const vm = require("node:vm");
const { test } = require("node:test");

test("Plausibility findings share the central dialog and open the affected editor", () => {
    function element() {
        const classes = new Set();
        const attributes = new Map();
        return {
            children: [],
            get childElementCount() { return this.children.length; },
            isConnected: true,
            classList: {
                add: (...values) => values.forEach(value => classes.add(value)),
                remove: (...values) => values.forEach(value => classes.delete(value)),
                contains: value => classes.has(value),
            },
            attributes,
            setAttribute: (key, value) => attributes.set(key, value),
            removeAttribute: key => attributes.delete(key),
            append(...items) { this.children.push(...items); },
            replaceChildren() { this.children = []; },
            closest: () => true,
            focus() { this.focused = true; },
            scrollIntoView() { this.scrolled = true; },
        };
    }

    const heading = element();
    const list = element();
    const dialog = Object.assign(element(), {
        querySelector: selector => selector === "h2" ? heading : selector === "[data-errors]" ? list : element(),
        showModal() { this.open = true; },
        close() { this.open = false; },
    });
    const path = "root.steps.0.additions.0.addition_after_minutes";
    const waterPath = "root.mash_water_l";
    const step = {collapsed: true};
    step.toggle_button = {click: () => { step.collapsed = false; }};
    const addition = {parent: step, collapsed: true};
    addition.toggle_button = {click: () => {
        assert.equal(step.collapsed, false);
        addition.collapsed = false;
    }};
    const timing = {
        parent: addition, input: element(), container: element(),
        schema: {title: "Zugabezeitpunkt"},
    };
    const water = {input: element(), container: element(), schema: {title: "Hauptguss"}};
    const editor = {
        editor: {getEditor: field => ({[path]: timing, [waterPath]: water})[field]},
        querySelector: () => undefined,
    };
    const environment = vm.createContext({
        window: {},
        CSS: {escape: text => text},
        requestAnimationFrame: callback => callback(),
        document: {
            createElement: tag => tag === "dialog" ? dialog : element(),
            createTextNode: text => text,
            body: element(),
            addEventListener() {},
            querySelector: selector => selector === "[data-recipe-editor]" ? editor : undefined,
        },
    });
    const app = resolve(__dirname, "../../../..");
    vm.runInContext(readFileSync(resolve(app, "static/js/form_errors.js"), "utf8"), environment);
    environment.FormErrors = environment.window.FormErrors;
    vm.runInContext(readFileSync(resolve(app, "modules/rezepte/static/js/recipe_validation.js"), "utf8"), environment);

    editor.showPlausibility({
        valid: false,
        errors: [
            {path, message: "Minute 75 liegt nach Schrittende bei Minute 15."},
            {path: waterPath, message: "Hauptguss muss positiv sein."},
        ],
        warnings: [{path: "root", message: "Allgemeiner Hinweis."}],
    });
    assert.equal(list.children.length, 3);
    assert.equal(timing.input.attributes.get("aria-invalid"), "true");
    assert.equal(water.input.attributes.get("aria-invalid"), "true");
    assert.match(list.children[0].children[1], /Minute 75/);
    assert.match(list.children[2].textContent, /Allgemeiner Hinweis/);
    list.children[0].children[0].onclick({preventDefault() {}});
    assert.equal(addition.collapsed, false);
    assert.equal(timing.input.focused, true);
    assert.equal(timing.container.scrolled, true);

    editor.showPlausibility({valid: true, errors: [], warnings: []});
    assert.equal(heading.textContent, "Keine Plausibilitätsfehler gefunden");
    assert.equal(timing.input.attributes.has("aria-invalid"), false);
    assert.equal(water.input.attributes.has("aria-invalid"), false);
});
