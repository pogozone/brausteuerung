// Bearbeitet Brauanlagen und Komponenten und zeigt Rechercheergebnisse zur Prüfung an.
const $ = id => document.getElementById(id);
let systemId = Number($('hardware-editor').dataset.systemId) || null, componentId = null;
const draftImages = new Map();
let sourceCandidates = [], selectedDraftKey = null, selection = null, dragStart = null;
let sourceImage = new Image();
let pickerTarget = 'draft', pendingComponentImage = null;
const fields = ['name', 'manufacturer', 'model', 'description', 'specifications', 'sources'];
const profileFields = ['efficiency_percent', 'max_mash_l', 'max_kettle_l', 'max_brewing_water_l', 'boiloff_l_per_hour', 'trub_loss_l', 'mash_loss_l'];
const addressFields = ['name', 'street', 'postal_code', 'city', 'country', 'phone', 'email'];
const notice = text => { const node = $('message'); node.textContent = text; node.setAttribute('role', 'status'); node.classList.remove('text-red-700'); };

// Zeigt den aktuellen Upload- oder KI-Schritt im Wartemodal.
function busyText(text) { BrewBusy.update(text); }

// Liest die Formularfelder und prüft die technischen Angaben.
function read(prefix = '') {
  const value = Object.fromEntries(fields.map(key => [key, $(prefix + key).value.trim()]));
  try { value.specifications = JSON.parse(value.specifications || '{}'); }
  catch { throw FormErrors.field('Technische Spezifikationen enthalten kein gültiges JSON.', [prefix + 'specifications']); }
  value.sources = value.sources.split('\n').map(x => x.trim()).filter(Boolean);
  if (prefix) value.kind = $('kind').value.trim();
  else { value.address = Object.fromEntries(addressFields.map(key => [key, $('address-' + key).value.trim()])); value.equipment_profile = Object.fromEntries(profileFields.map(key => [key, $('profile-' + key).value.trim()])); }
  return value;
}

// Befüllt ein Formular mit vorhandenen oder recherchierten Daten.
function fill(value, prefix = '') {
  fields.forEach(key => {
    const item = value[key];
    $(prefix + key).value = key === 'specifications' ? JSON.stringify(item || {}, null, 2) :
      key === 'sources' ? (item || []).map(x => typeof x === 'string' ? x : x.url).join('\n') : item || '';
  });
  if (prefix) $('kind').value = value.kind || '';
  else { if (value.address !== undefined) addressFields.forEach(key => { $('address-' + key).value = value.address?.[key] || ''; }); if (value.equipment_profile !== undefined) profileFields.forEach(key => { $('profile-' + key).value = value.equipment_profile?.[key] || ''; }); }
}

// Sendet JSON an den lokalen Backend-Proxy.
async function api(path, method = 'GET', data) {
  const response = await fetch(`/hardware/api/${path}`, {method, headers: {'Content-Type': 'application/json'}, body: data ? JSON.stringify(data) : undefined});
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = result.error;
    if (detail && typeof detail === 'object') throw FormErrors.field(detail.message || 'Anfrage fehlgeschlagen.', detail.fields || (detail.field ? [detail.field] : []));
    const message = detail || 'Anfrage fehlgeschlagen.';
    const field = /Spezifikationen|specifications/i.test(message) ? 'specifications' :
      /Quellen|sources|URL/i.test(message) ? 'sources' :
      /max_mash_l/i.test(message) ? 'profile-max_mash_l' :
      /max_kettle_l/i.test(message) ? 'profile-max_kettle_l' :
      /max_brewing_water_l/i.test(message) ? 'profile-max_brewing_water_l' :
      /Name/i.test(message) ? 'name' : null;
    throw FormErrors.field(message, field ? [field] : []);
  }
  return result;
}

