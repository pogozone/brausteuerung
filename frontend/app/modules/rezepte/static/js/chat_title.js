// Bearbeitet den Titel eines archivierten Chats direkt auf seiner Detailseite.
const editor = document.querySelector('[data-chat-title-editor]');

if (editor) {
  const title = editor.querySelector('[data-chat-title]');
  const edit = editor.querySelector('[data-title-edit]');
  const form = editor.querySelector('[data-title-form]');
  const input = editor.querySelector('[data-title-input]');
  const save = editor.querySelector('[data-title-save]');
  const error = editor.querySelector('[data-title-error]');

  // Schaltet zwischen Titel und Eingabefeld um.
  function editing(active) {
    title.hidden = active;
    edit.hidden = active;
    form.classList.toggle('hidden', !active);
    form.classList.toggle('flex', active);
    error.hidden = true;
    if (active) { input.focus(); input.select(); }
  }

  edit.onclick = () => editing(true);
  editor.querySelector('[data-title-cancel]').onclick = () => { input.value = title.textContent; editing(false); };
  input.onkeydown = event => {
    if (event.key === 'Escape') { event.preventDefault(); input.value = title.textContent; editing(false); edit.focus(); }
  };

  // Speichert den Titel und zeigt API-Fehler ohne Datenverlust an.
  form.onsubmit = async event => {
    event.preventDefault();
    const value = input.value.trim();
    if (!value || value.length > 200) { error.textContent = 'Der Titel muss 1 bis 200 Zeichen lang sein.'; error.hidden = false; return; }
    save.disabled = true;
    try {
      const response = await fetch(editor.dataset.url, {method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({title: value})});
      const result = await response.json();
      if (!response.ok) throw Error(result.error || 'Der Titel konnte nicht gespeichert werden.');
      title.textContent = result.title;
      input.value = result.title;
      editing(false);
      edit.focus();
    } catch (reason) { error.textContent = reason.message; error.hidden = false; }
    finally { save.disabled = false; }
  };
}
