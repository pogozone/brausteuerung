(() => {
    const component = document.querySelector("[data-recipe-editor]");
    if (!component) return;

    function fieldEntry(path, message, hint = false) {
        const parts = path.split(".");
        const editor = component.editor;
        const field = parts.length > 1 ? editor?.getEditor(path) : undefined;
        let ancestor = field;
        for (let index = parts.length - 1; !ancestor && index > 1; index--) {
            ancestor = editor?.getEditor(parts.slice(0, index).join("."));
        }
        const target = field?.container ||
            component.querySelector(`[data-schemapath="${CSS.escape(path)}"]`) ||
            ancestor?.container;
        const input = field?.ingredientSelect || field?.input ||
            target?.querySelector("select, input:not([type='hidden']), textarea");
        const labels = [];
        for (let index = 1; index < parts.length - 1; index++) {
            const label = {ingredients: "Zutat", steps: "Brauschritt", additions: "Zugabe"}[parts[index]];
            if (label && /^\d+$/.test(parts[index + 1])) {
                labels.push(`${label} ${Number(parts[index + 1]) + 1}`);
            }
        }
        if (field?.schema?.title) labels.push(field.schema.title);
        return {
            target,
            input,
            label: labels.join(" → "),
            message,
            hint,
            onSelect() {
                document.querySelector('[data-view="editor"]')?.click();
                const hierarchy = [];
                for (let current = ancestor; current; current = current.parent) hierarchy.unshift(current);
                for (const current of hierarchy) {
                    if (current.collapsed && current.toggle_button) current.toggle_button.click();
                }
            },
        };
    }

    component.showSaveError = (message, fieldPath, title = "Speichern fehlgeschlagen") => {
        FormErrors.showEntries([fieldPath ? fieldEntry(`root.${fieldPath}`, message) : {message}], {title});
    };

    component.showPlausibility = (result) => {
        const title = result.valid ? "Keine Plausibilitätsfehler gefunden" : "Plausibilitätsprüfung";
        FormErrors.showEntries([
            ...result.errors.map(item => fieldEntry(item.path, `Fehler: ${item.message}`)),
            ...result.warnings.map(item => fieldEntry(item.path, `Hinweis: ${item.message}`, true)),
            ...(!result.errors.length && !result.warnings.length
                ? [{message: "Das Rezept wurde geprüft."}] : []),
        ], {title});
    };
})();
