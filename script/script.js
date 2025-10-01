const FHIR_GUI = (() => {
    // Globale Anwendungszustände 
    const state = {
        fhirServer: null,
        currentResource: null,
        searchParams: [],
        savedQueries: [],
        currentFilters: [],
        availableResources: []
    };

    // DOM-Elemente
    const dom = {
        resourceInput: document.getElementById('ressource-suchen'),
        feedback: document.getElementById("connection-feedback"),
        resourceList: document.getElementById('resource-list'),
        paramContainer: document.getElementById('surch-param-container'),
        queryDisplay: document.getElementById('url-generierung'),
        serverUrlInput: document.getElementById('fhir-server-url'),
        connectionFeedback: document.getElementById('connection-feedback'),
        whereBtn: document.getElementById('where-btn'),
        andBtn: document.getElementById('and-btn'),
        orBtn: document.getElementById('or-btn'),
        saveBtn: document.getElementById('query-speicherung'),
        resetBtn: document.getElementById('query-zurücksetzung'),
        executeBtn: document.getElementById('query-execute'),
        connectionStatus: document.getElementById('connectionStatus'),
        copyBtn: document.getElementById('copy-url'),
        testConnectionBtn: document.getElementById('test-connection')
    };

    // CSRF-Token aus Cookies holen
    const getCookie = (name) => {
        let cookieValue = null;
        if (document.cookie && document.cookie !== '') {
            const cookies = document.cookie.split(';');
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.startsWith(name + '=')) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    };

    // Initialisierung
    const init = () => {
        setupEventListeners();
        const storeUrl = sessionStorage.getItem("fhir_url");
        const storeUser = sessionStorage.getItem("username");
        const storePass = sessionStorage.getItem("password");

        if (storeUrl && storeUser && storePass) {
            state.fhirServer = storeUrl;
            testConnection();

            const fromServer = sessionStorage.getItem("server_restore_query");
            if (fromServer) {
                try {
                    const parsed = JSON.parse(fromServer);
                    sessionStorage.setItem("last_saved_query", JSON.stringify(parsed));
                    sessionStorage.removeItem("server_restore_query");
                } catch (e) {
                    console.warn("Fehler beim Wiederherstellen der Server-Abfrage", e);
                }
            }
        } else {
            showError("Keine URL wurde erkannt – Bitte versuchen Sie erneut");
        }

        const restore = sessionStorage.getItem("last_saved_query");
        if (restore) {
            try {
                const data = JSON.parse(restore);
                if (data.resource) {
                    state.currentResource = data.resource;
                    dom.resourceInput.value = data.resource;
                    loadResourceParameters(data.resource).then(() => {
                        if (Array.isArray(data.filters)) {
                            for (const filter of data.filters) {
                                addFilter(filter === data.filters[0] ? "WHERE" : "AND", filter);
                            }
                        }
                        dom.queryDisplay.textContent = data.url;
                    });
                }
            } catch (e) {
                console.warn("Restoration fehlgeschlagen", e);
            }
        }
    };

    // Fehlermeldung anzeigen
    const showError = (msg, element = null) => {
        const alertDiv = document.createElement('div');
        alertDiv.className = 'alert alert-danger fade show';
        alertDiv.innerHTML = `
            ${msg}
            <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
        `;

        if (element) {
            element.parentNode.insertBefore(alertDiv, element.nextSibling);
        } else if (dom.feedback) {
            dom.feedback.innerHTML = '';
            dom.feedback.appendChild(alertDiv);
        } else {
            console.warn(msg);
        }

        setTimeout(() => {
            alertDiv.classList.remove('show');
            setTimeout(() => alertDiv.remove(), 150);
        }, 5000);
    };

    // Erfolgsmeldung anzeigen
    const showSuccess = (msg, element = null) => {
        const alertDiv = document.createElement('div');
        alertDiv.className = 'alert alert-success fade show';
        alertDiv.innerHTML = `
            ${msg}
            <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
        `;

        if (element) {
            element.nextSibling?.remove();
            element.parentNode.insertBefore(alertDiv, element.nextSibling);
        } else if (dom.feedback) {
            dom.feedback.innerHTML = '';
            dom.feedback.appendChild(alertDiv);
        } else {
            console.log(msg);
        }

        setTimeout(() => {
            alertDiv.classList.remove('show');
            setTimeout(() => alertDiv.remove(), 150);
        }, 5000);
    };

    // Abfrage speichern
    const saveQuery = async () => {
        if (!state.fhirServer || !state.currentResource || getCurrentFilters().length === 0) {
            showError("Unvollständige Angaben zum Speichern", dom.saveBtn);
            return;
        }

        const fullUrl = dom.queryDisplay.textContent
            .replace('GET ', '')
            .replace('[base]', state.fhirServer);

        if (!fullUrl.startsWith('http')) {
            throw new Error("Ungültige URL: " + fullUrl);
        }

        const queryData = {
            server_url: state.fhirServer,
            resource_type: state.currentResource,
            query_parameters: getCurrentFilters(),
            full_url: fullUrl
        };

        try {
            showLoading("Abfrage wird gespeichert...", dom.saveBtn);
            const response = await fetch('/save_query/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCookie('csrftoken'),
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body: JSON.stringify(queryData)
            });

            const result = await response.json();
            if (result.status === 'success') {
                showSuccess("Abfrage erfolgreich gespeichert!", dom.saveBtn);
                resetQueryBuilder();
            } else {
                throw new Error(result.message);
            }
        } catch (error) {
            showError(`Fehler beim Speichern: ${error.message}`, dom.saveBtn);
        } finally {
            hideLoading();
        }
    };

    // Abfrage ausführen mit Paginierung
    const executeQuery = async () => {
        if (!state.fhirServer || !state.currentResource) {
            showError("Bitte Ressource wählen", dom.executeBtn);
            return;
        }

        const base = state.fhirServer.replace(/\/$/, '');
        let queryPath = dom.queryDisplay.textContent
            .replace("GET [base]/", "")
            .replace(/\?$/, "");

        // Entferne vorhandene _count Parameter
        queryPath = queryPath.replace(/&?_count=\d+/g, '');

        // Füge _count Parameter hinzu
        const separator = queryPath.includes('?') ? '&' : '?';
        queryPath += `${separator}_count=10000`;

        if (!queryPath.match(/^[A-Za-z]+(\?|$)/)) {
            showError("Ungültige FHIR-Ressource");
            return;
        }

        const initialUrl = `${base}/${queryPath}`;
   
        if (!initialUrl.startsWith(base) || /[\s<>]|\.\./.test(initialUrl)) {
            showError("Unsicherer Pfad");
            return;
        }

        try {
            showLoading("Abfrage läuft...");
            
            let allResults = [];
            let nextUrl = initialUrl;
            let totalResults = 0;
            let pageCount = 0;
            const maxPages = 50;

            while (nextUrl && pageCount < maxPages) {
                const controller = new AbortController();
                const timeout = setTimeout(() => controller.abort(), 30000);

                const response = await fetch(`/api/fhir-proxy/?url=${encodeURIComponent(nextUrl)}`, {
                    headers: {
                        'Accept': 'application/fhir+json',
                        'Authorization': `Basic ${btoa(sessionStorage.getItem("username") + ":" + sessionStorage.getItem("password"))}`
                    },
                    signal: controller.signal
                });

                clearTimeout(timeout);

                if (!response.ok) {
                    const error = await response.json().catch(() => ({}));
                    throw error.issue?.[0]?.details?.text || 
                          error.message || 
                          `HTTP error ${response.status}`;
                }

                const data = await response.json();
                
                if (data.entry) {
                    allResults = allResults.concat(data.entry);
                }
                
                if (data.total) {
                    totalResults = data.total;
                }
                
                nextUrl = null;
                if (data.link) {
                    const nextLink = data.link.find(l => l.relation === "next");
                    if (nextLink && nextLink.url) {
                        nextUrl = nextLink.url.replace(base, '');
                        nextUrl = `${base}${nextUrl}`;
                    }
                }
                
                pageCount++;
                
                if (dom.feedback) {
                    dom.feedback.innerHTML = 
                        `<div class="alert alert-info">Lade Seite ${pageCount}... ` + 
                        `${allResults.length} von ${totalResults || '?'} Ergebnissen</div>`;
                }
            }

            const completeBundle = {
                resourceType: "Bundle",
                type: "searchset",
                total: allResults.length,
                entry: allResults
            };

            if (allResults.length === 0) {
                showSuccess("Keine Ergebnisse gefunden");
            } else {
                showSuccess(`${allResults.length} Ergebnisse geladen`);
                await sendDataToErgebnisseite(completeBundle);
            }

        } catch (error) {
            const message = error.issue?.[0]?.details?.text || error.message || "Serverfehler";
            showError(message || "Unbekannter Fehler");
        } finally {
            hideLoading();
        }
    };

    // Daten zur Ergebnissseite senden
    const sendDataToErgebnisseite = async (jsonData) => {
        const form = document.createElement("form");
        form.method = "POST";
        form.action = "/ergebnisseite/";
        form.style.display = "none";

        const csrfToken = getCookie('csrftoken');
        const csrfInput = document.createElement("input");
        csrfInput.type = "hidden";
        csrfInput.name = "csrfmiddlewaretoken";
        csrfInput.value = csrfToken;
        form.appendChild(csrfInput);

        const dataInput = document.createElement("input");
        dataInput.type = "hidden";
        dataInput.name = "raw_json";
        dataInput.value = JSON.stringify(jsonData);
        form.appendChild(dataInput);

        const paramInput = document.createElement("input");
        paramInput.type = "hidden";
        paramInput.name = "parameters";
        paramInput.value = JSON.stringify({
            resource: state.currentResource,
            filters: getCurrentFilters(),
            url: dom.queryDisplay.textContent
        });
        form.appendChild(paramInput);

        document.body.appendChild(form);
        form.submit();
    };

    // Event Listener einrichten
    const setupEventListeners = () => {
        dom.testConnectionBtn?.addEventListener('click', testConnection);
        dom.resourceInput?.addEventListener('input', debounce(handleResourceSearch, 300));
        dom.whereBtn?.addEventListener('click', () => addFilter('WHERE'));
        dom.andBtn?.addEventListener('click', () => addFilter('AND'));
        dom.orBtn?.addEventListener('click', () => addFilter('OR'));
        dom.saveBtn?.addEventListener('click', saveQuery);
        dom.resetBtn?.addEventListener('click', resetQueryBuilder);
        dom.executeBtn?.addEventListener('click', executeQuery);
        dom.copyBtn?.addEventListener('click', copyToClipboard);
        dom.paramContainer?.addEventListener('input', updateQueryDisplay);

        document.addEventListener('click', (event) => {
            if (event.target.classList.contains('remove-condition')) {
                const filterItem = event.target.closest('.filter-item');
                if (filterItem) {
                    filterItem.remove();
                    updateQueryDisplay();
                }
            }
        });
    };

    // FHIR-Daten abrufen
    const fetchFhirData = async (path, method = 'GET', body = null) => {
        if (!state.fhirServer) throw new Error("Kein Server konfiguriert");

        const fullUrl = `${state.fhirServer}${path}`;
        const response = await fetch(`/api/fhir-proxy/?url=${encodeURIComponent(fullUrl)}`, {
            method,
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCookie('csrftoken')
            },
            body: body ? JSON.stringify(body) : null
        });

        if (!response.ok) {
            const errorData = await response.json().catch(() => ({}));
            throw new Error(errorData.error || `FHIR-Fehler: ${response.status}`);
        }
        return await response.json();
    };

    // Verbindung testen
    const testConnection = async () => {
        const url = sessionStorage.getItem("fhir_url");
        const username = sessionStorage.getItem("username");
        const password = sessionStorage.getItem("password");

        if (!url || !username || !password) {
            showError("Keine Anmeldedaten gefunden - bitte erneut anmelden");
            return;
        }

        try {
            showLoading("Verbindung wird hergestellt");

            state.fhirServer = url;

            const metadataUrl = `${url}/metadata?_summary=true`;
            const proxyUrl = `/api/fhir-proxy/?url=${encodeURIComponent(metadataUrl)}`;

            const response = await fetch(proxyUrl, {
                headers: {
                    "Authorization": "Basic " + btoa(username + ":" + password),
                    "Accept": "application/fhir+json"
                }
            });

            if (!response.ok) throw new Error(`HTTP-Fehler! Status: ${response.status}`);

            const data = await response.json();

            if (!data.resourceType || data.resourceType !== "CapabilityStatement") {
                throw new Error("Ungültige Antwort vom Server");
            }

            document.getElementById("statusText").textContent = "Verbunden";
            document.getElementById("connectionStatus").classList.remove("bg-danger");
            document.getElementById("connectionStatus").classList.add("bg-success");
            showSuccess("Verbindung erfolgreich!");

            dom.resourceInput.disabled = false;
            dom.resourceInput.focus();

            if (data.rest && data.rest[0].resource) {
                state.availableResources = data.rest[0].resource.map(r => r.type);
            }

        } catch (error) {
            state.fhirServer = null;
            document.getElementById("statusText").textContent = "Nicht verbunden";
            document.getElementById("connectionStatus").classList.remove("bg-success");
            document.getElementById("connectionStatus").classList.add("bg-danger");
            showError(`Fehler bei der Verbindung: ${error.message}`);
        } finally {
            hideLoading();
        }
    };

    // Ressourcensuche
    const handleResourceSearch = (e) => {
        if (!state.fhirServer || !state.availableResources) return;
        const term = e.target.value.trim().toLowerCase();
        if (term.length < 2) return (dom.resourceList.innerHTML = "");
        const filtered = state.availableResources.filter(r => r.toLowerCase().includes(term));
        displayResources(filtered);
    };

    // Ressourcen anzeigen
    const displayResources = (resources) => {
        dom.resourceList.innerHTML = resources.map(r => `
                <button type="button" class="list-group-item list-group-item-action resource-item">${r}</button>
            `).join('');
        document.querySelectorAll('.resource-item').forEach(item => {
            item.addEventListener('click', async (e) => {
                state.currentResource = e.target.textContent;
                dom.resourceInput.value = state.currentResource;
                dom.resourceList.innerHTML = '';
                showSuccess(`Ressource "${state.currentResource}" ausgewählt`, dom.resourceInput);
                await loadResourceParameters(state.currentResource);
                saveLastQueryToSession();
            });
        });

        dom.resourceList.style.display = 'block';
    };

    // Ressourcenparameter laden
    const loadResourceParameters = async (resourceType) => {
        try {
            const response = await fetchFhirData(`/StructureDefinition/${resourceType}`);
            const params = response.snapshot?.element?.map(el => el.path)
                .filter(p => p.startsWith(resourceType + '.'))
                .map(p => p.replace(resourceType + '.', '')) || [];
            state.searchParams = [...new Set(params)];
        } catch (err) {
            console.error("Fehler beim Laden der Parameter:", err);
            showError("Fehler beim Laden der Parameter");
        }
    };

    // Filter hinzufügen
    const addFilter = (operator) => {
        if (!state.currentResource) return showError("Bitte zuerst Ressource wählen");
        if (operator !== 'WHERE' && state.currentFilters.length === 0) return showError("Erst WHERE hinzufügen");

        const filterId = `filter-${Date.now()}`;
        const filterHTML = `
                <div id="${filterId}" class="filter-item border p-2 rounded mb-2 bg-light">
                    <div class="d-flex align-items-center gap-2">
                        <span class="badge bg-${getOperatorColor(operator)}">${operator}</span>
                        <select class="form-select field-select">
                            <option value="">-- Parameter --</option>
                            ${state.searchParams.map(p => `<option value="${p}">${p}</option>`).join('')}
                        </select>
                        <select class="form-select operator-select">
                            <option value="=">=</option>
                            <option value="!=">!=</option>
                            <option value=">">></option>
                            <option value="<"><</option>
                            <option value="contains">enthält</option>
                        </select>
                        <input type="text" class="form-control value-input" placeholder="Wert">
                        <button class="btn btn-sm btn-outline-danger remove-condition">x</button>
                    </div>
                </div>`;

        dom.paramContainer.insertAdjacentHTML('beforeend', filterHTML);
        state.currentFilters.push({ id: filterId, operator });
        updateQueryDisplay();
        saveLastQueryToSession();
    };

    // Abfrageanzeige aktualisieren
    const updateQueryDisplay = () => {
        if (!state.currentResource) return;
        
        let query = `GET [base]/${state.currentResource}`;
        const params = [];
        const items = dom.paramContainer.querySelectorAll('.filter-item');

        items.forEach(item => {
            const field = item.querySelector('.field-select').value;
            const operator = item.querySelector('.operator-select').value;
            const value = item.querySelector('.value-input').value.trim();

            if (!field || !value) return;

            let fhirParam = field;
            let fhirValue = encodeURIComponent(value);

            if (field.includes('.')) {
                const [refField, targetField] = field.split('.');
                fhirParam = `${refField}.${targetField}`;
            } else {
                switch (operator) {
                    case '=':
                        if (field === 'name') {
                            fhirParam = 'name:exact';
                        } else if (field === 'birthdate') {
                            fhirParam = 'birthdate';
                            fhirValue = 'eq' + fhirValue;
                        }
                        break;
                    case '!=':
                        fhirParam = field + ':not';
                        break;
                    case '>':
                        fhirParam = field + '=gt';
                        break;
                    case '<':
                        fhirParam = field + '=lt';
                        break;
                    case 'contains':
                        fhirParam = field + ':contains';
                        break;
                    default:
                        fhirParam = field + operator;
                }
            }

            params.push(`${fhirParam}=${fhirValue}`);
        });

        if (params.length > 0) {
            query += `?${params.join('&')}`;
        } else {
            query += '?';
        }

        dom.queryDisplay.textContent = query;
        saveLastQueryToSession();
    };

    // Abfrage zurücksetzen
    const resetQueryBuilder = () => {
        state.currentResource = null;
        state.searchParams = [];
        state.currentFilters = [];
        dom.paramContainer.innerHTML = '';
        dom.queryDisplay.textContent = `GET [base]/`;
        dom.resourceInput.value = '';
        dom.resourceList.innerHTML = '';
        dom.resourceList.style.display = 'none';
    };

    // In Zwischenablage kopieren
    const copyToClipboard = () => {
        const text = dom.queryDisplay.textContent;
        navigator.clipboard.writeText(text)
            .then(() => {
                const originalText = dom.copyBtn.innerHTML;
                dom.copyBtn.innerHTML = '<i class="fas fa-check"></i> Kopiert!';
                setTimeout(() => {
                    dom.copyBtn.innerHTML = originalText;
                }, 2000);
            })
            .catch(() => showError("Kopieren fehlgeschlagen!", dom.queryDisplay));
    };

    // Operator-Farbe
    const getOperatorColor = (op) => ({ WHERE: 'dark', AND: 'primary', OR: 'info' }[op] || 'secondary');

    // Debounce-Funktion
    const debounce = (func, wait) => {
        let timeout;
        return (...args) => {
            clearTimeout(timeout);
            timeout = setTimeout(() => func.apply(this, args), wait);
        };
    };

    // Ladeanzeige
    const showLoading = (msg, element = null) => {
        const loader = document.createElement('div');
        loader.className = 'alert alert-info';
        loader.innerHTML = `
            <div class="spinner-border spinner-border-sm me-2"></div>
            ${msg}
        `;
        (element || dom.connectionFeedback).appendChild(loader);
    };

    // Ladeanzeige ausblenden
    const hideLoading = () => {
        document.querySelectorAll('.alert-info').forEach(el => el.remove());
    };

    // Aktuelle Filter
    const getCurrentFilters = () => {
        return Array.from(dom.paramContainer.querySelectorAll('.filter-item')).map(item => {
            return {
                field: item.querySelector('.field-select').value,
                operator: item.querySelector('.operator-select').value,
                value: item.querySelector('.value-input').value
            };
        });
    };

    // Letzte Abfrage speichern
    const saveLastQueryToSession = () => {
        const queryData = {
            resource: state.currentResource,
            filters: getCurrentFilters(),
            url: dom.queryDisplay?.textContent || ""
        };
        sessionStorage.setItem("last_saved_query", JSON.stringify(queryData));
    };

    return {
        init,
        state,
        saveLastQueryToSession,
        loadResourceParameters,
        addFilter
    };
})();

