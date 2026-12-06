/**
 * Matrix Control Center — Global App
 * Connects to the /stats WebSocket and dispatches updates.
 */
const mccApp = (() => {
  const statsSocket = io('/stats', { transports: ['websocket'] });

  statsSocket.on('connect', () => {
    const el = document.getElementById('header-status');
    if (el) { el.textContent = '● connected'; el.className = 'badge bg-success'; }
  });

  statsSocket.on('disconnect', () => {
    const el = document.getElementById('header-status');
    if (el) { el.textContent = '● disconnected'; el.className = 'badge bg-danger'; }
  });

  statsSocket.on('stats_update', (data) => {
    // Update sidebar temperature
    const tempEl = document.getElementById('sidebar-temp');
    if (tempEl && data.system) {
      tempEl.innerHTML = `<i class="bi bi-thermometer-half me-1"></i>${data.system.cpu_temp}°C`;
    }
    // Dispatch to individual pages
    document.dispatchEvent(new CustomEvent('mcc:stats', { detail: data }));
  });

  return { statsSocket };
})();
