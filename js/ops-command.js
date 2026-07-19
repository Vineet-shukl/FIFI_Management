/**
 * StadiumPulse AI — Ops Command Dashboard Client
 * Handles live heatmap, crowd streaming, NL queries, incidents, and simulation controls.
 */

// Auto-detect: use live backend on localhost, demo mode when deployed
const IS_LOCAL = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1';
const API_BASE = IS_LOCAL ? 'http://localhost:8000' : null;

// ─── DOM ───
const matchClock     = document.getElementById('matchClock');
const phaseLabel     = document.getElementById('phaseLabel');
const overallDensity = document.getElementById('overallDensity');
const totalOccupancy = document.getElementById('totalOccupancy');
const totalCapacity  = document.getElementById('totalCapacity');
const zoneListEl     = document.getElementById('zoneList');
const recoList       = document.getElementById('recoList');
const recoCount      = document.getElementById('recoCount');
const noAlerts       = document.getElementById('noAlerts');
const queryInput     = document.getElementById('queryInput');
const queryBtn       = document.getElementById('queryBtn');
const queryResult    = document.getElementById('queryResult');
const incidentInput  = document.getElementById('incidentInput');
const summarizeBtn   = document.getElementById('summarizeBtn');
const incidentList   = document.getElementById('incidentList');
const tooltip        = document.getElementById('tooltip');
const tooltipName    = document.getElementById('tooltipName');
const tooltipStat    = document.getElementById('tooltipStat');

// ─── State ───
let currentState = null;
let eventSource = null;
let previousAlerts = new Set();

// ─── Color Mapping ───
function densityColor(pct) {
  if (pct < 50) return 'rgba(34,197,94,0.35)';
  if (pct < 75) return 'rgba(251,191,36,0.45)';
  if (pct < 85) return 'rgba(251,146,60,0.5)';
  return 'rgba(248,113,113,0.55)';
}
function densityTextColor(pct) {
  if (pct < 50) return 'var(--pitch)';
  if (pct < 75) return 'var(--gold)';
  if (pct < 85) return 'var(--orange)';
  return 'var(--red)';
}
function trendArrow(trend) {
  if (trend === 'rising') return '↑';
  if (trend === 'falling') return '↓';
  return '→';
}
function trendClass(trend) {
  if (trend === 'rising') return 'trend-up';
  if (trend === 'falling') return 'trend-down';
  return 'trend-stable';
}

// ─── Heatmap Update ───
function updateHeatmap(state) {
  if (!state || !state.zones) return;

  // Update clock
  const min = state.match_minute;
  if (min < 0) {
    matchClock.textContent = `T${Math.floor(min)}'`;
  } else {
    matchClock.textContent = `${Math.floor(min)}'`;
  }
  phaseLabel.textContent = state.phase_label;
  overallDensity.textContent = `${state.overall_density}%`;
  overallDensity.style.color = densityTextColor(state.overall_density);
  totalOccupancy.textContent = state.total_occupancy.toLocaleString();
  totalCapacity.textContent = state.total_capacity.toLocaleString();

  // Update zones
  for (const zone of state.zones) {
    // SVG zone shape
    const shape = document.getElementById(`zone-${zone.id}`);
    if (shape) {
      shape.setAttribute('fill', densityColor(zone.density));
      // Add pulsing for critical zones
      if (zone.density >= 85) {
        shape.style.animation = 'zonePulse 1.5s infinite';
      } else {
        shape.style.animation = 'none';
      }
    }

    // SVG percentage label
    const pctLabel = document.getElementById(`pct-${zone.id}`);
    if (pctLabel) {
      pctLabel.textContent = `${zone.density}%`;
    }

    // Sidebar zone item
    const item = document.getElementById(`sidebar-${zone.id}`);
    if (item) {
      const pct = item.querySelector('.zone-pct');
      const fill = item.querySelector('.zone-bar-fill');
      const trendEl = item.querySelector('.zone-trend');
      const throughputEl = item.querySelector('.zone-throughput');

      pct.textContent = `${zone.density}%`;
      pct.style.color = densityTextColor(zone.density);
      fill.style.width = `${zone.density}%`;
      fill.style.background = densityColor(zone.density);
      trendEl.textContent = `${trendArrow(zone.trend)} ${zone.trend}`;
      trendEl.className = `zone-trend ${trendClass(zone.trend)}`;
      throughputEl.textContent = `${zone.throughput}/hr`;
    }
  }

  // Update recommendations
  updateRecommendations(state.alerts);
}

