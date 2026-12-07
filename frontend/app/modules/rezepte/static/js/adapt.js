// Führt die regelbasierte Anpassung durch und bewahrt den Originalstand.
const $ = id => document.getElementById(id);
const recipeId = $('adapt').dataset.recipeId;
let draft = null;

// Sendet eine Anfrage an die Rezept-API und zeigt Fehlermeldungen an.
async function call(action, data) {
  const response = await fetch(`/rezepte/${recipeId}/adaptations/${action}`, {method: action === 'list' ? 'GET' : 'POST', headers: {'Content-Type': 'application/json'}, body: data ? JSON.stringify(data) : undefined});
  const result = await response.json();
  if (!response.ok) throw Error(result.error || 'Anfrage fehlgeschlagen.');
  return result;
}

// Zeigt die Ausgangswerte und übernimmt sie als Vorschlag für den neuen Sud.
function selectVersion() {
  const option = $('version').selectedOptions[0];
  $('mash-water').value = option?.dataset.mash || '';
  $('sparge-water').value = option?.dataset.sparge || '';
  $('source-water').textContent = option?.dataset.mash
    ? `Ausgangsrezept: ${option.dataset.mash} l Hauptguss und ${option.dataset.sparge} l Nachguss.`
    : 'Im Ausgangsrezept fehlen Hauptguss oder Nachguss. Bitte dort zuerst ergänzen.';
}
$('version').addEventListener('change', selectVersion);
// Verwirft die Vorschau, sobald sich ihre Berechnungsgrundlage ändert.
$('adapt-form').addEventListener('input', () => {
  draft = null; $('result').classList.add('hidden');
  $('status').textContent = 'Eingaben geändert. Bitte neu berechnen.';
});
selectVersion();

// Zeigt Mengen und Warnungen zum Bearbeiten an.
function show(data) {
  draft = data;
  $('result').classList.remove('hidden');
  $('warnings').replaceChildren(...data.warnings.map(value => { const li = document.createElement('li'); li.textContent = value; return li; }));
  $('plan-values').textContent = `Hauptguss ${data.mash_water_l} l · Nachguss ${data.sparge_water_l} l · Zielstammwürze ${data.target_original_extract_plato ?? 'offen'} °P · Zielbittere ${data.target_bitterness_ibu ?? 'offen'} IBU`;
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
      const ingredient = data.ingredients.find(item => item.id === addition.recipe_ingredient_id);
      const label = document.createElement('label'); label.textContent = `${ingredient?.name || 'Zugabe'} (${ingredient?.unit || ''}) `;
      const input = document.createElement('input'); input.type = 'number'; input.step = '0.0001'; input.min = '0.0001'; input.value = addition.amount; input.className = 'w-32 rounded border p-2';
      input.oninput = () => { addition.amount = input.value; }; label.append(input); row.append(label);
    }); return row;
  }));
}

// Berechnet eine Vorschau für die gewählte Rezeptversion und Anlage.
$('adapt-form').onsubmit = async event => {
  event.preventDefault(); $('status').textContent = 'Berechnung läuft …'; $('result').classList.add('hidden'); draft = null;
  try { show(await call('preview', {version_id: Number($('version').value), system_id: Number($('system').value), mash_water_l: $('mash-water').value, sparge_water_l: $('sparge-water').value})); $('status').textContent = 'Entwurf berechnet. Bitte prüfen.'; }
  catch (error) { $('status').textContent = error.message; }
};

// Speichert die überprüften Eingaben und lädt die Liste erneut.
$('save-adaptation').onclick = async () => {
  if (!draft) return;
  $('status').textContent = 'Entwurf wird gespeichert …';
  try { const result = await call('save', draft); $('status').textContent = `${result.message} Nummer ${result.id}.`; await list(); }
  catch (error) { $('status').textContent = error.message; }
};

// Listet gespeicherte Entwürfe mit Möglichkeit zum erneuten Bearbeiten.
async function list() {
  try {
    const result = await call('list');
    $('saved').replaceChildren(...result.adaptations.map(item => {
      const li = document.createElement('li'); const button = document.createElement('button'); button.className = 'text-emerald-800 underline';
      button.textContent = item.data.mash_water_l == null ? `Alter Entwurf ${item.id} – bitte neu berechnen` : `Entwurf ${item.id}: ${item.data.system_name || 'Anlage'} · ${item.data.mash_water_l} l / ${item.data.sparge_water_l} l`;
      button.disabled = item.data.mash_water_l == null;
      button.onclick = () => { show(item.data); $('version').value = item.data.source_version_id; $('system').value = item.data.system_id; $('mash-water').value = item.data.mash_water_l; $('sparge-water').value = item.data.sparge_water_l; $('result').scrollIntoView(); };
      li.append(button); return li;
    }));
  } catch (error) { $('status').textContent = error.message; }
}
list();
