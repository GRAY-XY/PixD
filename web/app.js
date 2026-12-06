const elements = {
  authGate: document.querySelector('#authGate'),
  app: document.querySelector('#app'),
  workspace: document.querySelector('#workspace'),
  mobileSidebarDialog: document.querySelector('#mobileSidebarDialog'),
  loginForm: document.querySelector('#loginForm'),
  usernameInput: document.querySelector('#usernameInput'),
  passwordInput: document.querySelector('#passwordInput'),
  authMessage: document.querySelector('#authMessage'),
  passcodeLoginBtn: document.querySelector('#passcodeLoginBtn'),
  passcodeDialog: document.querySelector('#passcodeDialog'),
  passcodeForm: document.querySelector('#passcodeForm'),
  passcodeInput: document.querySelector('#passcodeInput'),
  passcodeMessage: document.querySelector('#passcodeMessage'),
  cancelPasscodeBtn: document.querySelector('#cancelPasscodeBtn'),
  submitPasscodeBtn: document.querySelector('#submitPasscodeBtn'),
  forgetTokenBtn: document.querySelector('#forgetTokenBtn'),
  serviceBadge: document.querySelector('#serviceBadge'),
  pixivSessionBtn: document.querySelector('#pixivSessionBtn'),
  pixivSessionDialog: document.querySelector('#pixivSessionDialog'),
  pixivSessionStatus: document.querySelector('#pixivSessionStatus'),
  pixivSessionMessage: document.querySelector('#pixivSessionMessage'),
  clearPixivSessionBtn: document.querySelector('#clearPixivSessionBtn'),
  closePixivSessionBtn: document.querySelector('#closePixivSessionBtn'),
  startPixivLoginBtn: document.querySelector('#startPixivLoginBtn'),
  pixivLoginWindow: document.querySelector('#pixivLoginWindow'),
  pixivLoginHost: document.querySelector('#pixivLoginHost'),
  pixivLoginFrame: document.querySelector('#pixivLoginFrame'),
  pixivCaptchaStatus: document.querySelector('#pixivCaptchaStatus'),
  pixivKeyboardBtn: document.querySelector('#pixivKeyboardBtn'),
  pixivKeyboard: document.querySelector('#pixivKeyboard'),
  appearanceBtn: document.querySelector('#appearanceBtn'),
  appearanceDialog: document.querySelector('#appearanceDialog'),
  appearanceForm: document.querySelector('#appearanceForm'),
  backgroundInput: document.querySelector('#backgroundInput'),
  appearanceMessage: document.querySelector('#appearanceMessage'),
  resetBackgroundBtn: document.querySelector('#resetBackgroundBtn'),
  closeAppearanceBtn: document.querySelector('#closeAppearanceBtn'),
  saveBackgroundBtn: document.querySelector('#saveBackgroundBtn'),
  proxyState: document.querySelector('#proxyState'),
  proxyDetail: document.querySelector('#proxyDetail'),
  authState: document.querySelector('#authState'),
  authDetail: document.querySelector('#authDetail'),
  refreshPixivStatusBtn: document.querySelector('#refreshPixivStatusBtn'),
  queueDepth: document.querySelector('#queueDepth'),
  queueDetail: document.querySelector('#queueDetail'),
  workCount: document.querySelector('#workCount'),
  workDetail: document.querySelector('#workDetail'),
  downloadForm: document.querySelector('#downloadForm'),
  artworkInput: document.querySelector('#artworkInput'),
  submitDownloadBtn: document.querySelector('#submitDownloadBtn'),
  downloadMessage: document.querySelector('#downloadMessage'),
  uploadForm: document.querySelector('#uploadForm'),
  uploadDropzone: document.querySelector('#uploadDropzone'),
  pdfInput: document.querySelector('#pdfInput'),
  uploadPdfBtn: document.querySelector('#uploadPdfBtn'),
  uploadProgress: document.querySelector('#uploadProgress'),
  uploadMessage: document.querySelector('#uploadMessage'),
  uploadResults: document.querySelector('#uploadResults'),
  taskList: document.querySelector('#taskList'),
  taskSummary: document.querySelector('#taskSummary'),
  taskFilterButtons: [...document.querySelectorAll('[data-task-filter]')],
  workList: document.querySelector('#workList'),
  workSearch: document.querySelector('#workSearch'),
  workSort: document.querySelector('#workSort'),
  workSearchSummary: document.querySelector('#workSearchSummary'),
  tagFilters: document.querySelector('#tagFilters'),
  newTagBtn: document.querySelector('#newTagBtn'),
  renameTagBtn: document.querySelector('#renameTagBtn'),
  deleteTagBtn: document.querySelector('#deleteTagBtn'),
  tagDialog: document.querySelector('#tagDialog'),
  tagForm: document.querySelector('#tagForm'),
  tagDialogTitle: document.querySelector('#tagDialogTitle'),
  tagNameInput: document.querySelector('#tagNameInput'),
  tagMessage: document.querySelector('#tagMessage'),
  saveTagBtn: document.querySelector('#saveTagBtn'),
  cancelTagBtn: document.querySelector('#cancelTagBtn'),
  workTagsDialog: document.querySelector('#workTagsDialog'),
  workTagsForm: document.querySelector('#workTagsForm'),
  editReaderTagsBtn: document.querySelector('#editReaderTagsBtn'),
  workTagsTitle: document.querySelector('#workTagsTitle'),
  workTagChoices: document.querySelector('#workTagChoices'),
  workTagOptions: document.querySelector('#workTagOptions'),
  workTagsMessage: document.querySelector('#workTagsMessage'),
  saveWorkTagsBtn: document.querySelector('#saveWorkTagsBtn'),
  cancelWorkTagsBtn: document.querySelector('#cancelWorkTagsBtn'),
  trashList: document.querySelector('#trashList'),
  trashCount: document.querySelector('#trashCount'),
  refreshTasksBtn: document.querySelector('#refreshTasksBtn'),
  refreshWorksBtn: document.querySelector('#refreshWorksBtn'),
  refreshTrashBtn: document.querySelector('#refreshTrashBtn'),
  readerDialog: document.querySelector('#readerDialog'),
  readerViewport: document.querySelector('#readerViewport'),
  readerPages: document.querySelector('#readerPages'),
  readerTitle: document.querySelector('#readerTitle'),
  readerAuthor: document.querySelector('#readerAuthor'),
  readerProgress: document.querySelector('#readerProgress'),
  readerZoomOut: document.querySelector('#readerZoomOut'),
  readerZoomReset: document.querySelector('#readerZoomReset'),
  readerZoomIn: document.querySelector('#readerZoomIn'),
  readerSourceLink: document.querySelector('#readerSourceLink'),
  readerPdfLink: document.querySelector('#readerPdfLink'),
  downloadWorkBtn: document.querySelector('#downloadWorkBtn'),
  deleteWorkBtn: document.querySelector('#deleteWorkBtn'),
  closeReaderBtn: document.querySelector('#closeReaderBtn'),
  toast: document.querySelector('#toast'),
};

let pollTimer = 0;
let lastCompleted = -1;
let currentWork = null;
let readerObserver = null;
let pdfRenderObserver = null;
let pdfLoadingTask = null;
let pdfDocument = null;
let pdfRenderQueue = [];
let pdfActiveRenders = 0;
let pdfRenderTasks = new Map();
let pdfVisiblePages = new Set();
let pdfRenderedPages = new Map();
let pdfRenderEpoch = 0;
let readerGeneration = 0;
let readerZoom = 1;
let readerBaseWidth = 0;
let pinchStart = null;
let pdfRerenderTimer = 0;
let toastTimer = 0;
let allJobs = [];
let taskFilter = 'all';
let allWorks = [];
let shelfPageObserver = null;
const shelfPdfPageCounts = new WeakMap();
let libraryTags = [];
const tagFilterModes = new Map();
const workDragType = 'application/x-pixiv-work';
let tagDrag = null;
let savingTagOrder = false;
let untaggedOnly = false;
let editingTag = null;
let editingWorkId = null;
let uploading = false;
const compactWorkspace = window.matchMedia('(max-width: 960px)');
const workSidebars = ['operations', 'tags'].map((name) => ({
  name,
  panel: document.querySelector(`#${name}Sidebar`),
  slot: document.querySelector(`#${name}SidebarSlot`),
  trigger: document.querySelector(`#${name}SidebarToggle`),
  close: document.querySelector(`#${name}SidebarClose`),
  dockedOpen: true,
}));
let drawerSidebar = null;

function syncWorkSidebars() {
  for (const sidebar of workSidebars) {
    const docked = !compactWorkspace.matches && sidebar.dockedOpen;
    sidebar.slot.classList.toggle('hidden', !docked);
    elements.workspace.classList.toggle(`has-${sidebar.name}-sidebar`, docked);
    sidebar.trigger.setAttribute('aria-expanded', String(docked || drawerSidebar === sidebar));
    if (compactWorkspace.matches) sidebar.trigger.setAttribute('aria-haspopup', 'dialog');
    else sidebar.trigger.removeAttribute('aria-haspopup');
  }
}

function closeSidebarDrawer(restoreFocus = true) {
  if (!drawerSidebar) return;
  const sidebar = drawerSidebar;
  drawerSidebar = null;
  if (elements.mobileSidebarDialog.open) elements.mobileSidebarDialog.close();
  sidebar.slot.append(sidebar.panel);
  document.body.classList.remove('sidebar-open');
  syncWorkSidebars();
  if (restoreFocus) sidebar.trigger.focus({ preventScroll: true });
}

function toggleWorkSidebar(sidebar) {
  if (!compactWorkspace.matches) {
    sidebar.dockedOpen = !sidebar.dockedOpen;
    syncWorkSidebars();
    (sidebar.dockedOpen ? sidebar.close : sidebar.trigger).focus({ preventScroll: true });
    return;
  }
  if (drawerSidebar === sidebar) {
    closeSidebarDrawer();
    return;
  }
  closeSidebarDrawer(false);
  drawerSidebar = sidebar;
  const dialog = elements.mobileSidebarDialog;
  dialog.dataset.side = sidebar.name;
  dialog.setAttribute('aria-labelledby', sidebar.panel.getAttribute('aria-labelledby'));
  dialog.append(sidebar.panel);
  syncWorkSidebars();
  dialog.showModal();
  document.body.classList.add('sidebar-open');
  sidebar.close.focus({ preventScroll: true });
}

