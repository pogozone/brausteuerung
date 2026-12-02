// Verwaltet Suche und Bearbeitungsmaske des Glossars.
const $ = id => document.getElementById(id);
let entryId = null, timer;

// Liest oder schreibt Glossareinträge über den lokalen API-Proxy.
async function api(path = '', method = 'GET', data) {
  const response = await fetch('/glossary/api' + path, {method, headers: {'Content-Type': 'application/json'}, body: data ? JSON.stringify(data) : undefined});
  const result = await response.json();
  if (!response.ok) throw Error(result.error || 'Anfrage fehlgeschlagen.');
  return result;
}

// Leert die Maske für einen neuen Begriff.
function clear() {
  entryId = null; $('glossary-form').reset(); $('glossary-heading').textContent = 'Begriff anlegen';
}

// Zeigt die alphabetisch sortierten Treffer an.
async function load() {
  try {
    const {entries} = await api('?q=' + encodeURIComponent($('glossary-search').value));
    const list = $('glossary-list'); list.replaceChildren();
    if (!entries.length) { const li = document.createElement('li'); li.textContent = 'Keine Begriffe gefunden.'; list.append(li); }
    entries.forEach(entry => {
      const li = document.createElement('li'); li.className = 'rounded-lg bg-white p-4 shadow-sm';
      const title = document.createElement('h3'); title.className = 'font-semibold'; title.textContent = entry.term;
      const description = document.createElement('p'); description.className = 'mt-1 whitespace-pre-wrap'; description.textContent = entry.description;
      const button = document.createElement('button'); button.type = 'button'; button.className = 'mt-2 text-emerald-700 underline'; button.textContent = 'Bearbeiten';
      button.onclick = () => { entryId = entry.id; $('glossary-term').value = entry.term; $('glossary-description').value = entry.description; $('glossary-heading').textContent = 'Begriff bearbeiten'; $('glossary-term').focus(); };
      li.append(title, description, button); list.append(li);
    });
  } catch (error) { $('glossary-message').textContent = error.message; }
}

// Speichert neue oder bearbeitete Begriffe und lädt die Liste neu.
$('glossary-form').onsubmit = async event => {
  event.preventDefault();
  try {
    await api(entryId === null ? '' : '/' + entryId, entryId === null ? 'POST' : 'PUT', {term: $('glossary-term').value, description: $('glossary-description').value});
    clear(); $('glossary-message').textContent = 'Begriff gespeichert.'; await load();
  } catch (error) { $('glossary-message').textContent = error.message; }
};
$('glossary-new').onclick = clear;
$('glossary-search').oninput = () => { clearTimeout(timer); timer = setTimeout(load, 200); };
load();