// ─── Build Zone Sidebar ───
function buildZoneSidebar(zones) {
  // Keep the title
  const title = zoneListEl.querySelector('.sidebar-title');
  zoneListEl.innerHTML = '';
  if (title) zoneListEl.appendChild(title);

  for (const zone of zones) {
    const div = document.createElement('div');
    div.className = 'zone-item';
    div.id = `sidebar-${zone.id}`;
    div.innerHTML = `
      <div class="zone-header">
        <span class="zone-name">${zone.name}</span>
        <span class="zone-pct" style="color:${densityTextColor(zone.density)}">${zone.density}%</span>
      </div>
      <div class="zone-bar">
        <div class="zone-bar-fill" style="width:${zone.density}%; background:${densityColor(zone.density)}"></div>
      </div>
      <div class="zone-meta">
        <span class="zone-trend ${trendClass(zone.trend)}">${trendArrow(zone.trend)} ${zone.trend}</span>
        <span class="zone-throughput">${zone.throughput}/hr</span>
      </div>
    `;
    zoneListEl.appendChild(div);
  }
}

// ─── Recommendations ───
function updateRecommendations(alerts) {
  const count = alerts ? alerts.length : 0;
  recoCount.textContent = count;

  if (count === 0) {
    noAlerts.style.display = 'block';
    // Clear old cards after a delay
    const cards = recoList.querySelectorAll('.reco-card');
    cards.forEach(c => c.remove());
    return;
  }

  noAlerts.style.display = 'none';

  // Track new alerts to avoid duplicating cards
  const currentAlertIds = new Set(alerts.map(a => a.zone_id));

  // Remove cards for zones no longer alerting
  const existingCards = recoList.querySelectorAll('.reco-card');
  existingCards.forEach(card => {
    if (!currentAlertIds.has(card.dataset.zoneId)) {
      card.remove();
    }
  });

  for (const alert of alerts) {
    let card = recoList.querySelector(`.reco-card[data-zone-id="${alert.zone_id}"]`);

    if (!card) {
      card = document.createElement('div');
      card.className = `reco-card ${alert.level === 'critical' ? 'critical' : ''}`;
      card.dataset.zoneId = alert.zone_id;
      card.innerHTML = `
        <div class="reco-card-header">
          <div>
            <span class="badge ${alert.level === 'critical' ? 'badge-red' : 'badge-orange'}">${alert.level}</span>
            <span class="reco-zone">${alert.zone_name}</span>
          </div>
          <button class="reco-dismiss" title="Dismiss">&times;</button>
        </div>
        <div class="reco-body">
          ${alert.zone_name} at <strong>${alert.density.toFixed(0)}%</strong> capacity (${alert.trend} ${trendArrow(alert.trend)}). Throughput: ${alert.throughput}/hr.
          ${alert.level === 'critical' ? '<br>⚠️ Recommend opening adjacent gates and redirecting foot traffic.' : '<br>📊 Monitor closely — approaching threshold.'}
        </div>
      `;
      card.querySelector('.reco-dismiss').addEventListener('click', () => card.remove());
      recoList.appendChild(card);
    } else {
      // Update existing card
      const body = card.querySelector('.reco-body');
      body.innerHTML = `
        ${alert.zone_name} at <strong>${alert.density.toFixed(0)}%</strong> capacity (${alert.trend} ${trendArrow(alert.trend)}). Throughput: ${alert.throughput}/hr.
        ${alert.level === 'critical' ? '<br>⚠️ Recommend opening adjacent gates and redirecting foot traffic.' : '<br>📊 Monitor closely — approaching threshold.'}
      `;
      card.className = `reco-card ${alert.level === 'critical' ? 'critical' : ''}`;
    }
  }
}

