const tg = window.Telegram?.WebApp;
if (tg) {
  tg.ready();
  tg.expand();
  tg.setHeaderColor?.("#100d18");
  tg.setBackgroundColor?.("#100d18");
}

const API_BASE = (window.ZYRAXIS_API_BASE || "").replace(/\/$/, "");
const view = document.getElementById("view");
const toast = document.getElementById("toast");
const homeMarkup = view.innerHTML;
let accessToken = null;
let profile = null;

function notify(message) {
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(notify.timer);
  notify.timer = setTimeout(() => toast.classList.remove("show"), 2600);
}

function escapeHTML(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[char]));
}

async function api(path, options = {}) {
  if (!API_BASE) throw new Error("Mini App backend URL has not been configured.");
  if (!accessToken) throw new Error("Open ZyraXis inside Telegram to authenticate.");
  const response = await fetch(API_BASE + "/api/miniapp" + path, {
    method: options.method || "GET",
    headers: {
      "Authorization": "Bearer " + accessToken,
      ...(options.body ? { "Content-Type": "application/json" } : {})
    },
    body: options.body ? JSON.stringify(options.body) : undefined
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "Request failed.");
  return data;
}

async function authenticate() {
  if (!API_BASE) return notify("Backend URL is not configured yet.");
  if (!tg?.initData) return notify("Open this Mini App from the ZyraXis Telegram bot.");
  try {
    const response = await fetch(API_BASE + "/api/miniapp/session", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ init_data: tg.initData })
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || "Telegram authentication failed.");
    accessToken = data.access_token;
    profile = await api("/profile");
    notify("Connected to ZyraXis.");
  } catch (error) {
    notify(error.message);
  }
}

function setActive(name) {
  document.querySelectorAll(".nav-item").forEach(button => {
    button.classList.toggle("active", button.dataset.view === name);
  });
}

function render(name) {
  setActive(name);
  if (name === "home") {
    view.innerHTML = homeMarkup;
    bindHome();
    return;
  }
  if (name === "chat") return renderChat();
  if (name === "image") return renderImage();
  if (name === "history") return renderHistory();
  if (name === "memory") return renderMemory();
  if (name === "models") return renderModels();
  if (name === "mcp") return renderMCP();
  if (name === "profile") return renderProfile();
  if (name === "usage") return renderUsage();
  if (name === "plans") return renderPlans();
  const pages = {
    features: ["Explore ZyraXis", "Feature access is checked by the backend.", "Your AI tools"]
  };
  const page = pages[name] || pages.features;
  view.innerHTML = '<section class="subview"><p class="eyebrow">ZYRAXIS AI</p><h1>' + page[0] + '</h1><p>' + page[1] + '</p><div class="placeholder-card"><strong>' + page[2] + '</strong><small>This section will be connected in a later integration pass.</small></div></section>';
}

function bindHome() {
  const send = document.getElementById("sendButton");
  const prompt = document.getElementById("prompt");
  if (!send || !prompt) return;
  send.addEventListener("click", async () => {
    const text = prompt.value.trim();
    if (!text) return notify("Write a message first.");
    send.disabled = true;
    try {
      const result = await api("/messages", { method: "POST", body: { text, feature: "chat" } });
      if (result.status === "success") {
        prompt.value = "";
        view.insertAdjacentHTML("beforeend", '<div class="response-card"><strong>ZyraXis</strong><p>' + escapeHTML(result.data) + '</p></div>');
      } else {
        notify(result.detail || result.status || "The request could not be completed.");
      }
    } catch (error) {
      notify(error.message);
    } finally {
      send.disabled = false;
    }
  });
  prompt.addEventListener("keydown", event => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      send.click();
    }
  });
}




