(() => {
    const component = document.querySelector("[data-chat-comparison]");
    if (!component) return;

    const form = component.querySelector("[data-comparison-form]");
    const input = component.querySelector("[data-comparison-input]");
    const start = component.querySelector("[data-comparison-start]");
    const cancel = component.querySelector("[data-comparison-cancel]");
    const status = component.querySelector("[data-comparison-status]");

    let controller = null;

    function panel(name) {
        const root = component.querySelector(
            `[data-comparison-panel="${name}"]`
        );

        return {
            answer: root.querySelector("[data-panel-answer]"),
            status: root.querySelector("[data-panel-status]"),
            metrics: root.querySelector("[data-panel-metrics]"),
            error: root.querySelector("[data-panel-error]"),
            tools: root.querySelector("[data-panel-tools]"),
        };
    }

    const panels = {
        plain: panel("plain"),
        tools: panel("tools"),
    };

    function reset(view) {
        view.answer.textContent = "";
        view.status.textContent = "Anfrage läuft …";
        view.metrics.textContent = "";
        view.error.textContent = "";
        view.error.hidden = true;
        view.tools.textContent = "Keine Tool-Aufrufe.";
    }

    function errorMessage(result, fallback) {
        return (
            typeof result?.error === "string"
                ? result.error
                : result?.error?.message
        ) || fallback;
    }

    async function readStream(response, onEvent) {
        if (!response.body) {
            throw new Error("Der Antwortstream ist nicht verfügbar.");
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();

        let buffer = "";
        let eventName = "";
        let data = [];

        function dispatch() {
            const name = eventName;
            const raw = data.join("\n");

            eventName = "";
            data = [];

            if (!raw) return false;
            if (raw === "[DONE]") return true;

            onEvent(name, JSON.parse(raw));
            return false;
        }

        try {
            while (true) {
                const { value, done } = await reader.read();
                buffer += decoder.decode(value, { stream: !done });

                let newline;

                while ((newline = buffer.indexOf("\n")) !== -1) {
                    const line = buffer.slice(0, newline).replace(/\r$/, "");
                    buffer = buffer.slice(newline + 1);

                    if (line === "") {
                        if (dispatch()) return;
                    } else if (line.startsWith("event:")) {
                        eventName = line.slice(6).trim();
                    } else if (line.startsWith("data:")) {
                        data.push(line.slice(5).replace(/^ /, ""));
                    }
                }

                if (done) {
                    throw new Error("Die Antwort wurde nicht vollständig empfangen.");
                }
            }
        } finally {
            try {
                await reader.cancel();
            } finally {
                reader.releaseLock();
            }
        }
    }

    async function run(name, prompt, signal) {
        const view = panels[name];
        const started = performance.now();

        const result = {
            request: null,
            answer: "",
            events: [],
            completed: false,
        };

        let toolCount = 0;

        try {
            const response = await fetch(component.dataset.url, {
                method: "POST",
                signal,
                headers: {
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream",
                },
                body: JSON.stringify({
                    tools_enabled: name === "tools",
                    messages: [{ role: "user", content: prompt }],
                }),
            });

            if (!response.ok) {
                const body = await response.json().catch(() => null);

                throw new Error(
                    errorMessage(body, `HTTP ${response.status}`)
                );
            }

            await readStream(response, (event, chunk) => {
                if (event === "request") {
                    result.request = chunk.messages;
                    return;
                }

                if (event === "tool") {
                    result.events.push(chunk);

                    if (chunk.state === "started") {
                        toolCount += 1;
                        view.status.textContent =
                            `Tool wird ausgeführt: ${chunk.name}`;
                    } else {
                        view.status.textContent =
                            "Tool-Ergebnis empfangen. Antwort wird erstellt …";
                    }

                    view.tools.textContent = JSON.stringify(
                        result.events,
                        null,
                        2
                    );
                    return;
                }

                if (chunk.error) {
                    throw new Error(
                        errorMessage(chunk, "Die KI-Anfrage ist fehlgeschlagen.")
                    );
                }

                const content = chunk.choices?.[0]?.delta?.content;

                if (typeof content === "string") {
                    result.answer += content;
                    view.answer.textContent = result.answer;
                }
            });

            if (!result.request || !result.answer.trim()) {
                throw new Error("Ausgangsnachrichten oder Antwort fehlen.");
            }

            result.completed = true;
            view.status.textContent = "Abgeschlossen.";
        } catch (error) {
            view.status.textContent = error.name === "AbortError"
                ? "Abgebrochen."
                : "Fehlgeschlagen.";

            view.error.textContent = error.name === "AbortError"
                ? "Die Anfrage wurde abgebrochen. Vorhandener Text kann unvollständig sein."
                : error.message;

            view.error.hidden = false;
        } finally {
            const seconds = (performance.now() - started) / 1000;

            view.metrics.textContent =
                `${seconds.toFixed(1).replace(".", ",")} s Gesamtdauer`
                + ` · ${toolCount} Tool-Aufrufe`;
        }

        return result;
    }

    form.addEventListener("submit", async (event) => {
        event.preventDefault();

        const prompt = input.value.trim();
        if (!prompt || controller) return;

        controller = new AbortController();
        start.disabled = true;
        cancel.disabled = false;
        input.disabled = true;

        reset(panels.plain);
        reset(panels.tools);

        status.textContent = "Beide Varianten laufen parallel …";

        try {
            const [plain, tools] = await Promise.all([
                run("plain", prompt, controller.signal),
                run("tools", prompt, controller.signal),
            ]);

            const completed = [plain, tools].filter(
                (result) => result.completed
            ).length;

            if (plain.request && tools.request) {
                const sameContext = JSON.stringify(plain.request)
                    === JSON.stringify(tools.request);

                status.textContent = sameContext
                    ? `${completed} von 2 Antworten abgeschlossen. Ausgangsnachrichten identisch.`
                    : "Die Ausgangsnachrichten unterscheiden sich. Dieser Vergleich ist nicht gleichwertig.";
            } else {
                status.textContent =
                    `${completed} von 2 Antworten abgeschlossen.`;
            }
        } finally {
            controller = null;
            start.disabled = false;
            cancel.disabled = true;
            input.disabled = false;
        }
    });

    cancel.addEventListener("click", () => {
        controller?.abort();
    });
})();