// Lädt bei Bedarf die ausgewählte Anlage und zeigt nur deren Komponenten.
async function refresh(loadForm = false) {
  const {systems} = await api('systems');
  $('system').replaceChildren(...systems.map(item => new Option(item.name, item.id)));
  const item = systems.find(entry => entry.id === systemId);
  if (loadForm && !item) throw Error('Brauanlage nicht gefunden.');
  if (loadForm && item) fill(item);
  if (item) $('system').value = item.id;
  showDocuments(item?.documents || []);
  $('systems').replaceChildren(...(item?.components || []).map(child => {
    const button = document.createElement('button');
    button.type = 'button'; button.className = 'rounded-lg bg-white p-4 text-left shadow-sm hover:ring-2 hover:ring-emerald-600';
    button.textContent = `${child.name} · ${child.kind || 'Komponente'}`;
    button.onclick = () => openComponent(child);
    if (child.image) { const img = document.createElement('img'); img.src = `/hardware/component-images/${child.image.id}`; img.alt = ''; img.className = 'mt-2 max-h-32 rounded border'; button.append(img); }
    return button;
  }));
}

// Öffnet die gewählte oder eine neue Komponente mit allen Feldern und ihrem Bild.
function openComponent(component = {}) {
  componentId = component.id || null; pendingComponentImage = null;
  $('component-message').hidden = true; $('component-image').value = '';
  if (systemId) $('system').value = systemId;
  fill(component, 'component-'); showComponentImage(component.image);
  $('component-title').textContent = componentId ? 'Komponente bearbeiten' : 'Komponente erstellen';
  $('component-dialog').showModal();
}

// Zeigt die bereits hochgeladenen Dokumente als Links an.
function showDocuments(documents) {
  $('document-list').replaceChildren(...documents.map(doc => {
    const row = document.createElement('li');
    const link = document.createElement('a');
    link.href = `/hardware/documents/${doc.id}`;
    link.target = '_blank'; link.rel = 'noopener';
    link.className = 'text-emerald-700 underline'; link.textContent = doc.filename;
    row.append(link); return row;
  }));
}

// Zeigt das gespeicherte Komponentenbild in der Bearbeitungsmaske.
function showComponentImage(image) {
  const box = $('component-image-preview'); box.replaceChildren();
  if (!image) return;
  const img = document.createElement('img'); img.src = image.image_data || `/hardware/component-images/${image.id}`;
  img.alt = 'Bild der Komponente'; img.className = 'max-h-40 rounded border';
  const label = document.createElement('p'); label.textContent = `${image.origin}${image.source ? ' · ' + image.source : ''}`;
  label.className = 'text-sm text-slate-600'; box.append(img, label);
}

// Zeigt je Komponente den Bildausschnitt oder einen einzelnen Generieren-Button.
function showDraftImages(components) {
  const box = $('draft-image-previews'); box.replaceChildren();
  components.forEach(component => {
    const figure = document.createElement('figure'); figure.className = 'w-48 rounded border p-2';
    const data = draftImages.get(component._image_key);
    if (data) {
      const img = document.createElement('img'); img.src = data; img.alt = component.name || 'Komponente';
      img.className = 'max-h-36 rounded border'; figure.append(img);
    } else {
      const button = document.createElement('button'); button.type = 'button';
      button.className = 'text-emerald-700 underline'; button.textContent = 'KI-Bild erstellen';
      button.onclick = () => run(async () => {
        button.disabled = true; button.textContent = 'Bild wird erstellt …';
        try {
          const current = JSON.parse($('draft-components').value || '[]').find(item => item._image_key === component._image_key);
          if (!current) throw Error('Komponente im Entwurf nicht gefunden.');
          const result = await api('generate-component-image', 'POST', current);
          draftImages.set(component._image_key, result.image_data);
          current.image_origin = result.image_origin;
          $('draft-components').value = JSON.stringify(JSON.parse($('draft-components').value).map(item => item._image_key === component._image_key ? current : item), null, 2);
          showDraftImages(JSON.parse($('draft-components').value));
          notice(`Bild für ${current.name} erstellt. Bitte vor dem Speichern prüfen.`);
        } finally { button.disabled = false; button.textContent = 'KI-Bild erstellen'; }
      }, `KI-Bild für ${component.name || 'Komponente'} wird erstellt …`);
      figure.append(button);
    }
    if (sourceCandidates.length) {
      const choose = document.createElement('button'); choose.type = 'button';
      choose.className = 'block text-emerald-700 underline'; choose.textContent = 'Aus Dokument wählen';
      choose.onclick = () => openImagePicker(component._image_key);
      figure.append(choose);
    }
    const caption = document.createElement('figcaption'); caption.textContent = `${component.name || 'Komponente'} · ${component.image_origin || 'Kein Bild'}`;
    caption.className = 'text-xs text-slate-600'; figure.append(caption); box.append(figure);
  });
}

