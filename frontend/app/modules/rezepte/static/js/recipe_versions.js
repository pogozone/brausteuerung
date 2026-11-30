(() => {
    const modal = document.querySelector("#recipe-versions-modal");
    if (!modal) return;

    const name = modal.querySelector("[data-versions-name]");
    const status = modal.querySelector("[data-versions-status]");
    const table = modal.querySelector("[data-versions-table]");
    const body = modal.querySelector("[data-versions-body]");

    let controller = null;
    let opener = null;

    function formatDate(value) {
        if (!value) return "Nicht angegeben";

        // Das Backend speichert UTC ohne Zeitzonenkennung.
        const timestamp = /(?:Z|[+-]\d{2}:\d{2})$/i.test(value)
            ? value
            : `${value}Z`;

        const date = new Date(timestamp);

        if (Number.isNaN(date.getTime())) return "Nicht angegeben";

        return new Intl.DateTimeFormat("de-DE", {
            dateStyle: "medium",
            timeStyle: "short",
            timeZone: "Europe/Berlin",
        }).format(date);
    }

    function addCell(row, value, className = "") {
        const cell = document.createElement("td");
        cell.className = `px-4 py-3 ${className}`;
        cell.textContent = value;
        row.append(cell);
    }

    document.addEventListener("click", async (event) => {
        const button = event.target.closest("[data-recipe-versions]");
        if (!button) return;

        controller?.abort();

        const requestController = new AbortController();
        controller = requestController;
        opener = button;

        name.textContent = button.dataset.recipeName;
        status.textContent = "Versionen werden geladen …";
        status.className = "text-sm text-slate-600";
        status.setAttribute("role", "status");
        table.hidden = true;
        body.replaceChildren();

        if (!modal.open) modal.showModal();

        try {
            const response = await fetch(button.dataset.url, {
                signal: requestController.signal,
                headers: {"Accept": "application/json"},
            });

            const result = await response.json().catch(() => null);

            if (!response.ok) {
                throw new Error(
                    result?.error || "Die Versionen konnten nicht geladen werden."
                );
            }

            if (!Array.isArray(result?.versions)) {
                throw new Error("Die Versionsliste ist ungültig.");
            }

            name.textContent = result.recipe_name;

            if (!result.versions.length) {
                status.textContent = "Zu diesem Rezept sind keine Versionen vorhanden.";
                return;
            }

            for (const version of result.versions) {
                const row = document.createElement("tr");

                addCell(row, String(version.version_number), "font-medium");
                addCell(row, version.name);

                addCell(
                    row,
                    {
                        draft: "Entwurf",
                        released: "Freigegeben",
                    }[version.status] || version.status
                );

                addCell(
                    row,
                    formatDate(version.created_at),
                    "whitespace-nowrap text-slate-500"
                );

                body.append(row);
            }

            status.textContent = "";
            table.hidden = false;
        } catch (error) {
            if (error.name === "AbortError") return;

            status.textContent = error.message;
            status.className = "rounded-lg bg-red-50 p-4 text-sm text-red-800";
            status.setAttribute("role", "alert");
        }
    });

    modal.addEventListener("close", () => {
        controller?.abort();
        opener?.focus();
    });
})();