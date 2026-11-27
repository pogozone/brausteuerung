const workspace = document.getElementById("develop-workspace");
const container = workspace.querySelector("#develop-panels");
const panels = workspace.querySelectorAll("[data-panel]");
const buttons = workspace.querySelectorAll("[data-view]");

// Die bisherige Dreispaltenansicht entfernen.
container.classList.remove("xl:grid-cols-3");

function setView(view) {
    panels.forEach((panel) => {
        const visible = view === "split"
            ? ["chat", "editor"].includes(panel.dataset.panel)
            : panel.dataset.panel === view;

        panel.classList.toggle("hidden", !visible);
    });

    container.classList.toggle("lg:grid-cols-2", view === "split");

    buttons.forEach((button) => {
        button.setAttribute(
            "aria-pressed",
            String(button.dataset.view === view),
        );
    });
}

buttons.forEach((button) => {
    button.addEventListener("click", () => {
        setView(button.dataset.view);
    });
});

setView("split");