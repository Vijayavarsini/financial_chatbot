// ══════════════════════════════════════════════════════════════════════
// Financial Research Copilot — Professional Dashboard (script.js)
// ══════════════════════════════════════════════════════════════════════

// ── State ────────────────────────────────────────────────────────────
let currentSessionId = null;
let currentData = null;
let currentDocumentId = null;
let currentStockId = null;
let dashboardCharts = {};
let stockCharts = {};
let stockRenderToken = 0;
let scenarioBaseline = null;
let scenarioState = null;
let scenarioUpdateFrame = null;
let selectedStockFile = null;
const API_BASE = window.location.origin;

// ── Init ─────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
    currentSessionId = generateSessionId();
    const sid = document.getElementById('currentSessionId');
    if (sid) sid.value = currentSessionId;
    setupNav();
    setupTheme();
    setupUpload();
    setupChat();
    setupExport();
    setupMisc();
    configureChartDefaults();
});

function generateSessionId() {
    return 'sess_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
}

// ── Chart.js global config for dark theme ───────────────────────────
function configureChartDefaults() {
    const isDark = document.documentElement.getAttribute('data-theme') !== 'light';
    Chart.defaults.color = isDark ? '#94A3B8' : '#64748B';
    Chart.defaults.borderColor = isDark ? 'rgba(148,163,184,0.1)' : 'rgba(148,163,184,0.2)';
}

// ══════════════════════ NAVIGATION ══════════════════════════════════
function setupNav() {
    document.querySelectorAll('.nav-item[data-view]').forEach(item => {
        item.addEventListener('click', () => switchView(item.dataset.view));
    });
    document.getElementById('welcomeUploadBtn')?.addEventListener('click', () => switchView('upload'));
    document.getElementById('welcomeStockBtn')?.addEventListener('click', () => switchView('stock'));
    document.getElementById('topUploadBtn')?.addEventListener('click', () => switchView('upload'));
    document.getElementById('hamburger')?.addEventListener('click', () => {
        document.getElementById('sidebar').classList.toggle('open');
    });
}

function switchView(viewId) {
    // Update nav items
    document.querySelectorAll('.nav-item[data-view]').forEach(n => n.classList.remove('active'));
    document.querySelector(`.nav-item[data-view="${viewId}"]`)?.classList.add('active');
    // Update views
    document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
    document.getElementById(`view-${viewId}`)?.classList.add('active');
    // Update page title
    const titles = { dashboard: 'Dashboard', upload: 'Document Analysis', stock: 'Stock Analysis', chat: 'Chat Assistant', export: 'Export Reports' };
    document.getElementById('pageTitle').textContent = titles[viewId] || 'Dashboard';
    // Close mobile sidebar
    document.getElementById('sidebar').classList.remove('open');
}

function isViewActive(viewId) {
    return document.getElementById(`view-${viewId}`)?.classList.contains('active') === true;
}

// ══════════════════════ THEME ══════════════════════════════════════
function setupTheme() {
    const saved = localStorage.getItem('fincopilot-theme') || 'dark';
    document.documentElement.setAttribute('data-theme', saved);
    updateThemeIcons(saved);

    document.getElementById('themeToggle')?.addEventListener('click', toggleTheme);
    document.getElementById('themeToggleSidebar')?.addEventListener('click', toggleTheme);
}

function toggleTheme() {
    const current = document.documentElement.getAttribute('data-theme');
    const next = current === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('fincopilot-theme', next);
    updateThemeIcons(next);
    configureChartDefaults();
    // Re-render charts with new colors
    if (currentData && isViewActive('dashboard')) renderCharts(currentData);
}

function updateThemeIcons(theme) {
    const icon = theme === 'dark' ? 'fa-moon' : 'fa-sun';
    const alt = theme === 'dark' ? 'fa-sun' : 'fa-moon';
    [document.getElementById('themeIcon'), document.getElementById('themeIconSidebar')].forEach(el => {
        if (el) { el.classList.remove('fa-moon', 'fa-sun'); el.classList.add(icon); }
    });
}

// ══════════════════════ FILE UPLOAD ═══════════════════════════════
function setupUpload() {
    const b = (id, ev, fn) => { const el = document.getElementById(id); if (el) el.addEventListener(ev, fn); };

    b('analyzeBtn', 'click', analyzeText);
    b('inputText', 'keydown', e => { if (e.ctrlKey && e.key === 'Enter') analyzeText(); });

    // Doc upload zones
    setupDropZone('uploadArea', 'fileInput', file => {
        if (file.name.toLowerCase().endsWith('.csv')) {
            selectedStockFile = file;
            updateStockUploadUI(file.name);
            showToast(`Selected stock CSV: ${file.name}`, 'info');
        } else {
            uploadDocument(file);
        }
    });
    // Stock upload zones
    setupDropZone('stockUploadArea', 'stockFileInput', file => {
        selectedStockFile = file;
        updateStockUploadUI(file.name);
        showToast(`Stock CSV ready: ${file.name}`, 'info');
    });
    setupDropZone('stockUploadArea2', 'stockFileInput2', uploadStockFile);
}

function normalizeEnvelopeForDashboard(envelope) {
    if (!envelope || envelope.success === false) {
        return {
            summary: '',
            sentiment: { label: 'neutral', score: 0.5, emotions: {} },
            risk: { overall_severity: 'low', risk_score: 0, summary: '', flags: [] },
            signal: { stance: 'HOLD', score: 0, components: {} },
            rag_evidence: [],
            disclaimer: envelope?.disclaimer || 'Analysis temporarily unavailable.',
            combined_insight: null,
            confidence_value: 0,
            source: envelope?.source || 'error',
            confidence_badges: {},
            verification: { signal: 'LOW', support_ratio: 0, details: [] },
        };
    }

    const data = envelope?.data || {};
    const sentiment = data.sentiment || {};
    const risk = data.risk || {};
    const score = Number(sentiment.sentiment_score ?? 0);
    const score01 = Math.max(0, Math.min(1, (score + 1) / 2));

    const emotionsMap = sentiment.emotions || {};
    const emotionSignal = Math.max(-1, Math.min(1,
        (Number(emotionsMap.optimism || 0) + Number(emotionsMap.confidence || 0)) -
        (Number(emotionsMap.fear || 0) + Number(emotionsMap.uncertainty || 0) + Number(emotionsMap.caution || 0))
    ));
    const risk01 = Math.max(0, Math.min(1, Number(risk.risk_score ?? 0) / 100));
    const sentimentSigned = Math.max(-1, Math.min(1, score));
    const computedSignalScore = (0.45 * sentimentSigned) + (0.25 * emotionSignal) + (0.15 * 0) + (0.15 * (-risk01));
    const computedStance = computedSignalScore >= 0.2 ? 'BUY' : computedSignalScore <= -0.2 ? 'SELL' : 'HOLD';
    const signal = data.signal || {
        stance: computedStance,
        score: Number(computedSignalScore.toFixed(4)),
        components: {
            sentiment_label: String(sentiment.overall_sentiment || 'NEUTRAL').toLowerCase(),
            sentiment_score: Number(sentimentSigned.toFixed(4)),
            emotion_score: Number(emotionSignal.toFixed(4)),
            technical_signal: 'N/A',
            technical_score: 0,
            risk_score: Number((-risk01).toFixed(4)),
        },
    };

    return {
        summary: data.summary || '',
        sentiment: {
            label: String(sentiment.overall_sentiment || 'NEUTRAL').toLowerCase(),
            score: score01,
            emotions: sentiment.emotions || {},
        },
        risk: {
            overall_severity: String(risk.risk_level || 'LOW').toLowerCase(),
            risk_score: Math.max(0, Math.min(1, Number(risk.risk_score ?? 0) / 100)),
            summary: risk.risk_summary || '',
            flags: (risk.risk_flags || []).map(flag => ({
                severity: String(flag.severity || 'LOW').toLowerCase(),
                category: flag.risk_type || 'UNCERTAINTY',
                matched_text: flag.phrase || '',
            })),
        },
        signal,
        rag_evidence: envelope.supporting_evidence || [],
        disclaimer: envelope.disclaimer || '',
        combined_insight: data.combined_insight || null,
        confidence_value: Number(envelope.confidence || 0),
        source: envelope.source || 'runtime',
        confidence_badges: {
            evidence_confidence: {
                text: `Evidence Confidence: ${Math.round((Number(envelope.confidence || 0) * 100))}%`,
                color: Number(envelope.confidence || 0) >= 0.75 ? 'green' : Number(envelope.confidence || 0) < 0.5 ? 'red' : 'yellow',
            },
        },
        verification: {
            signal: Number(envelope.confidence || 0) >= 0.75 ? 'HIGH' : Number(envelope.confidence || 0) < 0.5 ? 'LOW' : 'MEDIUM',
            support_ratio: Number(envelope.confidence || 0),
            details: (envelope.supporting_evidence || []).map((e, idx) => ({
                supported: true,
                claim: (e?.text || `${e?.metric || 'Evidence'}: ${e?.value || ''}` || `Claim ${idx + 1}`).toString().slice(0, 160),
            })),
        },
    };
}

function updateStockUploadUI(fileName) {
    const zones = [document.getElementById('stockUploadArea'), document.getElementById('stockUploadArea2')];
    zones.forEach(z => {
        if (!z) return;
        const text = z.querySelector('.upload-zone-text');
        if (text) text.textContent = fileName;
        const sub = z.querySelector('.upload-zone-sub');
        if (sub) {
            sub.textContent = 'Ready to analyze with document';
            sub.style.color = 'var(--success)';
        }
        z.style.borderColor = 'var(--success)';
        z.style.background = 'var(--success-bg)';
    });
}

function setupDropZone(zoneId, inputId, handler) {
    const zone = document.getElementById(zoneId);
    const input = document.getElementById(inputId);
    if (!zone || !input) return;

    zone.addEventListener('click', () => input.click());
    zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('drag-over'); });
    zone.addEventListener('dragleave', () => zone.classList.remove('drag-over'));
    zone.addEventListener('drop', e => {
        e.preventDefault(); zone.classList.remove('drag-over');
        if (e.dataTransfer.files.length) handler(e.dataTransfer.files[0]);
    });
    input.addEventListener('change', e => { if (e.target.files.length) handler(e.target.files[0]); });
}