async function renderImage() {
  view.innerHTML = '<section class="subview"><p class="eyebrow">CREATIVE STUDIO</p><h1>Image Studio</h1><p>Describe the image you want to create. Your daily image allowance is shared with image editing.</p><form id="imageForm" class="settings-form"><label>Image description<textarea id="imagePrompt" rows="4" maxlength="4000" placeholder="Describe the scene, subject, style and details…" required></textarea></label><button id="imageGenerate" type="submit">Generate image</button></form><div id="imageResult" class="stack-list"></div></section>';
  const form = document.getElementById("imageForm");
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const prompt = document.getElementById("imagePrompt").value.trim();
    if (prompt.length < 3) return notify("Add a little more detail to the prompt.");
    const button = document.getElementById("imageGenerate");
    const result = document.getElementById("imageResult");
    button.disabled = true;
    button.textContent = "Generating…";
    result.innerHTML = '<div class="placeholder-card"><small>Creating your image. This may take a moment.</small></div>';
    try {
      const data = await api("/image", {method:"POST",body:{prompt}});
      if (data.status !== "success" || !data.data) {
        throw new Error(data.detail || data.message || "Image generation could not be completed.");
      }
      const encoded = String(data.data);
      if (!/^[A-Za-z0-9+/=_-]+$/.test(encoded)) throw new Error("The image provider returned an invalid image.");
      result.innerHTML = '<article class="list-card"><strong>Your image</strong><img class="generated-image" alt="Generated image" src="data:image/png;base64,' + encoded + '"></article>';
    } catch (error) {
      result.innerHTML = '<div class="placeholder-card"><strong>Generation failed</strong><small>' + escapeHTML(error.message) + '</small></div>';
    } finally {
      button.disabled = false;
      button.textContent = "Generate image";
    }
  });
}

async function renderChat() {
  view.innerHTML = '<section class="subview chat-view"><p class="eyebrow">YOUR AI WORKSPACE</p><h1>Chat</h1><p>Ask a question, explore an idea or work through a task.</p><div id="chatMessages" class="stack-list"><div class="placeholder-card"><small>Your conversation starts here.</small></div></div><form id="chatForm" class="chat-composer"><textarea id="chatPrompt" rows="3" maxlength="12000" placeholder="Message ZyraXis…"></textarea><div><small>Automatic model routing</small><button class="send-button" id="chatSend" type="submit">↑</button></div></form></section>';
  const form = document.getElementById("chatForm");
  const input = document.getElementById("chatPrompt");
  const messages = document.getElementById("chatMessages");
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    const send = document.getElementById("chatSend");
    send.disabled = true;
    messages.insertAdjacentHTML("beforeend", '<article class="list-card chat-message user-message"><strong>You</strong><p>' + escapeHTML(text) + '</p></article>');
    input.value = "";
    try {
      const result = await api("/messages", { method:"POST", body:{text,feature:"chat"} });
      if (result.status === "success") {
        messages.insertAdjacentHTML("beforeend", '<article class="list-card chat-message assistant-message"><strong>ZyraXis</strong><p>' + escapeHTML(result.data) + '</p></article>');
      } else {
        messages.insertAdjacentHTML("beforeend", '<div class="placeholder-card"><small>' + escapeHTML(result.detail || result.status || "The request could not be completed.") + '</small></div>');
      }
    } catch (error) {
      messages.insertAdjacentHTML("beforeend", '<div class="placeholder-card"><small>' + escapeHTML(error.message) + '</small></div>');
    } finally {
      send.disabled = false;
      input.focus();
    }
  });
}

async function renderUsage() {
  view.innerHTML = '<section class="subview"><p class="eyebrow">ACCOUNT OVERVIEW</p><h1>Your usage</h1><p>Daily activity for your current plan.</p><div id="usageState" class="placeholder-card">Loading usage…</div></section>';
  const state = document.getElementById("usageState");
  try {
    const data = await api("/usage");
    const labels = {chat:"AI replies",image_edit:"Image generations and edits",uploads:"File uploads"};
    state.innerHTML = '<strong>Current plan: ' + escapeHTML(data.tier) + '</strong>' +
      data.items.map(item => {
        const used = Number(item.used || 0);
        const limit = Number(item.limit);
        const unlimited = item.unlimited || limit < 0;
        const pct = unlimited ? 0 : (limit > 0 ? Math.min(100, Math.round(used / limit * 100)) : 100);
        const value = unlimited ? used + ' used' : used + ' / ' + limit;
        return '<div class="usage-row"><div class="usage-meta"><strong>' + escapeHTML(labels[item.feature] || item.label || item.feature) + '</strong><small>' + value + (unlimited ? '' : ' today') + '</small></div><div class="usage-meter"><span style="width:' + pct + '%"></span></div></div>';
      }).join("") +
      '<small>Daily allowances reset automatically. File analysis job allowances will appear when separate job tracking is deployed.</small>';
  } catch (error) {
    state.innerHTML = '<strong>Usage unavailable</strong><small>' + escapeHTML(error.message) + '</small>';
  }
}

