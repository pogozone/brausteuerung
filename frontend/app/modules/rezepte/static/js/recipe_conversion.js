(() => {
    const component = document.querySelector("[data-recipe-conversion]");
    if (!component) return;

    const button = component.querySelector("[data-convert]");
    const status = component.querySelector("[data-conversion-status]");
    const chat = document.querySelector("[data-brauknecht]");

    // Bisheriges Modal entfernen.
    const oldModal = component.querySelector("[data-conversion-modal]");

    if (oldModal) {
        if (oldModal.open) oldModal.close();
        oldModal.remove();
    }

    const confirmation = document.createElement("div");
    confirmation.className =
        "w-full rounded-lg border border-slate-300 bg-slate-50 p-4";
    confirmation.hidden = true;

    const explanation = document.createElement("p");
    explanation.className = "mb-3 text-sm text-slate-700";
    explanation.textContent =
        "Das Rezept ist bereit. Bei der Übernahme wird der aktuelle "
        + "Formularinhalt ersetzt. Es wird als neues Rezept behandelt "
        + "und noch nicht gespeichert.";

    const actions = document.createElement("div");
    actions.className = "flex flex-wrap gap-2";

    const accept = document.createElement("button");
    accept.type = "button";
    accept.textContent = "Übernehmen";
    accept.className =
        "rounded-lg bg-emerald-700 px-4 py-2 text-sm text-white "
        + "hover:bg-emerald-800";

    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.textContent = "Abbrechen";
    cancel.className =
        "rounded-lg border border-slate-300 px-4 py-2 text-sm "
        + "text-slate-700 hover:bg-slate-100";

    actions.append(accept, cancel);
    confirmation.append(explanation, actions);
    component.append(confirmation);

    let pendingRecipe = null;
    let busy = false;

    function showStatus(message, isError = false) {
        status.textContent = message;
        status.className = isError
            ? "w-full rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-800"
            : "text-sm text-slate-600";
    }

    function resetConfirmation() {
        pendingRecipe = null;
        confirmation.hidden = true;
        button.disabled = busy;
    }

    function getEditor() {
        const editor = document.querySelector("[data-recipe-editor]");

        if (typeof editor?.importRecipe !== "function") {
            throw new Error(
                "Der Rezepteditor ist noch nicht bereit. Bitte kurz warten."
            );
        }

        return editor;
    }

    function getSummary() {
        if (chat?.querySelector("[data-send]")?.disabled) {
            throw new Error(
                "Bitte warte, bis die laufende Chat-Anfrage abgeschlossen ist."
            );
        }

        let state;

        try {
            state = JSON.parse(
                localStorage.getItem("brausteuerung.brauknecht.chat.v1")
                || "null"
            );
        } catch {
            throw new Error("Der gespeicherte Chat konnte nicht gelesen werden.");
        }

        if (state?.partial) {
            throw new Error(
                "Die letzte Chat-Antwort ist unvollständig. "
                + "Bitte schließe diese Anfrage zuerst ab."
            );
        }

        const summary = state?.lastResponse;

        if (typeof summary !== "string" || !summary.trim()) {
            throw new Error(
                "Bitte lass Brauknecht zuerst das Rezept zusammenfassen."
            );
        }

        return { summary, conversation_id: state.conversationId, role_id: state.roleId ?? null };
    }

    button.addEventListener("click", async () => {
        if (busy || button.disabled) return;

        resetConfirmation();
        let closeBusy;

        try {
            getEditor();
            const { summary, conversation_id, role_id } = getSummary();

            busy = true;
            button.disabled = true;
            showStatus("Rezept wird umgewandelt …");
            closeBusy = BrewBusy.show("KI erstellt einen Rezeptentwurf …");

            const sampling = await RecipeAiConsole.sampling("conversion", role_id);
            RecipeAiConsole.add("Umwandlung", JSON.stringify({
                summary, conversation_id, role_id,
                temperature: Number(sampling.temperature),
                top_p: Number(sampling.top_p),
                role_system: sampling.role_system,
            }, null, 2));
            const response = await fetch(component.dataset.url, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({ summary, conversation_id, role_id }),
            });

            const result = await response.json().catch(() => null);

            if (!response.ok) {
                const message = typeof result?.error === "string"
                    ? result.error
                    : result?.error?.message;

                throw new Error(
                    message
                    || `Umwandlung fehlgeschlagen: HTTP ${response.status}.`
                );
            }

            const recipe = result?.recipe;

            if (
                !recipe ||
                typeof recipe !== "object" ||
                Array.isArray(recipe) ||
                typeof recipe.name !== "string" ||
                !recipe.name.trim()
            ) {
                throw new Error(
                    "Das Backend hat keine gültigen Rezeptdaten geliefert."
                );
            }

            pendingRecipe = recipe;
            confirmation.hidden = false;
            showStatus("Umwandlung abgeschlossen. Bitte Übernahme bestätigen.");
        } catch (error) {
            showStatus(error.message || "Die Umwandlung ist fehlgeschlagen.", true);
        } finally {
            closeBusy?.();
            busy = false;
            button.disabled = pendingRecipe !== null;
        }
    });

    accept.addEventListener("click", () => {
        if (!pendingRecipe) return;

        try {
            const editor = getEditor();
            editor.importRecipe(pendingRecipe);

            resetConfirmation();
            showStatus("Rezept in den Editor übernommen. Bitte prüfen und speichern.");

            document.querySelector('[data-view="editor"]')?.click();
        } catch (error) {
            showStatus(
                error.message || "Das Rezept konnte nicht übernommen werden.",
                true
            );
        }
    });

    cancel.addEventListener("click", () => {
        resetConfirmation();
        showStatus("Übernahme abgebrochen. Das Formular bleibt unverändert.");
    });
})();