function toCanonicalRecommendationLabel(rawRecommendation) {
    const value = String(rawRecommendation || '').toUpperCase();
    if (value.includes('BUY')) return 'BUY';
    if (value.includes('SELL')) return 'SELL';
    return 'HOLD';
}

function recommendationToTechnicalScore(rawRecommendation) {
    const value = String(rawRecommendation || '').toUpperCase();
    if (value === 'STRONG BUY') return 1.0;
    if (value.includes('BUY')) return 0.7;
    if (value === 'STRONG SELL') return -1.0;
    if (value.includes('SELL')) return -0.7;
    return 0.0;
}

// ══════════════════════ ANALYSIS ══════════════════════════════════
async function analyzeText() {
    const text = document.getElementById('inputText').value.trim();
    if (!text) { showToast('Please enter text to analyze', 'error'); return; }

    showProgress('Analyzing document...', 'Running NLP pipeline on your text');
    setStatus('analyzing');

    const fd = new FormData();
    fd.append('text', text);
    fd.append('session_id', currentSessionId);
    if (selectedStockFile) fd.append('stock_file', selectedStockFile);
    fd.append('include_sentiment', 'true'); fd.append('include_emotions', 'true');
    fd.append('include_risk', 'true'); fd.append('verify', 'true'); fd.append('fast_mode', 'false');
    fd.append('include_explainability', 'true');

    try {
        const res = await fetch(`${API_BASE}/analyze/file`, { method: 'POST', body: fd });
        if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error(e.detail || `HTTP ${res.status}`); }
        const data = await res.json();
        currentSessionId = data.session_id || currentSessionId;
        currentData = data;
        hideProgress(); setStatus('ready');
        displayResults(data);
        switchView('dashboard');
        showToast('Analysis complete!', 'success');
        selectedStockFile = null; // reset after success
    } catch (err) {
        console.error('Analysis error:', err);
        hideProgress(); setStatus('ready');
        showToast('Analysis failed: ' + err.message, 'error');
    }
}

async function uploadFile(file) {
    if (file.size > 10 * 1024 * 1024) { showToast('File too large (max 10MB)', 'error'); return; }
    showProgress('Processing file...', `Uploading ${file.name}`);
    setStatus('analyzing');

    const fd = new FormData();
    fd.append('file', file); fd.append('session_id', currentSessionId);
    if (selectedStockFile) fd.append('stock_file', selectedStockFile);
    fd.append('include_sentiment', 'true'); fd.append('include_emotions', 'true');
    fd.append('include_risk', 'true'); fd.append('verify', 'true'); fd.append('fast_mode', 'false');
    fd.append('include_explainability', 'true');

    try {
        const res = await fetch(`${API_BASE}/analyze/file`, { method: 'POST', body: fd });
        if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error(e.detail || `HTTP ${res.status}`); }
        const data = await res.json();
        currentSessionId = data.session_id || currentSessionId;
        currentData = data;
        hideProgress(); setStatus('ready');
        displayResults(data);
        switchView('dashboard');
        showToast('File analysis complete!', 'success');
        selectedStockFile = null; // reset after success
    } catch (err) {
        console.error('Upload error:', err);
        hideProgress(); setStatus('ready');
        showToast('Upload failed: ' + err.message, 'error');
    }
}

async function uploadDocument(file) {
    const lower = file.name.toLowerCase();
    if (!(lower.endsWith('.pdf') || lower.endsWith('.txt'))) {
        showToast('Only PDF and TXT files are supported', 'error');
        return;
    }
    if (file.size > 10 * 1024 * 1024) {
        showToast('File too large (max 10MB)', 'error');
        return;
    }

    showProgress('Processing financial document...', `Uploading ${file.name}`);
    setStatus('analyzing');

    const fd = new FormData();
    fd.append('file', file);
    fd.append('include_explainability', 'true');

    try {
        const res = await fetch(`${API_BASE}/api/upload-document`, { method: 'POST', body: fd });
        const payload = await res.json().catch(() => ({}));
        if (!res.ok || payload.success === false) {
            throw new Error(payload.error || payload.detail || `HTTP ${res.status}`);
        }

        currentDocumentId = payload.document_id || payload.data?.document_id || null;
        const normalized = normalizeEnvelopeForDashboard(payload);
        currentData = normalized;

        hideProgress();
        setStatus('ready');
        displayResults(normalized);
        if (currentDocumentId && currentStockId) {
            await fetchAndRenderCombinedInsight();
        }
        switchView('dashboard');
        showToast('Document upload and analysis complete!', 'success');
    } catch (err) {
        console.error('Upload document error:', err);
        hideProgress();
        setStatus('ready');
        showToast('Upload failed: ' + err.message, 'error');
    }
}

async function uploadStockFile(file) {
    if (!file.name.toLowerCase().endsWith('.csv')) { showToast('Please upload a CSV file', 'error'); return; }
    showToast('Uploading stock data...', 'info');

    const fd = new FormData();
    fd.append('file', file);

    try {
        const uploadRes = await fetch(`${API_BASE}/api/upload-stock-csv`, { method: 'POST', body: fd });
        const uploadData = await uploadRes.json().catch(() => ({}));
        if (!uploadRes.ok || uploadData.success === false) { throw new Error(uploadData?.data?.error || uploadData.error || uploadData.detail || `HTTP ${uploadRes.status}`); }

        const stockMeta = uploadData.data || {};
        currentStockId = stockMeta.stock_id;

        const indRes = await fetch(`${API_BASE}/api/calculate-indicators/${currentStockId}`, { method: 'POST' });
        const indData = await indRes.json().catch(() => ({}));
        if (!indRes.ok || indData.success === false) { throw new Error(indData?.data?.error || indData.error || indData.detail || `HTTP ${indRes.status}`); }

        const recRes = await fetch(`${API_BASE}/api/recommendation/${currentStockId}`);
        const recData = await recRes.json().catch(() => ({}));
        if (!recRes.ok || recData.success === false) { throw new Error(recData?.data?.error || recData.error || recData.detail || `HTTP ${recRes.status}`); }

        const indicatorsPayload = indData.data || {};
        const recPayload = recData.data || {};
        const canonicalRec = toCanonicalRecommendationLabel(recPayload.recommendation || 'HOLD');
        const technicalScore = recommendationToTechnicalScore(recPayload.recommendation || canonicalRec);
        const stockRec = {
            ...recPayload,
            raw_recommendation: String(recPayload.recommendation || canonicalRec).toUpperCase(),
            canonical_recommendation: canonicalRec,
            technical_score: technicalScore,
        };
        const renderToken = ++stockRenderToken;

        switchView('stock');
        renderStockAnalysisView(stockMeta, indicatorsPayload, stockRec, recData.disclaimer || '');
        initScenarioStressTester(indicatorsPayload, stockRec);
        requestAnimationFrame(() => renderStockIndicatorCharts(indicatorsPayload, renderToken));

        if (currentDocumentId && currentStockId) {
            await fetchAndRenderCombinedInsight();
        }
        if (currentData) {
            const priorSignal = currentData.signal || { components: {}, score: 0, stance: 'HOLD' };
            const priorComp = priorSignal.components || {};
            const updatedScore = Number((
                (0.45 * Number(priorComp.sentiment_score || 0)) +
                (0.25 * Number(priorComp.emotion_score || 0)) +
                (0.15 * Number(technicalScore)) +
                (0.15 * Number(priorComp.risk_score || 0))
            ).toFixed(4));
            currentData.signal = {
                stance: canonicalRec,
                score: updatedScore,
                components: {
                    ...priorComp,
                    technical_signal: canonicalRec,
                    technical_score: technicalScore,
                },
            };
            currentData.stockRecommendation = stockRec;
            currentData.latestRecommendation = canonicalRec;
            if (isViewActive('dashboard')) {
                displayResults(currentData);
            } else {
                renderCombinedInsight(currentData);
            }
        }
        showToast('Stock analysis complete!', 'success');
    } catch (err) {
        console.error('Stock error:', err);
        showToast('Stock analysis failed: ' + err.message, 'error');
    }
}

async function fetchAndRenderCombinedInsight() {
    if (!currentDocumentId || !currentStockId) return;
    try {
        const res = await fetch(`${API_BASE}/api/combined-insight`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ document_id: currentDocumentId, stock_id: currentStockId }),
        });
        const payload = await res.json().catch(() => ({}));
        if (!res.ok || payload.success === false) {
            throw new Error(payload?.data?.error || payload.error || payload.detail || `HTTP ${res.status}`);
        }
        if (!currentData) currentData = {};
        currentData.combined_insight = payload.data || null;
        currentData.combined_evidence = payload.supporting_evidence || [];
        currentData.combined_confidence = Number(payload.confidence || 0.65);
        currentData.disclaimer = payload.disclaimer || currentData.disclaimer;
        renderCombinedInsight(currentData);
    } catch (err) {
        console.error('Combined insight error:', err);
        renderCombinedInsight({
            combined_insight: null,
            combined_evidence: [],
            combined_confidence: 0,
            disclaimer: 'Combined insight unavailable. You can still review document and technical sections independently.',
        });
    }
}