async function renderPlans() {
  view.innerHTML = '<section class="subview"><p class="eyebrow">ZYRAXIS MEMBERSHIP</p><h1>Choose your plan</h1><p>Plans are designed around how you use ZyraXis.</p><div id="plansState" class="stack-list">Loading plans…</div></section>';
  const state = document.getElementById("plansState");
  try {
    const data = await api("/plans");
    const copy = {
      free:["Discover what AI can do.","For trying ZyraXis and exploring its features."],
      pro:["Your AI for everyday life.","For regular daily use."],
      plus:["Study smarter. Learn more. Do better.","For students who want an everyday study companion."],
      expert:["Your development workspace, powered by AI.","For developers and technical workflows."]
    };
    state.innerHTML = data.plans.map(plan => {
      const detail = copy[plan.tier] || ["", ""];
      const current = plan.tier === data.current_tier;
      const price = plan.price_stars === 0 ? "Free" : Number(plan.price_stars).toLocaleString() + " Stars";
      return '<article class="plan-card ' + (current ? 'current' : '') + '">' +
        (current ? '<span class="plan-tag">CURRENT PLAN</span>' : '') +
        '<h2>' + escapeHTML(plan.name) + '</h2><div class="plan-price">' + price + '</div>' +
        '<p><strong>' + escapeHTML(detail[0]) + '</strong></p><p>' + escapeHTML(detail[1]) + '</p>' +
        '</article>';
    }).join("") + '<div class="placeholder-card"><strong>Plan changes</strong><small>To upgrade or change your plan, use the Premium option in the ZyraXis Telegram bot. Checkout inside the Mini App will be connected after invoice-link support is added.</small></div>';
  } catch (error) {
    state.innerHTML = '<div class="placeholder-card"><strong>Plans unavailable</strong><small>' + escapeHTML(error.message) + '</small></div>';
  }
}

async function renderHistory() {
  view.innerHTML = '<section class="subview"><p class="eyebrow">YOUR CONVERSATIONS</p><h1>Message history</h1><p>Search messages ZyraXis has received and saved.</p><form id="historySearch" class="mini-form"><input id="historyQuery" minlength="2" maxlength="160" placeholder="Search your messages" required><button type="submit">Search</button></form><div id="historyResults" class="stack-list"><small>Loading conversations…</small></div></section>';
  const results = document.getElementById("historyResults");
  try {
    const data = await api("/history/conversations");
    results.innerHTML = data.items.length ? data.items.map(item =>
      '<button class="list-card" data-conversation="' + escapeHTML(item.id) + '"><strong>' + escapeHTML(item.title || item.feature) + '</strong><small>' + escapeHTML(item.feature) + ' · ' + escapeHTML(item.last_message_at || "") + '</small></button>'
    ).join("") : '<div class="placeholder-card"><strong>No grouped conversations yet</strong><small>Older messages can still be found using search.</small></div>';
  } catch (error) {
    results.innerHTML = '<div class="placeholder-card"><small>' + escapeHTML(error.message) + '</small></div>';
  }
  document.getElementById("historySearch").addEventListener("submit", async event => {
    event.preventDefault();
    const query = document.getElementById("historyQuery").value.trim();
    if (query.length < 2) return;
    results.innerHTML = "<small>Searching…</small>";
    try {
      const data = await api("/history/search?q=" + encodeURIComponent(query));
      results.innerHTML = data.items.length ? data.items.map(item =>
        '<button class="list-card" data-message-id="' + escapeHTML(item.id) + '"><strong>' + escapeHTML(item.role) + ' · ' + escapeHTML(item.feature) + '</strong><p>' + escapeHTML(item.snippet) + '</p><small>' + escapeHTML(item.created_at || "") + ' · Open context</small></button>'
      ).join("") : '<div class="placeholder-card"><strong>No matches</strong><small>Try another phrase.</small></div>';
    } catch (error) {
      results.innerHTML = '<div class="placeholder-card"><small>' + escapeHTML(error.message) + '</small></div>';
    }
  });
  results.addEventListener("click", async event => {
    const conversationButton = event.target.closest("[data-conversation]");
    const messageButton = event.target.closest("[data-message-id]");
    try {
      let messages = [];
      if (conversationButton) {
        const conversation = await api("/history/conversations/" + encodeURIComponent(conversationButton.dataset.conversation));
        messages = conversation.messages;
      } else if (messageButton) {
        const context = await api("/history/messages/" + encodeURIComponent(messageButton.dataset.messageId) + "/context");
        messages = context.messages;
      } else return;
      results.innerHTML = '<button class="text-button" id="historyBack">← Back to results</button>' + messages.map(message =>
        '<article class="list-card"><strong>' + escapeHTML(message.role) + '</strong><p>' + escapeHTML(message.content) + '</p><small>' + escapeHTML(message.created_at || "") + '</small></article>'
      ).join("");
      document.getElementById("historyBack").addEventListener("click", renderHistory);
    } catch (error) { notify(error.message); }
  });
}