for (const sidebar of workSidebars) {
  sidebar.trigger.addEventListener('click', () => toggleWorkSidebar(sidebar));
  sidebar.close.addEventListener('click', () => toggleWorkSidebar(sidebar));
}
elements.mobileSidebarDialog.addEventListener('cancel', (event) => {
  event.preventDefault();
  closeSidebarDrawer();
});
elements.mobileSidebarDialog.addEventListener('click', (event) => {
  if (event.target === elements.mobileSidebarDialog) closeSidebarDrawer();
});
compactWorkspace.addEventListener('change', () => {
  const focusedSidebar = drawerSidebar || workSidebars.find(({ panel }) => panel.contains(document.activeElement));
  closeSidebarDrawer(false);
  syncWorkSidebars();
  if (focusedSidebar?.slot.classList.contains('hidden')) focusedSidebar.trigger.focus({ preventScroll: true });
});
syncWorkSidebars();

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
  headers.set('X-Requested-With', 'PX-Archive');
  const response = await fetch(path, { ...options, headers, credentials: 'same-origin', cache: 'no-store' });
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    let payload = null;
    try {
      payload = await response.json();
      detail = payload.message || payload.error || detail;
    } catch {}
    const error = new Error(detail);
    error.status = response.status;
    error.payload = payload;
    throw error;
  }
  return response;
}

function setBadge(text, tone) {
  elements.serviceBadge.textContent = text;
  elements.serviceBadge.className = `badge ${tone}`;
}

function showApp() {
  elements.authGate.classList.add('hidden');
  elements.app.classList.remove('hidden');
  startPolling();
}

function showAuth(message = '') {
  stopPolling();
  if (elements.pixivSessionDialog.open) elements.pixivSessionDialog.close();
  if (elements.appearanceDialog.open) elements.appearanceDialog.close();
  if (elements.tagDialog.open) elements.tagDialog.close();
  if (elements.workTagsDialog.open) elements.workTagsDialog.close();
  if (elements.passcodeDialog.open) elements.passcodeDialog.close();
  if (elements.readerDialog.open) closeReader();
  closeSidebarDrawer(false);
  elements.app.classList.add('hidden');
  elements.authGate.classList.remove('hidden');
  elements.authMessage.textContent = message;
  elements.passwordInput.value = '';
  elements.usernameInput.focus();
}

function formatBytes(bytes) {
  const value = Number(bytes || 0);
  if (value < 1024) return `${value} B`;
  if (value < 1024 ** 2) return `${(value / 1024).toFixed(1)} KB`;
  if (value < 1024 ** 3) return `${(value / 1024 ** 2).toFixed(1)} MB`;
  return `${(value / 1024 ** 3).toFixed(1)} GB`;
}

function formatTime(value) {
  if (!value) return '--';
  return new Intl.DateTimeFormat('zh-CN', { dateStyle: 'short', timeStyle: 'short' }).format(new Date(value));
}

function stateLabel(state) {
  return {
    QUEUED: '排队', RESOLVING: '解析', DOWNLOADING: '下载', RETRYING: '切换节点',
    PACKAGING: '生成 PDF', COMPLETED: '完成', FAILED: '失败', CANCELLED: '已取消',
  }[state] || state || '--';
}

function stateTone(state) {
  return String(state || '').toLowerCase();
}

