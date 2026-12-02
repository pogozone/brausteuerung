(() => {
    const component = document.querySelector("[data-recipe-editor]");
    if (!component) return;

    const modal = document.createElement("dialog");
    modal.className = [
        "m-auto max-h-[80vh] w-[calc(100%-2rem)] max-w-lg",
        "overflow-auto rounded-xl border border-slate-200",
        "bg-white p-6 text-slate-800 shadow-xl",
        "backdrop:bg-slate-900/50",
    ].join(" ");
    modal.setAttribute("aria-labelledby", "recipe-validation-title");

    const title = document.createElement("h2");
    title.id = "recipe-validation-title";
    title.className = "text-xl font-semibold";
    title.textContent = "Bitte prüfe diese Felder";

    const list = document.createElement("ul");
    list.className = "mt-4 space-y-3";

    const closeForm = document.createElement("form");
    closeForm.method = "dialog";
    closeForm.className = "mt-6 flex justify-end";

    const closeButton = document.createElement("button");
    closeButton.type = "submit";
    closeButton.textContent = "Schließen";
    closeButton.className =
        "rounded-lg bg-slate-800 px-4 py-2 text-white";

    closeForm.append(closeButton);
    modal.append(title, list, closeForm);

    // Außerhalb der ausblendbaren Chat- und Editorbereiche.
    document.body.append(modal);

    let markedFields = [];

    function clearHighlights() {
        for (const entry of markedFields) {
            entry.container.classList.remove("recipe-field-error");

            if (entry.input) {
                entry.input.removeAttribute("aria-invalid");
            }
        }

        markedFields = [];
    }

    function fieldLabel(field, path) {
        const parts = [];

        for (const match of path.matchAll(
            /(?:^|\.)(ingredients|steps|additions)\.(\d+)(?=\.|$)/g
        )) {
            const label = {
                ingredients: "Zutat",
                steps: "Brauschritt",
                additions: "Zugabe",
            }[match[1]];

            parts.push(`${label} ${Number(match[2]) + 1}`);
        }

        parts.push(field?.schema?.title || path);
        return parts.join(" → ");
    }

    function required(field) {
        return (
            field.schema?.required === true ||
            field.parent?.schema?.required?.includes?.(field.key) === true
        );
    }

    function collectRequired(field, errors) {
        if (!field) return;

        const value = field.getValue();

        if (
            required(field) &&
            (
                value === undefined ||
                value === null ||
                (typeof value === "string" && !value.trim())
            )
        ) {
            errors.set(field.path, {
                field,
                message: "Bitte ausfüllen.",
            });
        }

        for (const child of Object.values(field.editors || {})) {
            collectRequired(child, errors);
        }

        for (const row of field.rows || []) {
            collectRequired(row, errors);
        }
    }

    function validationMessage(error) {
        const messages = {
            required: "Bitte ausfüllen.",
            pattern: "Bitte einen gültigen Wert eingeben.",
            type: "Bitte einen Wert im passenden Format eingeben.",
            enum: "Bitte einen gültigen Eintrag auswählen.",
            minimum: "Der Wert ist zu klein.",
            maximum: "Der Wert ist zu groß.",
            minLength: "Die Eingabe ist zu kurz oder fehlt.",
            maxLength: "Die Eingabe ist zu lang.",
            minItems: "Bitte mindestens einen Eintrag hinzufügen.",
            not: "Dieser Wert ist nicht zulässig.",
        };

        return messages[error.property] || "Bitte die Eingabe prüfen.";
    }

    function collectErrors(editor) {
        const errors = new Map();

        collectRequired(editor.getEditor("root"), errors);

        for (const error of editor.validate()) {
            const field = editor.getEditor(error.path);

            // Fehlende Pflichtfelder wurden oben bereits konkret zugeordnet.
            if (error.property === "required") continue;

            if (field) {
                const value = field.getValue();

                // Leere optionale Felder nicht als Pflichtangaben behandeln.
                if (
                    !required(field) &&
                    (value === "" || value === null || value === undefined)
                ) {
                    continue;
                }
            }

            if (!errors.has(error.path)) {
                errors.set(error.path, {
                    field,
                    message: validationMessage(error),
                });
            }
        }

        return errors;
    }

    function openErrors(errors) {
        list.replaceChildren();

        for (const [path, entry] of errors) {
            const field = entry.field;
            const container = field?.container || component;
            const input = field?.input || container.querySelector(
                "input:not([type='hidden']), select, textarea"
            );

            if (!container.id) {
                container.id = `recipe-field-${path.replace(/[^a-z0-9_-]/gi, "-")}`;
            }

            container.classList.add("recipe-field-error");

            if (input) {
                input.setAttribute("aria-invalid", "true");
            }

            markedFields.push({ container, input });

            const item = document.createElement("li");
            const link = document.createElement("a");

            link.href = `#${container.id}`;
            link.className =
                "font-medium text-red-800 underline underline-offset-2";
            link.textContent =
                `${fieldLabel(field, path)}: ${entry.message}`;

            link.addEventListener("click", (event) => {
                event.preventDefault();
                modal.close();

                document.querySelector('[data-view="editor"]')?.click();

                // Eventuell eingeklappte Generatorabschnitte öffnen.
                let current = field;

                while (current) {
                    if (current.collapsed && current.toggle_button) {
                        current.toggle_button.click();
                    }

                    current = current.parent;
                }

                requestAnimationFrame(() => {
                    container.scrollIntoView({
                        behavior: "smooth",
                        block: "center",
                    });

                    input?.focus({ preventScroll: true });
                });
            });

            item.append(link);
            list.append(item);
        }

        if (!modal.open) modal.showModal();
    }

    component.showSaveError = (message, fieldPath) => {
        // Zeigt auch Backend-Fehler im vorhandenen Modal an.
        clearHighlights();
        const field = fieldPath && component.editor?.getEditor(`root.${fieldPath}`);
        if (field) {
            title.textContent = "Speichern fehlgeschlagen";
            openErrors(new Map([[field.path, {field, message}]]));
            return;
        }
        title.textContent = "Speichern fehlgeschlagen";
        list.replaceChildren();
        const item = document.createElement("li");
        item.textContent = message;
        list.append(item);
        if (!modal.open) modal.showModal();
    };

    /*
     * Capture: vor den vorhandenen Speicher-Handlern prüfen.
     * Bei Fehlern wird deren Ausführung verhindert.
     */
    component.addEventListener("click", (event) => {
        const button = event.target.closest(
            "[data-editor-save], [data-editor-save-version]"
        );

        if (!button || button.disabled || !component.editor) return;

        clearHighlights();
        title.textContent = "Bitte prüfe diese Felder";

        const errors = collectErrors(component.editor);

        if (!errors.size) return;

        event.preventDefault();
        event.stopImmediatePropagation();

        openErrors(errors);
    }, true);

    component.addEventListener("input", (event) => {
        const container = event.target.closest(".recipe-field-error");
        if (!container) return;

        container.classList.remove("recipe-field-error");
        event.target.removeAttribute("aria-invalid");
    });
})();