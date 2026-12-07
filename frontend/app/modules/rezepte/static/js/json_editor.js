async function initRecipeEditor() {
    const component = document.querySelector("[data-recipe-editor]");
    if (!component) return;

    const fields = component.querySelector("[data-editor-fields]");
    const mode = component.querySelector("[data-editor-mode]");
    const status = component.querySelector("[data-editor-status]");
    const saveButton = component.querySelector("[data-editor-save]");
    const versionButton = component.querySelector("[data-editor-save-version]");
    const previewButton = component.querySelector("[data-editor-preview]");
    const output = component.querySelector("[data-editor-output]");
    const loader = document.querySelector("[data-recipe-load]");

    let recipeId = null;
    let versionNumber = null;
    let ready = false;
    let saveBlocked = false;
    let saving = false;

    function showMessage(title, message, isError = false) {
        status.textContent = `${title}: ${message}`;
        status.setAttribute("role", isError ? "alert" : "status");
        status.classList.toggle("recipe-editor-error", isError);
    }

    function updateControls() {
        const blocked = !ready || saving || saveBlocked;

        saveButton.disabled = blocked;
        versionButton.disabled = blocked || recipeId === null;
        previewButton.disabled = !ready || saving;

        mode.textContent = recipeId === null
            ? "Neues Rezept"
            : `Rezept bearbeiten · ID ${recipeId}`
                + (versionNumber ? ` · Version ${versionNumber}` : "");

        saveButton.textContent = recipeId === null
            ? "Rezept anlegen"
            : "Änderungen speichern";
    }

    function registerTheme() {
        const BaseTheme = window.JSONEditor.defaults.themes.barebones;

        class RecipeTheme extends BaseTheme {
            getGridRow() {
                const row = super.getGridRow();
                row.classList.add("recipe-editor-row");
                return row;
            }

            setGridColumnSize(element, size) {
                element.classList.add("recipe-editor-column");
                element.style.setProperty("--field-columns", String(size));
            }
        }

        window.JSONEditor.defaults.themes.recipe = RecipeTheme;
    }

    function configureLayout(schema) {
        function layout(object, widths) {
            if (!object) return;

            object.format = "grid-strict";
            object.options = {
                ...object.options,
                disable_properties: true,
            };

            for (const [name, width] of Object.entries(widths)) {
                const property = object.properties?.[name];
                if (!property) continue;

                property.options = {
                    ...property.options,
                    grid_columns: width,
                };
            }
        }

        layout(schema, {
            name: 6,
            version_name: 6,
            description: 12,
            beer_style: 6,
            author_name: 6,
            change_note: 12,
            mash_water_l: 4,
            sparge_water_l: 4,
            target_original_extract_plato: 4,
            target_final_extract_plato: 4,
            target_abv_percent: 4,
            target_bitterness_ibu: 4,
            target_color_ebc: 4,
            assumed_brewhouse_efficiency_percent: 4,
            ingredients: 12,
            steps: 12,
        });

        const definitions = schema.definitions || {};

        layout(definitions.ingredient, {
            position: 2,
            ingredient_type: 4,
            name: 6,
            amount: 4,
            unit: 4,
            alpha_acid_percent: 4,
            notes: 12,
        });

        layout(definitions.step, {
            position: 2,
            name: 6,
            step_type: 4,
            temperature_c: 4,
            duration_minutes: 4,
            completion_type: 4,
            completion_note: 12,
            instructions: 12,
            additions: 12,
        });

        layout(definitions.addition, {
            position: 2,
            ingredient_position: 4,
            amount: 3,
            addition_after_minutes: 3,
            notes: 12,
        });

        for (const array of [
            schema.properties?.ingredients,
            schema.properties?.steps,
            definitions.step?.properties?.additions,
        ]) {
            if (!array) continue;

            delete array.format;
            array.options = {
                ...array.options,
                disable_array_delete_all_rows: true,
                disable_array_delete_last_row: true,
            };
        }

        // Positionsfelder bleiben manuell bearbeitbar.
        for (const definition of [
            definitions.ingredient,
            definitions.step,
        ]) {
            const position = definition?.properties?.position;
            if (!position) continue;

            delete position.readOnly;
            delete position.readonly;

            if (position.options?.inputAttributes) {
                delete position.options.inputAttributes.readonly;
            }
        }

        return schema;
    }

    function errorMessage(result, fallback) {
        return (
            typeof result?.error === "string"
                ? result.error
                : result?.error?.message
        ) || fallback;
    }

    function recipeUrl(template) {
        return template.replace(/\/0\/?$/, `/${recipeId}/`);
    }

    function configurePositions(editor) {
        let changing = false;

        function listName(row) {
            const match = /^root\.(ingredients|steps)\.\d+$/.exec(
                row?.path || ""
            );

            return match?.[1];
        }

        function renumber(name) {
            const array = editor.getEditor(`root.${name}`);
            if (!array) return;

            const positions = new Map(array.rows.map((row, index) => [
                editor.getEditor(`${row.path}.position`).getValue(),
                index + 1,
            ]));

            // Zugaben bleiben bei derselben Zutat.
            if (name === "ingredients") {
                const steps = editor.getEditor("root.steps");

                for (const step of steps?.rows || []) {
                    const additions = editor.getEditor(
                        `${step.path}.additions`
                    );

                    for (const addition of additions?.rows || []) {
                        const field = editor.getEditor(
                            `${addition.path}.ingredient_position`
                        );
                        const replacement = positions.get(field.getValue());

                        if (replacement !== undefined) {
                            field.setValue(replacement);
                        }
                    }
                }
            }

            array.rows.forEach((row, index) => {
                editor.getEditor(`${row.path}.position`).setValue(index + 1);
            });
        }

        // Move up / Move down
        editor.on("moveRow", (row) => {
            const name = listName(row);
            if (!name || changing) return;

            changing = true;

            try {
                renumber(name);
            } finally {
                changing = false;
            }
        });

        // Neue Zeile: Position erst nach vollständigem Aufbau vergeben.
        editor.on("addRow", (row) => {
            const name = listName(row);
            if (!name || changing) return;

            queueMicrotask(() => {
                if (changing) return;

                const array = editor.getEditor(`root.${name}`);
                if (!array) return;

                const fields = array.rows.map((item) =>
                    editor.getEditor(`${item.path}.position`)
                );

                const used = new Set();
                let next = Math.max(
                    0,
                    ...fields.map((field) => field.getValue())
                        .filter(Number.isSafeInteger)
                ) + 1;

                changing = true;

                try {
                    for (const field of fields) {
                        let value = field.getValue();

                        if (
                            !Number.isSafeInteger(value) ||
                            value < 1 ||
                            used.has(value)
                        ) {
                            value = next++;
                            field.setValue(value);
                        }

                        used.add(value);
                    }
                } finally {
                    changing = false;
                }
            });
        });

        // Manuelle Eingabe vor dem internen change-Handler abfangen.
        component.addEventListener("change", (event) => {
            if (changing) return;

            for (const name of ["ingredients", "steps"]) {
                const array = editor.getEditor(`root.${name}`);
                if (!array) continue;

                const index = array.rows.findIndex((row) =>
                    editor.getEditor(`${row.path}.position`)?.input
                    === event.target
                );

                if (index < 0) continue;

                event.preventDefault();
                event.stopImmediatePropagation();

                const field = editor.getEditor(
                    `${array.rows[index].path}.position`
                );
                const oldPosition = field.getValue();
                const target = Number(event.target.value) - 1;

                if (
                    !Number.isInteger(target) ||
                    target < 0 ||
                    target >= array.rows.length
                ) {
                    event.target.value = String(oldPosition);

                    showMessage(
                        "Ungültige Position",
                        `Bitte eine Zahl zwischen 1 und ${array.rows.length} eingeben.`,
                        true
                    );
                    return;
                }

                changing = true;

                try {
                    const items = array.rows.map((row) => ({
                        ...structuredClone(row.getValue()),
                        position: editor.getEditor(
                            `${row.path}.position`
                        ).getValue(),
                    }));

                    const [moved] = items.splice(index, 1);
                    items.splice(target, 0, moved);

                    array.setValue(items);
                    renumber(name);
                } finally {
                    changing = false;
                }

                return;
            }
        }, true);

        component.addEventListener("keydown", (event) => {
            if (event.key !== "Enter") return;

            for (const name of ["ingredients", "steps"]) {
                const array = editor.getEditor(`root.${name}`);

                const isPosition = array?.rows.some((row) =>
                    editor.getEditor(`${row.path}.position`)?.input
                    === event.target
                );

                if (isPosition) {
                    event.preventDefault();
                    event.target.blur();
                    return;
                }
            }
        }, true);
    }

    try {
        updateControls();

        if (typeof window.JSONEditor !== "function") {
            throw new Error("Die Editor-Bibliothek wurde nicht geladen.");
        }

        const schemaResponse = await fetch(component.dataset.schemaUrl);

        if (!schemaResponse.ok) {
            throw new Error("Das Formularschema konnte nicht geladen werden.");
        }

        const schema = configureLayout(await schemaResponse.json());

        registerTheme();

        const editor = new window.JSONEditor(fields, {
            schema,
            theme: "recipe",
            show_opt_in: false,
            show_errors: "never",
            disable_edit_json: true,
            disable_properties: true,
            disable_array_add: false,
            disable_array_delete: false,
            disable_array_reorder: false,
            prompt_before_delete: false,
        });

        editor.on("ready", async () => {
            component.editor = editor;
            configurePositions(editor);

            component.importRecipe = (recipe) => {
                if (!ready || saving || saveBlocked) {
                    throw new Error("Der Editor ist gerade gesperrt.");
                }

                if (
                    !recipe ||
                    typeof recipe !== "object" ||
                    Array.isArray(recipe) ||
                    typeof recipe.name !== "string" ||
                    !recipe.name.trim()
                ) {
                    throw new Error("Die Rezeptdaten sind ungültig.");
                }

                if (!Array.isArray(recipe.steps) || !recipe.steps.length) {
                    throw new Error("Das Rezept enthält keine Brauschritte.");
                }

                editor.setValue(recipe);
                const importedSteps = editor.getValue().steps || [];
                if (importedSteps.length !== recipe.steps.length) {
                    editor.getEditor("root.steps")?.setValue(recipe.steps);
                }
                if ((editor.getValue().steps || []).length !== recipe.steps.length) {
                    throw new Error("Die Brauschritte konnten nicht in das Formular übernommen werden.");
                }

                recipeId = null;
                versionNumber = null;
                delete component.dataset.recipeId;

                output.textContent = "";
                output.hidden = true;

                updateControls();

                showMessage(
                    "Rezept übernommen",
                    "Bitte prüfen und als neues Rezept speichern."
                );
            };

            if (!loader) {
                ready = true;
                updateControls();

                showMessage(
                    "Editor bereit",
                    "Rezept bearbeiten und anschließend speichern."
                );
                return;
            }

            document.querySelector('[data-view="editor"]')?.click();

            editor.disable();
            showMessage("Rezept laden", "Die Rezeptdaten werden geladen …");

            try {
                const response = await fetch(loader.dataset.url);
                const result = await response.json().catch(() => null);

                if (!response.ok || !result?.recipe) {
                    throw new Error(
                        errorMessage(
                            result,
                            "Das Rezept konnte nicht geladen werden."
                        )
                    );
                }

                const id = Number(result.recipe_id);

                if (!Number.isSafeInteger(id) || id <= 0) {
                    throw new Error("Die Rezept-ID ist ungültig.");
                }

                editor.setValue(result.recipe);

                recipeId = id;
                versionNumber = Number(result.version_number) || null;
                component.dataset.recipeId = String(id);

                ready = true;
                editor.enable();
                updateControls();

                showMessage(
                    "Rezept geladen",
                    "Änderungen speichern oder eine neue Version anlegen."
                );
            } catch (error) {
                saveBlocked = true;
                updateControls();
                showMessage("Rezept nicht geladen", error.message, true);
            }
        });

        previewButton.addEventListener("click", () => {
            output.textContent = JSON.stringify(editor.getValue(), null, 2);
            output.hidden = false;
        });

        async function save(asNewVersion) {
            if (!ready || saving || saveBlocked) return;
            if (asNewVersion && recipeId === null) return;

            const data = editor.getValue();

            if (typeof data.name !== "string" || !data.name.trim()) {
                showMessage(
                    "Rezeptname fehlt",
                    "Bitte gib einen Namen für das Rezept ein.",
                    true
                );
                return;
            }

            data.name = data.name.trim();

            const creating = recipeId === null;
            const createsRecord = creating || asNewVersion;

            let url;

            if (asNewVersion) {
                url = recipeUrl(component.dataset.versionUrl);

                if (versionNumber !== null) {
                    data.base_version_number = versionNumber;
                }
            } else {
                url = creating
                    ? component.dataset.saveUrl
                    : recipeUrl(component.dataset.updateUrl);
            }

            saving = true;
            updateControls();
            editor.disable();

            showMessage(
                "Speicherung",
                asNewVersion
                    ? "Neue Version wird angelegt …"
                    : "Rezept wird gespeichert …"
            );

            let requestStarted = false;
            let serverRejected = false;
            let serverError = null;
            const closeBusy = BrewBusy.show(asNewVersion
                ? "Neue Rezeptversion wird angelegt …"
                : "Rezept wird gespeichert …");

            try {
                requestStarted = true;

                const response = await fetch(url, {
                    method: "POST",
                    headers: {"Content-Type": "application/json"},
                    body: JSON.stringify(data),
                });

                const result = await response.json().catch(() => null);

                if (!response.ok) {
                    serverRejected = response.status >= 400
                        && response.status < 500;
                    serverError = result?.error;

                    throw new Error(
                        errorMessage(
                            result,
                            `Speichern fehlgeschlagen: HTTP ${response.status}.`
                        )
                    );
                }

                if (!result) {
                    throw new Error(
                        "Das Backend hat keine gültige JSON-Antwort geliefert."
                    );
                }

                const id = Number(
                    result.recipe_id ?? result.id ?? recipeId
                );

                if (!Number.isSafeInteger(id) || id <= 0) {
                    throw new Error(
                        "Das Backend liefert keine gültige Rezept-ID."
                    );
                }

                if (asNewVersion) {
                    const number = Number(result.version_number);
                    const versionId = Number(result.version_id);

                    if (
                        !Number.isSafeInteger(number) || number <= 0 ||
                        !Number.isSafeInteger(versionId) || versionId <= 0 ||
                        typeof result.version_name !== "string" ||
                        !result.version_name.trim()
                    ) {
                        throw new Error(
                            "Die Antwort enthält keine vollständigen Versionsdaten."
                        );
                    }

                    versionNumber = number;
                } else if (creating) {
                    versionNumber = Number(result.version_number) || 1;
                }

                recipeId = id;
                component.dataset.recipeId = String(id);

                const current = editor.getValue();

                if (typeof result.name === "string") {
                    current.name = result.name;
                }

                if (typeof result.version_name === "string") {
                    current.version_name = result.version_name;
                } else if (creating && typeof result.name === "string") {
                    current.version_name = result.name;
                }

                editor.setValue(current);
                output.hidden = true;

                showMessage(
                    asNewVersion
                        ? "Neue Version angelegt"
                        : creating
                            ? "Rezept angelegt"
                            : "Änderungen gespeichert",
                    asNewVersion
                        ? `${result.version_name}. `
                            + "Weitere Änderungen speichern aktualisiert diese Version."
                        : "Die Rezeptdaten wurden gespeichert."
                );
            } catch (error) {
                if (
                    createsRecord &&
                    requestStarted &&
                    !serverRejected
                ) {
                    saveBlocked = true;
                }

                component.showSaveError?.(
                    error.message,
                    serverError?.field || (serverError?.code === "RECIPE_NAME_EXISTS" ? "name" : null)
                );
                showMessage(
                    "Speichern nicht bestätigt",
                    error.message + (
                        saveBlocked
                            ? " Bitte die Rezept- beziehungsweise Versionsliste "
                                + "prüfen und den Editor neu öffnen."
                            : ""
                    ),
                    true
                );
            } finally {
                closeBusy();
                saving = false;
                editor.enable();
                updateControls();
            }
        }

        saveButton.addEventListener("click", () => save(false));
        versionButton.addEventListener("click", () => save(true));
    } catch (error) {
        console.error(error);

        ready = false;
        saveBlocked = true;
        updateControls();

        showMessage("Editor nicht verfügbar", error.message, true);
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initRecipeEditor);
} else {
    initRecipeEditor();
}
