// Stellt allen Modulen dasselbe Wartemodal für asynchrone Vorgänge bereit.
window.BrewBusy = (() => {
  const modal = document.getElementById('busy-modal');
  const label = document.getElementById('busy-text');
  let active = 0;

  // Öffnet das Modal und liefert eine einmalig verwendbare Schließfunktion.
  function show(text) {
    active++;
    label.textContent = text;
    if (!modal.open) modal.showModal();
    let closed = false;
    return () => {
      if (closed) return;
      closed = true;
      if (--active === 0) modal.close();
    };
  }

  // Benennt den gerade laufenden Arbeitsschritt.
  function update(text) { if (active) label.textContent = text; }

  return {show, update};
})();
