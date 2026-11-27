function initRecipeSorting() {
  const list = document.getElementById("recipe-list");
  const links = [...document.querySelectorAll("a[data-sort]")];
  if (!list || !links.length) return;

  const collator = new Intl.Collator("de", { sensitivity: "base", numeric: true });
  let sortField = "name";
  let ascending = true;

  function compareRows(a, b) {
    const direction = ascending ? 1 : -1;

    if (sortField === "name") {
      return direction * collator.compare(a.dataset.name || "", b.dataset.name || "");
    }

    const dateA = Date.parse(a.dataset.date || "");
    const dateB = Date.parse(b.dataset.date || "");
    if (Number.isNaN(dateA) && Number.isNaN(dateB)) return 0;
    if (Number.isNaN(dateA)) return 1;
    if (Number.isNaN(dateB)) return -1;
    return direction * (dateA - dateB);
  }

  function updateUI(rows) {
    list.append(...rows);

    for (const link of links) {
      const isActive = link.dataset.sort === sortField;
      const indicator = link.querySelector(".sort-indicator");
      if (indicator) indicator.textContent = isActive ? (ascending ? "↑" : "↓") : "";

      const header = link.closest("th");
      if (header) {
        header.setAttribute("aria-sort", isActive ? (ascending ? "ascending" : "descending") : "none");
      }
    }
  }

  function sortAndRender() {
    const rows = [...list.querySelectorAll(".recipe-row")].sort(compareRows);
    updateUI(rows);
  }

  for (const link of links) {
    link.addEventListener("click", (event) => {
      event.preventDefault();
      const field = link.dataset.sort;
      ascending = field === sortField ? !ascending : true;
      sortField = field;
      sortAndRender();
    });
  }

  sortAndRender();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initRecipeSorting);
} else {
  initRecipeSorting();
}