// Öffnet eine gerenderte Dokumentseite zur manuellen Bildzuordnung.
function openImagePicker(key) {
  selectedDraftKey = key; pickerTarget = key === null ? 'component' : 'draft'; selection = null;
  $('image-source').replaceChildren(...sourceCandidates.map((item, index) => new Option(item.source, index)));
  $('image-source').value = '0';
  loadSource(); $('image-picker').showModal();
}

// Zeichnet die gewählte Dokumentseite und den markierten Ausschnitt.
function drawSource() {
  const canvas = $('image-canvas');
  if (!sourceImage.complete || !sourceImage.naturalWidth) return;
  canvas.width = sourceImage.naturalWidth; canvas.height = sourceImage.naturalHeight;
  const context = canvas.getContext('2d');
  context.drawImage(sourceImage, 0, 0);
  if (selection) {
    context.strokeStyle = '#e11d48'; context.lineWidth = Math.max(3, canvas.width / 300);
    context.strokeRect(selection.x, selection.y, selection.width, selection.height);
  }
}

// Lädt die Bilddaten der gewählten Dokumentseite.
function loadSource() {
  selection = null;
  sourceImage = new Image(); sourceImage.onload = drawSource;
  sourceImage.src = sourceCandidates[Number($('image-source').value)].data;
}

// Rechnet Mauspositionen auf die tatsächliche Bildauflösung um.
function canvasPoint(event) {
  const rect = $('image-canvas').getBoundingClientRect();
  return {x: (event.clientX - rect.left) * $('image-canvas').width / rect.width,
          y: (event.clientY - rect.top) * $('image-canvas').height / rect.height};
}
$('image-source').onchange = loadSource;
$('image-canvas').onpointerdown = event => {
  dragStart = canvasPoint(event); $('image-canvas').setPointerCapture(event.pointerId);
};
$('image-canvas').onpointermove = event => {
  if (!dragStart) return;
  const end = canvasPoint(event);
  selection = {x: Math.min(dragStart.x, end.x), y: Math.min(dragStart.y, end.y),
               width: Math.abs(dragStart.x - end.x), height: Math.abs(dragStart.y - end.y)};
  drawSource();
};
$('image-canvas').onpointerup = () => { dragStart = null; };
$('image-cancel').onclick = () => $('image-picker').close();
$('image-choose').onclick = () => run(async () => {
  if (!selection || selection.width < 12 || selection.height < 12) throw Error('Bitte einen Ausschnitt markieren.');
  const output = document.createElement('canvas');
  output.width = Math.round(selection.width); output.height = Math.round(selection.height);
  output.getContext('2d').drawImage(sourceImage, selection.x, selection.y, selection.width, selection.height,
                                    0, 0, output.width, output.height);
  const imageData = output.toDataURL('image/png');
  if (imageData.length > 8_000_000) throw Error('Ausschnitt ist zu groß.');
  const source = sourceCandidates[Number($('image-source').value)].source;
  if (pickerTarget === 'component') {
    pendingComponentImage = {image_data: imageData, image_origin: 'Manueller Dokumentausschnitt', image_source: source};
    showComponentImage({image_data: imageData, origin: pendingComponentImage.image_origin, source});
    $('image-picker').close(); notice('Ausschnitt zugeordnet. Komponente speichern, um das Bild zu übernehmen.');
    return;
  }
  draftImages.set(selectedDraftKey, imageData);
  const items = JSON.parse($('draft-components').value || '[]');
  const item = items.find(value => value._image_key === selectedDraftKey);
  if (!item) throw Error('Komponente nicht gefunden.');
  item.image_origin = 'Manueller Dokumentausschnitt';
  item.image_source = source;
  $('draft-components').value = JSON.stringify(items, null, 2);
  showDraftImages(items); $('image-picker').close(); notice(`Bild für ${item.name} zugeordnet.`);
});

