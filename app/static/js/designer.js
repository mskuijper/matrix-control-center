/**
 * Matrix Control Center — Layout Designer
 * Manages widget list, renders preview, and syncs with API.
 */
(function () {
  // ----------------------------------------------------------------
  // State
  // ----------------------------------------------------------------

  let widgets = [];
  let nextId = 1;

  const FONTS = [
    '4x6', '5x7', '5x8', '6x9', '6x10', '6x12', '6x13', '6x13B', '7x13', '7x13B', '7x14', '7x14B',
    '8x13', '8x13B', '9x15', '9x15B', '9x18', '9x18B', '10x20', 'clR6x12', 'helvR12', 'texgyre-27', 'tom-thumb'
  ];
  const FONT_SIZES = {
    '4x6': 6, '5x7': 7, '5x8': 8, '6x9': 9, '6x10': 10, '6x12': 12, '6x13': 13, '6x13B': 13,
    '7x13': 13, '7x13B': 13, '7x14': 14, '7x14B': 14, '8x13': 13, '8x13B': 13, '9x15': 15, '9x15B': 15,
    '9x18': 18, '9x18B': 18, '10x20': 20, 'clR6x12': 12, 'helvR12': 12, 'texgyre-27': 27, 'tom-thumb': 8,
  };

  const WIDGET_DEFAULTS = {
    clock:       { width: 40, height: 8,  color: [0, 220, 255], time_format: '%H:%M' },
    date:        { width: 60, height: 8,  color: [180, 180, 180], date_format: '%d-%m-%Y' },
    weekday:     { width: 80, height: 8,  color: [180, 180, 180], weekday_format: '%A' },
    static_text: { width: 60, height: 8,  color: [255, 255, 255], text: 'Text' },
    scroll_text: { width: 64, height: 8,  color: [255, 200, 0], text: 'Scrolling text', speed: 2.0, loop_count: 0 },
    cpu_temp:    { width: 30, height: 8,  color: [255, 100, 50] },
    fan_status:  { width: 30, height: 8,  color: [100, 255, 100] },
    free_mem:    { width: 30, height: 8,  color: [255, 255, 0] },
    image:       { width: 32, height: 16, color: [255, 255, 255], path: '' },
    weather:     { width: 64, height: 32, color: [0, 200, 255],
                   mode: 'current', carousel_interval: 3.0, ticker_speed: 1.5, lang: 'en' },
  };

  const WIDGET_MODE_DEFAULTS = {
    single: {
      date: 60,
      weekday: 80,
      static_text: 60,
      scroll_text: 64,
      weather: 64,
    },
    extended: {
      date: 96,
      weekday: 110,
      static_text: 96,
      scroll_text: 112,
      weather: 128,
    },
  };

  // ----------------------------------------------------------------
  // Preview
  // ----------------------------------------------------------------

  const preview = new MatrixPreview('matrix-canvas', { ledSize: 10, gap: 1 });
  const matrixModeSelect = document.getElementById('designer-matrix-mode');
  const previewDimensionLabel = document.getElementById('preview-dimension-label');
  const MAX_MATRIX_WIDTH = 128;
  const MAX_MATRIX_HEIGHT = 32;
  let currentMatrixMode = 'single';

  function getMatrixBounds() {
    const isExtended = currentMatrixMode === 'extended';
    const maxX = isExtended ? 127 : 63;
    const maxY = 31;
    const maxWidth = isExtended ? 128 : 64;
    return { maxX, maxY, maxWidth, cols: maxWidth, rows: MAX_MATRIX_HEIGHT };
  }

  function refreshMatrixDimensions() {
    const { cols, rows } = getMatrixBounds();
    preview.setSize(cols, rows);
    if (previewDimensionLabel) {
      previewDimensionLabel.textContent = `${cols}×${rows}`;
    }
    renderWidgetList();
  }

  // Also listen for live matrix frames
  const matSocket = io('/matrix', { transports: ['websocket'] });
  matSocket.on('frame_update', (data) => {
    if (data && data.frame) {
      if (data.matrix_width && data.matrix_height) {
        preview.setSize(data.matrix_width, data.matrix_height);
        if (previewDimensionLabel) {
          previewDimensionLabel.textContent = `${data.matrix_width}×${data.matrix_height}`;
        }
        if (data.matrix_width > 64) {
          currentMatrixMode = 'extended';
          if (matrixModeSelect) matrixModeSelect.value = 'extended';
        } else {
          currentMatrixMode = 'single';
          if (matrixModeSelect) matrixModeSelect.value = 'single';
        }
      }
      preview.renderFrame(data.frame);
    }
  });

  // ----------------------------------------------------------------
  // Widget management
  // ----------------------------------------------------------------

  function addWidget(type) {
    const defaults = WIDGET_DEFAULTS[type] || {};
    const { maxWidth } = getMatrixBounds();
    const modeDefaults = WIDGET_MODE_DEFAULTS[currentMatrixMode] || {};
    const baseWidth = modeDefaults[type] ?? defaults.width ?? 20;
    const widget = {
      id: `w${nextId++}`,
      type,
      x: 0,
      y: 0,
      width: Math.min(baseWidth, maxWidth),
      height: defaults.height ?? 8,
      font: '5x8',
      font_size: FONT_SIZES['5x8'] ?? 8,
      color: [...(defaults.color ?? [255, 255, 255])],
      visible: true,
      z_index: 0,
      refresh_interval: 1.0,
      ...defaults,
      width: Math.min(baseWidth, maxWidth),
    };
    widgets.push(widget);
    renderWidgetList();
  }

  function removeWidget(id) {
    widgets = widgets.filter(w => w.id !== id);
    renderWidgetList();
  }

  function updateWidget(id, field, value) {
    const w = widgets.find(w => w.id === id);
    if (!w) return;
    if (field === 'color') {
      // Convert hex to [r,g,b]
      const r = parseInt(value.slice(1, 3), 16);
      const g = parseInt(value.slice(3, 5), 16);
      const b = parseInt(value.slice(5, 7), 16);
      w.color = [r, g, b];
    } else if (field === 'font') {
      w.font = value;
      const mappedSize = FONT_SIZES[value] ?? 10;
      w.font_size = mappedSize;
    } else if (field === 'weekday_format' || field === 'date_format' || field === 'time_format') {
      w[field] = value;
    } else if (['x', 'y', 'width', 'height', 'z_index', 'font_size'].includes(field)) {
      w[field] = parseInt(value) || 0;
    } else if (field === 'blink_colon') {
      w.blink_colon = !!value;
    } else if (['speed', 'refresh_interval', 'carousel_interval', 'ticker_speed'].includes(field)) {
      w[field] = parseFloat(value) || 0;
    } else if (field === 'visible') {
      w[field] = value;
    } else {
      w[field] = value;
    }
  }

  // ----------------------------------------------------------------
  // Widget list renderer
  // ----------------------------------------------------------------

  function rgbToHex(arr) {
    return '#' + arr.map(v => String(v.toString(16)).padStart(2, '0')).join('');
  }

  function renderWidgetList() {
    const container = document.getElementById('widget-list');
    if (!container) return;
    container.innerHTML = '';

    const { maxX, maxY, maxWidth } = getMatrixBounds();

    if (widgets.length === 0) {
      container.innerHTML = '<div class="text-secondary small text-center py-3">No widgets. Add one above.</div>';
      return;
    }

    widgets.forEach((w, _idx) => {
      const colorHex = rgbToHex(w.color);
      const card = document.createElement('div');
      card.className = 'widget-card';
      card.innerHTML = `
        <div class="widget-card-header" style="border-left: 3px solid ${colorHex}">
          <span class="badge bg-secondary me-2">${w.type}</span>
          <span class="text-white small">${w.id}</span>
          <div class="ms-auto d-flex align-items-center gap-1">
            <input type="checkbox" class="form-check-input" title="Visible"
                   ${w.visible ? 'checked' : ''}
                   onchange="designerUpdateWidget('${w.id}', 'visible', this.checked)">
            <button class="btn btn-sm btn-outline-danger py-0 px-1" onclick="designerRemoveWidget('${w.id}')">
              <i class="bi bi-x"></i>
            </button>
          </div>
        </div>
        <div class="widget-card-body">
          <div class="row g-1 mb-1">
            <div class="col-3">
              <label class="form-label small text-secondary mb-0">X</label>
              <input type="number" class="form-control form-control-sm bg-dark text-white border-secondary"
                     value="${w.x}" min="0" max="${maxX}" onchange="designerUpdateWidget('${w.id}','x',this.value)">
            </div>
            <div class="col-3">
              <label class="form-label small text-secondary mb-0">Y</label>
              <input type="number" class="form-control form-control-sm bg-dark text-white border-secondary"
                     value="${w.y}" min="0" max="${maxY}" onchange="designerUpdateWidget('${w.id}','y',this.value)">
            </div>
            <div class="col-3">
              <label class="form-label small text-secondary mb-0">W</label>
              <input type="number" class="form-control form-control-sm bg-dark text-white border-secondary"
                     value="${w.width}" min="1" max="${maxWidth}" onchange="designerUpdateWidget('${w.id}','width',this.value)">
            </div>
            <div class="col-3">
              <label class="form-label small text-secondary mb-0">H</label>
              <input type="number" class="form-control form-control-sm bg-dark text-white border-secondary"
                     value="${w.height}" min="1" max="${MAX_MATRIX_HEIGHT}" onchange="designerUpdateWidget('${w.id}','height',this.value)">
            </div>
          </div>
          <div class="row g-1 mb-1">
            <div class="col-5">
              <label class="form-label small text-secondary mb-0">Font</label>
              <select class="form-select form-select-sm bg-dark text-white border-secondary"
                      onchange="designerUpdateWidget('${w.id}','font',this.value)">
                ${FONTS.map(f => `<option value="${f}" ${w.font === f ? 'selected' : ''}>${f}</option>`).join('')}
              </select>
            </div>
            <div class="col-4">
              <label class="form-label small text-secondary mb-0">Color</label>
              <input type="color" class="form-control form-control-sm form-control-color bg-dark border-secondary w-100"
                     value="${colorHex}" onchange="designerUpdateWidget('${w.id}','color',this.value)">
            </div>
            <div class="col-3">
              <label class="form-label small text-secondary mb-0">Z</label>
              <input type="number" class="form-control form-control-sm bg-dark text-white border-secondary"
                     value="${w.z_index}" onchange="designerUpdateWidget('${w.id}','z_index',this.value)">
            </div>
          </div>
          ${renderExtraFields(w)}
        </div>`;
      container.appendChild(card);
    });
  }

  function renderExtraFields(w) {
    switch (w.type) {
      case 'clock':
        return `<div class="mt-1">
          <label class="form-label small text-secondary mb-0">Time Format</label>
          <select class="form-select form-select-sm bg-dark text-white border-secondary"
                  onchange="designerUpdateWidget('${w.id}','time_format',this.value)">
            <option value="%H:%M" ${w.time_format === '%H:%M' ? 'selected' : ''}>HH:MM</option>
            <option value="%H:%M:%S" ${w.time_format === '%H:%M:%S' ? 'selected' : ''}>HH:MM:SS</option>
          </select>
          <div class="form-check form-switch mt-2">
            <input class="form-check-input" type="checkbox" ${w.blink_colon ? 'checked' : ''}
                   onchange="designerUpdateWidget('${w.id}','blink_colon',this.checked)">
            <label class="form-check-label small text-secondary">Blink colon</label>
          </div>
        </div>`;
      case 'date':
        return `<div class="mt-1">
          <label class="form-label small text-secondary mb-0">Date Format</label>
          <select class="form-select form-select-sm bg-dark text-white border-secondary"
                  onchange="designerUpdateWidget('${w.id}','date_format',this.value)">
            <option value="%d-%m-%Y" ${w.date_format === '%d-%m-%Y' ? 'selected' : ''}>DD-MM-YYYY</option>
            <option value="%d %b %Y" ${w.date_format === '%d %b %Y' ? 'selected' : ''}>DD Month YYYY</option>
            <option value="%Y-%m-%d" ${w.date_format === '%Y-%m-%d' ? 'selected' : ''}>YYYY-MM-DD</option>
          </select>
        </div>`;
      case 'weekday':
        return `<div class="mt-1">
          <label class="form-label small text-secondary mb-0">Weekday Format</label>
          <select class="form-select form-select-sm bg-dark text-white border-secondary"
                  onchange="designerUpdateWidget('${w.id}','weekday_format',this.value)">
            <option value="%A" ${w.weekday_format === '%A' ? 'selected' : ''}>Long (Monday)</option>
            <option value="%a" ${w.weekday_format === '%a' ? 'selected' : ''}>Short (Mon)</option>
          </select>
        </div>`;
      case 'static_text':
        return `<div class="mt-1">
          <label class="form-label small text-secondary mb-0">Text</label>
          <input type="text" class="form-control form-control-sm bg-dark text-white border-secondary"
                 value="${escHtml(w.text || '')}" onchange="designerUpdateWidget('${w.id}','text',this.value)">
        </div>`;
      case 'scroll_text':
        return `<div class="mt-1">
          <label class="form-label small text-secondary mb-0">Text</label>
          <input type="text" class="form-control form-control-sm bg-dark text-white border-secondary mb-1"
                 value="${escHtml(w.text || '')}" onchange="designerUpdateWidget('${w.id}','text',this.value)">
          <div class="row g-1">
            <div class="col-6">
              <label class="form-label small text-secondary mb-0">Speed</label>
              <input type="number" class="form-control form-control-sm bg-dark text-white border-secondary"
                     value="${w.speed || 2}" step="0.5" min="0.5" max="10" onchange="designerUpdateWidget('${w.id}','speed',this.value)">
            </div>
            <div class="col-6">
              <label class="form-label small text-secondary mb-0">Loops (0=∞)</label>
              <input type="number" class="form-control form-control-sm bg-dark text-white border-secondary"
                     value="${w.loop_count || 0}" min="0" onchange="designerUpdateWidget('${w.id}','loop_count',this.value)">
            </div>
          </div>
        </div>`;
      case 'image':
        return `<div class="mt-1">
          <label class="form-label small text-secondary mb-0">Image Path</label>
          <input type="text" class="form-control form-control-sm bg-dark text-white border-secondary"
                 value="${escHtml(w.path || '')}" placeholder="/path/to/image.png"
                 onchange="designerUpdateWidget('${w.id}','path',this.value)">
        </div>`;
      case 'weather': {
        const mode = w.mode || 'current';
        const MODES = [
          ['current',       'Current Weather'],
          ['today',         "Today's Forecast"],
          ['carousel',      'Forecast Carousel'],
          ['ticker',        'Weather Ticker (EN)'],
          ['ticker_nl',     'Weather Ticker (NL)'],
          ['clock_weather', 'Clock + Weather'],
          ['dashboard',     'Dashboard (5 screens)'],
        ];
        const modeOpts = MODES.map(([v, l]) =>
          `<option value="${v}" ${mode === v ? 'selected' : ''}>${l}</option>`
        ).join('');
        const isCarousel = mode === 'carousel' || mode === 'dashboard';
        const isTicker   = mode === 'ticker' || mode === 'ticker_nl';
        return `
        <div class="mt-1 d-flex flex-column gap-1">
          <div>
            <label class="form-label small text-secondary mb-0">Display Mode</label>
            <select class="form-select form-select-sm bg-dark text-white border-secondary"
                    onchange="designerUpdateWidget('${w.id}','mode',this.value);renderWidgetListPublic()">
              ${modeOpts}
            </select>
          </div>
          <div class="row g-1">
            <div class="col-6">
              <label class="form-label small text-secondary mb-0"
                     title="Seconds per day card (carousel / dashboard)">Carousel interval (s)</label>
              <input type="number" class="form-control form-control-sm bg-dark text-white border-secondary"
                     value="${w.carousel_interval ?? 3}" step="0.5" min="1" max="30"
                     onchange="designerUpdateWidget('${w.id}','carousel_interval',this.value)">
            </div>
            <div class="col-6">
              <label class="form-label small text-secondary mb-0"
                     title="Pixels per frame the ticker scrolls">Ticker speed</label>
              <input type="number" class="form-control form-control-sm bg-dark text-white border-secondary"
                     value="${w.ticker_speed ?? 1.5}" step="0.5" min="0.5" max="8"
                     onchange="designerUpdateWidget('${w.id}','ticker_speed',this.value)">
            </div>
          </div>
        </div>`;
      }
      default:
        return '';
    }
  }

  function escHtml(s) {
    return s.replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  }

  // Expose for onchange handlers
  window.designerUpdateWidget  = (id, field, value) => { updateWidget(id, field, value); };
  window.designerRemoveWidget  = (id) => { removeWidget(id); };
  window.renderWidgetListPublic = () => { renderWidgetList(); };

  matrixModeSelect?.addEventListener('change', async function() {
    currentMatrixMode = this.value;
    refreshMatrixDimensions();
    await fetch('/api/matrix/mode', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode: currentMatrixMode }),
    });
  });

  function setMatrixMode(mode) {
    currentMatrixMode = mode === 'extended' ? 'extended' : 'single';
    if (matrixModeSelect) matrixModeSelect.value = currentMatrixMode;
    if (previewDimensionLabel) {
      const dims = getMatrixBounds();
      previewDimensionLabel.textContent = `${dims.cols}×${dims.rows}`;
    }
    widgets = widgets.map(w => {
      const defaults = WIDGET_DEFAULTS[w.type] || {};
      const modeDefaults = WIDGET_MODE_DEFAULTS[currentMatrixMode] || {};
      const preferred = modeDefaults[w.type] ?? defaults.width ?? w.width ?? 20;
      const nextWidth = Math.min(preferred, getMatrixBounds().maxWidth);
      return {
        ...w,
        width: Math.min(Math.max(1, Number(w.width) || nextWidth), getMatrixBounds().maxWidth),
        x: Math.min(Math.max(0, Number(w.x) || 0), getMatrixBounds().maxX),
      };
    });
    refreshMatrixDimensions();
  }

  // ----------------------------------------------------------------
  // Layout operations
  // ----------------------------------------------------------------

  async function loadLayoutsList() {
    const r = await fetch('/api/layouts');
    const d = await r.json();
    const sel = document.getElementById('layout-select');
    if (!sel) return;
    sel.innerHTML = d.layouts.map(n => `<option value="${n}">${n}</option>`).join('');
  }

  async function saveLayout() {
    const name = document.getElementById('layout-name').value.trim();
    if (!name) { alert('Enter a layout name first'); return; }
    const layout = { name, widgets: widgets.map(w => ({ ...w })) };
    const r = await fetch(`/api/layouts/${name}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(layout),
    });
    if (r.ok) {
      showToast(`Saved "${name}"`);
      loadLayoutsList();
    }
  }

  async function loadLayout() {
    const sel = document.getElementById('layout-select');
    const name = sel?.value;
    if (!name) return;
    const r = await fetch(`/api/layouts/${name}`);
    if (!r.ok) return;
    const data = await r.json();
    widgets = (data.widgets || []).map((w, i) => ({ ...w, id: w.id || `w${i+1}` }));
    nextId = widgets.length + 1;
    document.getElementById('layout-name').value = data.name || name;
    renderWidgetList();
    showToast(`Loaded "${name}"`);
  }

  async function deployLayout() {
    const layout = { widgets: widgets.map(w => ({ ...w })) };
    await fetch('/api/matrix/deploy', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(layout),
    });
    showToast('Deployed to matrix!');
  }

  async function deleteLayout() {
    const name = document.getElementById('layout-name').value.trim();
    if (!name || !confirm(`Delete layout "${name}"?`)) return;
    await fetch(`/api/layouts/${name}`, { method: 'DELETE' });
    widgets = [];
    renderWidgetList();
    loadLayoutsList();
    showToast(`Deleted "${name}"`);
  }

  async function duplicateLayout() {
    const name = document.getElementById('layout-name').value.trim();
    const dest = prompt('New layout name:', name + '_copy');
    if (!dest) return;
    await fetch(`/api/layouts/${name}/duplicate`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ dest }),
    });
    loadLayoutsList();
    showToast(`Duplicated to "${dest}"`);
  }

  function showToast(msg) {
    // Simple non-blocking status message
    let el = document.getElementById('designer-toast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'designer-toast';
      el.style.cssText = 'position:fixed;bottom:1rem;right:1rem;z-index:9999;';
      document.body.appendChild(el);
    }
    el.innerHTML = `<div class="alert alert-info py-2 px-3 small mb-0">${msg}</div>`;
    clearTimeout(el._timer);
    el._timer = setTimeout(() => { el.innerHTML = ''; }, 3000);
  }

  // ----------------------------------------------------------------
  // Event listeners
  // ----------------------------------------------------------------

  document.querySelectorAll('.add-widget-btn').forEach(btn => {
    btn.addEventListener('click', () => addWidget(btn.dataset.type));
  });

  document.getElementById('btn-save')?.addEventListener('click', saveLayout);
  document.getElementById('btn-load')?.addEventListener('click', loadLayout);
  document.getElementById('btn-deploy')?.addEventListener('click', deployLayout);
  document.getElementById('btn-delete')?.addEventListener('click', deleteLayout);
  document.getElementById('btn-duplicate')?.addEventListener('click', duplicateLayout);
  document.getElementById('btn-screenshot')?.addEventListener('click', () => preview.screenshot());

  // ----------------------------------------------------------------
  // Init
  // ----------------------------------------------------------------

  setMatrixMode('single');
  loadLayoutsList();
  renderWidgetList();

})();