function renderCombinedInsight(data) {
    const container = document.getElementById('combinedInsightContent');
    const evidenceContainer = document.getElementById('combinedEvidenceContent');
    if (!container || !evidenceContainer) return;

    const ci = data.combined_insight || {};
    const trust = ci.adaptive_trust || {};
    const confidence = Number(data.combined_confidence ?? data.confidence_value ?? 0);
    const confidencePct = Math.round(confidence * 100);
    const trustScore = Number(trust.trust_score ?? confidence);
    const trustPct = Math.round(trustScore * 100);
    const trustColor = trustScore >= 0.75 ? '#16a34a' : trustScore >= 0.5 ? '#eab308' : '#dc2626';

    const summaryText = typeof data.summary === 'string' ? data.summary : (data.summary?.text || 'Not available');
    const sent = data.sentiment || {};
    const risk = data.risk || {};
    const stockRec = data.stockRecommendation || {};
    const techRec = toCanonicalRecommendationLabel(
        stockRec.canonical_recommendation ||
        stockRec.recommendation ||
        data.latestRecommendation ||
        ci.signal_alignment?.technical_signal ||
        'HOLD'
    );

    container.innerHTML = `
        <div style="display:grid;gap:10px;">
            <div><b>Summary</b> <span class="confidence-badge-inline" style="background:rgba(59,130,246,0.12);color:#60a5fa;">${confidencePct}%</span><br><span style="color:var(--text-secondary);">${summaryText}</span></div>
            <div><b>Sentiment</b><br><span style="color:var(--text-secondary);">${(sent.label || ci.signal_alignment?.text_signal || 'neutral').toString().toUpperCase()}</span></div>
            <div><b>Risk</b><br><span style="color:var(--text-secondary);">${(risk.overall_severity || ci.overall_outlook || 'unknown').toString().toUpperCase()}</span></div>
            <div><b>Technical Recommendation</b><br><span style="color:var(--text-secondary);">${techRec}</span></div>
            <div><b>Final Confidence</b><br><span style="color:var(--text-secondary);">${confidencePct}%</span></div>

            <div style="margin-top:4px;">
                <b>Adaptive Trust Meter</b>
                <div class="trust-meter"><div class="trust-meter-fill" style="width:${trustPct}%;background:${trustColor};"></div></div>
                <div style="font-size:0.78rem;color:var(--text-secondary);">${trust.output_mode ? trust.output_mode.toUpperCase() : 'MEASURED'} ANALYSIS (${trustPct}%)</div>
                <div style="font-size:0.78rem;color:var(--text-muted);font-style:italic;">${trust.modifier || ''}</div>
            </div>
        </div>
    `;

    const evidence = data.combined_evidence || [];
    evidenceContainer.innerHTML = evidence.length
        ? evidence.map((e, idx) => `<div class="evidence-item"><div style="font-size:0.78rem;color:var(--text-secondary);">Evidence ${idx + 1}</div><p style="font-size:0.78rem;color:var(--text-muted);">${e.text || `${e.metric}: ${e.value}`}</p></div>`).join('')
        : '<p style="font-size:0.78rem;color:var(--text-muted);">No combined evidence available.</p>';
}

