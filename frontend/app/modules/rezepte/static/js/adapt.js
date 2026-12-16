// Anlagenanpassung: Vorschau, bearbeitbare Mengen und Übernahme als Version.
(() => {
const $ = id => document.getElementById(id);
const recipeId = $('adapt').dataset.recipeId;
let draft = null;
let busy = false;

async function call(action, data) {
  const response = await fetch(`/rezepte/${recipeId}/adaptations/${action}`, {
    method: action === 'list' ? 'GET' : 'POST',
    headers: {'Content-Type': 'application/json'},
    body: data ? JSON.stringify(data) : undefined
  });
  const result = await response.json();
  if (!response.ok) throw Error(result.error || 'Anfrage fehlgeschlagen.');
  return result;
}
function invalidate() {
  draft = null;
  $('result').classList.add('hidden');
  $('status').textContent = 'Eingaben geändert. Bitte neu berechnen.';
}
function selection() {
  const option = $('version').selectedOptions[0];
  const system = $('system').selectedOptions[0];
  $('source-water').textContent = option?.dataset.mash
    ? `Ausgangsrezept: ${option.dataset.mash} l Hauptguss und ${option.dataset.sparge} l Nachguss.`
    : 'Im Ausgangsrezept fehlen Hauptguss oder Nachguss.';
  $('source-mash').value = option?.dataset.mash || '';
  $('source-sparge').value = option?.dataset.sparge ?? '';
  $('system-water').textContent = system?.dataset.water
    ? `Maximale Brauwassermenge: ${system.dataset.water} l; wird standardmäßig vollständig verwendet.`
    : 'Für diese Anlage ist keine maximale Brauwassermenge hinterlegt.';
}
$('adapt-form').addEventListener('change', selection);
$('adapt-form').addEventListener('input', invalidate);
$('adapt-form').addEventListener('change', invalidate);
selection();
$('status').textContent = '';

function show(data) {
  draft = data;
  $('result').classList.remove('hidden');
  $('warnings').replaceChildren(...data.warnings.map(value => {
    const li = document.createElement('li'); li.textContent = value; return li;
  }));
  $('plan-values').textContent = `Gesamtwasser ${data.brauwasser_gesamt_l} l · Hauptguss ${data.mash_water_l} l · Nachguss ${data.sparge_water_l} l · Zielstammwürze ${data.target_original_extract_plato ?? 'offen'} °P · Zielbittere ${data.target_bitterness_ibu ?? 'offen'} IBU`;
  $('ingredients').replaceChildren(...data.ingredients.map(item => {
    const label = document.createElement('label'); label.className = 'grid grid-cols-2 gap-2'; label.textContent = `${item.name} (${item.unit})`;
    const input = document.createElement('input'); input.type = 'number'; input.step = '0.0001'; input.min = '0.0001'; input.value = item.amount; input.className = 'rounded border p-2';
    input.oninput = () => { item.amount = input.value; }; label.append(input); return label;
  }));
  $('steps').replaceChildren(...data.steps.map(step => {
    const row = document.createElement('div'); row.className = 'rounded border p-3';
    const heading = document.createElement('strong'); heading.textContent = step.name;
    const detail = document.createElement('p'); detail.textContent = `${step.temperature_c ?? '–'} °C · ${step.duration_minutes ?? '–'} min · ${step.instructions || ''}`;
    row.append(heading, detail);
    step.additions.forEach(addition => {
      const ingredient = data.ingredients.find(item => item.position === addition.ingredient_position);
      const label = document.createElement('label'); label.textContent = `${ingredient?.name || 'Zugabe'} (${ingredient?.unit || ''}) `;
      const input = document.createElement('input'); input.type = 'number'; input.step = '0.0001'; input.min = '0.0001'; input.value = addition.amount; input.className = 'w-32 rounded border p-2';
      input.oninput = () => { addition.amount = input.value; }; label.append(input); row.append(label);
    }); return row;
  }));
}
function lock(value) {
  busy = value;
  $('calculate-adaptation').disabled = value;
  $('save-adaptation').disabled = value;
}
async function calculate(event) {
  event.preventDefault();
  if (busy) return;
  lock(true); draft = null; $('result').classList.add('hidden'); $('status').textContent = 'Berechnung läuft …';
  try {
    show(await call('preview', {version_id: Number($('version').value), system_id: Number($('system').value), water_limit_l: $('water-limit').value}));
    $('status').textContent = 'Vorschau berechnet. Bitte Mengen und Hinweise prüfen.';
  } catch (error) { $('status').textContent = error.message; }
  finally { lock(false); }
}
$('adapt-form').addEventListener('submit', calculate);
$('calculate-adaptation').addEventListener('click', calculate);
$('save-adaptation').onclick = async () => {
  if (!draft || busy) return;
  lock(true); $('status').textContent = 'Rezeptversion wird angelegt …';
  try {
    const result = await call('versions', {version_id: draft.version_id, system_id: draft.system_id,
      source_fingerprint: draft.source_fingerprint, water_limit_l: draft.water_limit_l, preview: draft});
    draft = null;
    window.location.assign(`/rezepte/develop/?recipe_id=${result.recipe_id}&view=editor`);
  } catch (error) { $('status').textContent = error.message; lock(false); }
};
async function list() {
  try {
    const result = await call('list');
    $('saved').replaceChildren(...result.adaptations.map(item => {
      const li = document.createElement('li');
      const name = item.data?.system_name || `Anpassung ${item.id}`;
      const details = document.createElement('details');
      const summary = document.createElement('summary'); summary.textContent = `${name} · ${item.data?.mash_water_l ?? '?'} l / ${item.data?.sparge_water_l ?? '?'} l`;
      const json = document.createElement('pre'); json.className = 'overflow-auto text-xs'; json.textContent = JSON.stringify(item.data, null, 2);
      details.append(summary, json); li.append(details); return li;
    }));
  } catch (error) { $('saved').textContent = error.message; }
}
list();
})();