// ─── SSE Crowd Stream ───
function connectCrowdStream() {
  if (!API_BASE) {
    // No backend — use demo data immediately
    useDemoData();
    return;
  }

  if (eventSource) eventSource.close();

  eventSource = new EventSource(`${API_BASE}/api/crowd/stream`);

  eventSource.onmessage = (event) => {
    try {
      const state = JSON.parse(event.data);
      if (!currentState) {
        buildZoneSidebar(state.zones);
      }
      currentState = state;
      updateHeatmap(state);
    } catch (e) {
      console.error('Parse error:', e);
    }
  };

  eventSource.onerror = () => {
    console.warn('SSE connection lost, retrying...');
    phaseLabel.textContent = 'Reconnecting...';
    setTimeout(() => {
      if (eventSource.readyState === EventSource.CLOSED) {
        startPolling();
      }
    }, 5000);
  };
}

// Polling fallback
let pollInterval = null;
function startPolling() {
  if (pollInterval) return;
  console.log('Falling back to polling...');
  pollInterval = setInterval(async () => {
    try {
      const resp = await fetch(`${API_BASE}/api/crowd/state`);
      const state = await resp.json();
      if (!currentState) buildZoneSidebar(state.zones);
      currentState = state;
      updateHeatmap(state);
    } catch (e) {
      // Backend not running — use demo data
      if (!currentState) {
        useDemoData();
      }
    }
  }, 2000);
}

// ─── Demo Data ───
function useDemoData() {
  const demoZones = [
    { id: 'north_stand', name: 'North Stand', capacity: 12000, occupancy: 8400, density: 70, density_level: 'medium', trend: 'rising', throughput: 340, adjacent: [] },
    { id: 'south_stand', name: 'South Stand', capacity: 12000, occupancy: 7200, density: 60, density_level: 'medium', trend: 'stable', throughput: 280, adjacent: [] },
    { id: 'east_concourse', name: 'East Concourse', capacity: 8000, occupancy: 5760, density: 72, density_level: 'medium', trend: 'rising', throughput: 410, adjacent: [] },
    { id: 'west_concourse', name: 'West Concourse', capacity: 8000, occupancy: 3600, density: 45, density_level: 'low', trend: 'stable', throughput: 190, adjacent: [] },
    { id: 'gate_plaza_a', name: 'Gate Plaza A', capacity: 6000, occupancy: 4080, density: 68, density_level: 'medium', trend: 'rising', throughput: 520, adjacent: [] },
    { id: 'gate_plaza_b', name: 'Gate Plaza B', capacity: 6000, occupancy: 2280, density: 38, density_level: 'low', trend: 'falling', throughput: 150, adjacent: [] },
    { id: 'food_court_l1', name: 'Food Court Level 1', capacity: 4000, occupancy: 2800, density: 70, density_level: 'medium', trend: 'rising', throughput: 310, adjacent: [] },
    { id: 'food_court_l2', name: 'Food Court Level 2', capacity: 3000, occupancy: 1200, density: 40, density_level: 'low', trend: 'stable', throughput: 130, adjacent: [] },
  ];

  const demoState = {
    match_minute: -55,
    phase: 'pre_match',
    phase_label: 'Pre-Match (55 min to kickoff)',
    total_occupancy: 35320,
    total_capacity: 59000,
    overall_density: 59.9,
    zones: demoZones,
    alerts: [],
    timestamp: Date.now() / 1000,
  };

  currentState = demoState;
  buildZoneSidebar(demoState.zones);
  updateHeatmap(demoState);

  // Animate demo data
  setInterval(() => {
    for (const z of demoState.zones) {
      const delta = (Math.random() - 0.45) * z.capacity * 0.02;
      z.occupancy = Math.max(0, Math.min(z.capacity, z.occupancy + delta));
      z.density = Math.round((z.occupancy / z.capacity) * 100 * 10) / 10;
      z.density_level = z.density < 50 ? 'low' : z.density < 75 ? 'medium' : z.density < 85 ? 'high' : 'critical';
      z.trend = delta > 0 ? 'rising' : delta < -z.capacity * 0.005 ? 'falling' : 'stable';
      z.throughput = Math.max(50, z.throughput + Math.floor((Math.random() - 0.5) * 40));
    }
    demoState.match_minute += 0.5;
    if (demoState.match_minute >= 0) demoState.phase_label = `1st Half — ${Math.floor(demoState.match_minute)}'`;
    demoState.total_occupancy = demoState.zones.reduce((s, z) => s + z.occupancy, 0);
    demoState.overall_density = Math.round((demoState.total_occupancy / demoState.total_capacity) * 100 * 10) / 10;
    demoState.alerts = demoState.zones.filter(z => z.density >= 75).map(z => ({
      zone_id: z.id, zone_name: z.name, density: z.density,
      level: z.density >= 85 ? 'critical' : 'warning',
      trend: z.trend, throughput: z.throughput, match_minute: demoState.match_minute,
    }));
    updateHeatmap(demoState);
  }, 2000);
}

