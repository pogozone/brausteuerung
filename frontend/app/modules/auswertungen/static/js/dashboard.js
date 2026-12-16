(() => {
  const root = document.querySelector('[data-dashboard]');
  if (!root) return;
  const period = root.querySelector('[data-period]');
  const error = root.querySelector('[data-error]');
  const format = (value, unit = '') => value == null ? 'unbekannt' : Number(value).toLocaleString('de-DE', {
    minimumFractionDigits: unit === 'USD' ? 2 : 0,
    maximumFractionDigits: unit === 'USD' ? 2 : 0,
  });
  const dateTimeFormat = new Intl.DateTimeFormat('de-DE', {
    day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit', second: '2-digit',
    hourCycle: 'h23', timeZone: 'UTC',
  });
  const dateFormat = new Intl.DateTimeFormat('de-DE', {
    day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'UTC',
  });
  const displayTimestamp = value => `${dateTimeFormat.format(new Date(value))} UTC`;
  const displayDate = value => dateFormat.format(new Date(`${value}T00:00:00Z`));
  const cell = (row, value) => {
    const td = document.createElement('td');
    td.className = 'border-b border-slate-100 p-2 align-top';
    if (value && typeof value === 'object' && value.href) {
      const link = document.createElement('a');
      link.href = value.href;
      link.textContent = value.label;
      link.className = 'accent-text underline';
      td.append(link);
    } else {
      td.textContent = value == null || value === '' ? '–' : String(value);
    }
    row.append(td);
  };
  const rows = (selector, data, columns) => {
    const body = root.querySelector(selector);
    body.replaceChildren();
    for (const item of data) {
      const row = document.createElement('tr');
      columns.forEach(column => cell(row, column(item)));
      body.append(row);
    }
    if (!data.length) {
      const row = document.createElement('tr');
      const td = document.createElement('td');
      td.colSpan = columns.length;
      td.className = 'p-4 text-slate-500';
      td.textContent = 'Noch keine Aufrufe im gewählten Zeitraum.';
      row.append(td); body.append(row);
    }
  };
  let busy = false;
  async function refresh() {
    if (busy || document.hidden) return;
    busy = true;
    try {
      const response = await fetch(`${root.dataset.url}?hours=${period.value}`, {cache: 'no-store'});
      let data;
      try {
        data = await response.json();
      } catch {
        throw new Error('Die Dashboard-API lieferte keine gültigen JSON-Daten.');
      }
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      error.hidden = true;
      for (const [key, value] of Object.entries(data.totals)) {
        const node = root.querySelector(`[data-metric="${key}"]`);
        if (node) node.textContent = format(value, key === 'cost_usd' ? 'USD' : '');
      }
      rows('[data-features]', data.features, [
        x => `${x.module} / ${x.operation}`, x => x.requests, x => x.failed, x => format(x.cost_usd, 'USD'),
      ]);
      rows('[data-recent]', data.recent, [
        x => displayTimestamp(x.time), x => x.request_id,
        x => x.trace_id ? {label: x.trace_id.slice(0, 8), href: root.dataset.tracePrefix + encodeURIComponent(x.trace_id)} : '–',
        x => x.feature,
        x => x.environment, x => x.model, x => x.prompt_version, x => x.status,
        x => x.error_type, x => x.attempts,
        x => x.latency_ms == null ? 'nicht erfasst' : x.latency_ms,
        x => x.input_tokens, x => x.output_tokens, x => format(x.cost_usd, 'USD'),
      ]);
      const trend = root.querySelector('[data-trend]');
      trend.replaceChildren();
      const max = Math.max(1, ...data.trend.map(x => x.requests));
      for (const point of data.trend) {
        const line = document.createElement('div');
        const label = document.createElement('p');
        label.className = 'text-sm';
        label.textContent = `${displayDate(point.day)}: ${point.requests} Anfragen · ${point.failed} Fehler`;
        const bar = document.createElement('div');
        bar.className = 'mt-1 h-3 rounded accent-fill';
        bar.classList.add("request-bar");
        bar.style.setProperty("--request-share", String(point.requests / max));
        line.append(label, bar); trend.append(line);
      }
      if (!data.trend.length) trend.textContent = 'Noch keine Aufrufe.';
      root.querySelector('[data-updated]').textContent = displayTimestamp(data.generated_at);
    } catch (reason) {
      error.hidden = false;
      error.textContent = reason.message || 'Dashboard konnte nicht aktualisiert werden.';
    } finally { busy = false; }
  }
  period.addEventListener('change', refresh);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
  refresh();
  setInterval(refresh, 15000);
})();