function child(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

let pixivAuthRevision = 0;

function renderStatus(status, authRevision) {
  setBadge('服务在线', 'healthy');
  const proxy = status.proxy || {};
  elements.proxyState.textContent = proxy.state || 'UNKNOWN';
  elements.proxyDetail.textContent = proxy.active_slot
    ? `节点 ${proxy.active_slot}/${proxy.total_slots || 5} · ${proxy.active_region || '未知地区'}`
    : '未取得活动节点';

  if (authRevision === pixivAuthRevision) renderPixivAuth(status.pixiv_auth || {});

  const depth = Number(status.queue_depth || 0);
  elements.queueDepth.textContent = String(depth);
  elements.queueDetail.textContent = status.active_job
    ? `${stateLabel(status.active_job.state)} · ${status.active_job.artwork_id}`
    : depth ? `${depth} 个任务等待处理` : '没有等待任务';

  const completed = Number((status.counts || {}).COMPLETED || 0);
  if (lastCompleted >= 0 && completed > lastCompleted) refreshWorks().catch(handleBackgroundError);
  lastCompleted = completed;
}

function renderPixivAuth(auth) {
  pixivAuthRevision += 1;
  const labels = { valid: '有效', invalid: '不可用', missing: '未配置', unknown: '待检测' };
  elements.authState.textContent = labels[auth.state] || labels.unknown;
  elements.authDetail.textContent = auth.checked_at ? `检测于 ${formatTime(auth.checked_at)}` :
    auth.state === 'missing' ? '可在页面顶部绑定账号' : '可手动刷新，也会随下载检测';
}

function renderTasks(jobs) {
  elements.taskList.replaceChildren();
  if (!jobs.length) {
    const emptyMessage = { today: '今天没有任务', week: '本周没有任务', all: '还没有任务' }[taskFilter];
    elements.taskList.append(child('div', 'empty', emptyMessage));
    return;
  }
  for (const job of jobs) {
    const item = child('div', 'task-item');
    const top = child('div', 'task-top');
    top.append(child('div', 'task-title', job.title || `作品 ${job.artwork_id}`));
    top.append(child('span', `state-pill ${stateTone(job.state)}`, stateLabel(job.state)));
    item.append(top);

    const progress = job.progress || {};
    const current = Number(progress.current || 0);
    const total = Number(progress.total || 0);
    const metaParts = [`ID ${job.artwork_id}`];
    if (total) metaParts.push(`${current}/${total} 页`);
    if (progress.bytes_downloaded) metaParts.push(formatBytes(progress.bytes_downloaded));
    if (job.pdf) metaParts.push(`PDF ${job.pdf.pages} 页 · ${formatBytes(job.pdf.bytes)}`);
    if ((job.network || {}).attempt > 1) metaParts.push(`网络尝试 ${job.network.attempt}/${job.network.max_attempts}`);
    item.append(child('div', 'task-meta', metaParts.join('  ·  ')));

    if (job.error) item.append(child('div', 'task-error', `${job.error.code}: ${job.error.message}`));
    const track = child('div', 'progress-track');
    const fill = child('div', 'progress-fill');
    fill.style.width = job.state === 'COMPLETED' ? '100%' : total ? `${Math.min(100, current / total * 100)}%` : '5%';
    track.append(fill);
    item.append(track);
    elements.taskList.append(item);
  }
}

function filteredJobs(jobs, filter, now = new Date()) {
  if (filter === 'all') return jobs;
  const startOfDay = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const start = new Date(startOfDay);
  const end = new Date(startOfDay);
  if (filter === 'week') {
    start.setDate(start.getDate() - (start.getDay() + 6) % 7);
    end.setTime(start.getTime());
    end.setDate(end.getDate() + 7);
  } else {
    end.setDate(end.getDate() + 1);
  }
  return jobs.filter((job) => {
    const created = Date.parse(job.created_at || '');
    return Number.isFinite(created) && created >= start.getTime() && created < end.getTime();
  });
}

function renderFilteredTasks() {
  const visible = filteredJobs(allJobs, taskFilter);
  elements.taskSummary.textContent = `按创建时间筛选 · 显示 ${visible.length} / ${allJobs.length} 条`;
  for (const button of elements.taskFilterButtons) {
    const selected = button.dataset.taskFilter === taskFilter;
    button.classList.toggle('is-active', selected);
    button.setAttribute('aria-pressed', String(selected));
  }
  renderTasks(visible);
}

function clearTagFilters() {
  tagFilterModes.clear();
  untaggedOnly = false;
}

function updateTagFilters() {
  for (const button of elements.tagFilters.querySelectorAll('[data-filter-id]')) {
    const id = button.dataset.filterId;
    if (id === 'all' || id === 'untagged') {
      const active = id === 'all' ? !untaggedOnly && !tagFilterModes.size : untaggedOnly;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-pressed', String(active));
      continue;
    }
    const mode = tagFilterModes.get(id);
    const name = button.querySelector('.tag-filter-name').textContent;
    button.classList.toggle('is-active', mode === 'include');
    button.classList.toggle('is-excluded', mode === 'exclude');
    const state = mode === 'include' ? '包含，点击排除' :
      mode === 'exclude' ? '排除，点击取消筛选' : '未筛选，点击包含';
    button.title = `${name}：${state}`;
    button.setAttribute('aria-label', button.title);
  }
  elements.renameTagBtn.classList.toggle('hidden', tagFilterModes.size !== 1);
  elements.deleteTagBtn.classList.toggle('hidden', tagFilterModes.size !== 1);
}

async function moveLibraryTag(tagId, targetId, after) {
  if (savingTagOrder || tagId === targetId) return;
  const order = libraryTags.map((tag) => tag.id);
  const previousIndex = order.indexOf(tagId);
  if (previousIndex < 0) return;
  order.splice(previousIndex, 1);
  const targetIndex = order.indexOf(targetId);
  const nextIndex = targetIndex + Number(after);
  if (targetIndex < 0 || nextIndex === previousIndex) return;
  order.splice(nextIndex, 0, tagId);

  savingTagOrder = true;
  elements.tagFilters.setAttribute('aria-busy', 'true');
  try {
    const response = await api('/api/v1/library-tags/reorder', {
      method: 'POST', body: JSON.stringify({ tag_ids: order }),
    });
    libraryTags = (await response.json()).library_tags;
    renderTagFilters();
    renderWorks();
    showToast('标签顺序已保存。');
  } catch (error) {
    showToast(`保存顺序失败：${error.message}`, 'error');
    if (error.status === 401) showAuth('登录会话已失效，请重新登录。');
    else if (error.status === 409) await refreshWorks().catch(handleBackgroundError);
  } finally {
    elements.tagFilters.removeAttribute('aria-busy');
    savingTagOrder = false;
  }
}

function tagDropTarget(x, y) {
  const area = elements.tagFilters.getBoundingClientRect();
  if (x < area.left || x > area.right || y < area.top || y > area.bottom) return null;
  let closest = null;
  let closestDistance = Infinity;
  for (const item of elements.tagFilters.querySelectorAll('[data-reorder-id]')) {
    const box = item.getBoundingClientRect();
    if (y < box.top - 4 || y >= box.bottom + 4) continue;
    const distance = Math.max(box.left - x, x - box.right, 0);
    if (distance >= closestDistance) continue;
    closestDistance = distance;
    closest = { item, after: x > (box.left + box.right) / 2 };
  }
  return closest;
}

function clearTagDrag() {
  if (!tagDrag) return;
  tagDrag.item.classList.remove('is-reordering');
  tagDrag.drop?.item.classList.remove('drop-before', 'drop-after');
  tagDrag = null;
}

function createTagReorderHandle(entry, item) {
  const handle = child('button', 'tag-reorder-handle', '⠿');
  handle.type = 'button';
  handle.dataset.reorderHandle = entry.id;
  handle.title = '拖动排序，或使用左右方向键';
  handle.setAttribute('aria-label', `调整标签“${entry.name}”的顺序，使用左右方向键`);
  handle.addEventListener('keydown', (event) => {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    const forward = event.key === 'ArrowRight';
    const current = libraryTags.findIndex((tag) => tag.id === entry.id);
    const neighbor = current < 0 ? null : libraryTags[current + (forward ? 1 : -1)];
    if (neighbor) moveLibraryTag(entry.id, neighbor.id, forward);
  });
  handle.addEventListener('pointerdown', (event) => {
    if (event.button !== 0 || !event.isPrimary || savingTagOrder || tagDrag) return;
    handle.setPointerCapture(event.pointerId);
    tagDrag = { pointerId: event.pointerId, item, x: event.clientX, y: event.clientY, active: false, drop: null };
  });
  handle.addEventListener('pointermove', (event) => {
    if (tagDrag?.pointerId !== event.pointerId) return;
    if (!tagDrag.active) {
      if (Math.hypot(event.clientX - tagDrag.x, event.clientY - tagDrag.y) < 5) return;
      tagDrag.active = true;
      item.classList.add('is-reordering');
    }
    tagDrag.drop?.item.classList.remove('drop-before', 'drop-after');
    const drop = tagDropTarget(event.clientX, event.clientY);
    tagDrag.drop = drop?.item !== item ? drop : null;
    if (tagDrag.drop) drop.item.classList.add(drop.after ? 'drop-after' : 'drop-before');
  });
  handle.addEventListener('pointerup', (event) => {
    if (tagDrag?.pointerId !== event.pointerId) return;
    const drop = tagDrag.active ? tagDropTarget(event.clientX, event.clientY) : null;
    clearTagDrag();
    if (drop) moveLibraryTag(entry.id, drop.item.dataset.reorderId, drop.after);
  });
  for (const type of ['pointercancel', 'lostpointercapture']) {
    handle.addEventListener(type, (event) => {
      if (tagDrag?.pointerId === event.pointerId) clearTagDrag();
    });
  }
  return handle;
}

function renderTagFilters() {
  clearTagDrag();
  const counts = new Map(libraryTags.map((tag) => [tag.id, 0]));
  for (const id of tagFilterModes.keys()) {
    if (!counts.has(id)) tagFilterModes.delete(id);
  }
  let untagged = 0;
  for (const work of allWorks) {
    const ids = work.tag_ids || [];
    if (!ids.length) untagged++;
    for (const id of ids) {
      if (counts.has(id)) counts.set(id, counts.get(id) + 1);
    }
  }
  const entries = [
    { id: 'all', name: '全部作品', count: allWorks.length },
    { id: 'untagged', name: '无标签', count: untagged },
    ...libraryTags.map((tag) => ({ ...tag, count: counts.get(tag.id) })),
  ];
  const focused = elements.tagFilters.contains(document.activeElement) ? document.activeElement?.dataset : null;
  const scrollTop = elements.tagFilters.scrollTop;
  elements.tagFilters.replaceChildren();
  for (const entry of entries) {
    const button = child('button', 'tag-filter');
    button.type = 'button';
    button.dataset.filterId = entry.id;
    button.title = entry.name;
    button.append(child('span', 'tag-filter-name', entry.name));
    const count = child('span', 'tag-filter-count', String(entry.count));
    count.setAttribute('aria-hidden', 'true');
    button.append(count);
    button.addEventListener('click', () => {
      if (entry.id === 'all') {
        clearTagFilters();
      } else if (entry.id === 'untagged') {
        tagFilterModes.clear();
        untaggedOnly = !untaggedOnly;
      } else {
        untaggedOnly = false;
        const mode = tagFilterModes.get(entry.id);
        if (mode === 'include') tagFilterModes.set(entry.id, 'exclude');
        else if (mode === 'exclude') tagFilterModes.delete(entry.id);
        else tagFilterModes.set(entry.id, 'include');
      }
      updateTagFilters();
      renderWorks();
    });
    if (counts.has(entry.id)) {
      const item = child('div', 'tag-item');
      item.dataset.reorderId = entry.id;
      const handle = createTagReorderHandle(entry, item);
      item.append(handle, button);
      item.addEventListener('dragover', (event) => {
        if (!event.dataTransfer.types.includes(workDragType)) return;
        event.preventDefault();
        event.dataTransfer.dropEffect = 'copy';
        button.classList.add('drag-over');
      });
      item.addEventListener('dragleave', (event) => {
        if (!item.contains(event.relatedTarget)) button.classList.remove('drag-over');
      });
      item.addEventListener('drop', (event) => {
        button.classList.remove('drag-over');
        const workId = event.dataTransfer.getData(workDragType);
        if (!workId) return;
        event.preventDefault();
        addWorkTag(workId, entry);
      });
      elements.tagFilters.append(item);
      if (entry.id === focused?.reorderHandle) handle.focus({ preventScroll: true });
    } else {
      elements.tagFilters.append(button);
    }
    if (entry.id === focused?.filterId) button.focus({ preventScroll: true });
  }
  elements.tagFilters.scrollTop = scrollTop;
  updateTagFilters();
}

function normalizeWorkName(value) {
  return String(value ?? '').normalize('NFKC').trim().toLowerCase();
}

function workAddedTime(work) {
  for (const value of [work.downloaded_at, work.modified_at]) {
    if (typeof value !== 'string' || !value.trim()) continue;
    const timestamp = Date.parse(value);
    if (Number.isFinite(timestamp)) return timestamp;
  }
  return null;
}

function shelfPdfPageCount(work) {
  if (!shelfPdfPageCounts.has(work)) {
    const request = api(`/api/v1/works/${encodeURIComponent(work.id)}/pdf-page-count`)
      .then((response) => response.json())
      .then((result) => result.page_count)
      .catch(() => {
        shelfPdfPageCounts.delete(work);
        return null;
      });
    shelfPdfPageCounts.set(work, request);
  }
  return shelfPdfPageCounts.get(work);
}

function renderWorks() {
  shelfPageObserver?.disconnect();
  shelfPageObserver = null;
  const totalBytes = allWorks.reduce((total, work) => total + (work.storage_bytes ?? NaN), 0);
  const size = Number.isFinite(totalBytes) ? formatBytes(totalBytes).replace(' ', '') : '—';
  elements.workCount.textContent = `${allWorks.length}/${size}`;
  elements.workDetail.textContent = allWorks.length ? `${libraryTags.length} 个标签` : '书架暂时为空';
  elements.workList.replaceChildren();
  const query = normalizeWorkName(elements.workSearch.value);
  const direction = elements.workSort.value === 'oldest' ? 1 : -1;
  const tagConditions = [...tagFilterModes];
  const works = allWorks.filter((work) => {
    const ids = work.tag_ids || [];
    const matchesTags = untaggedOnly ? !ids.length :
      tagConditions.every(([id, mode]) => ids.includes(id) === (mode === 'include'));
    return matchesTags && (!query || normalizeWorkName(work.title).includes(query));
  }).map((work) => ({ work, addedTime: workAddedTime(work) })).sort((left, right) => {
    if (left.addedTime === right.addedTime) return 0;
    if (left.addedTime === null) return 1;
    if (right.addedTime === null) return -1;
    return direction * (left.addedTime - right.addedTime);
  });
  const includeCount = tagConditions.filter(([, mode]) => mode === 'include').length;
  const excludeCount = tagConditions.length - includeCount;
  const filters = [
    includeCount ? `包含 ${includeCount} 个标签` : '',
    excludeCount ? `排除 ${excludeCount} 个标签` : '',
    untaggedOnly ? '无标签' : '',
    query ? '名称搜索' : '',
  ].filter(Boolean);
  elements.workSearchSummary.textContent = filters.length ? `${filters.join(' · ')} · 显示 ${works.length} 部作品` : '';
  if (!works.length) {
    let message = '还没有作品';
    if (filters.length) message = '没有符合当前条件的作品，可调整关键词或标签筛选';
    elements.workList.append(child('div', 'empty work-empty', message));
    return;
  }
  const tagNames = new Map(libraryTags.map((tag, index) => [tag.id, { name: tag.name, index }]));
  const pendingPdfBadges = new Map();
  for (const { work } of works) {
    const entry = child('article', 'work-entry');
    const card = child('button', 'work-card');
    card.type = 'button';
    card.draggable = true;
    card.setAttribute('aria-label', `阅读 ${work.title}`);
    card.addEventListener('dragstart', (event) => {
      event.dataTransfer.setData(workDragType, work.id);
      event.dataTransfer.effectAllowed = 'copy';
      card.classList.add('dragging');
    });
    card.addEventListener('dragend', () => card.classList.remove('dragging'));

    const cover = child('div', 'work-cover');
    if (work.pdf && !work.page_count) {
      cover.classList.add('pdf-work');
      const pdfArt = child('div', 'pdf-cover-art');
      pdfArt.append(child('span', 'pdf-cover-mark', 'PDF'));
      pdfArt.append(child('span', 'pdf-cover-title', work.title));
      cover.append(pdfArt);
    }
    if (work.cover_url) {
      const image = document.createElement('img');
      image.src = work.cover_url;
      image.alt = `${work.title} 封面`;
      image.loading = 'lazy';
      image.decoding = 'async';
      image.addEventListener('load', () => cover.classList.add('loaded'));
      image.addEventListener('error', () => cover.classList.add('failed'));
      cover.append(image);
    }
    const countBadge = child('span', 'page-badge');
    const setPageCount = (count) => {
      countBadge.textContent = `${count} 页`;
      card.setAttribute('aria-label', `阅读 ${work.title}，${count} 页`);
    };
    if (work.page_count > 0) {
      setPageCount(work.page_count);
    } else if (work.pdf) {
      countBadge.textContent = 'PDF';
      pendingPdfBadges.set(countBadge, { work, setPageCount });
    }
    if (countBadge.textContent) cover.append(countBadge);
    card.append(cover);

    const copy = child('div', 'work-copy');
    copy.append(child('div', 'work-title', work.title));
    copy.append(child('div', 'work-author', work.author || '未知作者'));
    const meta = [];
    if (work.artwork_id) meta.push(`ID ${work.artwork_id}`);
    if (work.pdf) meta.push(formatBytes(work.pdf.bytes));
    copy.append(child('div', 'work-meta', meta.join(' · ')));
    const names = (work.tag_ids || []).map((id) => tagNames.get(id)).filter(Boolean)
      .sort((left, right) => left.index - right.index).map((tag) => tag.name);
    if (names.length) {
      const label = names.join(' · ');
      const summary = child('div', 'work-tag-summary', label);
      summary.title = label;
      copy.append(summary);
    }
    card.append(copy);
    card.addEventListener('click', () => openReader(work));
    const edit = child('button', 'small-button work-edit-tags', '编辑标签');
    edit.type = 'button';
    edit.setAttribute('aria-label', `编辑《${work.title}》的标签`);
    edit.addEventListener('click', () => openWorkTagsDialog(work));
    entry.append(card, edit);
    elements.workList.append(entry);
  }
  if (pendingPdfBadges.size) {
    shelfPageObserver = new IntersectionObserver((entries, observer) => {
      for (const { target, isIntersecting } of entries) {
        if (!isIntersecting) continue;
        observer.unobserve(target);
        const pending = pendingPdfBadges.get(target);
        pendingPdfBadges.delete(target);
        if (!pending || !target.isConnected) continue;
        shelfPdfPageCount(pending.work).then((count) => {
          if (Number.isInteger(count) && count > 0) pending.setPageCount(count);
        });
      }
    }, { rootMargin: '160px 0px' });
    for (const badge of pendingPdfBadges.keys()) shelfPageObserver.observe(badge);
  }
}

function renderTrash(items) {
  elements.trashCount.textContent = String(items.length);
  elements.trashList.replaceChildren();
  if (!items.length) {
    elements.trashList.append(child('div', 'empty', '回收站为空'));
    return;
  }
  for (const item of items) {
    const row = child('article', 'trash-item');
    const details = child('div', 'trash-info');
    details.append(child('strong', 'trash-title', item.title));
    const meta = [item.author, `删除于 ${formatTime(item.deleted_at)}`, formatBytes(item.bytes)];
    if (item.page_count) meta.push(`${item.page_count} 页`);
    details.append(child('div', 'trash-meta', meta.join(' · ')));
    const actions = child('div', 'trash-actions');
    const restore = child('button', 'small-button', '恢复');
    restore.type = 'button';
    restore.setAttribute('aria-label', `恢复 ${item.title}`);
    restore.addEventListener('click', () => actOnTrash(item, 'restore', restore, purge));
    const purge = child('button', 'small-button danger-button', '永久删除');
    purge.type = 'button';
    purge.setAttribute('aria-label', `永久删除 ${item.title}`);
    purge.addEventListener('click', () => actOnTrash(item, 'purge', restore, purge));
    actions.append(restore, purge);
    row.append(details, actions);
    elements.trashList.append(row);
  }
}

async function actOnTrash(item, action, restoreButton, purgeButton) {
  const options = action === 'purge'
    ? { method: 'POST', body: JSON.stringify({ confirm: '永久删除' }) }
    : { method: 'POST' };
  restoreButton.disabled = true;
  purgeButton.disabled = true;
  try {
    await api(`/api/v1/trash/${encodeURIComponent(item.id)}/${action}`, options);
  } catch (error) {
    restoreButton.disabled = false;
    purgeButton.disabled = false;
    showToast(`${action === 'restore' ? '恢复' : '永久删除'}失败：${error.message}`, 'error');
    if (error.status === 401) showAuth('登录会话已失效，请重新登录。');
    return;
  }
  try {
    await Promise.all([refreshTrash(), refreshWorks()]);
    showToast(action === 'restore' ? `《${item.title}》已恢复到书架。` : `《${item.title}》已永久删除。`);
  } catch (error) {
    showToast('操作已完成，列表刷新失败，请手动刷新。', 'error');
    handleBackgroundError(error);
  }
}

async function refreshStatus() {
  const authRevision = pixivAuthRevision;
  const response = await api('/api/v1/status');
  renderStatus(await response.json(), authRevision);
}

async function refreshTasks() {
  const response = await api('/api/v1/jobs?limit=all');
  allJobs = (await response.json()).jobs || [];
  renderFilteredTasks();
}

async function refreshWorks() {
  const response = await api('/api/v1/works');
  const result = await response.json();
  allWorks = result.works || [];
  libraryTags = result.library_tags || [];
  renderTagFilters();
  renderWorks();
}

async function saveWorkTags(workId, payload) {
  const response = await api(`/api/v1/works/${encodeURIComponent(workId)}/tags`, {
    method: 'POST', body: JSON.stringify(payload),
  });
  const { tag_ids: ids } = await response.json();
  const work = allWorks.find((item) => item.id === workId);
  if (work) work.tag_ids = ids;
  if (currentWork?.id === workId) currentWork.tag_ids = ids;
}

async function addWorkTag(workId, tag) {
  const work = allWorks.find((item) => item.id === workId);
  if (!work || (work.tag_ids || []).includes(tag.id)) return;
  try {
    await saveWorkTags(workId, { add_tag_id: tag.id });
    renderTagFilters();
    renderWorks();
    showToast(`已为《${work.title}》添加标签“${tag.name}”。`);
  } catch (error) {
    showToast(`添加标签失败：${error.message}`, 'error');
    if (error.status === 401) showAuth('登录会话已失效，请重新登录。');
  }
}

function openTagDialog(tag = null) {
  editingTag = tag;
  elements.tagDialogTitle.textContent = tag ? '重命名标签' : '新建标签';
  elements.tagNameInput.value = tag?.name || '';
  elements.tagMessage.textContent = '';
  elements.tagDialog.showModal();
  elements.tagNameInput.focus();
}

function openWorkTagsDialog(work) {
  if (!work) return;
  editingWorkId = work.id;
  const ids = new Set((allWorks.find((item) => item.id === work.id) || work).tag_ids || []);
  elements.workTagsTitle.textContent = `《${work.title}》`;
  elements.workTagsMessage.textContent = '';
  elements.workTagOptions.replaceChildren();
  elements.workTagChoices.disabled = false;
  elements.saveWorkTagsBtn.disabled = !libraryTags.length;
  if (!libraryTags.length) {
    elements.workTagOptions.append(child('p', 'empty', '还没有标签。请先在书架点击“新建标签”。'));
  }
  for (const tag of libraryTags) {
    const option = child('label', 'work-tag-option');
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.name = 'tag';
    checkbox.value = tag.id;
    checkbox.checked = ids.has(tag.id);
    option.append(checkbox, child('span', '', tag.name));
    elements.workTagOptions.append(option);
  }
  elements.workTagsDialog.showModal();
}

async function refreshTrash() {
  const response = await api('/api/v1/trash');
  renderTrash((await response.json()).items || []);
}

async function refreshAll() {
  await Promise.all([refreshStatus(), refreshTasks(), refreshWorks(), refreshTrash()]);
}

function handleBackgroundError(error) {
  setBadge('连接中断', 'danger');
  if (error.status === 401) {
    showAuth('登录会话已失效，请重新登录。');
  }
}

function startPolling() {
  stopPolling();
  refreshAll().catch(handleBackgroundError);
  pollTimer = window.setInterval(() => {
    Promise.all([refreshStatus(), refreshTasks()]).catch(handleBackgroundError);
  }, 2000);
}

function stopPolling() {
  if (pollTimer) window.clearInterval(pollTimer);
  pollTimer = 0;
}

function downloadWork(work) {
  if (!work || !work.pdf) return;
  const link = document.createElement('a');
  link.href = work.pdf.download_url;
  link.download = work.pdf.name;
  document.body.append(link);
  link.click();
  link.remove();
}

function closeReader() {
  if (elements.readerDialog.open) elements.readerDialog.close();
}

function showToast(message, tone = 'success') {
  if (toastTimer) window.clearTimeout(toastTimer);
  elements.toast.textContent = message;
  elements.toast.className = `toast ${tone}`;
  toastTimer = window.setTimeout(() => elements.toast.classList.add('hidden'), 3600);
}

async function deleteCurrentWork() {
  const work = currentWork;
  if (!work) return;
  const confirmed = window.confirm(
    `确定删除《${work.title}》吗？\n\n原图、PDF 和作品信息会从书架移除，并暂存到 RP4 回收站。`,
  );
  if (!confirmed) return;
  elements.deleteWorkBtn.disabled = true;
  try {
    await api(`/api/v1/works/${encodeURIComponent(work.id)}/delete`, { method: 'POST' });
  } catch (error) {
    elements.deleteWorkBtn.disabled = false;
    showToast(`删除失败：${error.message}`, 'error');
    if (error.status === 401) showAuth('登录会话已失效，请重新登录。');
    return;
  }
  closeReader();
  try {
    await Promise.all([refreshWorks(), refreshTrash(), refreshStatus(), refreshTasks()]);
    showToast(`《${work.title}》已移到 RP4 回收站。`);
  } catch (error) {
    showToast('作品已移到回收站，列表刷新失败，请手动刷新。', 'error');
    handleBackgroundError(error);
  }
}

function updateReaderProgress() {
  if (!currentWork) return;
  const pages = [...elements.readerPages.querySelectorAll('.reader-page')];
  if (!pages.length) return;
  const viewportTop = elements.readerViewport.getBoundingClientRect().top;
  let nearest = pages[0];
  let distance = Number.POSITIVE_INFINITY;
  for (const page of pages) {
    const delta = Math.abs(page.getBoundingClientRect().top - viewportTop - 18);
    if (delta < distance) {
      distance = delta;
      nearest = page;
    }
  }
  elements.readerProgress.textContent = `${Number(nearest.dataset.page) + 1} / ${pages.length}`;
}

function setReaderZoom(value, clientX, clientY) {
  if (!elements.readerDialog.open || !readerBaseWidth) return;
  const next = Math.max(0.5, Math.min(4, Math.round(value * 100) / 100));
  if (next === readerZoom) return;
  const viewport = elements.readerViewport;
  const viewportRect = viewport.getBoundingClientRect();
  const x = clientX ?? viewportRect.left + viewportRect.width / 2;
  const y = clientY ?? viewportRect.top + viewportRect.height / 2;
  const before = elements.readerPages.getBoundingClientRect();
  const ratio = next / readerZoom;
  readerZoom = next;
  elements.readerPages.style.width = `${Math.round(readerBaseWidth * next)}px`;
  elements.readerZoomReset.textContent = `${Math.round(next * 100)}%`;
  elements.readerZoomOut.disabled = next <= 0.5;
  elements.readerZoomIn.disabled = next >= 4;
  const after = elements.readerPages.getBoundingClientRect();
  viewport.scrollLeft += after.left + (x - before.left) * ratio - x;
  viewport.scrollTop += after.top + (y - before.top) * ratio - y;
  updateReaderProgress();
  if (pdfDocument) {
    window.clearTimeout(pdfRerenderTimer);
    pdfRerenderTimer = window.setTimeout(refreshPdfRenders, 180);
  }
}

function resetReaderZoom() {
  readerBaseWidth = Math.min(1080, elements.readerViewport.clientWidth);
  readerZoom = 1;
  elements.readerPages.style.width = '';
  elements.readerZoomReset.textContent = '100%';
  elements.readerZoomOut.disabled = false;
  elements.readerZoomIn.disabled = false;
  elements.readerViewport.scrollLeft = 0;
  elements.readerViewport.scrollTop = 0;
}

function evictPdfCanvases() {
  while (pdfRenderedPages.size > 8) {
    const stale = [...pdfRenderedPages.keys()].find((frame) => !pdfVisiblePages.has(frame));
    if (!stale) break;
    stale.querySelector('canvas')?.remove();
    stale.classList.remove('loaded');
    delete stale.dataset.rendered;
    pdfRenderedPages.delete(stale);
  }
}

async function renderPdfPage(frame, epoch, generation) {
  let canvas = null;
  let task = null;
  try {
    const page = await pdfDocument.getPage(Number(frame.dataset.page) + 1);
    if (generation !== readerGeneration || epoch !== pdfRenderEpoch) return;
    const natural = page.getViewport({ scale: 1 });
    const displayWidth = readerBaseWidth * readerZoom;
    const quality = Math.min(window.devicePixelRatio || 1, 2);
    const scale = Math.min(displayWidth * quality / natural.width, 3500 / natural.width, 4500 / natural.height);
    const viewport = page.getViewport({ scale });
    canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.floor(viewport.width));
    canvas.height = Math.max(1, Math.floor(viewport.height));
    canvas.setAttribute('aria-label', `PDF 第 ${Number(frame.dataset.page) + 1} 页`);
    frame.style.aspectRatio = `${natural.width} / ${natural.height}`;
    frame.prepend(canvas);
    task = page.render({ canvas, canvasContext: canvas.getContext('2d', { alpha: false }), viewport });
    pdfRenderTasks.set(frame, task);
    await task.promise;
    if (generation !== readerGeneration || epoch !== pdfRenderEpoch) {
      canvas.remove();
      return;
    }
    frame.classList.add('loaded');
    frame.dataset.rendered = '1';
    pdfRenderedPages.delete(frame);
    pdfRenderedPages.set(frame, true);
    evictPdfCanvases();
  } catch (error) {
    canvas?.remove();
    if (generation === readerGeneration && epoch === pdfRenderEpoch && error.name !== 'RenderingCancelledException') {
      frame.classList.add('failed');
      frame.append(child('div', 'reader-page-error', `第 ${Number(frame.dataset.page) + 1} 页加载失败`));
    }
  } finally {
    if (pdfRenderTasks.get(frame) === task) pdfRenderTasks.delete(frame);
    if (frame.dataset.rendering === String(epoch)) delete frame.dataset.rendering;
  }
}