// ─── NL Query ───
async function submitQuery() {
  const question = queryInput.value.trim();
  if (!question) return;

  queryResult.classList.add('active');
  queryResult.innerHTML = '<span style="color:var(--muted)">⏳ Analyzing...</span>';
  queryBtn.disabled = true;

  if (!API_BASE) {
    await new Promise(r => setTimeout(r, 800));
    queryResult.innerHTML = getDemoOpsAnswer(question);
    queryBtn.disabled = false;
    return;
  }

  try {
    const resp = await fetch(`${API_BASE}/api/ops/query`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
    });

    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);

    let fullText = '';
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const data = line.slice(6).trim();
        if (data === '[DONE]') continue;
        try {
          const parsed = JSON.parse(data);
          if (parsed.text) {
            fullText += parsed.text;
            queryResult.innerHTML = formatMd(fullText);
          }
        } catch (e) {}
      }
    }
  } catch (err) {
    queryResult.innerHTML = getDemoOpsAnswer(question);
  }

  queryBtn.disabled = false;
}

function getDemoOpsAnswer(q) {
  return `<strong>📊 Ops Analysis</strong><br><br>Based on current simulation data:<br><br>The East Concourse and Gate Plaza A are showing the highest density (72% and 68%). At current trend, East Concourse may reach 85% within 15 minutes of halftime.<br><br><strong>Recommended Actions:</strong><br>1. Pre-position stewards at East Concourse junctions<br>2. Prepare to open auxiliary Gate D<br>3. Direct fans to West Concourse food options<br><br><strong>Confidence:</strong> Medium`;
}

// ─── Incident Summarizer ───
async function submitIncidents() {
  const reports = incidentInput.value.trim();
  if (!reports) return;

  summarizeBtn.disabled = true;
  summarizeBtn.textContent = '⏳ Analyzing...';
  incidentList.innerHTML = '<div style="color:var(--muted); font-size:0.85rem; padding:12px;">Processing reports...</div>';

  if (!API_BASE) {
    await new Promise(r => setTimeout(r, 1000));
    incidentList.innerHTML = getDemoIncidents();
    summarizeBtn.disabled = false;
    summarizeBtn.textContent = '✨ AI Summarize';
    return;
  }

  try {
    const resp = await fetch(`${API_BASE}/api/ops/summarize-incidents`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reports }),
    });

    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);

    let fullText = '';
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const data = line.slice(6).trim();
        if (data === '[DONE]') continue;
        try {
          const parsed = JSON.parse(data);
          if (parsed.text) {
            fullText += parsed.text;
            incidentList.innerHTML = formatMd(fullText);
          }
        } catch (e) {}
      }
    }
  } catch (err) {
    incidentList.innerHTML = getDemoIncidents();
  }

  summarizeBtn.disabled = false;
  summarizeBtn.textContent = '✨ AI Summarize';
}

