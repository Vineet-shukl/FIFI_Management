/**
 * StadiumPulse AI — Fan Copilot Client
 * Handles chat, voice input/output, matchday planner, and SSE streaming.
 */

// Auto-detect: use local backend if on localhost, otherwise pure demo mode
const IS_LOCAL = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1';
const API_BASE = IS_LOCAL ? 'http://localhost:8000' : null;

// ─── DOM ───
const welcomeScreen = document.getElementById('welcomeScreen');
const chatMessages  = document.getElementById('chatMessages');
const chatInput     = document.getElementById('chatInput');
const sendBtn       = document.getElementById('sendBtn');
const micBtn        = document.getElementById('micBtn');
const ttsToggle     = document.getElementById('ttsToggle');
const typingInd     = document.getElementById('typingIndicator');
const langSelect    = document.getElementById('langSelect');
const drawerOverlay = document.getElementById('drawerOverlay');
const drawerClose   = document.getElementById('drawerClose');
const generatePlan  = document.getElementById('generatePlanBtn');
const seatInput     = document.getElementById('seatInput');
const kickoffInput  = document.getElementById('kickoffInput');

// ─── State ───
let history = [];
let isStreaming = false;
let ttsEnabled = false;
let recognition = null;
let isRecording = false;

// ─── Chat Core ───

function showChat() {
  welcomeScreen.classList.add('hidden');
  chatMessages.classList.add('active');
}

function addMessage(role, text, isHtml = false) {
  showChat();
  const div = document.createElement('div');
  div.className = `msg msg-${role}`;

  if (role === 'ai') {
    const label = document.createElement('div');
    label.className = 'ai-label';
    label.innerHTML = '<span class="dot"></span> StadiumPulse AI';
    div.appendChild(label);
  }

  const body = document.createElement('div');
  if (isHtml) {
    body.innerHTML = text;
  } else {
    body.innerHTML = formatMarkdown(text);
  }
  div.appendChild(body);

  // RTL detection
  if (/[\u0600-\u06FF\u0750-\u077F]/.test(text)) {
    div.dir = 'rtl';
  }

  chatMessages.appendChild(div);
  scrollToBottom();
  return div;
}

function formatMarkdown(text) {
  return text
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/\n/g, '<br>')
    .replace(/^- (.+)/gm, '• $1');
}

function scrollToBottom() {
  requestAnimationFrame(() => {
    chatMessages.scrollTop = chatMessages.scrollHeight;
  });
}

function showTyping() { typingInd.classList.add('active'); scrollToBottom(); }
function hideTyping() { typingInd.classList.remove('active'); }

// ─── Send Message ───