function pumpPdfRenders() {
  while (pdfDocument && pdfActiveRenders < 2 && pdfRenderQueue.length) {
    const { frame, epoch, generation } = pdfRenderQueue.shift();
    if (epoch !== pdfRenderEpoch || generation !== readerGeneration || frame.dataset.rendered || frame.classList.contains('failed')) continue;
    pdfActiveRenders += 1;
    renderPdfPage(frame, epoch, generation).finally(() => {
      pdfActiveRenders -= 1;
      pumpPdfRenders();
    });
  }
}

function queuePdfPage(frame) {
  if (!pdfDocument || frame.dataset.rendered || frame.classList.contains('failed') ||
      frame.dataset.rendering === String(pdfRenderEpoch)) return;
  frame.dataset.rendering = String(pdfRenderEpoch);
  pdfRenderQueue.push({ frame, epoch: pdfRenderEpoch, generation: readerGeneration });
  pumpPdfRenders();
}

function refreshPdfRenders() {
  if (!pdfDocument) return;
  pdfRenderEpoch += 1;
  for (const task of pdfRenderTasks.values()) task.cancel();
  pdfRenderTasks.clear();
  pdfRenderQueue = [];
  pdfRenderedPages.clear();
  for (const frame of elements.readerPages.querySelectorAll('.reader-page')) {
    frame.querySelector('canvas')?.remove();
    frame.classList.remove('loaded');
    delete frame.dataset.rendered;
  }
  for (const frame of pdfVisiblePages) queuePdfPage(frame);
}