function getDemoIncidents() {
  return `
    <div class="incident-card">
      <div class="incident-card-header">
        <span class="badge badge-red">P1 · Medical</span>
      </div>
      <div class="incident-card-body">
        <strong>Fan collapse near Section 118</strong><br>
        Adult male collapsed near food court. Dispatch medical team. Nearest AED at Section 120.
      </div>
    </div>
    <div class="incident-card">
      <div class="incident-card-header">
        <span class="badge badge-orange">P2 · Crowd</span>
      </div>
      <div class="incident-card-body">
        <strong>Congestion at Gate B</strong><br>
        Queue exceeding 200, 15+ min wait. Open additional screening lane. Redirect to Gate C.
      </div>
    </div>
    <div class="incident-card">
      <div class="incident-card-header">
        <span class="badge badge-yellow">P3 · Facility</span>
      </div>
      <div class="incident-card-body">
        <strong>Restroom out of service</strong><br>
        R1 (Section 104) plumbing issue. Direct fans to R2 (Section 118, 120m).
      </div>
    </div>
  `;
}

// ─── Simulation Controls ───
document.querySelectorAll('.sim-controls button[data-speed]').forEach(btn => {
  btn.addEventListener('click', async () => {
    document.querySelectorAll('.sim-controls button[data-speed]').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    try {
      await fetch(`${API_BASE}/api/sim/control`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ speed: parseFloat(btn.dataset.speed) }),
      });
    } catch (e) {}
  });
});

document.querySelectorAll('.sim-controls button[data-jump]').forEach(btn => {
  btn.addEventListener('click', async () => {
    try {
      await fetch(`${API_BASE}/api/sim/control`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ match_minute: parseFloat(btn.dataset.jump) }),
      });
    } catch (e) {}
  });
});

// ─── Tooltip ───
document.querySelectorAll('.zone-shape').forEach(shape => {
  shape.addEventListener('mouseenter', (e) => {
    const zoneId = shape.id.replace('zone-', '');
    if (!currentState) return;
    const zone = currentState.zones.find(z => z.id === zoneId);
    if (!zone) return;

    tooltipName.textContent = zone.name;
    tooltipStat.innerHTML = `Density: <strong>${zone.density}%</strong> · ${zone.trend} ${trendArrow(zone.trend)}<br>Occupancy: ${zone.occupancy.toLocaleString()} / ${zone.capacity.toLocaleString()}<br>Throughput: ${zone.throughput}/hr`;
    tooltip.classList.add('visible');
  });

  shape.addEventListener('mousemove', (e) => {
    const container = document.querySelector('.heatmap-container');
    const rect = container.getBoundingClientRect();
    tooltip.style.left = (e.clientX - rect.left + 12) + 'px';
    tooltip.style.top = (e.clientY - rect.top - 10) + 'px';
  });

  shape.addEventListener('mouseleave', () => {
    tooltip.classList.remove('visible');
  });
});

// ─── Markdown helper ───
function formatMd(text) {
  return text
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/\n/g, '<br>')
    .replace(/^- (.+)/gm, '• $1');
}

// ─── Event Listeners ───
queryBtn.addEventListener('click', submitQuery);
queryInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') submitQuery(); });
summarizeBtn.addEventListener('click', submitIncidents);

// ─── Add zone pulse animation ───
const style = document.createElement('style');
style.textContent = `
  @keyframes zonePulse {
    0% { opacity: 1; }
    50% { opacity: 0.6; }
    100% { opacity: 1; }
  }
`;
document.head.appendChild(style);

// ─── Init ───
connectCrowdStream();

// Only set fallback timer when using live backend
if (API_BASE) {
  setTimeout(() => {
    if (!currentState) {
      console.log('Backend not detected, using demo data');
      useDemoData();
    }
  }, 3000);
}