async function renderMemory() {
  view.innerHTML = '<section class="subview"><p class="eyebrow">PERSONAL CONTEXT</p><h1>Saved memory</h1><p>Only memories you save are retained in this first version. You can edit, delete or disable retrieval.</p><div id="memoryState" class="placeholder-card">Loading memory…</div><form id="memoryCreate" class="mini-form"><input id="memoryContent" maxlength="1200" placeholder="Add a memory" required><button type="submit">Save</button></form><button id="clearMemories" class="danger-button" type="button">Clear all saved memories</button><div id="memoryItems" class="stack-list"></div></section>';
  const state = document.getElementById("memoryState");
  const items = document.getElementById("memoryItems");
  async function load() {
    try {
      const data = await api("/memory");
      state.innerHTML = '<label class="toggle-row"><span>Memory retrieval</span><input type="checkbox" id="memoryToggle" ' + (data.enabled ? "checked" : "") + '></label>';
      items.innerHTML = data.items.length ? data.items.map(item =>
        '<article class="list-card"><p>' + escapeHTML(item.content) + '</p><small>' + escapeHTML(item.category) + '</small><div class="card-actions"><button data-edit-memory="' + escapeHTML(item.id) + '" data-memory-content="' + escapeHTML(item.content) + '">Edit</button><button data-delete-memory="' + escapeHTML(item.id) + '">Delete</button></div></article>'
      ).join("") : '<div class="placeholder-card"><small>No saved memories yet.</small></div>';
      document.getElementById("memoryToggle").addEventListener("change", async event => {
        try { await api("/memory-settings", { method: "PUT", body: { enabled: event.target.checked } }); }
        catch (error) { event.target.checked = !event.target.checked; notify(error.message); }
      });
    } catch (error) { state.textContent = error.message; }
  }
  await load();
  document.getElementById("memoryCreate").addEventListener("submit", async event => {
    event.preventDefault();
    const input = document.getElementById("memoryContent");
    try {
      await api("/memory", { method: "POST", body: { content: input.value.trim(), category: "general" } });
      input.value = "";
      await load();
      notify("Memory saved.");
    } catch (error) { notify(error.message); }
  });
  items.addEventListener("click", async event => {
    const remove = event.target.closest("[data-delete-memory]");
    const edit = event.target.closest("[data-edit-memory]");
    try {
      if (remove) {
        await api("/memory/" + encodeURIComponent(remove.dataset.deleteMemory), { method: "DELETE" });
        await load();
      } else if (edit) {
        const updated = window.prompt("Edit saved memory", edit.dataset.memoryContent || "");
        if (updated === null || !updated.trim()) return;
        await api("/memory/" + encodeURIComponent(edit.dataset.editMemory), {
          method: "PUT", body: { content: updated.trim(), category: "general" }
        });
        await load();
      }
    } catch (error) { notify(error.message); }
  });
  document.getElementById("clearMemories").addEventListener("click", async () => {
    if (!window.confirm("Clear all saved memories?")) return;
    try { await api("/memory", { method: "DELETE" }); await load(); notify("Saved memories cleared."); }
    catch (error) { notify(error.message); }
  });
}