function stopPdfReader() {
  window.clearTimeout(pdfRerenderTimer);
  pdfRerenderTimer = 0;
  pdfRenderObserver?.disconnect();
  pdfRenderObserver = null;
  pdfRenderEpoch += 1;
  for (const task of pdfRenderTasks.values()) task.cancel();
  pdfRenderTasks.clear();
  pdfRenderQueue = [];
  pdfVisiblePages.clear();
  pdfRenderedPages.clear();
  pdfDocument = null;
  if (pdfLoadingTask) {
    Promise.resolve(pdfLoadingTask.destroy()).catch(() => {});
    pdfLoadingTask = null;
  }
}

async function openPdfReader(detail, generation) {
  elements.readerPages.classList.add('pdf-mode');
  elements.readerPages.replaceChildren(child('div', 'reader-loading', '正在打开 PDF…'));
  elements.readerPdfLink.href = detail.pdf.url;
  elements.readerPdfLink.classList.remove('hidden');
  const pdfjs = await import('/vendor/pdf.mjs');
  if (generation !== readerGeneration) return;
  pdfjs.GlobalWorkerOptions.workerSrc = '/vendor/pdf.worker.mjs';
  const loadingTask = pdfjs.getDocument({ url: detail.pdf.url, withCredentials: true });
  pdfLoadingTask = loadingTask;
  const document = await loadingTask.promise;
  if (generation !== readerGeneration) return;
  pdfDocument = document;
  const firstPage = await document.getPage(1);
  if (generation !== readerGeneration) return;
  const firstSize = firstPage.getViewport({ scale: 1 });
  elements.readerPages.replaceChildren();
  for (let index = 0; index < document.numPages; index += 1) {
    const frame = child('figure', 'reader-page');
    frame.dataset.page = String(index);
    frame.style.aspectRatio = `${firstSize.width} / ${firstSize.height}`;
    frame.append(child('figcaption', 'reader-page-number', `${index + 1} / ${document.numPages}`));
    elements.readerPages.append(frame);
  }
  elements.readerProgress.textContent = `1 / ${document.numPages}`;
  elements.readerViewport.scrollTop = 0;
  readerObserver = new IntersectionObserver(updateReaderProgress, {
    root: elements.readerViewport, rootMargin: '-8% 0px -72% 0px', threshold: [0, 0.1],
  });
  pdfRenderObserver = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (entry.isIntersecting) {
        pdfVisiblePages.add(entry.target);
        queuePdfPage(entry.target);
      } else {
        pdfVisiblePages.delete(entry.target);
      }
    }
    evictPdfCanvases();
  }, { root: elements.readerViewport, rootMargin: '700px 0px', threshold: 0 });
  for (const frame of elements.readerPages.querySelectorAll('.reader-page')) {
    readerObserver.observe(frame);
    pdfRenderObserver.observe(frame);
  }
  requestAnimationFrame(() => {
    if (generation !== readerGeneration) return;
    elements.readerViewport.scrollTop = 0;
    updateReaderProgress();
  });
}

async function openReader(work) {
  const generation = ++readerGeneration;
  if (readerObserver) readerObserver.disconnect();
  readerObserver = null;
  stopPdfReader();
  currentWork = work;
  elements.readerTitle.textContent = work.title;
  elements.readerAuthor.textContent = work.author || '';
  elements.readerProgress.textContent = `-- / ${work.page_count || '--'}`;
  elements.readerSourceLink.href = work.source_url || '#';
  elements.readerSourceLink.classList.toggle('hidden', !work.source_url);
  elements.readerPdfLink.classList.add('hidden');
  elements.downloadWorkBtn.disabled = !work.pdf;
  elements.deleteWorkBtn.disabled = false;
  elements.readerPages.classList.remove('pdf-mode');
  elements.readerPages.replaceChildren(child('div', 'reader-loading', '正在准备页面…'));
  elements.readerDialog.showModal();
  document.body.classList.add('reader-open');
  resetReaderZoom();

  try {
    const response = await api(`/api/v1/works/${encodeURIComponent(work.id)}`);
    const detail = await response.json();
    if (generation !== readerGeneration) return;
    currentWork = detail;
    elements.readerTitle.textContent = detail.title;
    elements.readerAuthor.textContent = detail.author || '';
    elements.readerSourceLink.href = detail.source_url || '#';
    elements.readerSourceLink.classList.toggle('hidden', !detail.source_url);
    elements.downloadWorkBtn.disabled = !detail.pdf;
    elements.readerPages.replaceChildren();

    const pages = detail.pages || [];
    if (!pages.length) {
      if (detail.pdf) {
        await openPdfReader(detail, generation);
      } else {
        elements.readerPages.append(child('div', 'reader-loading', '这个作品没有可阅读的页面。'));
        elements.readerProgress.textContent = '0 / 0';
      }
      return;
    }
    for (const page of pages) {
      const frame = child('figure', 'reader-page');
      frame.dataset.page = String(page.index);
      const image = document.createElement('img');
      image.src = page.url;
      image.alt = `${detail.title} 第 ${page.index + 1} 页`;
      image.loading = page.index < 2 ? 'eager' : 'lazy';
      image.decoding = 'async';
      image.addEventListener('load', () => frame.classList.add('loaded'));
      image.addEventListener('error', () => {
        frame.classList.add('failed');
        frame.append(child('div', 'reader-page-error', `第 ${page.index + 1} 页加载失败`));
      });
      frame.append(image, child('figcaption', 'reader-page-number', `${page.index + 1} / ${pages.length}`));
      elements.readerPages.append(frame);
    }
    elements.readerProgress.textContent = `1 / ${pages.length}`;
    elements.readerViewport.scrollTop = 0;
    if (readerObserver) readerObserver.disconnect();
    readerObserver = new IntersectionObserver(updateReaderProgress, {
      root: elements.readerViewport,
      rootMargin: '-8% 0px -72% 0px',
      threshold: [0, 0.1],
    });
    elements.readerPages.querySelectorAll('.reader-page').forEach((page) => readerObserver.observe(page));
  } catch (error) {
    if (generation !== readerGeneration) return;
    elements.readerPages.replaceChildren(child('div', 'reader-loading error', `打开失败：${error.message}`));
    if (error.status === 401) showAuth('登录会话已失效，请重新登录。');
  }
}

