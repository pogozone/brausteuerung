// Bestätigt das Löschen eines archivierten Chats und entfernt seine Tabellenzeile.
(() => {
    const dialog = document.querySelector("[data-delete-dialog]");
    if (!dialog) return;

    const question = dialog.querySelector("[data-delete-question]");
    const error = dialog.querySelector("[data-delete-error]");
    const confirm = dialog.querySelector("[data-delete-confirm]");
    const cancel = dialog.querySelector("[data-delete-cancel]");
    let selected = null;

    document.querySelectorAll("[data-delete-chat]").forEach((button) => {
        button.addEventListener("click", () => {
            // Zeigt den Titel als Text an, ohne HTML aus Chatnamen auszuführen.
            selected = button;
            question.textContent = `Den Chat „${button.dataset.title}“ wirklich löschen?`;
            error.classList.add("hidden");
            dialog.showModal();
        });
    });

    cancel.addEventListener("click", () => dialog.close());
    dialog.addEventListener("close", () => { selected = null; });

    confirm.addEventListener("click", async () => {
        // Löscht erst nach ausdrücklicher Bestätigung und erfolgreicher API-Antwort.
        if (!selected) return;
        const button = selected;
        confirm.disabled = true;
        cancel.disabled = true;
        try {
            const response = await fetch(button.dataset.url, {method: "DELETE"});
            if (!response.ok) {
                const result = await response.json().catch(() => null);
                throw new Error(result?.error || `Löschen fehlgeschlagen: HTTP ${response.status}.`);
            }
            button.closest("tr").remove();
            dialog.close();
            if (!document.querySelector("[data-delete-chat]")) location.reload();
        } catch (exception) {
            error.textContent = exception.message;
            error.classList.remove("hidden");
        } finally {
            confirm.disabled = false;
            cancel.disabled = false;
        }
    });
})();
