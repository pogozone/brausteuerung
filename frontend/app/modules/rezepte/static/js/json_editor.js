async function initRecipeEditor() {
    const component = document.querySelector("[data-recipe-editor]");
    if (!component) return;

    const fields = component.querySelector("[data-editor-fields]");
    const mode = component.querySelector("[data-editor-mode]");
    const status = component.querySelector("[data-editor-status]");
    const saveButton = component.querySelector("[data-editor-save]");
    const previewButton = component.querySelector("[data-editor-preview]");
    const output = component.querySelector("[data-editor-output]");

    const modal = component.querySelector("[data-editor-modal]");
    let recipeId = null;
    let saveBlocked = false;
    let saving = false;

    // Meldungen erscheinen direkt im Editor.
    if (modal) {
        if (modal.open) modal.close();
        modal.remove();
    }

    function showMessage(title, message, isError = false) {
        status.textContent = `${title}: ${message}`;
        status.setAttribute("role", isError ? "alert" : "status");
        status.classList.toggle("recipe-editor-error", isError);
    }

    function updateMode() {
        mode.textContent = recipeId === null
            ? "Neues Rezept"
            : `Rezept bearbeiten · ID ${recipeId}`;

        saveButton.textContent = recipeId === null
            ? "Rezept anlegen"
            : "Änderungen speichern";
    }

    /*
     * Das barebones-Theme besitzt keine eigene Spaltenberechnung.
     * Dieses lokale Theme ergänzt ein responsives 12-Spalten-Raster.
     */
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

        // Allgemeines, Beschreibung und kompakte Zielwerte.
        layout(schema, {
            name: 6,
            version_name: 6,
            description: 12,
            beer_style: 6,
            author_name: 6,
            change_note: 12,
            batch_volume_l: 4,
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

        // Keine seitlichen Tabs: Einträge als getrennte Karten anzeigen.
        const arrays = [
            schema.properties?.ingredients,
            schema.properties?.steps,
            definitions.step?.properties?.additions,
        ];

        for (const array of arrays) {
            if (!array) continue;

            delete array.format;
            array.options = {
                ...array.options,
                disable_array_delete_all_rows: true,
                disable_array_delete_last_row: true,
            };
        }

        return schema;
    }

    try {
        if (typeof window.JSONEditor !== "function") {
            throw new Error("Die Editor-Bibliothek wurde nicht geladen.");
        }

        saveButton.disabled = true;
        previewButton.disabled = true;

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

        editor.on("ready", () => {
            component.editor = editor;

            component.importRecipe = (recipe) => {
                if (saving || saveBlocked) {
                    throw new Error(
                        "Der Editor ist gerade für das Speichern gesperrt."
                    );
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

                editor.setValue(recipe);

                recipeId = null;
                saveBlocked = false;
                delete component.dataset.recipeId;

                output.textContent = "";
                output.hidden = true;

                updateMode();
                showMessage(
                    "Rezept übernommen",
                    "Bitte prüfe die Angaben und speichere das neue Rezept."
                );
            };

            saveButton.disabled = false;
            previewButton.disabled = false;
            updateMode();

            showMessage(
                "Editor bereit",
                "Rezept bearbeiten und anschließend speichern."
            );
        });

        previewButton.addEventListener("click", () => {
            output.textContent = JSON.stringify(editor.getValue(), null, 2);
            output.hidden = false;
        });

        saveButton.addEventListener("click", async () => {
            if (saving || saveBlocked) return;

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
            const url = creating
                ? component.dataset.saveUrl
                : component.dataset.updateUrl.replace(
                    /\/0\/?$/,
                    `/${recipeId}/`
                );

            saving = true;
            saveButton.disabled = true;
            showMessage("Speicherung", "Rezept wird gespeichert …");

            try {
                const response = await fetch(url, {
                    method: "POST",
                    headers: {"Content-Type": "application/json"},
                    body: JSON.stringify(data),
                });

                const result = await response.json().catch(() => null);

                if (!result) {
                    if (creating && response.ok) {
                        saveBlocked = true;
                    }

                    throw new Error(
                        "Das Backend hat keine gültige JSON-Antwort geliefert."
                    );
                }

                if (!response.ok) {
                    const message = typeof result.error === "string"
                        ? result.error
                        : result.error?.message;

                    throw new Error(
                        message || "Das Rezept konnte nicht gespeichert werden."
                    );
                }

                if (creating) {
                    const id = Number(result.recipe_id ?? result.id);

                    if (!Number.isSafeInteger(id) || id <= 0) {
                        saveBlocked = true;

                        throw new Error(
                            "Das Backend meldet Erfolg, liefert aber keine gültige "
                            + "Rezept-ID. Weiteres Speichern wurde gesperrt, "
                            + "um doppelte Rezepte zu vermeiden."
                        );
                    }

                    recipeId = id;
                    component.dataset.recipeId = String(id);
                    updateMode();
                }

                showMessage(
                    creating ? "Rezept angelegt" : "Änderungen gespeichert",
                    creating
                        ? "Weitere Speicherungen aktualisieren dieses Rezept."
                        : "Deine Änderungen wurden gespeichert."
                );
            } catch (error) {
                showMessage(
                    "Speichern nicht bestätigt",
                    error.message || "Bitte versuche es erneut.",
                    true
                );
            } finally {
                saving = false;
                saveButton.disabled = saveBlocked;
            }
        });
    } catch (error) {
        console.error(error);
        showMessage("Editor nicht verfügbar", error.message, true);
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initRecipeEditor);
} else {
    initRecipeEditor();
}