// Speichert die Stammdaten und zugehörige neue Komponenten.
async function saveSystem() {
  let draftComponents;
  try { draftComponents = JSON.parse($('draft-components').value || '[]'); }
  catch { throw FormErrors.field('Komponenten enthalten kein gültiges JSON.', ['draft-components']); }
  if (!Array.isArray(draftComponents) || draftComponents.some(x => !x || typeof x.name !== 'string' || !x.name.trim())) throw FormErrors.field('Komponenten benötigen eine JSON-Liste mit Namen.', ['draft-components']);
  for (const id of ['name']) {
    if (!$(id).value.trim()) throw FormErrors.field('Dieses Pflichtfeld fehlt.', [id]);
  }
  const result = await api(systemId ? `systems/${systemId}` : 'systems', systemId ? 'PUT' : 'POST', read());
  systemId = result.id;
  for (const component of draftComponents) {
    const { _image_key, ...details } = component;
    if (_image_key && draftImages.has(_image_key)) details.image_data = draftImages.get(_image_key);
    await api(`systems/${systemId}/components`, 'POST', details);
  }
  draftImages.clear(); showDraftImages([]);
  $('draft-components').value = '[]';
  history.replaceState(null, '', `/hardware/${systemId}/bearbeiten/`);
  await refresh();
}

// Lädt ausgewählte Dateien nach dem Speichern der Brauanlage hoch.
async function uploadDocuments() {
  const files = [...$('documents').files];
  if (!files.length) return;
  busyText(`${files.length} Dokument(e) werden hochgeladen …`);
  if (!systemId) await saveSystem();
  for (const [index, file] of files.entries()) {
    busyText(`Upload ${index + 1} von ${files.length}: ${file.name}`);
    const body = new FormData(); body.append('file', file);
    const response = await fetch(`/hardware/api/systems/${systemId}/documents`, {method: 'POST', body});
    const data = await response.json();
    if (!response.ok) throw Error(data.error || `${file.name} konnte nicht hochgeladen werden.`);
  }
  $('documents').value = '';
  await refresh();
  notice(`${files.length} Dokument(e) hochgeladen.`);
}

