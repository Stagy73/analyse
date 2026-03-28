/* app.js — Reddit Outreach Bot Dashboard */

const API = '';
let allPosts = [];
let currentFilter = 'all';
let selectedPostId = null;

// ─── NAVIGATION ────────────────────────────────────────────────────

function navigate(page) {
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
  document.getElementById(`page-${page}`).classList.add('active');
  document.querySelector(`[data-page="${page}"]`)?.classList.add('active');
  const titles = { dashboard: 'Dashboard', posts: 'Posts Reddit', compose: 'Composer', logs: 'Logs', settings: 'Paramètres' };
  document.getElementById('pageTitle').textContent = titles[page] || page;
  if (page === 'dashboard') loadDashboard();
  if (page === 'posts')     loadPosts();
  if (page === 'logs')      loadLogs();
  if (page === 'settings')  loadSettings();
}

// ─── TOAST ─────────────────────────────────────────────────────────

let toastTimer;
function toast(msg, type = 'info') {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = `toast show ${type}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 3200);
}

// ─── API HELPERS ───────────────────────────────────────────────────

async function api(path, opts = {}) {
  try {
    const res = await fetch(API + path, {
      headers: { 'Content-Type': 'application/json' },
      ...opts,
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  } catch (e) {
    toast(`Erreur API : ${e.message}`, 'error');
    throw e;
  }
}

// ─── STATUS ────────────────────────────────────────────────────────

async function loadStatus() {
  try {
    const data = await api('/api/status');
    const dot   = document.getElementById('authDot');
    const label = document.getElementById('authLabel');
    const badge = document.getElementById('simBadge');

    if (data.reddit_auth?.authenticated) {
      dot.className = 'status-dot ok';
      label.textContent = data.reddit_auth.username;
    } else {
      dot.className = 'status-dot err';
      label.textContent = 'Non connecté';
    }

    badge.style.display = data.simulation_mode ? 'inline' : 'none';
  } catch (_) {}
}

// ─── DASHBOARD ─────────────────────────────────────────────────────

async function loadDashboard() {
  const [stats, posts] = await Promise.all([
    api('/api/stats'),
    api('/api/posts?limit=5'),
  ]);

  document.getElementById('stat-total').textContent   = stats.totals.posts_scraped;
  document.getElementById('stat-pending').textContent = stats.totals.pending_posts;
  document.getElementById('stat-posted').textContent  = stats.totals.replies_posted;

  const today = stats.daily[0] || {};
  document.getElementById('stat-today').textContent = today.posts_scraped ?? 0;

  renderPostList(document.getElementById('dashPosts'), posts.posts.slice(0, 5), true);
  renderChart(stats.daily);
}

function renderChart(days) {
  const wrap = document.getElementById('chartWrap');
  if (!days || !days.length) { wrap.innerHTML = '<div class="loading">Aucune donnée</div>'; return; }
  const maxVal = Math.max(...days.flatMap(d => [d.posts_scraped, d.replies_sent]), 1);
  wrap.innerHTML = [...days].reverse().map(d => `
    <div class="chart-col">
      <div class="chart-bars">
        <div class="chart-bar scraped" style="height:${Math.round((d.posts_scraped/maxVal)*52)}px" title="Posts: ${d.posts_scraped}"></div>
        <div class="chart-bar replied" style="height:${Math.round((d.replies_sent/maxVal)*52)}px" title="Réponses: ${d.replies_sent}"></div>
      </div>
      <div class="chart-label">${d.date?.slice(5) || ''}</div>
    </div>
  `).join('');
}

// ─── POSTS ─────────────────────────────────────────────────────────

async function loadPosts() {
  document.getElementById('allPosts').innerHTML = '<div class="loading"><span class="spinner">⟳</span> Chargement…</div>';
  const data = await api('/api/posts?limit=200');
  allPosts = data.posts;
  renderAllPosts();
}

function renderAllPosts() {
  const query  = document.getElementById('searchBox')?.value?.toLowerCase() || '';
  let filtered = allPosts;
  if (currentFilter !== 'all') filtered = filtered.filter(p => p.status === currentFilter);
  if (query) filtered = filtered.filter(p =>
    p.title.toLowerCase().includes(query) ||
    p.subreddit.toLowerCase().includes(query) ||
    (p.tags || []).some(t => t.toLowerCase().includes(query))
  );
  renderPostList(document.getElementById('allPosts'), filtered, false);
}

function filterPosts(status, btn) {
  currentFilter = status;
  document.querySelectorAll('.ftab').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  renderAllPosts();
}

function filterSearch() { renderAllPosts(); }

function renderPostList(container, posts, compact) {
  if (!posts.length) { container.innerHTML = '<div class="empty-state"><span>Aucun post trouvé</span></div>'; return; }
  container.innerHTML = posts.map(p => renderPostCard(p, compact)).join('');
}

function renderPostCard(p, compact) {
  const score    = p.opportunity_score || 0;
  const scoreCls = score >= 70 ? 'high' : score >= 40 ? 'mid' : 'low';
  const tags     = (p.tags || []).map(t => `<span class="tag ${tagClass(t)}">${t}</span>`).join('');
  const statusBadge = `<span class="status-badge ${p.status}">${p.status === 'replied' ? '✓ Répondu' : 'Nouveau'}</span>`;

  return `
  <div class="post-card ${selectedPostId === p.id ? 'selected' : ''}" onclick="selectPost('${p.id}')">
    <div class="post-score ${scoreCls}">${score}</div>
    <div class="post-meta">
      <div class="post-title">${esc(p.title)}</div>
      <div class="post-sub">r/${p.subreddit} · ${p.num_comments} commentaires · ${p.created_human || ''}</div>
      ${tags ? `<div class="post-tags">${tags}</div>` : ''}
    </div>
    <div class="post-actions">
      ${!compact ? `<span class="intent-badge">${p.intent || '?'}</span>` : ''}
      ${statusBadge}
      ${!compact ? `
        <a href="${p.url}" target="_blank" class="btn btn-ghost btn-sm" onclick="event.stopPropagation()">↗</a>
        <button class="btn btn-primary btn-sm" onclick="event.stopPropagation(); openCompose('${p.id}')">Composer</button>
      ` : ''}
    </div>
  </div>`;
}

function tagClass(tag) {
  if (tag.includes('KYC'))      return 'kyc';
  if (tag.includes('casino'))   return 'casino';
  if (tag.includes('Crypto'))   return 'crypto';
  if (tag.includes('Withdraw')) return 'withdraw';
  return '';
}

function esc(str) {
  return String(str).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

// ─── SELECT POST → COMPOSE ─────────────────────────────────────────

function selectPost(postId) {
  selectedPostId = postId;
  document.querySelectorAll('.post-card').forEach(c => c.classList.remove('selected'));
  event.currentTarget?.classList?.add('selected');
}

async function openCompose(postId) {
  selectedPostId = postId;
  navigate('compose');
  const data = await api(`/api/posts/${postId}`);
  const post = data.post;

  document.getElementById('genBtn').disabled = false;

  document.getElementById('selectedPost').innerHTML = `
    <div class="post-detail-card">
      <div class="post-detail-title">${esc(post.title)}</div>
      <div class="post-detail-body">${esc((post.body || '').slice(0, 300))}${post.body?.length > 300 ? '…' : ''}</div>
      <div class="post-detail-meta">
        <span>r/${post.subreddit}</span>
        <span>${post.num_comments} comments</span>
        <span>${post.score_label || ''}</span>
        <a href="${post.url}" target="_blank">Ouvrir ↗</a>
      </div>
    </div>
  `;

  // Afficher les réponses existantes si dispo
  if (data.replies && data.replies.length > 0) {
    renderVariants(data.replies);
  } else {
    document.getElementById('variantsWrap').innerHTML = '<div class="empty-state"><span>Cliquer "Générer" pour créer des réponses</span></div>';
  }
}

// ─── GENERATE ──────────────────────────────────────────────────────

async function generateReplies() {
  if (!selectedPostId) { toast('Aucun post sélectionné', 'error'); return; }
  const useAI = document.getElementById('useAI')?.checked || false;

  document.getElementById('variantsWrap').innerHTML = '<div class="loading"><span class="spinner">⟳</span> Génération en cours…</div>';

  try {
    const data = await api('/api/generate', {
      method: 'POST',
      body: JSON.stringify({ post_id: selectedPostId, use_ai: useAI }),
    });
    if (data.success) {
      renderVariants(data.variants);
      toast('3 variantes générées !', 'success');
    }
  } catch (_) {}
}

function renderVariants(variants) {
  document.getElementById('variantsWrap').innerHTML = variants.map(v => `
    <div class="variant-card">
      <div class="variant-header">
        <span class="variant-name ${v.variant}">${variantLabel(v.variant)}</span>
        <div style="display:flex;gap:6px;align-items:center">
          ${v.has_link ? '<span class="has-link-badge">🔗 Avec lien</span>' : ''}
        </div>
      </div>
      <textarea class="variant-textarea" id="reply-${v.id}" onchange="saveEdit(${v.id}, this.value)">${esc(v.content)}</textarea>
      <div class="variant-actions">
        <button class="btn btn-ghost btn-sm" onclick="copyReply(${v.id})">📋 Copier</button>
        <button class="btn btn-green btn-sm" onclick="postReply(${v.id})">
          ▶ Poster${isSimMode() ? ' (Sim)' : ''}
        </button>
      </div>
    </div>
  `).join('');
}

function variantLabel(v) {
  return { clean: '● Neutre', subtle: '◈ Avec lien', expert: '▲ Expert' }[v] || v;
}

function isSimMode() {
  return document.getElementById('simBadge')?.style.display !== 'none';
}

async function saveEdit(replyId, content) {
  await api(`/api/replies/${replyId}`, {
    method: 'PUT',
    body: JSON.stringify({ content }),
  });
}

function copyReply(replyId) {
  const ta = document.getElementById(`reply-${replyId}`);
  if (ta) { navigator.clipboard.writeText(ta.value); toast('Copié !', 'success'); }
}

async function postReply(replyId) {
  if (!confirm(isSimMode()
    ? 'Poster en mode SIMULATION (aucun vrai post) ?'
    : '⚠️  POSTER RÉELLEMENT sur Reddit. Confirmer ?')) return;

  const data = await api('/api/post', {
    method: 'POST',
    body: JSON.stringify({ reply_id: replyId }),
  });

  if (data.success) {
    toast(data.message, 'success');
    if (selectedPostId) openCompose(selectedPostId);
  } else {
    toast(data.message, 'error');
  }
}

// ─── SCRAPE ────────────────────────────────────────────────────────

async function triggerScrape() {
  toast('⟳ Scraping lancé…', 'info');
  try {
    const data = await api('/api/scrape/sync', {
      method: 'POST',
      body: JSON.stringify({}),
    });
    if (data.error) { toast(data.error, 'error'); return; }
    const s = data.stats;
    toast(`✅ ${s.new} nouveaux posts (${s.found} trouvés, ${s.skipped} ignorés)`, 'success');
    if (document.getElementById('page-posts').classList.contains('active')) loadPosts();
    if (document.getElementById('page-dashboard').classList.contains('active')) loadDashboard();
  } catch (_) {}
}

// ─── LOGS ──────────────────────────────────────────────────────────

async function loadLogs() {
  const data = await api('/api/logs?limit=300');
  const tbody = document.getElementById('logsBody');
  if (!data.logs.length) {
    tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;color:var(--muted)">Aucun log</td></tr>';
    return;
  }
  tbody.innerHTML = data.logs.map(l => `
    <tr>
      <td>${l.created_at?.slice(11,19) || ''}</td>
      <td><span class="log-action ${l.action}">${l.action}</span></td>
      <td>${esc(l.target_id || '—')}</td>
      <td style="max-width:200px;overflow:hidden;text-overflow:ellipsis">${esc(l.result || '—')}</td>
      <td style="color:var(--red)">${esc(l.error || '')}</td>
    </tr>
  `).join('');
}

async function clearLogs() {
  if (!confirm('Vider tous les logs ?')) return;
  await api('/api/logs', { method: 'DELETE' });
  toast('Logs vidés', 'success');
  loadLogs();
}

// ─── SETTINGS ──────────────────────────────────────────────────────

async function loadSettings() {
  const s = await api('/api/settings');

  // Keywords
  const kw = Array.isArray(s.keywords) ? s.keywords : [];
  document.getElementById('s-keywords').value = kw.join('\n');
  // Blacklist
  const bl = Array.isArray(s.subreddit_blacklist) ? s.subreddit_blacklist : [];
  document.getElementById('s-subreddit_blacklist').value = bl.join('\n');

  const fields = ['max_posts_per_day','max_replies_per_day','min_delay','max_delay',
                  'link_ratio','affiliate_link','schedule_interval_hours'];
  fields.forEach(f => {
    const el = document.getElementById(`s-${f}`);
    if (el) el.value = s[f] || '';
  });
  // Checkboxes
  document.getElementById('s-simulation_mode').checked = s.simulation_mode === 'true';
  document.getElementById('s-auto_schedule').checked   = s.auto_schedule === 'true';

  // Auth status
  const auth = await api('/api/status');
  const box = document.getElementById('authStatusBox');
  if (auth.reddit_auth?.authenticated) {
    box.innerHTML = `<span style="color:var(--green)">✓ Connecté en tant que u/${auth.reddit_auth.username}</span>`;
  } else {
    box.innerHTML = `<span style="color:var(--red)">✗ Non authentifié — ${auth.reddit_auth?.error || ''}</span>`;
  }
}

async function saveSettings() {
  const kw = document.getElementById('s-keywords').value.split('\n').map(s=>s.trim()).filter(Boolean);
  const bl = document.getElementById('s-subreddit_blacklist').value.split('\n').map(s=>s.trim()).filter(Boolean);

  const settings = {
    keywords:              JSON.stringify(kw),
    subreddit_blacklist:   JSON.stringify(bl),
    max_posts_per_day:     document.getElementById('s-max_posts_per_day').value,
    max_replies_per_day:   document.getElementById('s-max_replies_per_day').value,
    min_delay:             document.getElementById('s-min_delay').value,
    max_delay:             document.getElementById('s-max_delay').value,
    link_ratio:            document.getElementById('s-link_ratio').value,
    affiliate_link:        document.getElementById('s-affiliate_link').value,
    schedule_interval_hours: document.getElementById('s-schedule_interval_hours').value,
    simulation_mode:       document.getElementById('s-simulation_mode').checked ? 'true' : 'false',
    auto_schedule:         document.getElementById('s-auto_schedule').checked ? 'true' : 'false',
  };

  await api('/api/settings', { method: 'POST', body: JSON.stringify({ settings }) });
  toast('✅ Paramètres sauvegardés', 'success');
  loadStatus(); // Refresh sim badge
}

// ─── MODAL ─────────────────────────────────────────────────────────

function closeModal() {
  document.getElementById('modal').classList.remove('open');
  document.getElementById('modalOverlay').classList.remove('open');
}

// ─── INIT ──────────────────────────────────────────────────────────

async function init() {
  await loadStatus();
  await loadDashboard();
  setInterval(loadStatus, 30000);
}

init();
