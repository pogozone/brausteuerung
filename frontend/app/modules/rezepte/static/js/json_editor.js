async function initRecipeEditor() {
    const component = document.querySelector("[data-recipe-editor]");
    if (!component) return;

    const fields = component.querySelector("[data-editor-fields]");
    const mode = component.querySelector("[data-editor-mode]");
    const status = component.querySelector("[data-editor-status]");
    const newButton = component.querySelector("[data-editor-new]");
    const saveButton = component.querySelector("[data-editor-save]");
    const versionButton = component.querySelector("[data-editor-save-version]");
    const checkButton = component.querySelector("[data-editor-check]");
    const previewButton = component.querySelector("[data-editor-preview]");
    const output = component.querySelector("[data-editor-output]");
    const loader = document.querySelector("[data-recipe-load]");

    let recipeId = null;
    let versionNumber = null;
    let ready = false;
    let saveBlocked = false;
    let saving = false;
    let checking = false;
    let original = {};
    let baseline = {};

    function showMessage(title, message, isError = false) {
        status.textContent = `${title}: ${message}`;
        status.setAttribute("role", isError ? "alert" : "status");
        status.classList.toggle("recipe-editor-error", isError);
    }

    function updateControls() {
        const blocked = !ready || saving || saveBlocked;

        newButton.disabled = !ready || saving || checking;
        saveButton.disabled = blocked;
        versionButton.disabled = blocked || recipeId === null;
        checkButton.hidden = recipeId === null;
        checkButton.disabled = blocked || checking;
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
        if (definitions.addition?.properties?.ingredient_position) {
            definitions.addition.properties.ingredient_position.title = "Zutat";
            definitions.addition.properties.ingredient_position.description =
                "Zutat aus der Zutatenliste auswählen.";
        }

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

    function savedDraft(data, response) {
        const draft = {...data};
        delete draft.base_version_number;
        if (typeof response.version_name === "string" && response.version_name.trim()) {
            draft.version_name = response.version_name;
        }
        return draft;
    }

    function draftSchema(schema) {
        for (const definition of [schema, ...Object.values(schema.definitions)]) {
            delete definition.required;
            definition.defaultProperties = Object.keys(definition.properties);
            for (const [name, property] of Object.entries(definition.properties)) {
                if (property.enum) {
                    const suggestions = document.createElement("datalist");
                    suggestions.id = `recipe-options-${name}`;
                    property.enum.forEach((value, index) => {
                        const option = document.createElement("option");
                        option.value = value;
                        option.label = property.options?.enum_titles?.[index] || value;
                        suggestions.append(option);
                    });
                    component.append(suggestions);
                    property.options = {
                        ...property.options,
                        inputAttributes: {...property.options?.inputAttributes, list: suggestions.id},
                    };
                    delete property.enum;
                    delete property.options?.enum_titles;
                }
                if (property.type === "integer") property.type = "string";
                for (const key of ["default", "minLength", "maxLength", "minimum", "pattern", "not"]) {
                    delete property[key];
                }
            }
        }
        schema.required = ["name"];
        return schema;
    }

    function useDraft(editor, recipe, schema) {
        original = structuredClone(recipe);
        editor.setValue(withEditableFields(recipe, schema));
        baseline = structuredClone(editor.getValue());
    }

    function withEditableFields(recipe, schema) {
        // JSON Editor otherwise drops absent optional properties on setValue().
        // Only the editor gets placeholders; collectDraft restores unchanged originals.
        function fill(value, definition) {
            if (definition.$ref) {
                const name = definition.$ref.split("/").at(-1);
                return fill(value, schema.definitions[name]);
            }
            if (definition.type === "array") {
                return (Array.isArray(value) ? value : []).map(item => fill(item, definition.items));
            }
            if (definition.type === "object" && definition.properties) {
                const result = value && typeof value === "object" && !Array.isArray(value)
                    ? {...value} : {};
                for (const [key, property] of Object.entries(definition.properties)) {
                    result[key] = fill(result[key], property);
                }
                return result;
            }
            return value === undefined || value === null ? "" : value;
        }
        return fill(recipe, schema);
    }

    function collectDraft(editor) {
        function restore(value, initial, source) {
            if (JSON.stringify(value) === JSON.stringify(initial)) return source;
            if (Array.isArray(value)) {
                const before = Array.isArray(initial) ? initial : [];
                const rows = Array.isArray(source) ? source : [];
                const used = new Set();
                return value.map((row, index) => {
                    const same = candidate => !used.has(candidate) &&
                        JSON.stringify(before[candidate]) === JSON.stringify(row);
                    const matchingIndex = same(index) ? index : before.findIndex((_, candidate) => same(candidate));
                    const previousIndex = matchingIndex >= 0 ? matchingIndex : index;
                    if (used.has(previousIndex)) return row;
                    used.add(previousIndex);
                    return restore(row, before[previousIndex], rows[previousIndex]) ?? row;
                });
            }
            if (value && typeof value === "object") {
                const result = {...source};
                for (const [key, item] of Object.entries(value)) {
                    const preserved = restore(item, initial?.[key], source?.[key]);
                    if (preserved === undefined) delete result[key];
                    else result[key] = preserved;
                }
                return result;
            }
            return value;
        }

        return restore(editor.getValue(), baseline, original);
    }

    function configurePositions(editor) {
        editor.on("addRow", (row) => {
            const field = row.editors?.position;
            if (!field) return;
            const positions = (row.parent?.rows || []).map(item => Number(item.editors?.position?.getValue()));
            const max = Math.max(0, ...positions.filter(Number.isSafeInteger));
            if (max < Number.MAX_SAFE_INTEGER) field.setValue(String(max + 1));
        });
    }

    function configureIngredientSelectors(editor) {
        // The persisted value is still ingredient_position; only its editor control changes.
        function refresh() {
            const ingredients = (editor.getValue().ingredients || [])
                .filter(item => item && item.position !== undefined && item.position !== null &&
                    String(item.position).trim() !== "")
                .map(item => ({
                    value: String(item.position),
                    label: `${item.name?.trim() || "Unbenannte Zutat"}` +
                        `${item.unit ? ` (${item.unit})` : ""}`,
                }));
            for (const step of editor.getEditor("root.steps")?.rows || []) {
                for (const row of step.editors?.additions?.rows || []) {
                    const field = row.editors?.ingredient_position;
                    if (!field?.input || !field.container) continue;
                    let select = field.ingredientSelect;
                    if (!select || !select.isConnected) {
                        select = document.createElement("select");
                        select.className = field.input.className;
                        select.id = `${field.input.id || field.path.replace(/[^a-z0-9_-]/gi, "-")}-select`;
                        const label = [...field.container.querySelectorAll("label")]
                            .find(item => item.htmlFor === field.input.id);
                        if (label) label.htmlFor = select.id;
                        else select.setAttribute("aria-label", "Zutat auswählen");
                        field.input.insertAdjacentElement("afterend", select);
                        field.input.style.display = "none";
                        field.input.setAttribute("aria-hidden", "true");
                        field.input.tabIndex = -1;
                        field.ingredientSelect = select;
                        select.addEventListener("change", () => field.setValue(select.value));
                    }
                    const value = String(field.getValue() ?? "");
                    const options = [{value: "", label: "Bitte Zutat wählen"}, ...ingredients];
                    if (value && !ingredients.some(item => item.value === value)) {
                        options.push({value, label: `Nicht mehr vorhandene Zutat (Position ${value})`});
                    }
                    const signature = JSON.stringify(options);
                    if (select.dataset.options !== signature) {
                        select.replaceChildren(...options.map(item => {
                            const option = document.createElement("option");
                            option.value = item.value;
                            option.textContent = item.label;
                            return option;
                        }));
                        select.dataset.options = signature;
                    }
                    select.value = value;
                    select.disabled = field.input.disabled;
                }
            }
        }
        editor.on("change", () => queueMicrotask(refresh));
        editor.on("addRow", () => queueMicrotask(refresh));
        refresh();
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

        const schema = configureLayout(draftSchema(await schemaResponse.json()));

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
            component.hasUnsavedChanges = () => ready && (
                recipeId !== null ||
                JSON.stringify(collectDraft(editor)) !== JSON.stringify(original)
            );
            configurePositions(editor);
            configureIngredientSelectors(editor);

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

                useDraft(editor, recipe, schema);
                if ((editor.getValue().steps || []).length !== (recipe.steps || []).length) {
                    editor.getEditor("root.steps")?.setValue(withEditableFields(recipe, schema).steps);
                    baseline = structuredClone(editor.getValue());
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
                baseline = structuredClone(editor.getValue());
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

                useDraft(editor, result.recipe, schema);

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
            output.textContent = JSON.stringify(collectDraft(editor), null, 2);
            output.hidden = false;
        });

        checkButton.addEventListener("click", async () => {
            if (recipeId === null || saving || checking) return;
            const checkedRecipeId = recipeId;
            const body = JSON.stringify(collectDraft(editor));
            checking = true;
            updateControls();
            try {
                const response = await fetch(recipeUrl(component.dataset.checkUrl), {
                    method: "POST",
                    headers: {"Content-Type": "application/json"},
                    body,
                });
                const result = await response.json();
                if (!response.ok) throw new Error(errorMessage(result, "Rezeptprüfung fehlgeschlagen."));
                if (recipeId !== checkedRecipeId || body !== JSON.stringify(collectDraft(editor))) {
                    showMessage("Rezept geändert", "Bitte die aktuellen Eingaben erneut prüfen.");
                    return;
                }
                component.showPlausibility(result);
            } catch (error) {
                component.showSaveError?.(error.message, null, "Rezeptprüfung fehlgeschlagen");
            } finally {
                checking = false;
                updateControls();
            }
        });

        async function save(asNewVersion) {
            if (!ready || saving || saveBlocked) return;
            if (asNewVersion && recipeId === null) return;

            const data = {...collectDraft(editor)};

            if (typeof data.name !== "string" || !data.name.trim()) {
                showMessage(
                    "Rezeptname fehlt",
                    "Bitte gib einen Namen für das Rezept ein.",
                    true
                );
                return;
            }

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

                useDraft(editor, savedDraft(data, result), schema);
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

        newButton.addEventListener("click", () => {
            if (!ready || saving || checking) return;
            if (JSON.stringify(editor.getValue()) !== JSON.stringify(baseline)
                && !window.confirm("Ungespeicherte Änderungen verwerfen und ein neues Rezept beginnen?")) {
                return;
            }

            window.FormErrors?.clear();
            useDraft(editor, {name: ""}, schema);
            recipeId = null;
            versionNumber = null;
            saveBlocked = false;
            delete component.dataset.recipeId;
            output.textContent = "";
            output.hidden = true;
            updateControls();
            showMessage("Neues Rezept", "Formular geleert. Jetzt einen Namen eingeben und das Rezept anlegen.");
        });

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