async function sendMessage(text) {
  if (!text.trim() || isStreaming) return;
  isStreaming = true;
  sendBtn.disabled = true;

  // Add user message
  addMessage('user', text);
  history.push({ role: 'user', content: text });
  chatInput.value = '';

  showTyping();

  // Build request
  const lang = langSelect.value === 'auto' ? null : langSelect.value;
  const body = {
    message: text,
    language: lang,
    history: history.slice(-6),
  };

  // If no backend available, go straight to demo
  if (!API_BASE) {
    hideTyping();
    const demoResp = getDemoResponse(text);
    addMessage('ai', demoResp);
    history.push({ role: 'model', content: demoResp });
    if (ttsEnabled && demoResp) speak(demoResp);
    isStreaming = false;
    sendBtn.disabled = false;
    chatInput.focus();
    return;
  }

  try {
    const response = await fetch(`${API_BASE}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });

    hideTyping();

    if (!response.ok) throw new Error(`HTTP ${response.status}`);

    // Stream SSE response
    const aiMsg = addMessage('ai', '');
    const bodyDiv = aiMsg.querySelector('div:last-child');
    let fullText = '';

    const reader = response.body.getReader();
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
            bodyDiv.innerHTML = formatMarkdown(fullText);
            scrollToBottom();
          }
        } catch (e) { /* skip parse errors */ }
      }
    }

    history.push({ role: 'model', content: fullText });

    // TTS
    if (ttsEnabled && fullText) {
      speak(fullText);
    }

  } catch (err) {
    hideTyping();
    console.error('Chat error:', err);
    // Fallback to demo response silently
    const demoResp = getDemoResponse(text);
    addMessage('ai', demoResp);
    history.push({ role: 'model', content: demoResp });
    if (ttsEnabled && demoResp) speak(demoResp);
  }

  isStreaming = false;
  sendBtn.disabled = false;
  chatInput.focus();
}

// ─── Demo Fallback ───

function getDemoResponse(msg) {
  const m = msg.toLowerCase();
  if (m.includes('gate c') || m.includes('puerta') || m.includes('porta'))
    return '🚪 **Gate C** is on the East Side at Ground Level. Enter and you\'ll find Food Court East 80m to your left. It\'s wheelchair accessible with a ramp. Nearest sections: 117-124.';
  if (m.includes('restroom') || m.includes('bathroom') || m.includes('baño'))
    return '🚻 The nearest restrooms are on Level 1: North (Section 104), East (Section 118), South (Section 136), West (Section 152). All are wheelchair accessible.';
  if (m.includes('food') || m.includes('eat') || m.includes('comida'))
    return '🍔 **Food Court East** (Level 1, Section 120): Burgers, Pizza, Tacos, Sushi, Halal Kitchen, Vegan Bites. **Food Court West** (Level 1, Section 150): BBQ, Pasta, Asian Wok, Kosher Deli. Opens 2 hrs before kickoff!';
  if (m.includes('prayer') || m.includes('mosque') || m.includes('صلاة'))
    return '🕌 **Prayer Room A**: Level 2, Room 215A (behind Section 215). Capacity 30. Ablution facility, prayer mats, Qibla direction. Opens 3 hrs before kickoff.\n**Prayer Room B**: Level 2, Room 235B. Smaller & quieter.';
  if (m.includes('wheelchair') || m.includes('accessible') || m.includes('accesible'))
    return '♿ Accessible gates: A, B, C, D, E, G, H. Gate F has stairs only — use Gate E or G.\n\n**Elevators:** E1 (North), E2 (East), E3 (South), E4 (West) connect all levels. Free wheelchairs at First Aid stations.';
  if (m.includes('first aid') || m.includes('medical') || m.includes('doctor'))
    return '🏥 **First Aid Stations:**\n- North: Level 1, behind Section 106\n- South: Level 1, behind Section 138\n- Mezzanine: Level 2, near Section 220\n\nAll open during match hours. AEDs available. For emergencies text HELP to +1-555-FIFA-26.';
  if (m.includes('prohibit') || m.includes('bag') || m.includes('allowed'))
    return '🚫 **Bag Policy:** Only clear bags (12"×6"×12") or small clutches (4.5"×6.5"). No backpacks.\n\n**Allowed:** Phone, sealed water (500ml), small flags, sunscreen, binoculars.\n**Not allowed:** Weapons, outside food, drones, pro cameras, noisemakers.\n\nFree bag check at Gate A & Gate E.';
  if (m.includes('train') || m.includes('transit') || m.includes('bus'))
    return '🚇 **By Train:** NJ Transit Meadowlands Rail from Secaucus Junction — every 10 min on matchday.\n**By Bus:** NJ Transit 160 from Port Authority, NYC.\n**Fan Shuttle:** Free from Times Square (4 hrs before kickoff).\n**Parking:** Lots A-K, $60 prepaid online only.';
  return '👋 Welcome to MetLife Stadium! I can help with gates, food, restrooms, prayer rooms, first aid, navigation, and more. Try asking a specific question!';
}

// ─── Matchday Planner ───

window.openDrawer = function() { drawerOverlay.classList.add('open'); };
function closeDrawer() { drawerOverlay.classList.remove('open'); }

async function generateMatchday() {
  const seat = seatInput.value.trim();
  const kickoff = kickoffInput.value.trim();
  if (!seat || !kickoff) return;

  closeDrawer();
  const query = `Plan my matchday — my seat is ${seat} and kickoff is at ${kickoff}`;
  addMessage('user', query);
  history.push({ role: 'user', content: query });
  showTyping();

  if (!API_BASE) {
    hideTyping();
    const demo = `⚽ **Your Matchday Plan — Seat ${seat}**\n\n🕐 **${kickoff} Kickoff**\n\n📍 **3 hrs before** — Arrive via NJ Transit (Meadowlands Line from Secaucus Junction)\n🚪 **2.5 hrs** — Enter **Gate A** (North End, wheelchair accessible)\n🎪 **2 hrs** — Visit the FIFA Family Fan Zone outside Gate A (face painting, kids area)\n🍔 **1.5 hrs** — Food at Food Court East, Level 1, Section 120 — try the Halal Kitchen!\n🪑 **45 min** — Head to your seat and watch warmups!\n⚽ **Kickoff!**\n🚻 **Halftime** — Nearest restroom + grab a snack\n📱 **Full time** — Exit via Gate A · NJ Transit trains run every 10 min post-match`;
    addMessage('ai', demo);
    history.push({ role: 'model', content: demo });
    return;
  }

  try {
    const response = await fetch(`${API_BASE}/api/plan-matchday`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ seat, kickoff, language: langSelect.value === 'auto' ? null : langSelect.value }),
    });

    hideTyping();
    if (!response.ok) throw new Error(`HTTP ${response.status}`);

    const aiMsg = addMessage('ai', '');
    const bodyDiv = aiMsg.querySelector('div:last-child');
    let fullText = '';

    const reader = response.body.getReader();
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
            bodyDiv.innerHTML = formatMarkdown(fullText);
            scrollToBottom();
          }
        } catch (e) {}
      }
    }
    history.push({ role: 'model', content: fullText });
  } catch (err) {
    hideTyping();
    const demo = `⚽ **Your Matchday Plan — Seat ${seat}**\n\n🕐 **${kickoff} Kickoff**\n\n📍 **3 hrs before** — Arrive via NJ Transit (Meadowlands Line)\n🚪 **2.5 hrs** — Enter **Gate A** (North End, accessible)\n🎪 **2 hrs** — Visit FIFA Fan Zone outside Gate A\n🍔 **1.5 hrs** — Food Court East (Level 1, Section 120)\n🪑 **45 min** — Head to your seat — warmups!\n⚽ **Kickoff!**\n🚻 **Halftime** — Nearest restroom + snacks\n📱 **Full time** — Exit via Gate A, trains every 10 min`;
    addMessage('ai', demo);
    history.push({ role: 'model', content: demo });
  }
}

// ─── Voice Input (Web Speech API) ───

function initVoice() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    micBtn.style.display = 'none';
    return;
  }

  recognition = new SpeechRecognition();
  recognition.continuous = false;
  recognition.interimResults = false;

  // Map language select to BCP-47 codes
  const langMap = {
    auto: '', en: 'en-US', es: 'es-ES', pt: 'pt-BR',
    ar: 'ar-SA', hi: 'hi-IN', fr: 'fr-FR', de: 'de-DE',
    ja: 'ja-JP', zh: 'zh-CN',
  };

  recognition.onstart = () => {
    isRecording = true;
    micBtn.classList.add('recording');
    micBtn.textContent = '⏹';
    chatInput.placeholder = 'Listening...';
  };

  recognition.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    chatInput.value = transcript;
    sendMessage(transcript);
  };

  recognition.onerror = (event) => {
    console.warn('Speech recognition error:', event.error);
    stopRecording();
  };

  recognition.onend = () => {
    stopRecording();
  };

  micBtn.addEventListener('click', () => {
    if (isRecording) {
      recognition.stop();
    } else {
      const lang = langSelect.value;
      recognition.lang = langMap[lang] || '';
      recognition.start();
    }
  });
}

function stopRecording() {
  isRecording = false;
  micBtn.classList.remove('recording');
  micBtn.textContent = '🎤';
  chatInput.placeholder = 'Ask about the stadium...';
}

// ─── TTS (Browser SpeechSynthesis) ───

function speak(text) {
  if (!window.speechSynthesis) return;
  window.speechSynthesis.cancel();

  // Strip markdown
  const clean = text.replace(/\*\*/g, '').replace(/[#\-•]/g, '').replace(/\n+/g, '. ');
  const utter = new SpeechSynthesisUtterance(clean);

  const langMap = {
    auto: '', en: 'en-US', es: 'es-ES', pt: 'pt-BR',
    ar: 'ar-SA', hi: 'hi-IN', fr: 'fr-FR', de: 'de-DE',
    ja: 'ja-JP', zh: 'zh-CN',
  };
  utter.lang = langMap[langSelect.value] || '';
  utter.rate = 1.0;
  window.speechSynthesis.speak(utter);
}

ttsToggle.addEventListener('click', () => {
  ttsEnabled = !ttsEnabled;
  ttsToggle.classList.toggle('active', ttsEnabled);
  ttsToggle.textContent = ttsEnabled ? '🔊' : '🔇';
});

// ─── Event Listeners ───

sendBtn.addEventListener('click', () => sendMessage(chatInput.value));
chatInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    sendMessage(chatInput.value);
  }
});

// Quick action buttons
document.querySelectorAll('.quick-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    sendMessage(btn.dataset.q);
  });
});

// Drawer
drawerClose.addEventListener('click', closeDrawer);
drawerOverlay.addEventListener('click', (e) => {
  if (e.target === drawerOverlay) closeDrawer();
});
generatePlan.addEventListener('click', generateMatchday);

// ─── Init ───
initVoice();
chatInput.focus();