function renderStockAnalysisView(stockMeta, indicatorsPayload, recommendation, safetyDisclaimer) {
    const card = document.getElementById('stockResultsCard');
    const content = document.getElementById('stockResultsContent');
    if (!card || !content) return;
    card.classList.remove('hidden');

    const recRaw = String(recommendation.raw_recommendation || recommendation.recommendation || 'HOLD').toUpperCase();
    const rec = toCanonicalRecommendationLabel(recRaw);
    const recColor = rec === 'BUY' ? '#00c853' : rec === 'SELL' ? '#ff5252' : '#ffd600';
    const latest = indicatorsPayload.latest || {};
    const indicatorWarning = indicatorsPayload.indicator_warning;
    const primaryIndicator = (recommendation.primary_indicator || '').toUpperCase();

    content.innerHTML = `
        <div style="display:grid;gap:16px;">
            <div style="background:var(--bg-input);border:1px solid var(--border);border-radius:12px;padding:14px;">
                <div style="font-size:0.75rem;color:var(--text-muted);margin-bottom:6px;">Uploaded CSV</div>
                <div style="font-size:0.88rem;color:var(--text-secondary);">${stockMeta.filename || '-'} | ${stockMeta.row_count || '-'} rows | ${stockMeta.date_range || '-'}</div>
                ${indicatorWarning ? `<div style="margin-top:8px;font-size:0.76rem;color:#b45309;background:#fffbeb;border:1px solid #fde68a;padding:8px;border-radius:8px;">${indicatorWarning}</div>` : ''}
            </div>

            <div style="background:var(--bg-input);border:1px solid var(--border);border-radius:12px;padding:14px;">
                <h3 style="margin:0 0 10px 0;font-size:0.95rem;">Price & Moving Averages (Last 90 Days)</h3>
                <div id="priceChartStatus" style="display:none;margin-bottom:8px;font-size:0.76rem;color:#b45309;background:#fffbeb;border:1px solid #fde68a;padding:8px;border-radius:8px;"></div>
                <div style="position:relative;height:320px;width:100%;"><canvas id="priceSmaChart" style="display:block;width:100%;height:100%;"></canvas></div>
            </div>

            <div style="background:var(--bg-input);border:1px solid var(--border);border-radius:12px;padding:14px;">
                <h3 style="margin:0 0 10px 0;font-size:0.95rem;">RSI-14 Momentum Indicator (Last 90 Days)</h3>
                <div id="rsiChartStatus" style="display:none;margin-bottom:8px;font-size:0.76rem;color:#b45309;background:#fffbeb;border:1px solid #fde68a;padding:8px;border-radius:8px;"></div>
                <div style="position:relative;height:240px;width:100%;"><canvas id="rsiChart" style="display:block;width:100%;height:100%;"></canvas></div>
            </div>

            <div style="background:var(--bg-input);border:1px solid var(--border);border-radius:12px;padding:14px;">
                <div style="display:flex;justify-content:center;">
                    <span style="padding:8px 20px;border-radius:999px;background:${recColor};color:#111;font-weight:800;">${rec}</span>
                </div>
                ${recRaw !== rec ? `<div style="text-align:center;margin-top:6px;font-size:0.72rem;color:var(--text-muted);">Raw signal: ${recRaw}</div>` : ''}
                ${primaryIndicator ? `<div style="text-align:center;margin-top:8px;font-size:0.74rem;color:var(--text-muted);">Primary driver: ${primaryIndicator}</div>` : ''}
                <p style="margin:12px 0 8px 0;color:var(--text-secondary);">${recommendation.reason || ''}</p>
                <div style="font-size:0.78rem;color:var(--text-muted);">As of ${recommendation.as_of_date || latest.date || '-'} at ${recommendation.as_of_price != null ? ('$' + Number(recommendation.as_of_price).toFixed(2)) : '-'}</div>
                <div style="margin-top:12px;overflow:auto;">
                    <table style="width:100%;border-collapse:collapse;font-size:0.78rem;">
                        <thead>
                            <tr>
                                <th style="text-align:left;border-bottom:1px solid var(--border);padding:6px;">Indicator</th>
                                <th style="text-align:left;border-bottom:1px solid var(--border);padding:6px;">Signal</th>
                                <th style="text-align:left;border-bottom:1px solid var(--border);padding:6px;">Detail</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${(recommendation.signals || []).map(s => `
                                <tr>
                                    <td style="padding:6px;border-bottom:1px solid var(--border);">${s.indicator}</td>
                                    <td style="padding:6px;border-bottom:1px solid var(--border);">${s.signal}</td>
                                    <td style="padding:6px;border-bottom:1px solid var(--border);">${s.detail}</td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
                <div style="margin-top:10px;font-size:0.75rem;font-style:italic;color:var(--text-muted);">${recommendation.disclaimer || ''}</div>
                <div style="margin-top:8px;background:#fff7cc;color:#222;padding:10px;border-radius:8px;font-size:12px;line-height:1.5;">${safetyDisclaimer || ''}</div>
            </div>

            <div style="background:var(--bg-input);border:1px solid var(--border);border-radius:12px;padding:14px;">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
                    <h3 style="margin:0;font-size:0.95rem;">Scenario Stress-Tester</h3>
                    <button id="scenarioResetBtn" type="button" style="border:1px solid var(--border);background:var(--surface);color:var(--text-secondary);border-radius:999px;padding:6px 12px;font-size:0.75rem;cursor:pointer;">Reset to Baseline</button>
                </div>
                <div style="margin-top:6px;font-size:0.76rem;color:var(--text-muted);">Hypothetical simulation. Baseline recommendation above remains the server-authoritative output.</div>

                <div style="display:grid;gap:12px;margin-top:14px;">
                    <label for="scenarioRsiSlider" style="display:grid;gap:6px;">
                        <div style="display:flex;justify-content:space-between;align-items:center;">
                            <span style="font-size:0.8rem;color:var(--text-secondary);">RSI Override</span>
                            <span id="scenarioRsiValue" style="font-size:0.8rem;font-weight:700;color:var(--text-primary);">50.0</span>
                        </div>
                        <input id="scenarioRsiSlider" type="range" min="0" max="100" step="0.5" value="50" aria-label="RSI Override Slider" />
                    </label>

                    <label for="scenarioPriceSlider" style="display:grid;gap:6px;">
                        <div style="display:flex;justify-content:space-between;align-items:center;">
                            <span style="font-size:0.8rem;color:var(--text-secondary);">Price vs SMA Shift</span>
                            <span id="scenarioPriceValue" style="font-size:0.8rem;font-weight:700;color:var(--text-primary);">+0.0%</span>
                        </div>
                        <input id="scenarioPriceSlider" type="range" min="-20" max="20" step="0.5" value="0" aria-label="Price versus SMA Slider" />
                    </label>

                    <label for="scenarioSentimentSlider" style="display:grid;gap:6px;">
                        <div style="display:flex;justify-content:space-between;align-items:center;">
                            <span style="font-size:0.8rem;color:var(--text-secondary);">Sentiment Score</span>
                            <span id="scenarioSentimentValue" style="font-size:0.8rem;font-weight:700;color:var(--text-primary);">0.00</span>
                        </div>
                        <input id="scenarioSentimentSlider" type="range" min="-1" max="1" step="0.01" value="0" aria-label="Sentiment Score Slider" />
                    </label>
                </div>

                <div style="margin-top:16px;display:grid;grid-template-columns:minmax(220px, 280px) 1fr;gap:14px;align-items:center;">
                    <div style="display:flex;flex-direction:column;align-items:center;justify-content:center;">
                        <svg id="scenarioGauge" viewBox="0 0 120 72" width="220" height="130" role="img" aria-label="Scenario confidence gauge">
                            <path d="M10 62 A50 50 0 0 1 110 62" fill="none" stroke="rgba(148,163,184,0.24)" stroke-width="10" stroke-linecap="round"></path>
                            <path id="scenarioGaugeFill" d="M10 62 A50 50 0 0 1 110 62" fill="none" stroke="#eab308" stroke-width="10" stroke-linecap="round" stroke-dasharray="0 999"></path>
                        </svg>
                        <div id="scenarioConfidenceText" style="margin-top:-32px;font-size:1.2rem;font-weight:800;color:var(--text-primary);">0%</div>
                        <div style="font-size:0.76rem;color:var(--text-muted);">Scenario Confidence</div>
                    </div>

                    <div style="display:grid;gap:8px;">
                        <div>
                            <div style="font-size:0.74rem;color:var(--text-muted);">Scenario Recommendation</div>
                            <div id="scenarioRecBadge" style="display:inline-block;margin-top:6px;padding:8px 18px;border-radius:999px;background:#ffd600;color:#111;font-weight:800;">HOLD</div>
                        </div>
                        <div id="scenarioReason" style="font-size:0.8rem;color:var(--text-secondary);line-height:1.55;">Move sliders to stress-test the decision logic.</div>
                        <div id="scenarioScoreLine" style="font-size:0.76rem;color:var(--text-muted);">Rule Score: 0.000 | Confidence: 0%</div>
                    </div>
                </div>
            </div>
        </div>
    `;
}

function clampRange(value, min, max) {
    const n = Number(value);
    if (!Number.isFinite(n)) return min;
    return Math.max(min, Math.min(max, n));
}

function formatSignedPct(value) {
    const n = Number(value);
    if (!Number.isFinite(n)) return '+0.0%';
    return `${n >= 0 ? '+' : ''}${n.toFixed(1)}%`;
}

function scenarioRecColor(rec) {
    if (rec === 'BUY') return '#00c853';
    if (rec === 'SELL') return '#ff5252';
    return '#ffd600';
}

function computeScenarioOutput(baseline, state) {
    const rsi = clampRange(state.rsi, 0, 100);
    const priceVsSmaPct = clampRange(state.priceVsSmaPct, -20, 20);
    const sentiment = clampRange(state.sentiment, -1, 1);

    const rsiComponent = clampRange((50 - rsi) / 20, -1, 1);
    const priceComponent = clampRange(priceVsSmaPct / 20, -1, 1);
    const sentimentComponent = sentiment;

    const score = Number((
        (0.35 * rsiComponent) +
        (0.45 * priceComponent) +
        (0.20 * sentimentComponent)
    ).toFixed(4));

    let recommendation = 'HOLD';
    if (score >= 0.35) recommendation = 'BUY';
    else if (score <= -0.35) recommendation = 'SELL';

    const confidence = Math.round(clampRange((Math.abs(score) * 100) + 15, 5, 99));
    const bullishDrivers = [];
    const bearishDrivers = [];

    if (rsiComponent > 0.15) bullishDrivers.push('RSI supports upside');
    else if (rsiComponent < -0.15) bearishDrivers.push('RSI indicates overheating');

    if (priceComponent > 0.15) bullishDrivers.push('Price is above SMA baseline');
    else if (priceComponent < -0.15) bearishDrivers.push('Price is below SMA baseline');

    if (sentimentComponent > 0.2) bullishDrivers.push('Sentiment is positive');
    else if (sentimentComponent < -0.2) bearishDrivers.push('Sentiment is negative');

    const reason = recommendation === 'BUY'
        ? (bullishDrivers[0] || 'Scenario inputs produce a bullish composite signal.')
        : recommendation === 'SELL'
            ? (bearishDrivers[0] || 'Scenario inputs produce a bearish composite signal.')
            : 'Inputs are mixed, so the scenario stays in HOLD territory.';

    return {
        recommendation,
        score,
        confidence,
        reason,
        components: {
            rsiComponent,
            priceComponent,
            sentimentComponent,
            baselineClose: baseline.close,
            baselineSma20: baseline.sma20,
            baselineSma50: baseline.sma50,
        },
    };
}

function renderScenarioOutput(output) {
    const recBadge = document.getElementById('scenarioRecBadge');
    const reasonEl = document.getElementById('scenarioReason');
    const scoreLine = document.getElementById('scenarioScoreLine');
    const confidenceText = document.getElementById('scenarioConfidenceText');
    const gaugeFill = document.getElementById('scenarioGaugeFill');
    if (!recBadge || !reasonEl || !scoreLine || !confidenceText || !gaugeFill) return;

    recBadge.textContent = output.recommendation;
    recBadge.style.background = scenarioRecColor(output.recommendation);
    reasonEl.textContent = output.reason;
    scoreLine.textContent = `Rule Score: ${output.score.toFixed(3)} | Confidence: ${output.confidence}%`;
    confidenceText.textContent = `${output.confidence}%`;

    const arcLen = 157.08;
    const fillLen = (output.confidence / 100) * arcLen;
    gaugeFill.setAttribute('stroke-dasharray', `${fillLen} 999`);
    gaugeFill.setAttribute('stroke', output.recommendation === 'BUY' ? '#00c853' : output.recommendation === 'SELL' ? '#ff5252' : '#eab308');
}

function queueScenarioRecompute() {
    if (!scenarioBaseline || !scenarioState) return;
    if (scenarioUpdateFrame) cancelAnimationFrame(scenarioUpdateFrame);
    scenarioUpdateFrame = requestAnimationFrame(() => {
        scenarioUpdateFrame = null;
        const output = computeScenarioOutput(scenarioBaseline, scenarioState);
        renderScenarioOutput(output);
    });
}

function initScenarioStressTester(indicatorsPayload, recommendation) {
    const latest = indicatorsPayload?.latest || {};
    scenarioBaseline = {
        rsi: clampRange(latest.rsi14 ?? 50, 0, 100),
        close: Number(latest.close ?? recommendation?.as_of_price ?? 0),
        sma20: Number(latest.sma20 ?? latest.close ?? 0),
        sma50: Number(latest.sma50 ?? latest.sma20 ?? latest.close ?? 0),
        recommendation: (recommendation?.recommendation || 'HOLD').toUpperCase(),
    };
    scenarioState = {
        rsi: scenarioBaseline.rsi,
        priceVsSmaPct: 0,
        sentiment: 0,
    };

    const rsiSlider = document.getElementById('scenarioRsiSlider');
    const priceSlider = document.getElementById('scenarioPriceSlider');
    const sentSlider = document.getElementById('scenarioSentimentSlider');
    const resetBtn = document.getElementById('scenarioResetBtn');
    const rsiValue = document.getElementById('scenarioRsiValue');
    const priceValue = document.getElementById('scenarioPriceValue');
    const sentValue = document.getElementById('scenarioSentimentValue');

    if (!rsiSlider || !priceSlider || !sentSlider || !resetBtn || !rsiValue || !priceValue || !sentValue) return;

    const syncLabels = () => {
        rsiValue.textContent = Number(scenarioState.rsi).toFixed(1);
        priceValue.textContent = formatSignedPct(scenarioState.priceVsSmaPct);
        sentValue.textContent = Number(scenarioState.sentiment).toFixed(2);
    };

    rsiSlider.value = String(scenarioState.rsi);
    priceSlider.value = String(scenarioState.priceVsSmaPct);
    sentSlider.value = String(scenarioState.sentiment);
    syncLabels();

    rsiSlider.addEventListener('input', () => {
        scenarioState.rsi = clampRange(rsiSlider.value, 0, 100);
        syncLabels();
        queueScenarioRecompute();
    });

    priceSlider.addEventListener('input', () => {
        scenarioState.priceVsSmaPct = clampRange(priceSlider.value, -20, 20);
        syncLabels();
        queueScenarioRecompute();
    });

    sentSlider.addEventListener('input', () => {
        scenarioState.sentiment = clampRange(sentSlider.value, -1, 1);
        syncLabels();
        queueScenarioRecompute();
    });

    resetBtn.addEventListener('click', () => {
        scenarioState = {
            rsi: scenarioBaseline.rsi,
            priceVsSmaPct: 0,
            sentiment: 0,
        };
        rsiSlider.value = String(scenarioState.rsi);
        priceSlider.value = String(scenarioState.priceVsSmaPct);
        sentSlider.value = String(scenarioState.sentiment);
        syncLabels();
        queueScenarioRecompute();
    });

    queueScenarioRecompute();
}

function renderStockIndicatorCharts(indicatorsPayload, renderToken = stockRenderToken) {
    try {
        if (renderToken !== stockRenderToken) {
            return;
        }

        const indicators = indicatorsPayload.indicators || {};
        const dates = Array.isArray(indicators.dates) ? indicators.dates : [];
        const close = Array.isArray(indicators.close) ? indicators.close : [];
        const sma20 = Array.isArray(indicators.sma20) ? indicators.sma20 : [];
        const sma50 = Array.isArray(indicators.sma50) ? indicators.sma50 : [];
        const rsi14 = Array.isArray(indicators.rsi14) ? indicators.rsi14 : [];

        const priceCtx = document.getElementById('priceSmaChart');
        const rsiCtx = document.getElementById('rsiChart');
        const priceStatus = document.getElementById('priceChartStatus');
        const rsiStatus = document.getElementById('rsiChartStatus');

        if (!priceCtx || !rsiCtx) {
            console.warn('Chart canvas elements not found');
            return;
        }

        if (!window.Chart) {
            if (priceStatus) {
                priceStatus.style.display = 'block';
                priceStatus.textContent = 'Chart library did not load. Refresh the page to reinitialize charts.';
            }
            if (rsiStatus) {
                rsiStatus.style.display = 'block';
                rsiStatus.textContent = 'Chart library did not load. Refresh the page to reinitialize charts.';
            }
            return;
        }

        // Check if canvas context is valid
        const priceContext = priceCtx.getContext('2d');
        const rsiContext = rsiCtx.getContext('2d');
        
        if (!priceContext || !rsiContext) {
            console.error('Failed to get canvas context');
            if (priceStatus) priceStatus.textContent = 'Canvas initialization failed.';
            return;
        }

        // Destroy existing charts
        if (stockCharts.priceSma) {
            try { stockCharts.priceSma.destroy(); } catch(e) { console.warn('Error destroying price chart:', e); }
        }
        if (stockCharts.rsi14) {
            try { stockCharts.rsi14.destroy(); } catch(e) { console.warn('Error destroying RSI chart:', e); }
        }

        const minLen = Math.min(dates.length, close.length, sma20.length, sma50.length, rsi14.length);
        if (minLen === 0) {
            if (priceStatus) {
                priceStatus.style.display = 'block';
                priceStatus.textContent = 'No chartable indicator data found for this file.';
            }
            if (rsiStatus) {
                rsiStatus.style.display = 'block';
                rsiStatus.textContent = 'No RSI series available for this file.';
            }
            return;
        }

        if (priceStatus) {
            priceStatus.style.display = 'none';
            priceStatus.textContent = '';
        }
        if (rsiStatus) {
            rsiStatus.style.display = 'none';
            rsiStatus.textContent = '';
        }

        const slicedDates = dates.slice(-minLen);
        const labels = slicedDates.map(d => {
            const dt = new Date(d);
            return Number.isNaN(dt.getTime()) ? String(d) : dt.toLocaleDateString(undefined, { month: 'short', day: '2-digit' });
        });

        const closeSeries = close.slice(-minLen).map(v => Number(v));
        const sma20Series = sma20.slice(-minLen).map(v => (v == null ? null : Number(v)));
        const sma50Series = sma50.slice(-minLen).map(v => (v == null ? null : Number(v)));
        const rsiSeries = rsi14.slice(-minLen).map(v => (v == null ? null : Number(v)));

        const validPrices = closeSeries.filter(v => Number.isFinite(v));
        const minP = validPrices.length ? Math.min(...validPrices) : 0;
        const maxP = validPrices.length ? Math.max(...validPrices) : 1;
        const pad = (maxP - minP) * 0.05 || 1;

        try {
            stockCharts.priceSma = new Chart(priceContext, {
                type: 'line',
                data: {
                    labels,
                    datasets: [
                        { label: 'Close Price', data: closeSeries, borderColor: '#2563eb', borderWidth: 2, pointRadius: 0, tension: 0.25 },
                        { label: 'SMA 20', data: sma20Series, borderColor: '#f59e0b', borderDash: [6, 4], borderWidth: 1.5, pointRadius: 0, spanGaps: true, tension: 0.25 },
                        { label: 'SMA 50', data: sma50Series, borderColor: '#7c3aed', borderDash: [6, 4], borderWidth: 1.5, pointRadius: 0, spanGaps: true, tension: 0.25 },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    animation: { duration: 0 },
                    plugins: {
                        legend: { position: 'top' },
                        tooltip: {
                            callbacks: {
                                label: ctx => `${ctx.dataset.label}: ${ctx.parsed.y == null ? 'N/A' : Number(ctx.parsed.y).toFixed(2)}`,
                            },
                        },
                    },
                    scales: {
                        y: { min: minP - pad, max: maxP + pad },
                    },
                },
            });
        } catch (chartErr) {
            console.error('Error creating price chart:', chartErr);
            if (priceStatus) priceStatus.textContent = 'Chart creation failed.';
        }

        try {
            stockCharts.rsi14 = new Chart(rsiContext, {
                type: 'line',
                data: {
                    labels,
                    datasets: [
                        {
                            label: 'RSI 14',
                            data: rsiSeries,
                            borderColor: '#16a34a',
                            borderWidth: 2,
                            pointRadius: 0,
                            spanGaps: true,
                            tension: 0.2,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    animation: { duration: 0 },
                    plugins: {
                        legend: { position: 'top' },
                        tooltip: {
                            callbacks: {
                                label: ctx => {
                                    const v = Number(ctx.parsed.y);
                                    const zone = v > 70 ? 'Overbought' : v < 30 ? 'Oversold' : 'Neutral';
                                    return `RSI: ${Number.isFinite(v) ? v.toFixed(1) : 'N/A'} (${zone})`;
                                },
                            },
                        },
                    },
                    scales: {
                        y: { min: 0, max: 100 },
                    },
                },
                plugins: [
                    {
                        id: 'rsiGuides',
                        beforeDraw(chart) {
                            const { ctx, chartArea, scales } = chart;
                            if (!chartArea) return;
                            const y70 = scales.y.getPixelForValue(70);
                            const y30 = scales.y.getPixelForValue(30);

                            ctx.save();
                            ctx.fillStyle = 'rgba(239, 68, 68, 0.10)';
                            ctx.fillRect(chartArea.left, chartArea.top, chartArea.right - chartArea.left, y70 - chartArea.top);
                            ctx.fillStyle = 'rgba(34, 197, 94, 0.10)';
                            ctx.fillRect(chartArea.left, y30, chartArea.right - chartArea.left, chartArea.bottom - y30);

                            ctx.setLineDash([6, 4]);
                            ctx.strokeStyle = '#ef4444';
                            ctx.beginPath();
                            ctx.moveTo(chartArea.left, y70);
                            ctx.lineTo(chartArea.right, y70);
                            ctx.stroke();
                            ctx.fillStyle = '#ef4444';
                            ctx.fillText('Overbought (70)', chartArea.left + 8, y70 - 6);

                            ctx.strokeStyle = '#22c55e';
                            ctx.beginPath();
                            ctx.moveTo(chartArea.left, y30);
                            ctx.lineTo(chartArea.right, y30);
                            ctx.stroke();
                            ctx.fillStyle = '#22c55e';
                            ctx.fillText('Oversold (30)', chartArea.left + 8, y30 - 6);
                            ctx.restore();
                        },
                    },
                ],
            });
        } catch (chartErr) {
            console.error('Error creating RSI chart:', chartErr);
            if (rsiStatus) rsiStatus.textContent = 'Chart creation failed.';
        }
    } catch (err) {
        console.error('Error in renderStockIndicatorCharts:', err);
    }
}

// ══════════════════════ DISPLAY RESULTS ══════════════════════════
function clamp01(v, fb = 0) { const n = Number(v); if (!Number.isFinite(n)) return fb; return Math.max(0, Math.min(1, n)); }
function toNum(v, fb = 0) { const n = Number(v); return Number.isFinite(n) ? n : fb; }
function extractScore(v, fb = 0) {
    if (typeof v === 'number') return clamp01(v, fb);
    if (typeof v === 'string') return clamp01(parseFloat(v), fb);
    if (v && typeof v === 'object') return clamp01(v.score ?? v.confidence ?? v.value, fb);
    return fb;
}

function getEmotions(data) {
    const src = data.emotions || data.sentiment?.emotions || [];
    if (Array.isArray(src)) return src.map(i => ({ label: i?.label || i?.emotion || i?.name || '?', score: toNum(i?.score ?? i?.value, 0) })).filter(e => e.label !== '?');
    if (typeof src === 'object') return Object.entries(src).map(([k, v]) => ({ label: k, score: toNum(v, 0) }));
    return [];
}

function getEvidence(data) {
    const r = data.rag_evidence;
    if (Array.isArray(r)) return r;
    if (r && Array.isArray(r.snippets)) return r.snippets;
    return [];
}

function escapeHtml(text) {
    return String(text || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function normalizeWordToken(text) {
    return String(text || '').toLowerCase().replace(/[^a-z0-9']+/g, '').trim();
}

function buildAttributionMap(attribution) {
    const map = new Map();
    if (!Array.isArray(attribution)) return map;
    attribution.forEach(item => {
        const word = normalizeWordToken(item?.word);
        if (!word) return;
        const score = Math.max(-1, Math.min(1, Number(item?.score || 0)));
        const current = map.get(word) || 0;
        map.set(word, current + score);
    });
    return map;
}

function heatStyleFromScore(score) {
    const abs = Math.min(1, Math.abs(score));
    if (abs < 0.08) return '';
    const alpha = (0.10 + (abs * 0.35)).toFixed(3);
    if (score > 0) return `background-color: rgba(52, 211, 153, ${alpha});`;
    return `background-color: rgba(248, 113, 113, ${alpha});`;
}

function renderWordHeatmap(text, attribution) {
    const words = String(text || '').split(/(\s+)/);
    const attrMap = buildAttributionMap(attribution);
    if (!attrMap.size) return escapeHtml(text || '');

    return words.map(part => {
        if (/^\s+$/.test(part)) return part;
        const normalized = normalizeWordToken(part);
        if (!normalized) return escapeHtml(part);
        const score = attrMap.get(normalized) || 0;
        const style = heatStyleFromScore(score);
        if (!style) return escapeHtml(part);
        const scoreText = score >= 0 ? `+${score.toFixed(3)}` : score.toFixed(3);
        return `<span class="word-heat" style="${style}" title="Attribution ${scoreText}">${escapeHtml(part)}</span>`;
    }).join('');
}

function displayResults(data) {
    document.getElementById('welcomeState').classList.add('hidden');
    document.getElementById('resultsState').classList.remove('hidden');
    document.getElementById('topExportPdf')?.classList.remove('hidden');
    document.getElementById('topExportCsv')?.classList.remove('hidden');
    document.getElementById('exportStatus').textContent = 'Analysis ready. Click a format to download.';
    document.getElementById('inputText').value = '';

    const sentiment = data.sentiment || {};
    const wordAttribution = sentiment.word_attribution || [];
    const sentLabel = (sentiment.label || 'neutral').toLowerCase();
    const sentScore = toNum(sentiment.score, 0.5);
    const risk = data.risk || {};
    const riskSev = (risk.overall_severity || 'none').toLowerCase();
    const riskScore = toNum(risk.risk_score, 0);
    const signal = data.signal || {};
    
    // Check for unified insight (merged text + stock)
    const insight = data.combined_insight || {};
    const stockRecommendation = data.stockRecommendation || {};
    const hasStockRecommendation = Boolean(stockRecommendation.recommendation || data.latestRecommendation);
    const stockStance = toCanonicalRecommendationLabel(
        stockRecommendation.canonical_recommendation ||
        stockRecommendation.recommendation ||
        data.latestRecommendation ||
        'HOLD'
    );
    const stance = hasStockRecommendation
        ? stockStance
        : toCanonicalRecommendationLabel(insight.decision || signal.stance || signal.direction || 'HOLD');
    const comp = insight.components || signal.components || {};
    const effectiveCompositeScore = toNum(insight.composite_score, toNum(signal.score, 0));
    const effectiveComponents = insight.components || signal.components || {};
    const effectiveConfidence = insight.confidence || (Math.abs(effectiveCompositeScore) >= 0.6 ? 'high' : Math.abs(effectiveCompositeScore) >= 0.3 ? 'medium' : 'low');
    
    const emotions = getEmotions(data);
    const evidence = getEvidence(data);
    const rec = hasStockRecommendation
        ? stockStance
        : toCanonicalRecommendationLabel(insight.decision || insight.recommendation || stance);
    const badges = data.confidence_badges || {};
    const verification = data.verification || {};

    // ── Disclaimers ──
    const da = document.getElementById('disclaimersArea');
    if (da) {
        const discs = data.disclaimers || [];
        const warns = data.uncertainty_warnings || [];
        let h = '';
        if (data.disclaimer) h += `<div class="disclaimer-strip info"><i class="fas fa-shield-halved" style="flex-shrink:0;"></i>${data.disclaimer}</div>`;
        discs.forEach(d => { if (d && d !== data.disclaimer) h += `<div class="disclaimer-strip warn"><i class="fas fa-triangle-exclamation" style="flex-shrink:0;"></i>${d}</div>`; });
        warns.forEach(w => h += `<div class="disclaimer-strip error"><i class="fas fa-exclamation-circle" style="flex-shrink:0;"></i>${w}</div>`);
        da.innerHTML = h;
    }

    // ── KPIs ──
    const kpiSent = document.getElementById('kpiSentiment');
    const kpiSentSub = document.getElementById('kpiSentimentSub');
    if (kpiSent) {
        kpiSent.textContent = sentLabel.charAt(0).toUpperCase() + sentLabel.slice(1);
        kpiSent.className = 'kpi-value ' + (sentLabel === 'positive' ? 'positive' : sentLabel === 'negative' ? 'negative' : 'neutral');
        kpiSentSub.textContent = `${Math.round(sentScore * 100)}% confidence`;
    }
    const kpiRisk = document.getElementById('kpiRisk');
    if (kpiRisk) {
        kpiRisk.textContent = riskSev === 'none' ? 'Low' : riskSev.charAt(0).toUpperCase() + riskSev.slice(1);
        kpiRisk.className = 'kpi-value ' + (riskSev === 'high' ? 'negative' : riskSev === 'medium' ? 'neutral' : 'positive');
        document.getElementById('kpiRiskSub').textContent = `Score: ${Math.round(riskScore * 100)}%`;
    }
    const kpiSig = document.getElementById('kpiSignal');
    if (kpiSig) {
        kpiSig.textContent = stance;
        kpiSig.className = 'kpi-value ' + stance.toLowerCase();
        document.getElementById('kpiSignalSub').textContent = `Score: ${effectiveCompositeScore.toFixed(3)}`;
    }
    const kpiConf = document.getElementById('kpiConfidence');
    if (kpiConf) {
        const confVal = Math.abs(effectiveCompositeScore);
        kpiConf.textContent = Math.round(Math.abs(confVal) * 100) + '%';
        document.getElementById('kpiConfidenceSub').textContent = effectiveConfidence.toUpperCase();
    }

    // ── Summary (Prioritize fused summary if available) ──
    const summary = data.combined_insight?.fused_summary || (typeof data.summary === 'string' ? data.summary : (data.summary?.brief || data.summary?.text || 'No summary available'));
    document.getElementById('summaryContent').innerHTML = `<p style="color:var(--text-secondary);line-height:1.85;">${escapeHtml(summary)}</p>`;

    // ── Recommendation ──
    const recCard = document.getElementById('recCard');
    recCard.className = `card grid-half rec-card ${rec.toLowerCase()}`;
    const reasoning = Array.isArray(insight.reasoning) ? insight.reasoning : [];
    const iComp = effectiveComponents;
    document.getElementById('recommendationContent').innerHTML = `
        <div class="rec-signal ${rec.toLowerCase()}">${rec}</div>
        <div class="rec-meta">Composite: ${effectiveCompositeScore.toFixed(4)} | Confidence: ${effectiveConfidence.toUpperCase()}</div>
        ${reasoning.length ? `<div class="rec-reasoning"><h4>Reasoning</h4><ul style="list-style:none;padding:0;">${reasoning.map(r => `<li><span class="rec-bullet">▸</span>${r}</li>`).join('')}</ul></div>` : ''}
        <div class="rec-components">
            <span class="rec-comp">Sentiment: <b>${toNum(iComp.sentiment_score, 0).toFixed(3)}</b></span>
            <span class="rec-comp">Risk: <b>${toNum(iComp.risk_score, 0).toFixed(3)}</b></span>
            <span class="rec-comp">Emotion: <b>${toNum(iComp.emotion_score, 0).toFixed(3)}</b></span>
            <span class="rec-comp">Technical: <b>${toNum(iComp.technical_score, 0).toFixed(3)}</b></span>
        </div>
    `;

    // ── Sentiment & Emotions ──
    const sentColor = sentLabel === 'positive' ? 'success' : sentLabel === 'negative' ? 'danger' : 'warning';
    document.getElementById('sentimentContent').innerHTML = `
        <div style="display:flex;align-items:baseline;gap:12px;">
            <span style="font-size:1.6rem;font-weight:800;color:var(--${sentColor});">${sentLabel.charAt(0).toUpperCase() + sentLabel.slice(1)}</span>
            <span class="badge badge-${sentColor}">${Math.round(sentScore * 100)}% confidence</span>
        </div>
        <div style="margin-top:12px;display:flex;gap:6px;flex-wrap:wrap;">
            ${emotions.slice(0, 4).map(e => {
        const pct = Math.round(e.score * 100);
        return `<span class="badge badge-neutral">${e.label}: ${pct}%</span>`;
    }).join('') || '<span class="badge badge-neutral">No emotion data</span>'}
        </div>
    `;

    // ── Emotion bars ──
    document.getElementById('emotionContent').innerHTML = `
        <div style="font-size:0.72rem;font-weight:600;color:var(--text-muted);text-transform:uppercase;letter-spacing:0.04em;margin-bottom:10px;">Emotion Breakdown</div>
        ${emotions.slice(0, 6).map(e => {
        const pct = Math.round(e.score * 100);
        const colors = { joy: '--success', fear: '--danger', anger: '--danger', sadness: '--accent', surprise: '--warning', optimism: '--success', pessimism: '--danger', neutral: '--text-muted' };
        const c = colors[e.label.toLowerCase()] || '--accent';
        return `<div style="display:flex;align-items:center;gap:10px;margin-bottom:6px;">
                <span style="width:70px;font-size:0.78rem;color:var(--text-secondary);">${e.label.charAt(0).toUpperCase() + e.label.slice(1)}</span>
                <div class="progress-track" style="flex:1;"><div class="progress-fill" style="width:${pct}%;background:var(${c});"></div></div>
                <span style="width:32px;font-size:0.72rem;color:var(--text-muted);text-align:right;">${pct}%</span>
            </div>`;
    }).join('') || '<p style="font-size:0.78rem;color:var(--text-muted);">No emotion data.</p>'}
    `;

    // ── Risk ──
    const flags = Array.isArray(risk.flags) ? risk.flags : [];
    const riskBadge = riskSev === 'high' ? 'danger' : riskSev === 'medium' ? 'warning' : 'success';
    document.getElementById('riskContent').innerHTML = `
        <div style="display:flex;align-items:center;gap:12px;margin-bottom:12px;">
            <span class="badge badge-${riskBadge}" style="font-size:0.82rem;padding:5px 14px;">${(riskSev === 'none' ? 'LOW' : riskSev).toUpperCase()}</span>
            <span style="font-size:0.78rem;color:var(--text-muted);">Risk Score: ${Math.round(riskScore * 100)}%</span>
        </div>
        <p style="font-size:0.82rem;color:var(--text-secondary);margin-bottom:12px;">${escapeHtml(risk.summary || 'No risk summary.')}</p>
        <div style="max-height:180px;overflow-y:auto;">
            ${flags.slice(0, 6).map(f => `
                <div style="display:flex;align-items:flex-start;gap:8px;margin-bottom:8px;font-size:0.78rem;">
                    <span style="color:var(--danger);flex-shrink:0;margin-top:1px;">⚠</span>
                    <div>
                        <span class="badge badge-${f.severity === 'high' ? 'danger' : f.severity === 'medium' ? 'warning' : 'neutral'}" style="margin-right:4px;">${escapeHtml((f.severity || '').toUpperCase())}</span>
                        <span style="color:var(--text-secondary);">${escapeHtml(f.category || '')}</span>
                        <p style="color:var(--text-muted);margin-top:2px;font-style:italic;">"${escapeHtml((f.matched_text || f.sentence || '').substring(0, 100))}"</p>
                    </div>
                </div>
            `).join('') || '<p style="font-size:0.78rem;color:var(--success);"><i class="fas fa-check-circle" style="margin-right:4px;"></i>No risk flags detected.</p>'}
        </div>
    `;

    // ── Technical indicators ──
    document.getElementById('technicalContent').innerHTML = `
        <div style="display:flex;align-items:baseline;gap:12px;margin-bottom:12px;">
            <span style="font-size:1.4rem;font-weight:800;color:var(--${stance === 'BUY' ? 'success' : stance === 'SELL' ? 'danger' : 'warning'});">${stance}</span>
            <span style="font-size:0.78rem;color:var(--text-muted);">Composite: ${toNum(signal.score, 0).toFixed(3)}</span>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
            <div style="background:var(--bg-input);padding:8px 12px;border-radius:var(--radius-sm);border:1px solid var(--border);">
                <div style="font-size:0.65rem;color:var(--text-muted);text-transform:uppercase;">Sentiment</div>
                <div style="font-size:0.9rem;font-weight:700;color:var(--text-primary);">${comp.sentiment_label || sentLabel} <span style="font-weight:400;color:var(--text-muted);">(${toNum(comp.sentiment_score, 0).toFixed(2)})</span></div>
            </div>
            <div style="background:var(--bg-input);padding:8px 12px;border-radius:var(--radius-sm);border:1px solid var(--border);">
                <div style="font-size:0.65rem;color:var(--text-muted);text-transform:uppercase;">Emotion</div>
                <div style="font-size:0.9rem;font-weight:700;color:var(--text-primary);">${toNum(comp.emotion_score, 0).toFixed(3)}</div>
            </div>
            <div style="background:var(--bg-input);padding:8px 12px;border-radius:var(--radius-sm);border:1px solid var(--border);">
                <div style="font-size:0.65rem;color:var(--text-muted);text-transform:uppercase;">Technical</div>
                <div style="font-size:0.9rem;font-weight:700;color:var(--text-primary);">${comp.technical_signal || 'N/A'} <span style="font-weight:400;color:var(--text-muted);">(${toNum(comp.technical_score, 0).toFixed(2)})</span></div>
            </div>
            <div style="background:var(--bg-input);padding:8px 12px;border-radius:var(--radius-sm);border:1px solid var(--border);">
                <div style="font-size:0.65rem;color:var(--text-muted);text-transform:uppercase;">Signal Score</div>
                <div style="font-size:0.9rem;font-weight:700;color:var(--text-primary);">${toNum(signal.score, 0).toFixed(4)}</div>
            </div>
        </div>
    `;

    // ── Confidence & Verification ──
    const sentBadge = badges.sentiment_confidence || {};
    const sigBadge = badges.signal_confidence || {};
    const riskBadgeData = badges.risk_confidence || {};
    const evBadge = badges.evidence_confidence || {};
    const badgeItems = [sentBadge, sigBadge, riskBadgeData, evBadge].filter(b => b.text);
    const bdgColor = c => c === 'green' ? 'var(--success)' : c === 'red' ? 'var(--danger)' : c === 'yellow' ? 'var(--warning)' : 'var(--text-muted)';

    document.getElementById('confidenceContent').innerHTML = `
        <div style="font-size:0.72rem;font-weight:600;color:var(--text-muted);text-transform:uppercase;letter-spacing:0.04em;margin-bottom:10px;">Confidence Badges</div>
        ${badgeItems.length ? badgeItems.map(b => `
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;">
                <span style="width:8px;height:8px;border-radius:50%;background:${bdgColor(b.color)};flex-shrink:0;"></span>
                <span style="font-size:0.78rem;color:var(--text-secondary);">${b.text}</span>
            </div>
        `).join('') : '<p style="font-size:0.78rem;color:var(--text-muted);">No confidence badges.</p>'}
    `;

    const suppRatio = toNum(verification.support_ratio, 0);
    const verDetails = Array.isArray(verification.details) ? verification.details : [];
    const supported = verDetails.filter(d => d.supported).length;
    document.getElementById('verificationContent').innerHTML = `
        <div style="font-size:0.72rem;font-weight:600;color:var(--text-muted);text-transform:uppercase;letter-spacing:0.04em;margin-bottom:10px;">Verification</div>
        <div style="display:flex;align-items:center;gap:12px;margin-bottom:8px;">
            <span style="font-size:0.85rem;font-weight:600;color:var(--text-primary);">${verification.signal || 'N/A'}</span>
            <span class="badge badge-neutral">${Math.round(suppRatio * 100)}% supported</span>
        </div>
        <p style="font-size:0.72rem;color:var(--text-muted);">${supported}/${verDetails.length} claims backed by evidence</p>
        <div style="margin-top:8px;max-height:140px;overflow:auto;display:grid;gap:6px;">
            ${verDetails.length ? verDetails.map((d, idx) => `
                <div style="font-size:0.74rem;color:var(--text-secondary);padding:6px;border:1px solid var(--border);border-radius:8px;background:var(--bg-input);">
                    <span class="badge badge-${d.supported ? 'success' : 'danger'}" style="margin-right:6px;">${d.supported ? 'SUPPORTED' : 'UNSUPPORTED'}</span>
                    ${(d.claim || d.text || d.statement || `Claim ${idx + 1}`).toString()}
                </div>
            `).join('') : '<div style="font-size:0.72rem;color:var(--text-muted);">No claim-level verification details available.</div>'}
        </div>
    `;

    // ── Evidence ──
    document.getElementById('evidenceContent').innerHTML = evidence.length ? evidence.slice(0, 6).map((s, i) => {
        const text = s?.text || s?.content || String(s || '');
        const chunkLabel = s?.chunk_index ?? s?.position ?? '?';
        const preview = escapeHtml(text.substring(0, 80));
        const fullText = renderWordHeatmap(text, wordAttribution);
        return `<div class="evidence-item" onclick="this.classList.toggle('expanded')">
            <div style="display:flex;justify-content:space-between;align-items:center;">
                <span style="font-size:0.78rem;font-weight:600;color:var(--text-secondary);"><i class="fas fa-quote-left" style="margin-right:4px;opacity:0.4;font-size:0.65rem;"></i>Source ${i + 1} <span style="color:var(--text-muted);font-weight:400;">(chunk ${escapeHtml(String(chunkLabel))})</span></span>
                <i class="fas fa-chevron-down" style="font-size:0.65rem;color:var(--text-muted);transition:transform 0.2s;"></i>
            </div>
            <p style="font-size:0.78rem;color:var(--text-muted);margin-top:4px;">${preview}...</p>
            <div class="evidence-full"><p style="font-size:0.78rem;color:var(--text-secondary);line-height:1.7;">${fullText}</p></div>
        </div>`;
    }).join('') : '<p style="font-size:0.78rem;color:var(--text-muted);">No evidence snippets available.</p>';

    // ── Stock chart ──
    displayTechnicalResults(data.technical_analysis);
    renderCombinedInsight(data);
    // ── Charts ──
    renderCharts(data);
}

function displayTechnicalResults(techData) {
    if (!techData || !techData.success) return;
    const chartCard = document.getElementById('stockChartCard');
    if (chartCard) chartCard.classList.remove('hidden');

    // Backend returns `chart_json` (not `chart`)
    const plotData = techData.chart_json || techData.chart;
    if (plotData && window.Plotly) {
        try {
            const isDark = document.documentElement.getAttribute('data-theme') !== 'light';
            const pd = typeof plotData === 'string' ? JSON.parse(plotData) : plotData;
            
            // Sync container height with layout height from backend
            const container = document.getElementById('plotlyChartContainer');
            if (pd.layout && pd.layout.height) {
                container.style.height = pd.layout.height + 'px';
            }
            
            const layout = { ...pd.layout, plot_bgcolor: 'transparent', paper_bgcolor: 'transparent', font: { color: isDark ? '#94A3B8' : '#64748B', family: 'Inter' }, xaxis: { ...pd.layout?.xaxis, gridcolor: isDark ? 'rgba(148,163,184,0.08)' : 'rgba(148,163,184,0.15)' }, yaxis: { ...pd.layout?.yaxis, gridcolor: isDark ? 'rgba(148,163,184,0.08)' : 'rgba(148,163,184,0.15)' } };
            Plotly.newPlot('plotlyChartContainer', pd.data, layout, { responsive: true, displayModeBar: false });
        } catch (e) { console.error('Plotly error:', e); }
    }

    // Update Technical Indicators panel with real stock data
    const ind = techData.indicators || {};
    const sig = techData.signal || {};
    const sum = techData.summary || {};

    // Update Technical Indicators card
    const techContent = document.getElementById('technicalContent');
    if (techContent) {
        const rec = toCanonicalRecommendationLabel(sig.recommendation || 'HOLD');
        const recColor = rec === 'BUY' ? 'var(--success)' : rec === 'SELL' ? 'var(--danger)' : 'var(--warning)';
        const rsi = ind.rsi_14 != null ? ind.rsi_14.toFixed(1) : 'N/A';
        const sma20 = ind.sma_20 != null ? '$' + ind.sma_20.toFixed(2) : 'N/A';
        const sma50 = ind.sma_50 != null ? '$' + ind.sma_50.toFixed(2) : 'N/A';
        const price = ind.current_price != null ? '$' + ind.current_price.toFixed(2) : 'N/A';
        const ret1d = ind.ret_1d != null ? (ind.ret_1d * 100).toFixed(2) + '%' : 'N/A';
        techContent.innerHTML = `
            <div style="display:flex;align-items:baseline;gap:12px;margin-bottom:12px;">
                <span style="font-size:1.4rem;font-weight:800;color:${recColor};">${rec}</span>
                <span style="font-size:0.78rem;color:var(--text-muted);">Score: ${(sig.score || 0).toFixed(2)}</span>
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
                <div style="background:var(--bg-input);padding:8px 12px;border-radius:var(--radius-sm);border:1px solid var(--border);">
                    <div style="font-size:0.65rem;color:var(--text-muted);text-transform:uppercase;">Price</div>
                    <div style="font-size:0.9rem;font-weight:700;color:var(--text-primary);">${price}</div>
                </div>
                <div style="background:var(--bg-input);padding:8px 12px;border-radius:var(--radius-sm);border:1px solid var(--border);">
                    <div style="font-size:0.65rem;color:var(--text-muted);text-transform:uppercase;">RSI (14)</div>
                    <div style="font-size:0.9rem;font-weight:700;color:var(--text-primary);">${rsi}</div>
                </div>
                <div style="background:var(--bg-input);padding:8px 12px;border-radius:var(--radius-sm);border:1px solid var(--border);">
                    <div style="font-size:0.65rem;color:var(--text-muted);text-transform:uppercase;">SMA 20</div>
                    <div style="font-size:0.9rem;font-weight:700;color:var(--text-primary);">${sma20}</div>
                </div>
                <div style="background:var(--bg-input);padding:8px 12px;border-radius:var(--radius-sm);border:1px solid var(--border);">
                    <div style="font-size:0.65rem;color:var(--text-muted);text-transform:uppercase;">SMA 50</div>
                    <div style="font-size:0.9rem;font-weight:700;color:var(--text-primary);">${sma50}</div>
                </div>
                <div style="background:var(--bg-input);padding:8px 12px;border-radius:var(--radius-sm);border:1px solid var(--border);">
                    <div style="font-size:0.65rem;color:var(--text-muted);text-transform:uppercase;">1D Return</div>
                    <div style="font-size:0.9rem;font-weight:700;color:var(--text-primary);">${ret1d}</div>
                </div>
                <div style="background:var(--bg-input);padding:8px 12px;border-radius:var(--radius-sm);border:1px solid var(--border);">
                    <div style="font-size:0.65rem;color:var(--text-muted);text-transform:uppercase;">Trend</div>
                    <div style="font-size:0.78rem;font-weight:600;color:var(--text-primary);">${sum.trend || 'N/A'}</div>
                </div>
            </div>
            ${sig.explanation ? `<p style="font-size:0.75rem;color:var(--text-muted);margin-top:10px;line-height:1.5;">${sig.explanation}</p>` : ''}
        `;
    }

    // Update KPI signal badge too
    const kpiSig = document.getElementById('kpiSignal');
    if (kpiSig && sig.recommendation) {
        const rec = toCanonicalRecommendationLabel(sig.recommendation);
        kpiSig.textContent = rec;
        kpiSig.className = 'kpi-value ' + rec.toLowerCase();
        const kpiSub = document.getElementById('kpiSignalSub');
        if (kpiSub) kpiSub.textContent = `Stock Score: ${(sig.score || 0).toFixed(2)}`;
    }
}

// ══════════════════════ CHARTS ════════════════════════════════════
function renderCharts(data) {
    Object.values(dashboardCharts).forEach(c => c.destroy?.());
    dashboardCharts = {};
    const isDark = document.documentElement.getAttribute('data-theme') !== 'light';
    const gridColor = isDark ? 'rgba(148,163,184,0.1)' : 'rgba(148,163,184,0.2)';
    const textColor = isDark ? '#94A3B8' : '#64748B';

    const emotions = getEmotions(data);
    const signal = data?.signal || {};
    const comp = signal.components || {};

    // Emotion Donut
    const sCtx = document.getElementById('sentimentChart');
    if (sCtx) {
        const labels = emotions.length ? emotions.map(e => e.label.charAt(0).toUpperCase() + e.label.slice(1)) : ['Positive', 'Neutral', 'Negative'];
        const values = emotions.length ? emotions.map(e => Math.round(e.score * 100)) : [33, 34, 33];
        const palette = ['#818CF8', '#34D399', '#FBBF24', '#F87171', '#A78BFA', '#FB923C', '#22D3EE'];
        dashboardCharts.sentiment = new Chart(sCtx, {
            type: 'doughnut',
            data: { labels, datasets: [{ data: values, backgroundColor: palette.slice(0, labels.length), borderWidth: 0, hoverBorderWidth: 2, hoverBorderColor: isDark ? '#1E293B' : '#fff' }] },
            options: { responsive: true, maintainAspectRatio: false, cutout: '65%', plugins: { legend: { position: 'bottom', labels: { color: textColor, font: { size: 10, family: 'Inter' }, padding: 8, usePointStyle: true, pointStyleWidth: 8 } } } }
        });
    }

    // Signal Radar
    const tCtx = document.getElementById('technicalChart');
    if (tCtx) {
        dashboardCharts.technical = new Chart(tCtx, {
            type: 'radar',
            data: {
                labels: ['Sentiment', 'Emotion', 'Technical', 'Composite'],
                datasets: [{ label: 'Strength', data: [Math.abs(toNum(comp.sentiment_score, 0)), Math.abs(toNum(comp.emotion_score, 0)), Math.abs(toNum(comp.technical_score, 0)), Math.abs(toNum(signal.score, 0))], borderColor: '#818CF8', backgroundColor: 'rgba(129,140,248,0.15)', pointBackgroundColor: '#818CF8', pointRadius: 4, borderWidth: 2 }]
            },
            options: { responsive: true, maintainAspectRatio: false, scales: { r: { min: 0, max: 1, ticks: { stepSize: 0.2, color: textColor, backdropColor: 'transparent', font: { size: 9 } }, grid: { color: gridColor }, angleLines: { color: gridColor }, pointLabels: { color: textColor, font: { size: 10, family: 'Inter' } } } }, plugins: { legend: { display: false } } }
        });
    }

    // Emotion Timeline (bar chart)
    const eCtx = document.getElementById('emotionTimelineChart');
    if (eCtx && emotions.length) {
        const labels = emotions.map(e => e.label.charAt(0).toUpperCase() + e.label.slice(1));
        const values = emotions.map(e => Math.round(e.score * 100));
        const bgColors = emotions.map((e, i) => ['#818CF8', '#34D399', '#FBBF24', '#F87171', '#A78BFA', '#FB923C'][i % 6]);
        dashboardCharts.emotionTimeline = new Chart(eCtx, {
            type: 'bar',
            data: { labels, datasets: [{ label: 'Score %', data: values, backgroundColor: bgColors, borderRadius: 6, borderSkipped: false, barPercentage: 0.6 }] },
            options: { responsive: true, maintainAspectRatio: false, indexAxis: 'y', scales: { x: { grid: { color: gridColor }, ticks: { color: textColor, font: { size: 9 } }, max: 100 }, y: { grid: { display: false }, ticks: { color: textColor, font: { size: 10, family: 'Inter' } } } }, plugins: { legend: { display: false } } }
        });
    }
}

// ══════════════════════ CHAT ═════════════════════════════════════
function setupChat() {
    const b = (id, ev, fn) => { const el = document.getElementById(id); if (el) el.addEventListener(ev, fn); };
    b('chatFab', 'click', toggleChatOverlay);
    b('closeChatOverlay', 'click', toggleChatOverlay);
    b('sendChatOverlay', 'click', () => sendChat('Overlay'));
    b('chatInputOverlay', 'keypress', e => { if (e.key === 'Enter') sendChat('Overlay'); });
    b('sendChatMain', 'click', () => sendChat('Main'));
    b('chatInputMain', 'keypress', e => { if (e.key === 'Enter') sendChat('Main'); });
}

function toggleChatOverlay() {
    document.getElementById('chatOverlay').classList.toggle('hidden');
    if (!document.getElementById('chatOverlay').classList.contains('hidden')) {
        document.getElementById('chatInputOverlay').focus();
    }
}

async function sendChat(target) {
    const input = document.getElementById(`chatInput${target}`);
    const msg = input.value.trim();
    if (!msg) return;
    if (!currentDocumentId) { showToast('Analyze a document first', 'error'); return; }

    addChatMsg(msg, 'user', target);
    input.value = '';
    showTyping(target, true);

    try {
        const res = await fetch(`${API_BASE}/api/rag-query`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ question: msg, document_id: currentDocumentId })
        });
        showTyping(target, false);
        if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error(e.detail || `HTTP ${res.status}`); }
        const data = await res.json();
        if (data.success === false) {
            throw new Error(data?.data?.error || 'RAG query failed');
        }
        const body = data.data || {};
        let answer = body.answer || 'No response.';
        if ((body.answer || '').toLowerCase().includes('not in the document') || (body.answer || '').toLowerCase().includes('could not find')) {
            answer = `Info: ${body.answer}`;
        }
        if (body.retrieved_chunks?.length) {
            answer += '\n\n📎 Sources:';
            body.retrieved_chunks.forEach((s, i) => { answer += `\n[${i + 1}] ${(s.text || '').substring(0, 80)}...`; });
        }
        addChatMsg(answer, 'assistant', target);
    } catch (err) {
        showTyping(target, false);
        addChatMsg('Error: ' + err.message, 'assistant', target);
    }
}

function addChatMsg(text, sender, target) {
    const container = document.getElementById(`chatMessages${target}`);
    const div = document.createElement('div');
    div.className = `chat-msg ${sender}`;
    div.innerHTML = `<p style="font-size:0.82rem;white-space:pre-wrap;">${text}</p>`;
    container.appendChild(div);
    container.scrollTop = container.scrollHeight;
    // Sync between main and overlay
    const other = target === 'Main' ? 'Overlay' : 'Main';
    const otherContainer = document.getElementById(`chatMessages${other}`);
    if (otherContainer) {
        const clone = div.cloneNode(true);
        otherContainer.appendChild(clone);
        otherContainer.scrollTop = otherContainer.scrollHeight;
    }
}

function showTyping(target, show) {
    const el = document.getElementById(`typing${target}`);
    if (el) el.classList.toggle('hidden', !show);
}

// ══════════════════════ EXPORT ═══════════════════════════════════
function setupExport() {
    const b = (id, ev, fn) => { const el = document.getElementById(id); if (el) el.addEventListener(ev, fn); };
    b('topExportPdf', 'click', () => doExport('pdf'));
    b('topExportCsv', 'click', () => doExport('csv'));
    b('exportPdfCard', 'click', () => doExport('pdf'));
    b('exportCsvCard', 'click', () => doExport('csv'));
}

async function doExport(format) {
    if (!currentDocumentId) { showToast('Analyze a document first to enable export', 'error'); return; }
    if (!currentData) { showToast('No analysis data available for export', 'error'); return; }
    showToast(`Generating ${format.toUpperCase()}...`, 'info');
    try {
        const res = await fetch(`${API_BASE}/api/export/${currentDocumentId}?format=${format}`);
        const contentType = (res.headers.get('content-type') || '').toLowerCase();
        if (!res.ok || contentType.includes('application/json')) {
            const e = await res.json().catch(() => ({}));
            throw new Error(e?.data?.error || e.detail || `HTTP ${res.status}`);
        }
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url; a.download = `financial-analysis.${format}`; document.body.appendChild(a); a.click();
        URL.revokeObjectURL(url); a.remove();
        showToast(`${format.toUpperCase()} exported!`, 'success');
    } catch (err) {
        showToast('Export failed: ' + err.message, 'error');
    }
}

// ══════════════════════ MISC ════════════════════════════════════
function setupMisc() {
    document.getElementById('toggleEvidence')?.addEventListener('click', () => {
        const content = document.getElementById('evidenceContent');
        content.classList.toggle('hidden');
        const icon = document.querySelector('#toggleEvidence i');
        if (icon) icon.style.transform = content.classList.contains('hidden') ? 'rotate(-90deg)' : '';
    });
    document.getElementById('toggleCombinedEvidence')?.addEventListener('click', () => {
        const content = document.getElementById('combinedEvidenceContent');
        if (!content) return;
        content.classList.toggle('hidden');
    });
}

// ══════════════════════ UI HELPERS ═══════════════════════════════
function showProgress(title, sub) {
    document.getElementById('progressText').textContent = title || 'Processing...';
    document.getElementById('progressSub').textContent = sub || '';
    document.getElementById('progressBar').style.width = '30%';
    document.getElementById('progressOverlay').classList.remove('hidden');
    // Animate progress
    setTimeout(() => document.getElementById('progressBar').style.width = '60%', 2000);
    setTimeout(() => document.getElementById('progressBar').style.width = '85%', 8000);
}

function hideProgress() {
    document.getElementById('progressBar').style.width = '100%';
    setTimeout(() => document.getElementById('progressOverlay').classList.add('hidden'), 300);
}

function setStatus(state) {
    const badge = document.getElementById('statusBadge');
    if (!badge) return;
    if (state === 'analyzing') {
        badge.className = 'status-badge analyzing';
        badge.innerHTML = '<span class="dot"></span> Analyzing';
    } else {
        badge.className = 'status-badge';
        badge.innerHTML = '<span class="dot"></span> Ready';
    }
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    const icons = { success: 'fa-check-circle', error: 'fa-circle-xmark', info: 'fa-circle-info' };
    toast.innerHTML = `<i class="fas ${icons[type] || icons.info}"></i><span>${message}</span>`;
    container.appendChild(toast);
    setTimeout(() => { toast.style.opacity = '0'; setTimeout(() => toast.remove(), 300); }, 3500);
}