// Zeigt Formularfehler im gemeinsamen Modal mit Feldlinks an.
async function run(action, label) {
  if (label && $('busy-modal').open) return;
  const close = label ? BrewBusy.show(label) : null;
  try { await action(); }
  catch (error) {
    close?.();
    const componentOpen = $('component-dialog').open;
    if (componentOpen && error.fields) error.fields = error.fields.map(id =>
      $('component-' + id) ? 'component-' + id : id);
    const message = error?.message || 'Die Anfrage ist fehlgeschlagen.';
    const status = componentOpen ? $('component-message') : $('message');
    status.hidden = false;
    status.textContent = message;
    status.setAttribute('role', 'alert');
    status.classList.add('text-red-700');
    FormErrors.show(error, componentOpen ? $('component-dialog') : $('hardware-editor'));
  }
  finally { close?.(); }
}
$('clear').onclick = () => { systemId = null; componentId = null; pendingComponentImage = null; $('draft-components').value = '[]'; $('documents').value = ''; $('component-image').value = ''; sourceCandidates = []; draftImages.clear(); showDraftImages([]); showComponentImage(null); showDocuments([]); fill({address: {}, equipment_profile: {}}); fill({}, 'component-'); history.replaceState(null, '', '/hardware/erstellen/'); refresh(); notice('Neue Anlage.'); };
$('save').onclick = () => run(async () => { await saveSystem(); notice('Anlage gespeichert.'); });
$('upload').onclick = () => run(uploadDocuments, 'Dokumente werden hochgeladen …');
$('component-new').onclick = () => openComponent();
$('component-cancel').onclick = () => $('component-dialog').close();
$('component-dialog').addEventListener('close', () => { componentId = null; pendingComponentImage = null; $('component-image').value = ''; });
$('component-image').onchange = () => {
  const file = $('component-image').files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => showComponentImage({image_data: reader.result, origin: 'Neuer Upload – noch nicht gespeichert'});
  reader.readAsDataURL(file);
};
$('component-from-document').onclick = () => run(async () => {
  const id = $('system').value;
  if (!id) throw Error('Bitte zuerst die Brauanlage speichern.');
  const result = await api(`systems/${id}/image-candidates`);
  sourceCandidates = result.images || [];
  if (!sourceCandidates.length) throw Error('Keine Bilder in den Anlagendokumenten gefunden.');
  openImagePicker(null);
}, 'Dokumentbilder werden geladen …');
$('component-generate').onclick = () => run(async () => {
  const button = $('component-generate');
  button.disabled = true; button.textContent = 'KI-Bild wird erstellt …';
  try {
    if (!$('component-name').value.trim()) throw FormErrors.field('Name der Komponente fehlt.', ['component-name']);
    const result = await api('generate-component-image', 'POST', read('component-'));
    pendingComponentImage = result;
    showComponentImage({image_data: result.image_data, origin: result.image_origin});
    notice('Bildentwurf fertig. Prüfen und „Komponente speichern“ wählen.');
  } finally {
    button.disabled = false; button.textContent = 'KI-Bild für diese Komponente erstellen';
  }
}, 'KI-Bild für die Komponente wird erstellt …');
$('component-save').onclick = () => run(async () => {
  const id = $('system').value; if (!id) throw FormErrors.field('Bitte zuerst eine Brauanlage auswählen.', ['system']);
  if (!$('component-name').value.trim()) throw FormErrors.field('Name der Komponente fehlt.', ['component-name']);
  const result = await api(componentId ? `components/${componentId}` : `systems/${id}/components`, componentId ? 'PUT' : 'POST', {...read('component-'), ...pendingComponentImage});
  componentId = result.id;
  const file = $('component-image').files[0];
  if (file) {
    const body = new FormData(); body.append('file', file);
    const response = await fetch(`/hardware/api/components/${result.id}/image`, {method: 'POST', body});
    const answer = await response.json();
    if (!response.ok) throw Error(answer.error || 'Bild-Upload fehlgeschlagen.');
  }
  componentId = null; pendingComponentImage = null; $('component-image').value = ''; showComponentImage(null);
  fill({}, 'component-'); await refresh(); $('component-dialog').close(); notice('Komponente gespeichert.');
}, $('component-image').files.length ? 'Komponentenbild wird hochgeladen …' : null);
$('research').onclick = () => run(async () => {
  notice('Quellen und Dokumente werden ausgewertet. Das kann einige Minuten dauern.');
  await uploadDocuments();
  busyText('KI wertet Text, URLs und Uploads aus …');
  notice('Text, URLs und Uploads werden ausgewertet …');
  const form = read();
  if (![form.manufacturer, form.model, form.name].some(Boolean)) {
    throw FormErrors.field('Name, Hersteller, Modell oder ein Suchbegriff fehlen.', ['name', 'manufacturer', 'model']);
  }
  const name = [form.manufacturer, form.model, form.name].filter(Boolean).join(' ');
  const {draft} = await api('research', 'POST', {...form, name, system_id: systemId});
  if (!draft.name) throw Error('Recherche enthält keinen Anlagenamen.');
  fill(draft); sourceCandidates = Array.isArray(draft.image_candidates) ? draft.image_candidates : [];
  const draftComponents = Array.isArray(draft.components) ? draft.components : [];
  draftImages.clear();
  draftComponents.forEach(component => {
    const key = crypto.randomUUID();
    component._image_key = key;
    if (component.image_data) draftImages.set(key, component.image_data);
    delete component.image_data;
  });
  $('draft-components').value = JSON.stringify(draftComponents, null, 2);
  showDraftImages(draftComponents);
  const missing = draftComponents.filter(component => !draftImages.has(component._image_key)).length;
  notice(`Entwurf geladen: ${draftComponents.length} Komponenten, davon ${missing} ohne Bild. Zuordnungen vor dem Speichern prüfen.${draft.warnings?.length ? ' Nicht geladene Quellen: ' + draft.warnings.join('; ') : ''}`);
}, 'KI-Recherche wird vorbereitet …');
run(() => refresh(Boolean(systemId)));
