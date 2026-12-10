// Zeigt Formularfehler aus allen Modulen mit Links zu den betroffenen Feldern.
window.FormErrors = (() => {
  const dialog = document.createElement('dialog');
  dialog.className = 'm-auto max-h-[80vh] w-[min(95vw,34rem)] overflow-auto rounded-xl border bg-white p-6 shadow-xl backdrop:bg-slate-950/60';
  dialog.innerHTML = '<h2 class="text-xl font-semibold">Bitte Eingaben prüfen</h2><ul class="mt-4 space-y-3" data-errors></ul><button type="button" class="mt-6 cursor-pointer rounded bg-slate-800 px-4 py-2 text-white hover:bg-slate-700" data-close>Schließen</button>';
  document.body.append(dialog);
  dialog.querySelector('[data-close]').onclick = () => dialog.close();
  let marked = [];

  function clear() {
    for (const {target, input} of marked) {
      target.classList.remove('border-red-600', 'ring-2', 'ring-red-300', 'recipe-field-error', 'border-amber-600', 'ring-amber-300');
      input?.removeAttribute('aria-invalid');
    }
    marked = [];
  }

  function field(message, fields) {
    const error = new Error(message);
    error.fields = fields;
    return error;
  }

  // entries: {message, label?, target?, input?, onSelect?}.
  // Module liefern nur Feldbezug und Navigation; Darstellung und Markierung sind zentral.
  function showEntries(entries, {title = 'Bitte Eingaben prüfen'} = {}) {
    clear();
    dialog.querySelector('h2').textContent = title;
    const list = dialog.querySelector('[data-errors]');
    list.replaceChildren();
    for (const entry of entries) {
      const target = entry.target;
      const input = entry.input || target;
      const item = document.createElement('li');
      if (target?.isConnected) {
        target.classList.add('ring-2', ...(entry.hint ? ['border-amber-600', 'ring-amber-300'] : ['border-red-600', 'ring-red-300']));
        if (!entry.hint) {
          if (target !== input && target.closest('[data-recipe-editor]')) target.classList.add('recipe-field-error');
          input?.setAttribute('aria-invalid', 'true');
        }
        marked.push({target, input});
        const link = document.createElement('a');
        link.href = target.id ? '#' + encodeURIComponent(target.id) : '#';
        link.className = `cursor-pointer underline underline-offset-2 ${entry.hint ? 'text-amber-900' : 'text-red-800'}`;
        link.textContent = entry.label || entry.message;
        link.onclick = event => {
          event.preventDefault();
          dialog.close();
          entry.onSelect?.();
          requestAnimationFrame(() => {
            target.scrollIntoView({behavior: 'smooth', block: 'center'});
            input?.focus({preventScroll: true});
          });
        };
        item.append(link);
        if (entry.label) item.append(document.createTextNode(` · ${entry.message}`));
      } else {
        item.textContent = `${entry.label ? entry.label + ': ' : ''}${entry.message}`;
      }
      list.append(item);
    }
    if (!list.childElementCount) {
      const item = document.createElement('li');
      item.textContent = 'Die Eingabe konnte nicht verarbeitet werden.';
      list.append(item);
    }
    if (!dialog.open) dialog.showModal();
  }

  function show(error, scope = document) {
    const fields = [...new Set(error.fields || (error.field ? [error.field] : []))];
    const message = error.message || 'Die Eingabe konnte nicht verarbeitet werden.';
    showEntries(fields.length ? fields.map(id => {
      const input = scope.querySelector('#' + CSS.escape(id));
      return {message, target: input, label: input?.closest('label')?.textContent.trim() || id};
    }) : [{message}]);
  }

  document.addEventListener('input', event => {
    const related = marked.filter(({target, input}) => input === event.target || target === event.target || target.contains(event.target));
    for (const {target, input} of related) {
      target.classList.remove('border-red-600', 'ring-2', 'ring-red-300', 'recipe-field-error', 'border-amber-600', 'ring-amber-300');
      input?.removeAttribute('aria-invalid');
    }
    marked = marked.filter(entry => !related.includes(entry));
  });
  // Öffnet auch nach einem klassischen Formular-POST die serverseitige Fehlermeldung.
  const serverError = document.querySelector('[data-form-error]');
  if (serverError) show(field(serverError.textContent.trim(),
    (serverError.dataset.fields || '').split(',').filter(Boolean)));
  return {show, showEntries, field, clear};
})();
