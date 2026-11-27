(() => {
    const component = document.querySelector("[data-brauknecht]");
    if (!component) return;

    const storageKey = "brausteuerung.brauknecht.chat.v1";
    const form = component.querySelector("[data-form]");
    const input = component.querySelector("[data-input]");
    const send = component.querySelector("[data-send]");
    const archive = component.querySelector("[data-archive]");
    const summarize = component.querySelector("[data-summarize]");
    const messages = component.querySelector("[data-messages]");
    const error = component.querySelector("[data-error]");
    const status = component.querySelector("[data-status]");

    function newChat() {
        return {
            conversationId: crypto.randomUUID(),
            history: [],
            lastRequest: null,
            lastResponse: "",
            draft: "",
            partial: null,
        };
    }

    let state;

    try {
        const saved = localStorage.getItem(storageKey);
        state = saved ? JSON.parse(saved) : newChat();

        if (!state.conversationId || !Array.isArray(state.history)) {
            throw new Error("Ungültiger gespeicherter Chat.");
        }
    } catch {
        error.textContent = "Der lokale Chat konnte nicht geladen werden.";
        error.classList.remove("hidden");
        send.disabled = true;
        return;
    }

    let busy = false;

    function persist() {
        localStorage.setItem(storageKey, JSON.stringify(state));
    }

    function showError(message) {
        error.textContent = message;
        error.classList.remove("hidden");
    }

    function updateControls() {
        send.disabled = busy;
        input.disabled = busy;

        summarize.disabled = (
            busy ||
            !state.history.length ||
            Boolean(state.partial)
        );

        archive.disabled = (
            busy ||
            !state.lastRequest ||
            !state.lastResponse ||
            Boolean(state.partial)
        );
    }

    function addMessage(label, content, isUser) {
        const article = document.createElement("article");
        article.className = isUser
            ? "ml-6 rounded-xl bg-emerald-50 p-4 text-slate-900"
            : "mr-6 rounded-xl bg-slate-100 p-4 text-slate-900";

        const heading = document.createElement("h3");
        heading.className = "mb-2 text-sm font-semibold";
        heading.textContent = label;

        const text = document.createElement("div");
        text.className = "whitespace-pre-wrap break-words";
        text.textContent = content;

        article.append(heading, text);
        messages.append(article);
        return text;
    }

    function render() {
        messages.replaceChildren();

        if (!state.history.length && !state.partial) {
            const empty = document.createElement("p");
            empty.className = "text-sm text-slate-500";
            empty.textContent = "Was möchtest du brauen?";
            messages.append(empty);
        }

        for (const message of state.history) {
            addMessage(
                message.role === "user" ? "Du" : "Brauknecht",
                message.content,
                message.role === "user",
            );
        }

        if (state.partial) {
            addMessage("Du", state.partial.question, true);
            addMessage(
                "Brauknecht – nicht abgeschlossen",
                state.partial.answer || "Keine vollständige Antwort vorhanden.",
                false,
            );
        }

        messages.scrollTop = messages.scrollHeight;
    }

    async function readStream(response, onRequest, onText) {
        if (!response.body) {
            throw new Error("Der Antwortstream ist nicht verfügbar.");
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let eventName = "";
        let eventData = [];

        function processEvent() {
            if (!eventData.length) {
                eventName = "";
                return false;
            }

            const name = eventName;
            const raw = eventData.join("\n");
            eventName = "";
            eventData = [];

            if (raw === "[DONE]") return true;

            const chunk = JSON.parse(raw);

            if (name === "request") {
                onRequest(chunk.messages);
                return false;
            }

            if (chunk.error) {
                throw new Error(
                    typeof chunk.error === "string"
                        ? chunk.error
                        : chunk.error.message || "Die KI-Anfrage ist fehlgeschlagen."
                );
            }

            const content = chunk.choices?.[0]?.delta?.content;
            if (typeof content === "string") onText(content);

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
                        if (processEvent()) return;
                    } else if (line.startsWith("event:")) {
                        eventName = line.slice(6).trim();
                    } else if (line.startsWith("data:")) {
                        eventData.push(line.slice(5).replace(/^ /, ""));
                    }
                }

                if (done) {
                    throw new Error("Der Antwortstream wurde nicht vollständig beendet.");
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

    input.value = state.draft;
    render();
    updateControls();

    if (state.partial) {
        status.textContent =
            "Die letzte Anfrage wurde nicht abgeschlossen. Bitte erneut senden.";
    }

    input.addEventListener("input", () => {
        state.draft = input.value;

        try {
            persist();
        } catch {
            showError("Der Entwurf konnte nicht im Browser gespeichert werden.");
        }
    });

        summarize.addEventListener("click", () => {
        if (summarize.disabled) return;

        if (input.value.trim()) {
            showError(
                "Bitte sende deine eingegebene Nachricht zuerst ab " +
                "oder leere das Eingabefeld."
            );
            input.focus();
            return;
        }

        input.value = [
            "Fasse das bisher besprochene Rezept vollständig zusammen.",
            "",
            "Verwende den zuletzt vereinbarten Stand:",
            "- Berücksichtige spätere Korrekturen.",
            "- Lasse verworfene Alternativen weg.",
            "- Erfinde keine fehlenden Angaben oder Mengen.",
            "- Kennzeichne offene oder widersprüchliche Angaben ausdrücklich.",
            "",
            "Gliedere die Zusammenfassung in:",
            "1. Rezeptname und Bierstil",
            "2. Bekannte Mengen und Zielwerte",
            "3. Sämtliche Zutaten mit Mengen und Einheiten",
            "4. Brauschritte in ihrer Reihenfolge, einschließlich Temperaturen,",
            "   Dauer und Zuordnung der Zutatenzugaben",
            "5. Gärung und Reifung",
            "6. Offene Angaben",
            "",
            "Die Zusammenfassung muss ohne die vorherigen Chatnachrichten",
            "verständlich sein. Eine fehlende Ausschlagmenge ist zulässig.",
            "Antworte als lesbares Rezept, noch nicht als JSON.",
        ].join("\n");

        state.draft = input.value;

        try {
            persist();
        } catch {
            showError("Die Anfrage konnte nicht im Browser gespeichert werden.");
            return;
        }

        form.requestSubmit();
    });

    form.addEventListener("submit", async (event) => {
        event.preventDefault();

        const content = input.value.trim();
        if (!content || busy) return;

        error.classList.add("hidden");
        busy = true;
        updateControls();

        let transmittedMessages = null;
        let answer = "";

        try {
            state.draft = input.value;
            state.partial = { question: content, answer: "" };
            persist();

            render();
            const answerElement = messages.lastElementChild.lastElementChild;
            status.textContent = "Brauknecht antwortet …";

            const response = await fetch(component.dataset.url, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream",
                },
                body: JSON.stringify({
                    messages: [
                        ...state.history,
                        { role: "user", content },
                    ],
                }),
            });

            if (!response.ok) {
                const result = await response.json().catch(() => null);
                throw new Error(result?.error || `HTTP ${response.status}`);
            }

            await readStream(
                response,
                (requestMessages) => {
                    if (!Array.isArray(requestMessages)) {
                        throw new Error("Die übermittelten Nachrichten sind ungültig.");
                    }
                    transmittedMessages = requestMessages;
                },
                (fragment) => {
                    answer += fragment;
                    state.partial.answer = answer;
                    answerElement.textContent = answer;
                    persist();
                    messages.scrollTop = messages.scrollHeight;
                },
            );

            if (!transmittedMessages || !answer.trim()) {
                throw new Error("Request oder KI-Antwort ist unvollständig.");
            }

            state.history.push(
                { role: "user", content },
                { role: "assistant", content: answer },
            );
            state.lastRequest = transmittedMessages;
            state.lastResponse = answer;
            state.partial = null;
            state.draft = "";

            persist();
            input.value = "";
            render();
            status.textContent = "";
        } catch (exception) {
            showError(exception.message);
            status.textContent =
                "Nicht abgeschlossen. Deine Eingabe bleibt für erneutes Senden erhalten.";
        } finally {
            busy = false;
            updateControls();
            input.focus();
        }
    });

    archive.addEventListener("click", async () => {
        if (archive.disabled) return;

        error.classList.add("hidden");
        busy = true;
        updateControls();
        status.textContent = "Chat wird archiviert …";

        try {
            const response = await fetch(component.dataset.archiveUrl, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    conversation_id: state.conversationId,
                    messages: state.lastRequest,
                    last_response: state.lastResponse,
                }),
            });

            const result = await response.json().catch(() => null);

            if (!response.ok || !result?.archive_id) {
                throw new Error(result?.error || "Archivierung wurde nicht bestätigt.");
            }

            // Erst nach bestätigter Archivierung lokal entfernen.
            localStorage.removeItem(storageKey);
            state = newChat();
            input.value = "";
            render();

            status.textContent = "Chat archiviert. Du kannst einen neuen Chat beginnen.";
        } catch (exception) {
            showError(exception.message);
            status.textContent = "Der Chat bleibt erhalten.";
        } finally {
            busy = false;
            updateControls();
        }
    });
})();