async function renderModels() {
  view.innerHTML = '<section class="subview"><p class="eyebrow">MODEL SETTINGS</p><h1>Bring your own key</h1><p>Premium users can connect an OpenRouter key. Provider usage is billed by OpenRouter directly. ZyraXis never displays a saved key again.</p><div id="byokState" class="placeholder-card">Checking BYOK status…</div><form id="byokForm" class="settings-form"><label>OpenRouter API key<input id="byokKey" type="password" autocomplete="off" minlength="20" maxlength="500" placeholder="Paste your key" required></label><label>Model identifier<input id="byokModel" value="openai/gpt-4o-mini" maxlength="120" required></label><button type="submit">Save key</button></form><button id="removeByok" class="danger-button" type="button">Remove saved key</button></section>';
  const state = document.getElementById("byokState");
  try {
    const data = await api("/byok");
    state.innerHTML = data.configured
      ? '<strong>Key configured</strong><small>Provider: ' + escapeHTML(data.provider) + ' · Model: ' + escapeHTML(data.model) + '</small>'
      : '<strong>No key configured</strong><small>ZyraXis will use its standard model routing.</small>';
    if (data.model) document.getElementById("byokModel").value = data.model;
  } catch (error) { state.textContent = error.message; }
  document.getElementById("byokForm").addEventListener("submit", async event => {
    event.preventDefault();
    const keyInput = document.getElementById("byokKey");
    const modelInput = document.getElementById("byokModel");
    const key = keyInput.value;
    keyInput.value = "";
    try {
      await api("/byok", { method: "PUT", body: { provider: "openrouter", api_key: key, model: modelInput.value.trim() } });
      notify("BYOK key saved.");
      renderModels();
    } catch (error) { notify(error.message); }
  });
  document.getElementById("removeByok").addEventListener("click", async () => {
    try { await api("/byok", { method: "DELETE" }); notify("Saved key removed."); renderModels(); }
    catch (error) { notify(error.message); }
  });
}

function renderMCP() {
  view.innerHTML = '<section class="subview"><p class="eyebrow">CONNECTED SERVICES</p><h1>MCP connections</h1><p>Connect external tools and services to ZyraXis with explicit permissions.</p><div class="placeholder-card"><strong>Connection management is not enabled yet</strong><small>The permission and credential layer must be completed before connecting live services. No tools are currently connected through this screen.</small></div></section>';
}

function renderProfile() {
  const name = profile?.username ? "@" + profile.username : "Telegram account";
  const tier = profile?.tier || "Unknown";
  view.innerHTML = '<section class="subview"><p class="eyebrow">ACCOUNT</p><h1>Settings</h1><div class="placeholder-card"><strong>' + escapeHTML(name) + '</strong><small>Current plan: ' + escapeHTML(tier) + '</small></div><div class="stack-list"><button class="list-card" data-view="memory"><strong>Saved memory</strong><small>View and manage what ZyraXis remembers</small></button><button class="list-card" data-view="models"><strong>Model API key</strong><small>Manage premium BYOK settings</small></button><button class="list-card" data-view="mcp"><strong>Connected tools</strong><small>Manage external service permissions</small></button></div></section>';
}

view.addEventListener("click", event => {
  const button = event.target.closest("[data-view]");
  if (button) render(button.dataset.view);
});
document.querySelectorAll(".nav-item").forEach(button => {
  button.addEventListener("click", () => render(button.dataset.view));
});
document.getElementById("viewPlans")?.addEventListener("click", () => render("plans"));
document.getElementById("profileButton")?.addEventListener("click", () => render("profile"));
bindHome();
authenticate();