elements.loginForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  elements.authMessage.textContent = '';
  try {
    await api('/api/v1/session', {
      method: 'POST',
      body: JSON.stringify({
        username: elements.usernameInput.value,
        password: elements.passwordInput.value,
      }),
    });
    elements.passwordInput.value = '';
    showApp();
  } catch (error) {
    elements.passwordInput.value = '';
    elements.authMessage.textContent = `无法进入：${error.message}`;
  }
});

elements.passcodeLoginBtn.addEventListener('click', () => {
  elements.passcodeInput.value = '';
  elements.passcodeMessage.textContent = '';
  elements.passcodeDialog.showModal();
  elements.passcodeInput.focus();
});

elements.cancelPasscodeBtn.addEventListener('click', () => {
  elements.passcodeInput.value = '';
  elements.passcodeMessage.textContent = '';
  elements.passcodeDialog.close();
});

elements.passcodeForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  elements.passcodeMessage.textContent = '';
  elements.submitPasscodeBtn.disabled = true;
  try {
    await api('/api/v1/session', {
      method: 'POST',
      body: JSON.stringify({ passcode: elements.passcodeInput.value }),
    });
    elements.passcodeInput.value = '';
    elements.passcodeDialog.close();
    showApp();
  } catch (error) {
    elements.passcodeInput.value = '';
    elements.passcodeMessage.textContent = `无法进入：${error.message}`;
    elements.passcodeInput.focus();
  } finally {
    elements.submitPasscodeBtn.disabled = false;
  }
});

elements.forgetTokenBtn.addEventListener('click', async () => {
  try { await api('/api/v1/logout', { method: 'POST' }); } catch {}
  showAuth();
});

let pixivSessionSettings = null;
let pixivSessionPending = false;
let pixivLogin = null;

elements.refreshPixivStatusBtn.addEventListener('click', async () => {
  const button = elements.refreshPixivStatusBtn;
  button.disabled = true;
  button.textContent = '检测中…';
  try {
    const response = await api('/api/v1/pixiv-session/refresh', { method: 'POST', body: '{}' });
    const { pixiv_auth: auth } = await response.json();
    renderPixivAuth(auth);
    if (auth.state === 'invalid') {
      showToast(auth.configured ? 'Pixiv 会话已失效，请重新登录。' : 'Pixiv 会话不可用，请重新登录。', 'error');
    } else {
      showToast(auth.configured ? 'Pixiv 会话有效。' : '尚未绑定 Pixiv 账号。');
    }
  } catch (error) {
    if (error.status === 401) showAuth('控制台会话已失效，请重新登录。');
    else showToast(error.message, 'error');
  } finally {
    button.disabled = false;
    button.textContent = '刷新登录状态';
  }
});

function renderPixivSessionSettings() {
  const auth = pixivSessionSettings?.pixiv_auth;
  const labels = { valid: '会话有效', invalid: '会话不可用', missing: '尚未关联', unknown: '已配置，待检测' };
  elements.pixivSessionStatus.textContent = auth ? `当前状态：${labels[auth.state] || labels.unknown}` : '正在读取会话状态…';
  const canManage = pixivSessionSettings?.can_manage === true;
  elements.startPixivLoginBtn.classList.toggle('hidden', Boolean(pixivLogin));
  const unavailable = Boolean(pixivSessionSettings && (!canManage || !pixivSessionSettings.browser_available));
  elements.startPixivLoginBtn.disabled = pixivSessionPending || unavailable;
  elements.clearPixivSessionBtn.disabled = pixivSessionPending || Boolean(pixivLogin) || !canManage || !auth?.configured;
  elements.closePixivSessionBtn.textContent = pixivLogin ? '取消登录' : '关闭';
}

function pixivMessage(text, success = false) {
  elements.pixivSessionMessage.className = success ? 'message success' : 'message';
  elements.pixivSessionMessage.textContent = text;
}

function showPixivSessionError(error) {
  pixivMessage(error.message);
  if (error.status === 401) showAuth('登录会话已失效，请重新登录。');
}

elements.pixivSessionBtn.addEventListener('click', () => {
  if (elements.pixivSessionDialog.open || pixivSessionPending) return;
  pixivSessionSettings = null;
  elements.pixivSessionDialog.showModal();
  startPixivLogin();
});

async function clearPixivSession() {
  if (pixivSessionPending || pixivLogin || !pixivSessionSettings?.can_manage) return;
  pixivSessionPending = true;
  renderPixivSessionSettings();
  pixivMessage('正在解除关联…');
  try {
    const response = await api('/api/v1/pixiv-session/clear', {
      method: 'POST', body: '{}',
    });
    Object.assign(pixivSessionSettings, await response.json());
    renderPixivAuth(pixivSessionSettings.pixiv_auth);
    pixivMessage('下载器的账号关联已移除。', true);
  } catch (error) {
    showPixivSessionError(error);
  } finally {
    pixivSessionPending = false;
    renderPixivSessionSettings();
  }
}

function pixivLoginRequest(action, body, keepalive = false) {
  return api('/api/v1/pixiv-login/' + action, { method: 'POST', body: JSON.stringify(body), keepalive })
    .then((response) => response.json());
}

function stopPixivLogin(cancel = true) {
  const login = pixivLogin;
  pixivLogin = null;
  if (login) {
    clearTimeout(login.timer);
    clearTimeout(login.scrollTimer);
    if (cancel && login.id) pixivLoginRequest('cancel', { id: login.id }, true).catch(() => {});
  }
  elements.pixivLoginWindow.classList.add('hidden');
  elements.pixivLoginFrame.removeAttribute('src');
  elements.pixivKeyboard.value = '';
  elements.pixivKeyboard.blur();
  renderPixivSessionSettings();
}

async function pollPixivLogin(login) {
  try {
    const payload = { id: login.id };
    if (login.frameId !== null) payload.frame_id = login.frameId;
    const result = await pixivLoginRequest('poll', payload);
    if (pixivLogin !== login) return;
    if (result.state === 'saved') {
      pixivSessionSettings.pixiv_auth = result.pixiv_auth;
      renderPixivAuth(result.pixiv_auth);
      stopPixivLogin(false);
      pixivMessage('登录成功。后续下载会自动使用此账号。', true);
      return;
    }
    if (result.state === 'ready') {
      elements.pixivLoginHost.textContent = result.host;
      if (result.image) {
        if (login.revision !== result.revision) login.revision = null;
        elements.pixivLoginFrame.src = 'data:image/jpeg;base64,' + result.image;
        await elements.pixivLoginFrame.decode();
        if (pixivLogin !== login) return;
      }
      login.frameId = result.frame_id ?? null;
      login.revision = result.revision;
      elements.pixivLoginWindow.classList.remove('hidden');
      elements.pixivCaptchaStatus.classList.toggle('hidden', !result.captcha_unavailable);
      elements.pixivCaptchaStatus.textContent = result.captcha_unavailable
        ? 'reCAPTCHA 的部分资源加载失败。请等页面恢复，或取消后重新打开。'
        : '';
      pixivMessage('');
    } else {
      login.revision = null;
      if (result.state === 'unsupported') {
        stopPixivLogin();
        pixivMessage('登录窗口只支持 Pixiv 账号。请重新打开并选择 Pixiv 账号登录。');
        return;
      }
      pixivMessage('正在等待 Pixiv 登录页…');
    }
    const frameDelay = result.state === 'ready' && login.frameId !== null ? 60 : 300;
    login.timer = setTimeout(() => pollPixivLogin(login), document.hidden ? 1000 : frameDelay);
  } catch (error) {
    if (pixivLogin !== login) return;
    stopPixivLogin();
    showPixivSessionError(error);
  }
}

async function startPixivLogin() {
  if (pixivLogin || pixivSessionPending || !elements.pixivSessionDialog.open) return;
  const login = {
    id: null, revision: null, frameId: null, timer: null,
    scrollTimer: null, scroll: null, inputQueue: Promise.resolve(),
  };
  elements.pixivCaptchaStatus.classList.add('hidden');
  pixivLogin = login;
  pixivMessage('RP4 正在打开 Pixiv 官网…');
  renderPixivSessionSettings();
  try {
    const response = await api('/api/v1/pixiv-session');
    const settings = await response.json();
    if (pixivLogin !== login) return;
    pixivSessionSettings = settings;
    if (!settings.can_manage || !settings.browser_available) {
      stopPixivLogin(false);
      pixivMessage(settings.can_manage ? 'RP4 登录浏览器尚未启用。' : '请从 RP4 的局域网或 Tailscale 面板入口打开 Pixiv 登录。');
      return;
    }
    renderPixivSessionSettings();
    const { id } = await pixivLoginRequest('start', {});
    if (pixivLogin !== login) {
      pixivLoginRequest('cancel', { id }, true).catch(() => {});
      return;
    }
    login.id = id;
    pollPixivLogin(login);
  } catch (error) {
    if (pixivLogin !== login) return;
    stopPixivLogin(false);
    if (!pixivSessionSettings) elements.pixivSessionStatus.textContent = '无法读取会话状态';
    showPixivSessionError(error);
  }
}

elements.startPixivLoginBtn.addEventListener('click', startPixivLogin);

function sendPixivInput(input) {
  const login = pixivLogin;
  if (!login?.id || login.revision == null) return;
  const revision = login.revision;
  login.inputQueue = login.inputQueue.then(async () => {
    if (pixivLogin === login && login.revision === revision) {
      await pixivLoginRequest('input', { id: login.id, revision, ...input });
    }
  }).catch((error) => {
    if (pixivLogin !== login) return;
    stopPixivLogin();
    showPixivSessionError(error);
  });
}

function pixivFramePoint(event) {
  const frame = elements.pixivLoginFrame;
  const bounds = frame.getBoundingClientRect();
  const width = frame.naturalWidth;
  const height = frame.naturalHeight;
  return {
    x: Math.max(0, Math.min(width - 1, Math.floor((event.clientX - bounds.left) * width / bounds.width))),
    y: Math.max(0, Math.min(height - 1, Math.floor((event.clientY - bounds.top) * height / bounds.height))),
  };
}

function focusPixivKeyboard() {
  elements.pixivKeyboard.focus({ preventScroll: true });
}

function flushPixivScroll(login) {
  clearTimeout(login.scrollTimer);
  login.scrollTimer = null;
  const scroll = login.scroll;
  login.scroll = null;
  if (scroll && pixivLogin === login && login.revision === scroll.revision) {
    sendPixivInput({ kind: 'scroll', ...scroll.point, amount: scroll.amount });
  }
}

