(() => {
  const integerMetrics = new Set([
    'attempts', 'latency_ms', 'input_tokens', 'output_tokens',
    'total_tokens_per_request', 'total_tokens',
  ]);
  const decimalMetrics = new Set([
    'cost_per_request_usd', 'cost_usd', 'error_rate',
  ]);
  const updateValueStep = form => {
    const metric = form.querySelector('[name="metric"]').value;
    form.querySelector('[name="value"]').step = integerMetrics.has(metric)
      ? '1'
      : decimalMetrics.has(metric) ? '0.01' : 'any';
  };

  const formatError = (error, form) => {
    const fields = error.fields || [];
    window.FormErrors.show(window.FormErrors.field(error.message, fields), form);
  };

  document.querySelectorAll('[data-threshold-form]').forEach(form => {
    const metric = form.querySelector('[name="metric"]');
    metric.addEventListener('change', () => updateValueStep(form));
    updateValueStep(form);
    form.addEventListener('submit', async event => {
      event.preventDefault();
      const data = Object.fromEntries(new FormData(form).entries());
      data.enabled = form.querySelector('[name="enabled"]').checked;
      try {
        const response = await fetch('/auswertungen/monitoring/thresholds', {
          method: 'POST',
          headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
          body: JSON.stringify(data),
        });
        const result = await response.json();
        if (!response.ok) {
          const error = new Error(result.error || `HTTP ${response.status}`);
          error.fields = result.fields || [];
          throw error;
        }
        location.reload();
      } catch (error) {
        formatError(error, form);
      }
    });
  });
})();
