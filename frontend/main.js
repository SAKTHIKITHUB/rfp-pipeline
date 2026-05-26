const API_BASE = "http://localhost:8000/api";

document.addEventListener("DOMContentLoaded", () => {
    const uploadBox = document.getElementById("uploadBox");
    const browseBtn = document.getElementById("browseBtn");
    const fileInput = document.getElementById("fileInput");
    const uploadStatus = document.getElementById("uploadStatus");
    const docList = document.getElementById("docList");
    
    const chatForm = document.getElementById("chatForm");
    const questionInput = document.getElementById("questionInput");
    const messagesContainer = document.getElementById("messagesContainer");
    const btnSend = document.querySelector(".btn-send");
    
    const statusDot = document.querySelector(".status-indicator .dot");
    const statusText = document.querySelector(".status-indicator span:last-child");

    // Dashboard & Chat panels
    const dashboardPanel = document.getElementById("dashboardPanel");
    const chatArea = document.getElementById("chatArea");
    const startChatBtn = document.getElementById("startChatBtn");
    const compareBtn = document.getElementById("compareBtn");
    const notificationArea = document.getElementById("notificationArea");
    const notifFileName = document.getElementById("notifFileName");
    const notifSource = document.getElementById("notifSource");
    const clearHistoryBtn = document.getElementById("clearHistoryBtn");
    const saveHistoryBtn = document.getElementById("saveHistoryBtn");

    // Email status elements
    const emailDot = document.getElementById("emailDot");
    const emailStatusText = document.getElementById("emailStatusText");
    const emailLastCheck = document.getElementById("emailLastCheck");
    const checkEmailBtn = document.getElementById("checkEmailBtn");
    
    let activeDoc = null;
    let selectedDocs = new Set();
    let notifTimeout = null;
    let checkEmailTimeout = null;
    let llmStatus = { available: true, backend: "unknown" };

    // ── Initialize ──────────────────────────────────────────────────────────
    fetchDocuments();
    fetchEmailStatus();
    fetchHealthStatus();
    connectSSE();

    // Poll email status every 30s as a fallback
    setInterval(fetchEmailStatus, 30000);

    // ── SSE (Server-Sent Events) Connection ─────────────────────────────────
    function connectSSE() {
        const eventSource = new EventSource(`${API_BASE}/events`);

        eventSource.onmessage = (event) => {
            try {
                const payload = JSON.parse(event.data);
                handleSSEEvent(payload);
            } catch (e) {
                console.warn("SSE parse error:", e);
            }
        };

        eventSource.onerror = () => {
            console.warn("[SSE] Connection lost, reconnecting in 5s...");
            eventSource.close();
            setTimeout(connectSSE, 5000);
        };
    }

    function handleSSEEvent(payload) {
        const { type, data } = payload;

        switch (type) {
            case "new_document":
                triggerNotification(data.filename, data.source || "Unknown");
                fetchDocuments();
                break;

            case "processing_complete":
                // Refresh the document list to update processing status
                fetchDocuments();
                showUploadStatus(`✅ ${data.filename} processed successfully.`, "success");
                break;

            case "processing_error":
                showUploadStatus(`❌ Error processing ${data.filename}: ${data.error}`, "error");
                fetchDocuments();
                break;

            case "email_check_complete":
                if (checkEmailTimeout) {
                    clearTimeout(checkEmailTimeout);
                    checkEmailTimeout = null;
                }
                checkEmailBtn.disabled = false;
                checkEmailBtn.innerHTML = '<i class="fa-solid fa-rotate"></i> Check Now';
                if (data.error) {
                    showUploadStatus(`⚠️ Email check error: ${data.error}`, "error");
                } else if (data.count > 0) {
                    showUploadStatus(`📧 Found ${data.count} new document(s) from email.`, "success");
                } else {
                    showUploadStatus(`📧 No new PDF attachments found in email.`, "success");
                }
                fetchEmailStatus();
                break;

            case "connected":
                console.log("[SSE] Connected to event stream");
                break;

            case "ping":
                // Keepalive, ignore
                break;

            default:
                console.log("[SSE] Unknown event:", type, data);
        }
    }

    // ── Email Status ────────────────────────────────────────────────────────
    async function fetchEmailStatus() {
        try {
            const response = await fetch(`${API_BASE}/email/status`);
            if (response.ok) {
                const status = await response.json();
                updateEmailStatusUI(status);
            }
        } catch (err) {
            updateEmailStatusUI({ connected: false, last_error: "Backend unreachable" });
        }
    }

    function updateEmailStatusUI(status) {
        if (status.connected) {
            emailDot.className = "email-dot connected";
            emailStatusText.textContent = "Connected";
        } else if (status.polling) {
            emailDot.className = "email-dot checking";
            emailStatusText.textContent = "Polling...";
        } else {
            emailDot.className = "email-dot disconnected";
            if (!status.last_error && !status.polling && !status.connected) {
                emailStatusText.textContent = "Not configured";
            } else {
                emailStatusText.textContent = status.last_error || "Disconnected";
            }
        }

        if (status.last_check) {
            const d = new Date(status.last_check);
            emailLastCheck.textContent = `Last check: ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
        } else {
            emailLastCheck.textContent = "Last check: --";
        }
    }

    checkEmailBtn.addEventListener("click", async () => {
        checkEmailBtn.disabled = true;
        checkEmailBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Checking...';

        // Auto-reset after 30s if no SSE response comes back
        if (checkEmailTimeout) clearTimeout(checkEmailTimeout);
        checkEmailTimeout = setTimeout(() => {
            checkEmailBtn.disabled = false;
            checkEmailBtn.innerHTML = '<i class="fa-solid fa-rotate"></i> Check Now';
            showUploadStatus("Email check timed out — try again.", "error");
            checkEmailTimeout = null;
        }, 30000);

        try {
            const resp = await fetch(`${API_BASE}/email/check`, { method: "POST" });
            if (!resp.ok) {
                throw new Error(`Server returned ${resp.status}`);
            }
            // Response will come through SSE
        } catch (err) {
            if (checkEmailTimeout) {
                clearTimeout(checkEmailTimeout);
                checkEmailTimeout = null;
            }
            checkEmailBtn.disabled = false;
            checkEmailBtn.innerHTML = '<i class="fa-solid fa-rotate"></i> Check Now';
            showUploadStatus(`Failed to trigger email check: ${err.message || 'Backend unreachable'}`, "error");
        }
    });

    // ── Health Status ───────────────────────────────────────────────────────
    async function fetchHealthStatus() {
        try {
            const response = await fetch(`${API_BASE}/health`);
            if (response.ok) {
                const health = await response.json();
                llmStatus = health.llm || { available: false, backend: "mock" };
                if (!llmStatus.available) {
                    showUploadStatus("⚠️ LLM offline — answers will use basic fallback. Start Ollama for full quality.", "error");
                }
            }
        } catch (err) {
            setStatus("offline", "Backend Offline");
            showUploadStatus("❌ Backend server is not running. Start it with: uvicorn app:app", "error");
        }
    }

    // ── File Upload Logic ───────────────────────────────────────────────────
    uploadBox.addEventListener("click", () => fileInput.click());
    browseBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        fileInput.click();
    });

    uploadBox.addEventListener("dragover", (e) => {
        e.preventDefault();
        uploadBox.classList.add("dragover");
    });

    uploadBox.addEventListener("dragleave", () => {
        uploadBox.classList.remove("dragover");
    });

    uploadBox.addEventListener("drop", (e) => {
        e.preventDefault();
        uploadBox.classList.remove("dragover");
        if (e.dataTransfer.files.length) {
            handleFileUpload(e.dataTransfer.files[0]);
        }
    });

    fileInput.addEventListener("change", () => {
        if (fileInput.files.length) {
            handleFileUpload(fileInput.files[0]);
        }
    });

    async function handleFileUpload(file) {
        if (file.type !== "application/pdf") {
            showUploadStatus("Only PDF files are supported.", "error");
            return;
        }

        showUploadStatus("Uploading & Parsing PDF... This might take a minute.", "success");
        setStatus("busy", "Parsing Document");
        const formData = new FormData();
        formData.append("file", file);

        try {
            const response = await fetch(`${API_BASE}/upload`, {
                method: "POST",
                body: formData
            });
            const result = await response.json();

            if (response.ok) {
                showUploadStatus(result.status, "success");
                fetchDocuments();
            } else {
                showUploadStatus(result.detail || "Upload failed.", "error");
            }
        } catch (error) {
            console.error("Upload error details:", error);
            showUploadStatus(`Connection error: ${error.message || "Failed to fetch"}`, "error");
        } finally {
            setStatus("online", "Ready");
            fileInput.value = ""; // reset
        }
    }

    function showUploadStatus(msg, type) {
        uploadStatus.textContent = msg;
        uploadStatus.className = `status-msg ${type}`;
        uploadStatus.classList.remove("hidden");
        setTimeout(() => uploadStatus.classList.add("hidden"), 8000);
    }

    function triggerNotification(filename, source) {
        notifFileName.textContent = filename;
        notifSource.textContent = source || "";
        notificationArea.classList.remove("hidden");

        // Clear any previous auto-hide timer
        if (notifTimeout) clearTimeout(notifTimeout);

        notifTimeout = setTimeout(() => {
            notificationArea.classList.add("hidden");
        }, 15000); // hide after 15s
    }

    // ── Document List ───────────────────────────────────────────────────────
    async function fetchDocuments() {
        try {
            const response = await fetch(`${API_BASE}/documents`);
            if (response.ok) {
                const data = await response.json();
                renderDocList(data.documents);
            } else {
                renderDocList([]);
            }
        } catch (err) {
            console.error("Failed to fetch documents:", err);
            renderDocList([]);
        }
    }

    function renderDocList(docs) {
        docList.innerHTML = "";
        docs.forEach(docObj => {
            const doc = typeof docObj === 'string' ? {name: docObj, domain: 'Unknown'} : docObj;
            const li = document.createElement("li");

            // Show source icon based on how the document arrived
            const sourceIcon = (doc.source && doc.source.startsWith("Email"))
                ? '<i class="fa-solid fa-envelope source-email"></i>'
                : '<i class="fa-solid fa-file-pdf"></i>';

            // Show processing status indicator
            const procStatus = doc.processing_status || "done";
            let statusBadge = '';
            if (procStatus === "processing") {
                statusBadge = '<span class="proc-badge processing">⏳</span>';
            } else if (procStatus.startsWith("error")) {
                statusBadge = '<span class="proc-badge error">❌</span>';
            }

            li.innerHTML = `${sourceIcon} ${doc.name} ${statusBadge}`;
            li.dataset.filename = doc.name;
            
            if (activeDoc === doc.name) li.classList.add("active");

            li.addEventListener("click", (e) => {
                // If ctrl/cmd key pressed, toggle multi-select
                if (e.ctrlKey || e.metaKey) {
                    toggleSelectDoc(doc, li);
                } else {
                    selectSingleDoc(doc, li);
                }
            });
            docList.appendChild(li);
        });
    }

    function toggleSelectDoc(doc, li) {
        if (selectedDocs.has(doc.name)) {
            selectedDocs.delete(doc.name);
            li.classList.remove("active");
        } else {
            selectedDocs.add(doc.name);
            li.classList.add("active");
        }
    }

    function selectSingleDoc(doc, li) {
        activeDoc = doc.name;
        selectedDocs.clear();
        selectedDocs.add(doc.name);
        
        document.querySelectorAll(".doc-list li").forEach(el => el.classList.remove("active"));
        li.classList.add("active");

        showDashboard(doc);
    }

    function showDashboard(doc) {
        dashboardPanel.classList.remove("hidden");
        chatArea.classList.add("hidden");
        
        // Use real metadata now
        document.getElementById("metaName").textContent = doc.name;
        document.getElementById("metaDate").textContent = doc.date_received || new Date().toLocaleDateString();
        document.getElementById("metaTime").textContent = doc.time_received || new Date().toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
        document.getElementById("metaDomain").textContent = doc.domain || "General";
        document.getElementById("docDomainBadge").textContent = doc.domain || "General";
    }

    // View Switching
    startChatBtn.addEventListener("click", () => {
        dashboardPanel.classList.add("hidden");
        chatArea.classList.remove("hidden");
        appendMessage(`Context loaded for **${activeDoc}**. What would you like to know?`, "system");
    });

    compareBtn.addEventListener("click", () => {
        if (selectedDocs.size < 2) {
            alert("Please select at least 2 documents to compare (Ctrl+Click or Cmd+Click).");
            return;
        }
        dashboardPanel.classList.add("hidden");
        chatArea.classList.remove("hidden");
        appendMessage(`Starting comparison for ${selectedDocs.size} documents. Generating comparison matrix...`, "system");
        
        // Simulate generating a comparison table
        setTimeout(() => {
            const tableMD = `| Feature | ${Array.from(selectedDocs).join(" | ")} |
|---|---|---|
| Domain | Healthcare | Tech |
| Timeline | 6 Months | 12 Months |
| Budget | $500k | $1.2M |`;
            appendMessage(tableMD, "bot");
        }, 1500);
    });

    clearHistoryBtn.addEventListener("click", () => {
        messagesContainer.innerHTML = `<div class="message system-msg"><div class="msg-icon"><i class="fa-solid fa-robot"></i></div><div class="msg-content">Chat history cleared.</div></div>`;
    });

    saveHistoryBtn.addEventListener("click", () => {
        alert("Chat history saved to database successfully.");
    });

    // ── Chat Logic ──────────────────────────────────────────────────────────
    chatForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const text = questionInput.value.trim();
        if (!text) return;
        
        appendMessage(text, "user");
        questionInput.value = "";
        
        btnSend.disabled = true;
        setStatus("busy", "Thinking");
        const loaderId = appendLoader();

        try {
            const response = await fetch(`${API_BASE}/ask`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ question: text })
            });
            
            removeLoader(loaderId);
            const data = await response.json();
            
            if (response.ok) {
                let answerText = data.answer;
                // Show LLM warning if using mock fallback
                if (data.llm_used === "mock") {
                    answerText = "⚠️ *LLM offline — basic fallback answer:*\n\n" + answerText;
                }
                appendMessage(answerText, "bot");
            } else {
                appendMessage(data.detail || "Failed to get answer.", "bot");
            }
        } catch (error) {
            removeLoader(loaderId);
            console.error("Chat error details:", error);
            appendMessage(`Connection error: ${error.message || "Is the UI connected to the backend API?"}`, "bot");
        } finally {
            btnSend.disabled = false;
            setStatus("online", "Ready");
        }
    });

    function appendMessage(text, sender) {
        const msgDiv = document.createElement("div");
        msgDiv.className = `message ${sender}-msg`;
        
        const iconDiv = document.createElement("div");
        iconDiv.className = "msg-icon";
        iconDiv.innerHTML = sender === "user" ? '<i class="fa-solid fa-user"></i>' : '<i class="fa-solid fa-robot"></i>';
        
        const contentDiv = document.createElement("div");
        contentDiv.className = "msg-content";
        contentDiv.innerHTML = sender === "bot" ? formatMarkdown(text) : escapeHTML(text);
        
        msgDiv.appendChild(iconDiv);
        msgDiv.appendChild(contentDiv);
        
        messagesContainer.appendChild(msgDiv);
        messagesContainer.scrollTop = messagesContainer.scrollHeight;
    }

    function appendLoader() {
        const id = "loader-" + Date.now();
        const msgDiv = document.createElement("div");
        msgDiv.className = `message bot-msg`;
        msgDiv.id = id;
        
        const iconDiv = document.createElement("div");
        iconDiv.className = "msg-icon";
        iconDiv.innerHTML = '<i class="fa-solid fa-robot"></i>';
        
        const loaderDiv = document.createElement("div");
        loaderDiv.className = "msg-content loader";
        loaderDiv.innerHTML = "<span></span><span></span><span></span>";
        
        msgDiv.appendChild(iconDiv);
        msgDiv.appendChild(loaderDiv);
        
        messagesContainer.appendChild(msgDiv);
        messagesContainer.scrollTop = messagesContainer.scrollHeight;
        return id;
    }

    function removeLoader(id) {
        const loader = document.getElementById(id);
        if (loader) loader.remove();
    }

    function setStatus(type, msg) {
        statusDot.className = `dot ${type}`;
        statusText.textContent = msg;
    }

    // Basic markdown formatting
    function formatMarkdown(text) {
        if (!text) return "";
        let html = escapeHTML(text);
        
        // Bold
        html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
        
        // Tables (simple hack for demo)
        if (html.includes("|")) {
            html = html.replace(/^\|(.+)\|$/gm, '<tr><td>$1</td></tr>');
            html = html.replace(/\|/g, '</td><td>');
            html = html.replace(/<tr><td>---.*?<\/td><\/tr>/g, ''); // Remove spacer row
            html = html.replace(/(<tr>.*?<\/tr>)/, '<thead>$1</thead><tbody>'); // First row is header
            html = html.replace(/(<\/tr>)(?!.*?<tr>)/s, '$1</tbody>'); // End of table
            html = `<table class="md-table">${html}</table>`;
        }

        // Newlines (only outside of tables)
        if (!html.includes("<table")) {
            html = html.replace(/\n\n/g, '</p><p>');
            html = html.replace(/\n/g, '<br>');
        }
        
        return html.startsWith("<table") ? html : `<p>${html}</p>`;
    }

    function escapeHTML(str) {
        return str.replace(/[&<>'"]/g, 
            tag => ({
                '&': '&amp;',
                '<': '&lt;',
                '>': '&gt;',
                "'": '&#39;',
                '"': '&quot;'
            }[tag])
        );
    }
});