let pixivPointerStart = null;
elements.pixivLoginFrame.addEventListener('pointerdown', (event) => {
  if (!event.isPrimary || event.button !== 0 || !elements.pixivLoginFrame.naturalWidth) return;
  pixivPointerStart = { id: event.pointerId, y: event.clientY };
  elements.pixivLoginFrame.setPointerCapture(event.pointerId);
});
elements.pixivLoginFrame.addEventListener('pointercancel', () => { pixivPointerStart = null; });
elements.pixivLoginFrame.addEventListener('pointerup', (event) => {
  if (pixivPointerStart?.id !== event.pointerId) return;
  const distance = pixivPointerStart.y - event.clientY;
  pixivPointerStart = null;
  const point = pixivFramePoint(event);
  if (pixivLogin) flushPixivScroll(pixivLogin);
  if (event.pointerType !== 'mouse' && Math.abs(distance) > 12) {
    sendPixivInput({ kind: 'scroll', ...point, amount: Math.max(-1000, Math.min(1000, Math.round(distance * 2))) });
    return;
  }
  sendPixivInput({ kind: 'click', ...point });
  if (event.pointerType === 'mouse') focusPixivKeyboard();
  else elements.pixivKeyboard.blur();
});
elements.pixivLoginFrame.addEventListener('wheel', (event) => {
  const login = pixivLogin;
  if (event.ctrlKey || login?.revision == null || !elements.pixivLoginFrame.naturalWidth) return;
  event.preventDefault();
  const pixels = event.deltaY * (event.deltaMode === 1 ? 20 : event.deltaMode === 2 ? 300 : 1);
  const previous = login.scroll?.revision === login.revision ? login.scroll.amount : 0;
  login.scroll = {
    point: pixivFramePoint(event),
    amount: Math.round(Math.max(-1000, Math.min(1000, previous + pixels))),
    revision: login.revision,
  };
  if (login.scrollTimer === null) login.scrollTimer = setTimeout(() => flushPixivScroll(login), 35);
}, { passive: false });
elements.pixivKeyboardBtn.addEventListener('pointerdown', (event) => event.preventDefault());
elements.pixivKeyboardBtn.addEventListener('click', () => {
  if (document.activeElement === elements.pixivKeyboard) elements.pixivKeyboard.blur();
  else focusPixivKeyboard();
});
elements.pixivKeyboard.addEventListener('focus', () => elements.pixivKeyboardBtn.setAttribute('aria-pressed', 'true'));
elements.pixivKeyboard.addEventListener('blur', () => elements.pixivKeyboardBtn.setAttribute('aria-pressed', 'false'));

function forwardPixivText(event) {
  if (event.isComposing) return;
  const text = elements.pixivKeyboard.value;
  elements.pixivKeyboard.value = '';
  if (text) sendPixivInput({ kind: 'text', text: text.slice(0, 512) });
}

elements.pixivKeyboard.addEventListener('input', forwardPixivText);
elements.pixivKeyboard.addEventListener('compositionend', forwardPixivText);
elements.pixivKeyboard.addEventListener('beforeinput', (event) => {
  if (event.inputType === 'deleteContentBackward' && !event.isComposing) {
    event.preventDefault();
    sendPixivInput({ kind: 'key', key: 'Backspace' });
  }
});
elements.pixivKeyboard.addEventListener('keydown', (event) => {
  if (event.isComposing) return;
  const keys = ['Backspace', 'Delete', 'Tab', 'Enter', 'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End', 'PageUp', 'PageDown'];
  const selectAll = (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'a';
  if (!selectAll && !keys.includes(event.key)) return;
  event.preventDefault();
  const key = selectAll ? 'ControlOrMeta+a' : event.shiftKey && event.key === 'Tab' ? 'Shift+Tab' : event.key;
  sendPixivInput({ kind: 'key', key });
});

elements.clearPixivSessionBtn.addEventListener('click', () => {
  if (window.confirm('解除下载器的 Pixiv 账号关联？')) clearPixivSession();
});
elements.closePixivSessionBtn.addEventListener('click', () => {
  if (pixivLogin) {
    stopPixivLogin();
    pixivMessage('已取消登录。');
  } else {
    elements.pixivSessionDialog.close();
  }
});
elements.pixivSessionDialog.addEventListener('close', () => stopPixivLogin());
window.addEventListener('pagehide', () => stopPixivLogin());

function applyBackground(custom) {
  document.body.classList.toggle('custom-background', custom);
  if (custom) {
    document.body.style.setProperty('--site-background-image', `url("/api/v1/appearance/background?v=${Date.now()}")`);
  } else {
    document.body.style.removeProperty('--site-background-image');
  }
  elements.resetBackgroundBtn.disabled = !custom;
}

async function refreshAppearance() {
  const response = await api('/api/v1/appearance');
  applyBackground((await response.json()).custom_background === true);
}

elements.appearanceBtn.addEventListener('click', () => {
  elements.appearanceMessage.textContent = '';
  elements.appearanceMessage.className = 'message';
  elements.backgroundInput.value = '';
  elements.appearanceDialog.showModal();
});
elements.closeAppearanceBtn.addEventListener('click', () => elements.appearanceDialog.close());
elements.appearanceForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const file = elements.backgroundInput.files?.[0];
  if (!file) return;
  const extension = file.name.toLowerCase().match(/\.(jpe?g|png|webp)$/)?.[1];
  const contentType = extension === 'png' ? 'image/png' : extension === 'webp' ? 'image/webp' : extension ? 'image/jpeg' : '';
  elements.appearanceMessage.className = 'message';
  if (!contentType || file.size < 1 || file.size > 12 * 1024 * 1024) {
    elements.appearanceMessage.textContent = '请选择小于 12 MB 的 JPG、PNG 或 WebP 图片。';
    return;
  }
  elements.saveBackgroundBtn.disabled = true;
  elements.resetBackgroundBtn.disabled = true;
  elements.appearanceMessage.textContent = '正在保存背景…';
  try {
    await api('/api/v1/appearance/background', { method: 'POST', body: file, headers: { 'Content-Type': contentType } });
    applyBackground(true);
    elements.backgroundInput.value = '';
    elements.appearanceMessage.className = 'message success';
    elements.appearanceMessage.textContent = '背景已保存，局域网其他设备刷新网页后也会看到。';
  } catch (error) {
    elements.appearanceMessage.textContent = `保存失败：${error.message}`;
    if (error.status === 401) showAuth('登录会话已失效，请重新登录。');
  } finally {
    elements.saveBackgroundBtn.disabled = false;
    elements.resetBackgroundBtn.disabled = !document.body.classList.contains('custom-background');
  }
});
elements.resetBackgroundBtn.addEventListener('click', async () => {
  elements.saveBackgroundBtn.disabled = true;
  elements.resetBackgroundBtn.disabled = true;
  elements.appearanceMessage.className = 'message';
  try {
    await api('/api/v1/appearance/background/reset', { method: 'POST', body: '{}' });
    applyBackground(false);
    elements.backgroundInput.value = '';
    elements.appearanceMessage.className = 'message success';
    elements.appearanceMessage.textContent = '已恢复默认背景。';
  } catch (error) {
    elements.appearanceMessage.textContent = `恢复失败：${error.message}`;
    if (error.status === 401) showAuth('登录会话已失效，请重新登录。');
  } finally {
    elements.saveBackgroundBtn.disabled = false;
    elements.resetBackgroundBtn.disabled = !document.body.classList.contains('custom-background');
  }
});

function duplicateDownloadPrompt(duplicate) {
  const label = duplicate.title ? `《${duplicate.title}》（${duplicate.artwork_id}）` : `作品 ${duplicate.artwork_id}`;
  if (duplicate.kind === 'downloaded') {
    return `${label}已在书架中。\n继续会再创建下载任务；已有原图会按现有逻辑复用，PDF 可能重新生成。\n\n是否继续？`;
  }
  const state = duplicate.kind === 'queued' ? '已经在队列中' : '正在下载或处理中';
  return `${label} ${state}。\n继续会再创建一条任务，排在现有任务之后执行。\n\n是否继续？`;
}

elements.downloadForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const input = elements.artworkInput.value.trim();
  elements.submitDownloadBtn.disabled = true;
  elements.downloadMessage.className = 'message';
  elements.downloadMessage.textContent = '';
  try {
    let response;
    try {
      response = await api('/api/v1/jobs', { method: 'POST', body: JSON.stringify({ input }) });
    } catch (error) {
      if (error.status !== 409 || error.payload?.error !== 'duplicate_artwork' || !error.payload.duplicate) throw error;
      if (!window.confirm(duplicateDownloadPrompt(error.payload.duplicate))) {
        elements.downloadMessage.textContent = '已取消重复下载，没有加入新任务。';
        return;
      }
      response = await api('/api/v1/jobs', { method: 'POST', body: JSON.stringify({ input, force: true }) });
    }
    const result = await response.json();
    elements.downloadMessage.className = 'message success';
    elements.downloadMessage.textContent = `已加入队列：${result.job.artwork_id}`;
    elements.artworkInput.value = '';
    await refreshTasks();
  } catch (error) {
    elements.downloadMessage.textContent = `提交失败：${error.message}`;
  } finally {
    elements.submitDownloadBtn.disabled = false;
  }
});

function uploadPdf(file, onProgress) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open('POST', `/api/v1/uploads?name=${encodeURIComponent(file.name)}`);
    request.withCredentials = true;
    request.timeout = 10 * 60 * 1000;
    request.setRequestHeader('Content-Type', 'application/pdf');
    request.setRequestHeader('X-Requested-With', 'PX-Archive');
    request.upload.addEventListener('progress', (event) => {
      if (event.lengthComputable) onProgress(Math.round(event.loaded / event.total * 100));
    });
    request.addEventListener('load', () => {
      let result = {};
      try { result = JSON.parse(request.responseText); } catch {}
      if (request.status >= 200 && request.status < 300) {
        resolve(result);
      } else {
        const error = new Error(result.message || result.error || `上传失败：HTTP ${request.status}`);
        error.status = request.status;
        reject(error);
      }
    });
    request.addEventListener('error', () => reject(new Error('网络连接中断')));
    request.addEventListener('timeout', () => reject(new Error('上传超时，请重试')));
    request.send(file);
  });
}

function appendUploadResult(file, message, success) {
  const item = document.createElement('li');
  item.className = success ? 'success' : 'error';
  item.textContent = `${file.name}：${message}`;
  elements.uploadResults.append(item);
  elements.uploadResults.classList.remove('hidden');
}

