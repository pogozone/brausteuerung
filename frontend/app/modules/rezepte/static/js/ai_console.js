// Zeigt neue KI-Requests sofort als Text in der Rezeptkonsole an.
(() => {
    const root = document.querySelector("[data-ai-console]");
    if (!root) return;

    const output = root.querySelector("[data-console-output]");

    function add(label, value) {
        // Hängt einen Request an, ohne seinen Inhalt als HTML auszuführen.
        const entry = document.createElement("div");
        entry.className = "mb-3 border-b border-slate-700 pb-2";
        const title = document.createElement("div");
        title.className = "text-amber-300";
        title.textContent = `${new Date().toLocaleTimeString("de-DE")} · ${label}`;
        const body = document.createElement("pre");
        body.className = "whitespace-pre-wrap break-words";
        body.textContent = value;
        entry.append(title, body);
        output.append(entry);
        output.scrollTop = output.scrollHeight;
    }

    async function sampling(profile, roleId = null) {
        // Liest die aktuell gespeicherten Werte vor der Rezeptumwandlung.
        const response = await fetch(root.dataset.samplingUrl + (roleId === null ? "" : `?role_id=${roleId}`));
        if (!response.ok) throw new Error("Sampling-Einstellungen nicht verfügbar.");
        const data = await response.json();
        return { ...data.profiles[profile], role_system: data.role_system };
    }

    window.RecipeAiConsole = {add, sampling};
})();
