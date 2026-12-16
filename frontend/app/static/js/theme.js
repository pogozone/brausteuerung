// Apply the last selection before styles load, then reconcile with the role API.
(() => {
    const root = document.documentElement;
    const valid = new Set(root.dataset.themes.split(" "));
    const prefix = "brew.design.v1:" + root.dataset.themeUrl;
    const chatKey = "brausteuerung.brauknecht.chat.v1";
    const read = key => {
        try { return localStorage.getItem(key); } catch { return null; }
    };
    const remember = (key, value) => {
        try {
            if (value) localStorage.setItem(key, value);
            else localStorage.removeItem(key);
        } catch { /* The current page also works with storage disabled. */ }
    };
    const chat = () => {
        try { return JSON.parse(read(chatKey)) || {}; } catch { return {}; }
    };
    const safe = value => valid.has(value) ? value : null;
    let standard = safe(read(prefix)) || "bernstein";
    let assigned = safe(read(prefix + ":role"));
    let preview = null;
    let selector, info, label;

    function render() {
        const value = preview || assigned || standard;
        root.dataset.theme = value;
        if (!selector) return;
        selector.value = standard;
        const name = Array.from(selector.options).find(o => o.value === value).text;
        label.textContent = (preview ? "Vorschau · " : "") + name;
        info.textContent = preview ? "Vorschau für diese Seite" :
            assigned ? "Die Systemrolle bestimmt das aktuelle Design." :
            "Gilt für alle Rollen ohne eigenes Design.";
    }

    function sync(roles, state) {
        const selected = roles.find(r => r.id === state.roleId) || roles.find(r => r.active);
        const next = state.roleEnabled === false ? null : safe(selected?.theme);
        if (next !== assigned) {
            assigned = next;
            remember(prefix + ":role", assigned);
            render();
        }
    }

    async function refresh() {
        try {
            const response = await fetch(root.dataset.themeUrl, {cache: "no-store"});
            if (response.ok) sync((await response.json()).roles, chat());
        } catch { /* Retain the last working appearance when offline. */ }
    }

    window.BrewTheme = {sync};
    render();
    document.addEventListener("DOMContentLoaded", () => {
        selector = document.querySelector("#default-design");
        label = document.querySelector("[data-theme-name]");
        info = document.querySelector("[data-theme-info]");
        render();
        selector.addEventListener("change", () => {
            standard = safe(selector.value) || "bernstein";
            remember(prefix, standard);
            preview = null;
            render();
        });
        const menu = selector.closest("details");
        document.addEventListener("click", event => {
            if (!menu.contains(event.target)) menu.open = false;
        });
        menu.addEventListener("keydown", event => {
            if (event.key === "Escape") {
                menu.open = false;
                menu.querySelector("summary").focus();
            }
        });
        document.querySelectorAll(".design-picker input").forEach(input => {
            input.addEventListener("click", () => {
                preview = safe(input.value) || standard;
                render();
            });
        });
        document.querySelector("[data-stop-preview]")?.addEventListener("click", () => {
            preview = null;
            render();
        });
        if (!document.querySelector("[data-brauknecht]")) refresh();
    });
    window.addEventListener("pageshow", event => {
        if (event.persisted) {
            standard = safe(read(prefix)) || "bernstein";
            preview = null;
            render();
            refresh();
        }
    });
    window.addEventListener("storage", event => {
        if (event.key === prefix) {
            standard = safe(event.newValue) || "bernstein";
            render();
        }
        if (event.key === prefix + ":role" && !document.querySelector("[data-brauknecht]")) {
            assigned = safe(event.newValue);
            render();
        }
    });
})();
