(() => {
    const component = document.querySelector("[data-brauknecht]");
    if (!component) return;

    const storageKey = "brausteuerung.brauknecht.chat.v1";
    const find = (name) => component.querySelector(`[data-${name}]`);

    const form = find("form");
    const input = find("input");
    const send = find("send");
    const archive = find("archive");
    const discard = find("discard");
    const discardDialog = find("discard-dialog");
    const toolsEnabled = find("tools-enabled");
    const roleEnabled = find("role-enabled");
    const refreshRecipes = find("refresh-recipes");
    const toolChecks = [...component.querySelectorAll("[data-tool-select]")];
    const recipeToolNames = toolChecks.map(item => item.value);
    const roleSystem = find("role-system");
    const ragEnabled = find("rag-enabled");
    const ragMatches = find("rag-matches");
    const messages = find("messages");
    const error = find("error");
    const status = find("status");
    const toolEvents = find("tool-events");
    const toolsEmpty = find("tools-empty");

    function newChat(toolsActive = true) {
        return {
            conversationId: crypto.randomUUID(),
            toolsEnabled: toolsActive,
            selectedTools: [...recipeToolNames],
            roleEnabled: true,
            ragEnabled: true,
            selectedVersions: [],
            candidates: [],
            roleId: null,
            history: [],
            lastRequest: null,
            lastResponse: "",
            lastTools: [],
            runs: [],
            draft: "",
            partial: null,
        };
    }

    function showError(message) {
        error.textContent = message;
        error.classList.remove("hidden");
    }

    let state;
    let busy = false;
    let rolesReady = false;
    let designRoles = [];
    let activeRoleId = null;

    try {
        const saved = localStorage.getItem(storageKey);
        state = saved ? JSON.parse(saved) : newChat();

        if (!state.conversationId || !Array.isArray(state.history)) {
            throw new Error("Ungültiger gespeicherter Chat.");
        }

        state.toolsEnabled = state.toolsEnabled === true;
        state.selectedTools = Array.isArray(state.selectedTools)
            ? state.selectedTools.filter(name => recipeToolNames.includes(name))
            : [...recipeToolNames];
        state.roleId = Number.isInteger(state.roleId) ? state.roleId : null;
        state.roleEnabled = state.roleEnabled !== false;
        state.ragEnabled = state.ragEnabled !== false;
        state.selectedVersions = Array.isArray(state.selectedVersions) ? state.selectedVersions : [];
        state.candidates = Array.isArray(state.candidates) ? state.candidates : [];
        state.lastTools = state.lastTools || [];
        state.runs = state.runs || [];
    } catch {
        showError("Der lokale Chat konnte nicht geladen werden.");
        send.disabled = true;
        return;
    }

    function persist() {
        localStorage.setItem(storageKey, JSON.stringify(state));
    }

    function updateControls() {
        send.disabled = busy || !rolesReady;
        input.disabled = busy;

        roleEnabled.checked = state.roleEnabled;
        roleEnabled.disabled = busy;
        ragEnabled.checked = state.ragEnabled;
        ragEnabled.disabled = busy;
        refreshRecipes.disabled = busy || !state.ragEnabled;
        toolsEnabled.checked = state.toolsEnabled;
        toolsEnabled.disabled = busy || !state.ragEnabled;
        toolChecks.forEach(item => {
            item.checked = state.selectedTools.includes(item.value);
            item.disabled = busy || !state.ragEnabled || !state.toolsEnabled;
        });
        roleSystem.value = state.roleId === null
            ? (activeRoleId === null ? "" : String(activeRoleId))
            : String(state.roleId);
        roleSystem.disabled = busy || !rolesReady || !state.roleEnabled;
        if (rolesReady) window.BrewTheme?.sync(designRoles, state);

        discard.disabled = busy || !(
            state.history.length || state.partial || state.draft || state.runs.length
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
            ? "ml-6 rounded-xl accent-soft p-4 text-slate-900"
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

    function renderMessages() {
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
                message.role === "user"
            );
        }

        let partialText = null;

        if (state.partial) {
            addMessage("Du", state.partial.question, true);
            partialText = addMessage(
                "Brauknecht",
                state.partial.answer || "",
                false
            );
        }

        messages.scrollTop = messages.scrollHeight;
        return partialText;
    }

    function renderTools() {
        toolEvents.replaceChildren();
        toolsEmpty.hidden = state.lastTools.length > 0;

        for (const event of state.lastTools) {
            const item = document.createElement("li");
            item.className = "rounded-lg border border-slate-200 bg-white p-3";

            const heading = document.createElement("p");
            heading.className = "text-sm font-semibold";
            heading.textContent = `${event.name} · ${
                event.state === "started" ? "Aufgerufen" : "Ergebnis"
            }`;

            const output = document.createElement("pre");
            output.className =
                "mt-2 max-h-60 overflow-auto whitespace-pre-wrap break-words text-xs";

            output.textContent = event.state === "started"
                ? event.arguments
                : JSON.stringify(event.result, null, 2);

            item.append(heading, output);
            toolEvents.append(item);
        }
    }

    function responseError(result, fallback) {
        return (
            typeof result?.error === "string"
                ? result.error
                : result?.error?.message
        ) || fallback;
    }

    async function readStream(response, onRequest, onText, onTool, onRag, onUsage) {
        if (!response.body) {
            throw new Error("Der Antwortstream ist nicht verfügbar.");
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let eventName = "";
        let eventData = [];

        function processEvent() {
            const name = eventName;
            const raw = eventData.join("\n");

            eventName = "";
            eventData = [];

            if (!raw) return false;
            if (raw === "[DONE]") return true;

            const chunk = JSON.parse(raw);

            if (name === "rag") {
                onRag(chunk);
            } else if (name === "usage") {
                onUsage(chunk);
            } else if (name === "request") {
                onRequest(chunk);
            } else if (name === "tool") {
                onTool(chunk);
            } else {
                if (chunk.error) {
                    throw new Error(
                        responseError(chunk, "Die KI-Anfrage ist fehlgeschlagen.")
                    );
                }

                const content = chunk.choices?.[0]?.delta?.content;
                if (typeof content === "string") onText(content);
            }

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

    input.value = state.draft || "";
    renderMessages();
    renderTools();
    updateControls();

    if (state.partial) {
        status.textContent =
            "Die letzte Anfrage ist unvollständig. Bitte erneut senden.";
    }

    async function loadRoles() {
        // Bietet die verfügbaren Rollen an und bewahrt die Chat-Auswahl.
        try {
            const response = await fetch(component.dataset.rolesUrl);
            if (!response.ok) throw new Error("Rollen konnten nicht geladen werden.");
            const data = await response.json();
            activeRoleId = data.roles.find(role => role.active)?.id ?? null;
            for (const role of data.roles) {
                const option = new Option(role.name + (role.active ? " (aktiv)" : ""), String(role.id));
                roleSystem.add(option);
            }
            if (state.roleId !== null && !data.roles.some(role => role.id === state.roleId)) {
                state.roleId = null;
                persist();
                showError("Die bisherige Rolle existiert nicht mehr. Die aktive Rolle ist ausgewählt.");
            }
            designRoles = data.roles;
            rolesReady = true;
            updateControls();
        } catch (exception) {
            showError(exception.message);
            rolesReady = false;
            updateControls();
        }
    }

    loadRoles();

    roleSystem.addEventListener("change", () => {
        // Speichert die Rollenwahl bis zum Abschluss dieses Chats.
        const previous = state.roleId;
        state.roleId = roleSystem.value ? Number(roleSystem.value) : null;
        try {
            persist();
            updateControls();
            error.classList.add("hidden");
        } catch {
            state.roleId = previous;
            roleSystem.value = previous === null ? "" : String(previous);
            showError("Die Rollenwahl konnte nicht gespeichert werden.");
        }
    });

    toolsEnabled.addEventListener("change", () => {
        state.toolsEnabled = toolsEnabled.checked;
        persist(); updateControls();
    });
    toolChecks.forEach(item => item.addEventListener("change", () => {
        state.selectedTools = toolChecks.filter(check => check.checked).map(check => check.value);
        persist(); updateControls();
    }));

    roleEnabled.addEventListener("change", () => {
        state.roleEnabled = roleEnabled.checked;
        persist(); updateControls();
    });
    ragEnabled.addEventListener("change", () => {
        state.ragEnabled = ragEnabled.checked;
        if (!state.ragEnabled) state.selectedVersions = [];
        persist(); renderCandidates(); updateControls();
    });

    function renderCandidates() {
        ragMatches.replaceChildren();
        if (!state.ragEnabled) {
            ragMatches.textContent = "Rezept-RAG ausgeschaltet.";
            return;
        }
        if (!state.candidates.length) {
            ragMatches.textContent = "Keine Treffer geladen. Aktualisiere die Liste vor dem Senden.";
            return;
        }
        for (const hit of state.candidates) {
            const label = document.createElement("label");
            label.className = "flex cursor-pointer items-center gap-3 py-1";
            const check = document.createElement("input");
            check.type = "checkbox";
            check.className = "ui-switch";
            check.checked = state.selectedVersions.includes(hit.version_id);
            check.disabled = busy;
            check.addEventListener("change", () => {
                state.selectedVersions = state.candidates.filter(item =>
                    ragMatches.querySelector(`[data-version-id="${item.version_id}"]`)?.checked
                ).map(item => item.version_id);
                persist();
            });
            check.dataset.versionId = hit.version_id;
            const link = document.createElement("a");
            link.href = `/rezepte/${hit.recipe_id}/`;
            link.className = "ml-2 underline";
            link.textContent = `${hit.name} · Version ${hit.version}`;
            label.append(check, link);
            ragMatches.append(label);
        }
    }

    refreshRecipes.addEventListener("click", async () => {
        try {
            const response = await fetch(component.dataset.recipesUrl, {
                method: "POST", headers: {"Content-Type": "application/json"},
                body: JSON.stringify({messages: [...state.history,
                    {role: "user", content: input.value.trim() || "Braurezept"}]})
            });
            const result = await response.json();
            if (!response.ok) throw new Error(responseError(result, "Rezeptsuche fehlgeschlagen."));
            state.candidates = result.matches;
            state.selectedVersions = state.selectedVersions.filter(id =>
                state.candidates.some(hit => hit.version_id === id));
            persist(); renderCandidates();
        } catch (exception) { showError(exception.message); }
    });
    renderCandidates();

    input.addEventListener("input", () => {
        state.draft = input.value;

        try {
            persist();
        } catch {
            showError("Der Entwurf konnte nicht im Browser gespeichert werden.");
        }
    });

    form.addEventListener("submit", async (event) => {
        event.preventDefault();

        const operation = "chat";
        const content = input.value.trim();
        if (!content || busy) return;

        error.classList.add("hidden");
        busy = true;
        const closeBusy = BrewBusy.show("Brauknecht erstellt eine Antwort …");

        let transmittedMessages = null;
        let answer = "";

        try {
            state.draft = input.value;
            state.partial = { question: content, answer: "" };
            state.lastTools = [];
            persist();

            updateControls();
            const answerElement = renderMessages();
            renderTools();
            status.textContent = "Brauknecht antwortet …";

            const response = await fetch(component.dataset.url, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream",
                },
                body: JSON.stringify({
                    conversation_id: state.conversationId,
                    tools_enabled: state.ragEnabled && state.toolsEnabled,
                    selected_tools: state.ragEnabled && state.toolsEnabled ? state.selectedTools : [],
                    selected_recipe_versions: state.ragEnabled ? state.selectedVersions : [],
                    role_enabled: state.roleEnabled,
                    operation,
                    role_id: state.roleId,
                    rag_enabled: state.ragEnabled,
                    messages: [
                        ...state.history,
                        { role: "user", content },
                    ],
                }),
            });

            if (!response.ok) {
                const result = await response.json().catch(() => null);
                throw new Error(
                    responseError(result, `HTTP ${response.status}`)
                );
            }

            ragMatches.replaceChildren();
            await readStream(
                response,
                (requestPayload) => {
                    RecipeAiConsole?.add(operation === "summary" ? "Zusammenfassung" : "Chat",
                        JSON.stringify(requestPayload, null, 2));
                    const requestMessages = requestPayload.payload?.messages;
                    if (!Array.isArray(requestMessages)) {
                        throw new Error("Die übertragenen Nachrichten sind ungültig.");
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
                (toolEvent) => {
                    state.lastTools.push(toolEvent);
                    persist();
                    renderTools();

                    status.textContent = toolEvent.state === "started"
                        ? `Tool wird ausgeführt: ${toolEvent.name}`
                        : "Tool-Ergebnis empfangen. Brauknecht antwortet …";
                },
                (result) => {
                    state.candidates = result.matches || [];
                    renderCandidates();
                },
                (usage) => RecipeAiConsole?.add("Tokenverbrauch (Anbieter)", JSON.stringify(usage, null, 2))
            );

            if (!transmittedMessages || !answer.trim()) {
                throw new Error("Request oder KI-Antwort ist unvollständig.");
            }

            // Protokoll erst bei vollständig abgeschlossener Antwort ergänzen.
            state.runs.push({
                messages: structuredClone(transmittedMessages),
                response: answer,
                events: structuredClone(state.lastTools),
            });

            state.history.push(
                { role: "user", content },
                { role: "assistant", content: answer }
            );

            state.lastRequest = transmittedMessages;
            state.lastResponse = answer;
            state.partial = null;
            state.draft = "";

            persist();

            input.value = "";
            renderMessages();
            status.textContent = "";
        } catch (exception) {
            showError(exception.message);
            status.textContent =
                "Nicht abgeschlossen. Deine Eingabe bleibt für erneutes Senden erhalten.";
        } finally {
            closeBusy();
            busy = false;
            updateControls();
            input.focus();
        }
    });

    discard.addEventListener("click", () => {
        // Bittet vor dem unwiederbringlichen Verwerfen des lokalen Verlaufs um Bestätigung.
        if (!discard.disabled) discardDialog.showModal();
    });

    find("discard-cancel").addEventListener("click", () => discardDialog.close());
    find("discard-confirm").addEventListener("click", () => {
        // Entfernt nur den aktuellen lokalen Chat und beginnt ohne Archivaufruf neu.
        if (busy) return;
        try {
            localStorage.removeItem(storageKey);
            state = newChat(state.toolsEnabled);
            input.value = "";
            state.candidates = []; state.selectedVersions = [];
            renderCandidates();
            error.classList.add("hidden");
            renderMessages();
            renderTools();
            updateControls();
            status.textContent = "Chat ohne Archivierung geschlossen.";
            discardDialog.close();
            input.focus();
        } catch {
            showError("Der lokale Chat konnte nicht entfernt werden.");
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
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({
                    conversation_id: state.conversationId,
                    tools_enabled: state.toolsEnabled,
                    messages: state.lastRequest,
                    last_response: state.lastResponse,
                    tool_runs: state.runs,
                }),
            });

            const result = await response.json().catch(() => null);

            if (!response.ok || !result?.archive_id) {
                throw new Error(
                    responseError(result, "Archivierung wurde nicht bestätigt.")
                );
            }

            // Nur leeren, wenn das Backend auch die Metadaten bestätigt.
            if (
                result.tools_enabled !== state.toolsEnabled ||
                result.tool_runs_count !== state.runs.length
            ) {
                throw new Error(
                    "Das Backend hat das Tool-Protokoll nicht vollständig bestätigt. "
                    + "Der lokale Chat bleibt erhalten."
                );
            }

            const toolsEnabled = state.toolsEnabled;

            localStorage.removeItem(storageKey);
            const selectedTools = state.selectedTools;
            state = newChat(toolsEnabled);
            state.selectedTools = selectedTools;
            input.value = "";

            renderMessages();
            renderTools();
            renderCandidates();

            status.textContent =
                "Chat einschließlich Modus und Tool-Protokoll archiviert.";
        } catch (exception) {
            showError(exception.message);
            status.textContent = "Der Chat bleibt erhalten.";
        } finally {
            busy = false;
            updateControls();
        }
    });
})();