// Initialisierung beim Laden der Seite
document.addEventListener('DOMContentLoaded', () => {
    const loader = document.getElementById('pageLoader');
    const mainContent = document.querySelector('.main-content');
    if (loader) {
        loader.style.opacity = '0';
        setTimeout(() => {
            loader.style.display = 'none';
            if (mainContent) {
                mainContent.style.display = 'block';
                mainContent.style.opacity = '1';
            }
        }, 500);
    }

    FHIR_GUI.init();

    // Abfrage löschen
    document.querySelectorAll('.delete-query').forEach(btn => {
        btn.addEventListener('click', () => {
            const queryId = btn.getAttribute('data-query-id');
            const confirmBox = document.getElementById('deleteAlert');
            const confirmBtn = document.getElementById('confirmDeleteBtn');
            const queryLabel = document.getElementById('queryToDelete');

            if (confirmBox && confirmBtn && queryLabel) {
                queryLabel.textContent = `Abfrage ID: ${queryId}`;
                confirmBox.classList.remove('d-none');

                confirmBtn.onclick = function () {
                    fetch(`/delete_query/${queryId}/`, {
                        method: 'POST',
                        headers: {
                            'X-CSRFToken': getCookie('csrftoken'),
                            'Content-Type': 'application/json'
                        }
                    })
                        .then(res => res.json())
                        .then(data => {
                            if (data.status === 'success') {
                                window.location.reload();
                            } else {
                                alert('Fehlgeschlagen: ' + data.message);
                            }
                        })
                        .catch(error => alert('Fehler: ' + error));
                };
            }
        });
    });

    // Löschbestätigung ausblenden
    window.hideDeleteAlert = () => {
        const alertBox = document.getElementById('deleteAlert');
        if (alertBox) alertBox.classList.add('d-none');
    };
});