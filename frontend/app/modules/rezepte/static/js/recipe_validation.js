(() => {
    const component = document.querySelector("[data-recipe-editor]");
    if (!component) return;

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

    function openErrors(errors, title = "Bitte prüfe diese Felder") {
        FormErrors.showEntries([...errors].map(([path, entry]) => {
            const field = entry.field;
            const container = field?.container || component;
            const input = field?.input || container.querySelector(
                "input:not([type='hidden']), select, textarea"
            );
            if (!container.id) {
                container.id = `recipe-field-${path.replace(/[^a-z0-9_-]/gi, "-")}`;
            }
            return {
                target: container,
                input,
                label: fieldLabel(field, path),
                message: entry.message,
                onSelect() {
                    document.querySelector('[data-view="editor"]')?.click();
                    let current = field;
                    while (current) {
                        if (current.collapsed && current.toggle_button) current.toggle_button.click();
                        current = current.parent;
                    }
                },
            };
        }), {title});
    }

    component.showSaveError = (message, fieldPath) => {
        const field = fieldPath && component.editor?.getEditor(`root.${fieldPath}`);
        if (field) {
            openErrors(new Map([[field.path, {field, message}]]), "Speichern fehlgeschlagen");
        } else {
            FormErrors.showEntries([{message}], {title: "Speichern fehlgeschlagen"});
        }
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

        FormErrors.clear();
        const errors = collectErrors(component.editor);

        if (!errors.size) return;

        event.preventDefault();
        event.stopImmediatePropagation();

        openErrors(errors);
    }, true);

})();
