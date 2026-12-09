(() => {
  const root = document.querySelector('[data-ai-monitoring]');
  if (!root) return;

  const dialog = document.createElement('dialog');
  dialog.className = 'm-auto max-h-[85vh] w-[min(95vw,38rem)] overflow-auto rounded-xl border border-amber-300 bg-white p-6 shadow-xl backdrop:bg-slate-950/60';
  dialog.setAttribute('aria-labelledby', 'ai-monitoring-title');
  dialog.innerHTML = `
    <h2 id="ai-monitoring-title" class="text-xl font-semibold text-amber-900">KI-Monitoring-Warnung</h2>
    <p data-measure class="mt-4 font-medium"></p>
    <p data-period class="mt-2 text-sm text-slate-600"></p>
    <p data-feature class="mt-1 text-sm text-slate-600"></p>
    <p data-incomplete class="mt-2 text-sm text-amber-800" hidden></p>
    <a data-warning-link class="mt-4 inline-block text-emerald-700 underline">Warnung im KI-Monitoring öffnen</a>
    <button type="button" data-ack class="mt-6 block rounded bg-emerald-700 px-4 py-2 text-white hover:bg-emerald-800">Quittieren</button>
    <p data-ack-error class="mt-2 text-sm text-red-700" role="alert" hidden></p>`;
  document.body.append(dialog);

  const queue = [];
  const seen = new Set();
  let current = null;
  let busy = false;
  const displayNumber = (value, unit) => {
    const number = Number(value);
    if (!Number.isFinite(number)) return String(value);
    const places = unit === 'USD' || unit === '%' ? 2 : 0;
    return number.toLocaleString('de-DE', {
      minimumFractionDigits: places, maximumFractionDigits: places,
    });
  };
  const dateTimeFormat = new Intl.DateTimeFormat('de-DE', {
    day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit', second: '2-digit',
    hourCycle: 'h23', timeZone: 'UTC',
  });
  const displayTimestamp = value => `${dateTimeFormat.format(new Date(value))} UTC`;

  function showNext() {
    if (dialog.open || !queue.length) return;
    current = queue.shift();
    const amount = `${displayNumber(current.value, current.unit)} ${current.unit}`;
    const limit = `${displayNumber(current.threshold_value, current.unit)} ${current.unit}`;
    dialog.querySelector('[data-measure]').textContent =
      `${current.metric_label}: ${amount}; Grenzwert: ${limit}`;
    dialog.querySelector('[data-period]').textContent =
      `Zeitraum: ${displayTimestamp(current.period_start)} bis ${displayTimestamp(current.period_end)} · ${current.window_label}`;
    dialog.querySelector('[data-feature]').textContent =
      `Feature: ${current.feature_label}`;
    const incomplete = dialog.querySelector('[data-incomplete]');
    incomplete.hidden = current.measurement_complete;
    incomplete.textContent = current.unit === 'USD'
      ? 'Mindestens dieser Betrag ist bekannt; fehlende Kosten wurden nicht als 0 USD gezählt.'
      : 'Messdaten sind unvollständig; angezeigt wird der bekannte Mindestwert.';
    dialog.querySelector('[data-warning-link]').href =
      `${root.dataset.pageUrl}#warning-${encodeURIComponent(current.id)}`;
    dialog.querySelector('[data-ack-error]').hidden = true;
    dialog.querySelector('[data-ack]').disabled = false;
    dialog.showModal();
  }

  async function poll() {
    if (busy) return;
    busy = true;
    try {
      const response = await fetch(root.dataset.pendingUrl, {
        cache: 'no-store', headers: {'Accept': 'application/json'},
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.error || `HTTP ${response.status}`);
      for (const warning of body.items || []) {
        if (!seen.has(warning.id)) {
          seen.add(warning.id);
          queue.push(warning);
        }
      }
      queue.sort((a, b) => a.triggered_at.localeCompare(b.triggered_at) || a.id - b.id);
      showNext();
    } catch (error) {
      console.error('KI-Monitoring-Warnungen konnten nicht geladen werden:', error);
    } finally {
      busy = false;
    }
  }

  dialog.querySelector('[data-ack]').addEventListener('click', async () => {
    if (!current) return;
    const button = dialog.querySelector('[data-ack]');
    button.disabled = true;
    try {
      const url = root.dataset.ackUrlTemplate.replace('/999999999/ack', `/${current.id}/ack`);
      const response = await fetch(url, {
        method: 'POST', headers: {'Accept': 'application/json'},
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
      current = null;
      dialog.close();
      showNext();
    } catch (error) {
      const message = dialog.querySelector('[data-ack-error]');
      message.textContent = error.message || 'Warnung konnte nicht quittiert werden.';
      message.hidden = false;
      button.disabled = false;
    }
  });
  dialog.addEventListener('cancel', event => event.preventDefault());

  poll();
  window.setInterval(poll, 5000);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) poll();
  });
})();
