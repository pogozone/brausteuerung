(() => {
    const root = document.querySelector('[data-recipe-conversion]');
    const chat = document.querySelector('[data-brauknecht]');
    if (!root || !chat) return;

    const button = root.querySelector('[data-convert]');
    const status = root.querySelector('[data-conversion-status]');
    let busy = false;

    function report(step, message, failed = false, workflowId = null) {
        status.textContent = `${step}: ${message}`;
        status.setAttribute('role', failed ? 'alert' : 'status');
        status.className = failed
            ? 'rounded border border-red-300 bg-red-50 p-3 text-sm text-red-800'
            : 'text-sm text-slate-600';
        if (workflowId) console.info('Rezeptumwandlung', {workflowId, step,
            status: failed ? 'failed' : message.endsWith('…') ? 'started'
                : message.startsWith('abgebrochen') ? 'aborted' : 'success'});
    }

    function logTransfer(workflowId, outcome) {
        fetch(root.dataset.eventUrl, {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({workflow_id: workflowId, outcome})})
            .then(response => { if (!response.ok) console.warn('Übernahmeprotokoll fehlgeschlagen', workflowId); })
            .catch(() => console.warn('Übernahmeprotokoll nicht erreichbar', workflowId));
    }

    function currentChat() {
        if (chat.querySelector('[data-send]')?.disabled) {
            throw new Error('Eine Chat-Anfrage läuft oder der Chat ist nicht bereit.');
        }
        let saved;
        try {
            saved = JSON.parse(localStorage.getItem('brausteuerung.brauknecht.chat.v1') || 'null');
        } catch {
            throw new Error('Der Chatverlauf konnte nicht gelesen werden.');
        }
        if (!saved?.history?.length || saved.partial || saved.history.at(-1)?.role !== 'assistant') {
            throw new Error('Ein vollständig beantworteter Chat ist erforderlich.');
        }
        return structuredClone(saved);
    }

    function getEditor() {
        const editor = document.querySelector('[data-recipe-editor]');
        if (typeof editor?.importRecipe !== 'function' || typeof editor.hasUnsavedChanges !== 'function') {
            throw new Error('Der Rezepteditor ist nicht bereit.');
        }
        return editor;
    }

    function prompt() {
        return [
            'Fasse den zuletzt vereinbarten Rezeptstand vollständig und eigenständig lesbar zusammen.',
            'Berücksichtige sämtliche Korrekturen und Entscheidungen aus dem bisherigen Gespräch;',
            'verworfene Varianten gehören nicht in die Zusammenfassung.',
            'Nenne nur bekannte Zutaten, Mengen, Einheiten, Zielwerte und Prozessschritte.',
            'Kennzeichne fehlende oder widersprüchliche Angaben ausdrücklich; erfinde nichts.',
            'Gib ein lesbares Rezept mit allen für das Formular bekannten Angaben aus, kein JSON.'
        ].join(' ');
    }

    async function readSummary(stream, workflowId) {
        if (!stream.body) throw new Error('Zusammenfassung: Antwortstream fehlt.');
        const reader = stream.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '', event = '', lines = [], summary = '', complete = false, requests = 0;
        function process() {
            const raw = lines.join('\n');
            lines = [];
            if (!raw) { event = ''; return; }
            if (raw === '[DONE]') { complete = true; event = ''; return; }
            const value = JSON.parse(raw);
            if (event === 'request') {
                requests += 1;
                window.RecipeAiConsole?.add(`Zusammenfassung · ${workflowId}`, JSON.stringify(value, null, 2));
            } else if (event === 'usage') {
                window.RecipeAiConsole?.add(`Token · ${workflowId}`, JSON.stringify(value, null, 2));
            } else if (value.error) {
                throw new Error(value.error.message || 'Zusammenfassung fehlgeschlagen.');
            } else if (!event) {
                summary += value.choices?.[0]?.delta?.content || '';
            }
            event = '';
        }
        try {
            while (!complete) {
                const {value, done} = await reader.read();
                buffer += decoder.decode(value, {stream: !done});
                let newline;
                while ((newline = buffer.indexOf('\n')) !== -1) {
                    const line = buffer.slice(0, newline).replace(/\r$/, '');
                    buffer = buffer.slice(newline + 1);
                    if (!line) process();
                    else if (line.startsWith('event:')) event = line.slice(6).trim();
                    else if (line.startsWith('data:')) lines.push(line.slice(5).trimStart());
                }
                if (done && !complete) throw new Error('Zusammenfassung: unvollständiger KI-Stream.');
            }
        } finally {
            await reader.cancel();
            reader.releaseLock();
        }
        if (requests !== 1 || !summary.trim()) throw new Error('Zusammenfassung: unvollständige KI-Antwort.');
        return summary.trim();
    }

    async function summarize(snapshot, workflowId) {
        const response = await fetch(chat.dataset.url, {
            method: 'POST', headers: {'Content-Type': 'application/json', Accept: 'text/event-stream'},
            body: JSON.stringify({
                operation: 'summary', workflow_id: workflowId, rag_enabled: false,
                tools_enabled: false, selected_tools: [],
                role_enabled: snapshot.roleEnabled !== false,
                role_id: snapshot.roleId ?? null,
                messages: [...snapshot.history, {role: 'user', content: prompt()}],
            }),
        });
        if (!response.ok) {
            const error = await response.json().catch(() => ({}));
            throw new Error(error.error || `HTTP ${response.status}`);
        }
        return readSummary(response, workflowId);
    }

    async function convert(summary, snapshot, workflowId) {
        const response = await fetch(root.dataset.url, {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({summary, conversation_id: snapshot.conversationId,
                role_id: snapshot.roleId ?? null, role_enabled: snapshot.roleEnabled !== false,
                workflow_id: workflowId}),
        });
        const result = await response.json().catch(() => ({}));
        for (const request of result.requests || []) {
            window.RecipeAiConsole?.add(`Umwandlung · ${workflowId}`, JSON.stringify(request, null, 2));
        }
        if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
        if (!result.recipe || typeof result.recipe.name !== 'string' || !result.recipe.name.trim()) {
            throw new Error('Das Backend hat kein gültiges Rezept geliefert.');
        }
        return {recipe: result.recipe, warnings: result.warnings || []};
    }

    button.addEventListener('click', async () => {
        if (busy) return;
        let step = 'Vorbereitung';
        const workflowId = crypto.randomUUID();
        let closeBusy;
        try {
            const snapshot = currentChat();
            const editor = getEditor();
            busy = true;
            button.disabled = true;
            closeBusy = window.BrewBusy?.show('Rezept wird zusammengefasst und umgewandelt …');
            step = 'Zusammenfassung';
            report(step, 'KI fasst das Gespräch zusammen …', false, workflowId);
            const summary = await summarize(snapshot, workflowId);
            report(step, 'abgeschlossen.', false, workflowId);
            step = 'Umwandlung';
            report(step, 'Rezeptdaten werden erstellt und geprüft …', false, workflowId);
            const {recipe, warnings} = await convert(summary, snapshot, workflowId);
            report(step, 'abgeschlossen.', false, workflowId);
            step = 'Übernahme';
            if (editor.hasUnsavedChanges() && !window.confirm(
                'Der aktuelle Editorinhalt wird ersetzt. Rezept übernehmen?'
            )) {
                report(step, 'abgebrochen. Der Editor blieb unverändert.', false, workflowId);
                logTransfer(workflowId, 'cancelled');
                return;
            }
            editor.importRecipe(recipe);
            document.querySelector('[data-view="split"]')?.click();
            report(step, ['Im Editor übernommen. Bitte prüfen und manuell speichern.',
                          ...warnings].join(' '), false, workflowId);
            logTransfer(workflowId, 'accepted');
        } catch (error) {
            report(step, error.message || 'Vorgang fehlgeschlagen. Erneut versuchen.', true, workflowId);
        } finally {
            closeBusy?.();
            busy = false;
            button.disabled = false;
        }
    });
})();