async function uploadFiles(files) {
  if (uploading || !files.length) return;
  uploading = true;
  const batch = [...files];
  let succeeded = 0;
  let failed = 0;
  let sessionExpired = false;
  elements.uploadMessage.className = 'message';
  elements.uploadResults.replaceChildren();
  elements.uploadResults.classList.add('hidden');
  elements.uploadPdfBtn.disabled = true;
  elements.pdfInput.disabled = true;
  elements.uploadProgress.value = 0;
  elements.uploadProgress.classList.remove('hidden');
  try {
    for (const [index, file] of batch.entries()) {
      const label = `第 ${index + 1}/${batch.length} 个《${file.name}》`;
      elements.uploadProgress.value = 0;
      if (!file.name.toLowerCase().endsWith('.pdf') || file.name.length > 240 || file.size < 1 || file.size > 512 * 1024 * 1024) {
        failed++;
        appendUploadResult(file, '跳过：须为 1 字节至 512 MB、文件名不超过 240 字符的 PDF', false);
        continue;
      }
      elements.uploadMessage.textContent = `正在上传${label}…`;
      try {
        await uploadPdf(file, (percent) => {
          elements.uploadProgress.value = percent;
          elements.uploadMessage.textContent = percent < 100 ? `正在上传${label}… ${percent}%` : `${label}已传完，正在加入书架…`;
        });
        succeeded++;
        appendUploadResult(file, '已加入书架', true);
      } catch (error) {
        failed++;
        appendUploadResult(file, `失败：${error.message}`, false);
        if (error.status === 401) {
          sessionExpired = true;
          for (const pending of batch.slice(index + 1)) {
            failed++;
            appendUploadResult(pending, '未上传：登录会话已失效', false);
          }
          break;
        }
      }
    }
    if (succeeded) {
      clearTagFilters();
      try {
        await refreshWorks();
      } catch (error) {
        handleBackgroundError(error);
        elements.uploadMessage.textContent = `已上传 ${succeeded} 个，书架刷新失败，请手动刷新。`;
        return;
      }
    }
    elements.uploadMessage.className = `message${failed ? '' : ' success'}`;
    elements.uploadMessage.textContent = `上传结束：成功 ${succeeded} 个，失败或跳过 ${failed} 个。`;
    if (sessionExpired) showAuth('登录会话已失效，请重新登录。');
  } finally {
    elements.pdfInput.value = '';
    elements.uploadPdfBtn.disabled = false;
    elements.pdfInput.disabled = false;
    elements.uploadProgress.classList.add('hidden');
    uploading = false;
  }
}

elements.uploadForm.addEventListener('submit', (event) => {
  event.preventDefault();
  uploadFiles(elements.pdfInput.files || []);
});

let uploadDragDepth = 0;
elements.uploadDropzone.addEventListener('dragenter', (event) => {
  if (!event.dataTransfer?.types.includes('Files')) return;
  event.preventDefault();
  uploadDragDepth++;
  elements.uploadDropzone.classList.add('drag-over');
});
elements.uploadDropzone.addEventListener('dragover', (event) => {
  if (!event.dataTransfer?.types.includes('Files')) return;
  event.preventDefault();
  event.dataTransfer.dropEffect = uploading ? 'none' : 'copy';
});
elements.uploadDropzone.addEventListener('dragleave', () => {
  uploadDragDepth = Math.max(0, uploadDragDepth - 1);
  if (!uploadDragDepth) elements.uploadDropzone.classList.remove('drag-over');
});
elements.uploadDropzone.addEventListener('drop', (event) => {
  event.preventDefault();
  uploadDragDepth = 0;
  elements.uploadDropzone.classList.remove('drag-over');
  if (uploading) return;
  uploadFiles(event.dataTransfer?.files || []);
});

elements.refreshTasksBtn.addEventListener('click', () => refreshTasks().catch(handleBackgroundError));
elements.taskFilterButtons.forEach((button) => button.addEventListener('click', () => {
  taskFilter = button.dataset.taskFilter;
  renderFilteredTasks();
}));
elements.refreshWorksBtn.addEventListener('click', () => refreshWorks().catch(handleBackgroundError));
elements.workSearch.addEventListener('input', renderWorks);
elements.workSort.addEventListener('change', renderWorks);
elements.newTagBtn.addEventListener('click', () => openTagDialog());
elements.renameTagBtn.addEventListener('click', () => {
  const tag = libraryTags.find((item) => tagFilterModes.has(item.id));
  if (tag && tagFilterModes.size === 1) openTagDialog(tag);
});
elements.deleteTagBtn.addEventListener('click', async () => {
  const tag = libraryTags.find((item) => tagFilterModes.has(item.id));
  if (!tag || tagFilterModes.size !== 1 || !window.confirm(`删除标签“${tag.name}”？\n\n该标签会从所有作品移除，其他标签和作品文件会保留。`)) return;
  elements.deleteTagBtn.disabled = true;
  try {
    await api(`/api/v1/library-tags/${tag.id}/delete`, { method: 'POST', body: '{}' });
    tagFilterModes.delete(tag.id);
    await refreshWorks();
    showToast(`标签“${tag.name}”已删除。`);
  } catch (error) {
    showToast(`删除标签失败：${error.message}`, 'error');
    if (error.status === 401) showAuth('登录会话已失效，请重新登录。');
  } finally {
    elements.deleteTagBtn.disabled = false;
  }
});
elements.tagForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  elements.saveTagBtn.disabled = true;
  elements.tagMessage.textContent = '';
  try {
    const tag = editingTag;
    const path = tag ? `/api/v1/library-tags/${tag.id}/rename` : '/api/v1/library-tags';
    const response = await api(path, { method: 'POST', body: JSON.stringify({ name: elements.tagNameInput.value.trim() }) });
    const { tag: saved } = await response.json();
    elements.tagDialog.close();
    await refreshWorks();
    showToast(tag ? '标签已重命名。' : `标签“${saved.name}”已创建。`);
  } catch (error) {
    if (elements.tagDialog.open) elements.tagMessage.textContent = error.message;
    else showToast(`标签列表刷新失败：${error.message}`, 'error');
    if (error.status === 401) showAuth('登录会话已失效，请重新登录。');
  } finally {
    elements.saveTagBtn.disabled = false;
  }
});
elements.cancelTagBtn.addEventListener('click', () => elements.tagDialog.close());
elements.editReaderTagsBtn.addEventListener('click', () => openWorkTagsDialog(currentWork));
elements.workTagsForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!editingWorkId || elements.saveWorkTagsBtn.disabled) return;
  const workId = editingWorkId;
  const selectedIds = new FormData(elements.workTagsForm).getAll('tag');
  elements.workTagsMessage.textContent = '';
  elements.workTagChoices.disabled = true;
  elements.saveWorkTagsBtn.disabled = true;
  elements.cancelWorkTagsBtn.disabled = true;
  try {
    await saveWorkTags(workId, { tag_ids: selectedIds });
    elements.workTagsDialog.close();
    renderTagFilters();
    renderWorks();
    showToast('作品标签已保存。');
  } catch (error) {
    elements.workTagsMessage.textContent = error.message;
    if (error.status === 401) showAuth('登录会话已失效，请重新登录。');
  } finally {
    elements.workTagChoices.disabled = false;
    elements.saveWorkTagsBtn.disabled = !libraryTags.length;
    elements.cancelWorkTagsBtn.disabled = false;
  }
});
elements.workTagsDialog.addEventListener('cancel', (event) => {
  if (elements.workTagChoices.disabled) event.preventDefault();
});
elements.cancelWorkTagsBtn.addEventListener('click', () => elements.workTagsDialog.close());
elements.refreshTrashBtn.addEventListener('click', () => refreshTrash().catch(handleBackgroundError));
elements.closeReaderBtn.addEventListener('click', closeReader);
elements.readerZoomOut.addEventListener('click', () => setReaderZoom(readerZoom / 1.25));
elements.readerZoomReset.addEventListener('click', () => setReaderZoom(1));
elements.readerZoomIn.addEventListener('click', () => setReaderZoom(readerZoom * 1.25));
elements.downloadWorkBtn.addEventListener('click', () => downloadWork(currentWork));
elements.deleteWorkBtn.addEventListener('click', deleteCurrentWork);
elements.readerDialog.addEventListener('close', () => {
  readerGeneration += 1;
  if (readerObserver) readerObserver.disconnect();
  readerObserver = null;
  stopPdfReader();
  pinchStart = null;
  elements.readerPages.querySelectorAll('img').forEach((image) => image.removeAttribute('src'));
  elements.readerPages.replaceChildren(child('div', 'reader-loading', '正在准备页面…'));
  elements.readerPages.classList.remove('pdf-mode');
  elements.readerPages.style.width = '';
  elements.readerPdfLink.classList.add('hidden');
  document.body.classList.remove('reader-open');
  elements.deleteWorkBtn.disabled = false;
  currentWork = null;
});
elements.readerViewport.addEventListener('scroll', updateReaderProgress, { passive: true });
elements.readerViewport.addEventListener('wheel', (event) => {
  if (!event.ctrlKey) return;
  event.preventDefault();
  setReaderZoom(readerZoom * Math.exp(-event.deltaY * 0.005), event.clientX, event.clientY);
}, { passive: false });
elements.readerViewport.addEventListener('touchstart', (event) => {
  if (event.touches.length !== 2) return;
  const [a, b] = event.touches;
  pinchStart = { distance: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY), zoom: readerZoom };
}, { passive: true });
elements.readerViewport.addEventListener('touchmove', (event) => {
  if (!pinchStart || event.touches.length !== 2) return;
  event.preventDefault();
  const [a, b] = event.touches;
  const distance = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
  if (pinchStart.distance > 0) {
    setReaderZoom(pinchStart.zoom * distance / pinchStart.distance,
      (a.clientX + b.clientX) / 2, (a.clientY + b.clientY) / 2);
  }
}, { passive: false });
elements.readerViewport.addEventListener('touchend', (event) => {
  if (event.touches.length < 2) pinchStart = null;
}, { passive: true });
elements.readerViewport.addEventListener('touchcancel', () => { pinchStart = null; }, { passive: true });
window.addEventListener('resize', () => {
  if (!elements.readerDialog.open) return;
  readerBaseWidth = Math.min(1080, elements.readerViewport.clientWidth);
  elements.readerPages.style.width = `${Math.round(readerBaseWidth * readerZoom)}px`;
  if (pdfDocument) {
    window.clearTimeout(pdfRerenderTimer);
    pdfRerenderTimer = window.setTimeout(refreshPdfRenders, 180);
  }
});

async function restoreSession() {
  try {
    const response = await api('/api/v1/session');
    const session = await response.json();
    if (session.authenticated) showApp();
    else showAuth();
  } catch {
    showAuth();
  }
}

refreshAppearance().catch(() => {});
restoreSession();
