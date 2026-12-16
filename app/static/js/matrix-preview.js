/**
 * MatrixPreview — pixel-accurate 64×32 LED matrix renderer for the browser.
 *
 * Usage:
 *   const preview = new MatrixPreview(canvas, { ledSize: 10, gap: 1 });
 *   preview.renderFrame(flatPixels);           // flat array of 2048 [r,g,b] triples
 *
 *   // Or auto-connect to SocketIO:
 *   const preview = MatrixPreview.createWithSocket('canvas-id', '/matrix');
 */
window.MatrixPreview = (() => {
  class MatrixPreview {
    constructor(canvas, opts = {}) {
      this._canvas = typeof canvas === 'string'
        ? document.getElementById(canvas) : canvas;

      this._cols     = opts.cols    ?? 64;
      this._rows     = opts.rows    ?? 32;
      this._ledSize  = opts.ledSize ?? 10;
      this._gap      = opts.gap     ?? 1;
      this._showGrid   = opts.showGrid   ?? false;
      this._showCoords = opts.showCoords ?? false;
      this._showBounds = opts.showBounds ?? false;

      this._lastFrame = null;
      this._socket    = null;

      this._resize();
      this._drawBlank();
    }

    // ----------------------------------------------------------------
    // Size
    // ----------------------------------------------------------------

    _totalWidth()  { return this._cols * (this._ledSize + this._gap) + this._gap; }
    _totalHeight() { return this._rows * (this._ledSize + this._gap) + this._gap; }

    _resize() {
      const totalWidth = this._totalWidth();
      const totalHeight = this._totalHeight();
      this._canvas.width  = totalWidth;
      this._canvas.height = totalHeight;

      const parent = this._canvas.parentElement;
      const maxWidth = parent ? parent.clientWidth - 24 : totalWidth;
      if (maxWidth > 0 && totalWidth > maxWidth) {
        const scale = Math.max(0.1, maxWidth / totalWidth);
        this._canvas.style.width = `${Math.round(totalWidth * scale)}px`;
        this._canvas.style.height = `${Math.round(totalHeight * scale)}px`;
      } else {
        this._canvas.style.width = `${totalWidth}px`;
        this._canvas.style.height = `${totalHeight}px`;
      }
    }

    setLedSize(n) {
      this._ledSize = Math.max(2, Math.min(40, n));
      this._resize();
      if (this._lastFrame) this.renderFrame(this._lastFrame);
      else this._drawBlank();
    }

    setSize(cols, rows) {
      this._cols = Math.max(1, Number(cols) || 64);
      this._rows = Math.max(1, Number(rows) || 32);
      this._resize();
      if (this._lastFrame) this.renderFrame(this._lastFrame);
      else this._drawBlank();
    }

    // ----------------------------------------------------------------
    // Options
    // ----------------------------------------------------------------

    setShowGrid(v)   { this._showGrid   = v; if (this._lastFrame) this.renderFrame(this._lastFrame); }
    setShowCoords(v) { this._showCoords = v; if (this._lastFrame) this.renderFrame(this._lastFrame); }
    setShowBounds(v) { this._showBounds = v; if (this._lastFrame) this.renderFrame(this._lastFrame); }

    // ----------------------------------------------------------------
    // Rendering
    // ----------------------------------------------------------------

    _drawBlank() {
      const ctx = this._canvas.getContext('2d');
      ctx.fillStyle = '#000';
      ctx.fillRect(0, 0, this._canvas.width, this._canvas.height);
    }

    /**
     * Render a frame.
     * @param {Array} flatPixels — 2048-element array of [r,g,b] triples, row-major.
     */
    renderFrame(flatPixels) {
      if (!flatPixels || flatPixels.length < this._cols * this._rows) return;
      this._lastFrame = flatPixels;

      const ctx    = this._canvas.getContext('2d');
      const ls     = this._ledSize;
      const gap    = this._gap;
      const radius = Math.max(1, Math.floor(ls * 0.2));

      // Background
      ctx.fillStyle = '#080808';
      ctx.fillRect(0, 0, this._canvas.width, this._canvas.height);

      for (let y = 0; y < this._rows; y++) {
        for (let x = 0; x < this._cols; x++) {
          const idx = y * this._cols + x;
          const [r, g, b] = flatPixels[idx] || [0, 0, 0];

          const px = gap + x * (ls + gap);
          const py = gap + y * (ls + gap);

          const brightness = (r + g + b) / (255 * 3);

          // LED bezel (always slightly visible)
          ctx.fillStyle = `rgba(255,255,255,${0.04 + brightness * 0.06})`;
          this._roundRect(ctx, px - 1, py - 1, ls + 2, ls + 2, radius + 1);
          ctx.fill();

          // LED body
          if (brightness < 0.004) {
            // Off LED — dim dark circle
            ctx.fillStyle = '#111';
          } else {
            ctx.fillStyle = `rgb(${r},${g},${b})`;
            // Glow effect for bright LEDs
            if (brightness > 0.3) {
              ctx.shadowColor  = `rgba(${r},${g},${b},${brightness * 0.6})`;
              ctx.shadowBlur   = ls * 0.8;
            }
          }
          this._roundRect(ctx, px, py, ls, ls, radius);
          ctx.fill();
          ctx.shadowBlur = 0;
        }
      }

      // Grid overlay
      if (this._showGrid) {
        ctx.strokeStyle = 'rgba(255,255,255,0.12)';
        ctx.lineWidth = 0.5;
        for (let x = 0; x <= this._cols; x++) {
          const px = x * (ls + gap);
          ctx.beginPath(); ctx.moveTo(px, 0); ctx.lineTo(px, this._canvas.height); ctx.stroke();
        }
        for (let y = 0; y <= this._rows; y++) {
          const py = y * (ls + gap);
          ctx.beginPath(); ctx.moveTo(0, py); ctx.lineTo(this._canvas.width, py); ctx.stroke();
        }
      }

      // Coordinate labels every 8 pixels
      if (this._showCoords && ls >= 8) {
        ctx.fillStyle = 'rgba(255,255,0,0.7)';
        ctx.font = `${Math.max(6, ls * 0.5)}px monospace`;
        ctx.textAlign = 'center';
        for (let x = 0; x < this._cols; x += 8) {
          const px = gap + x * (ls + gap) + ls / 2;
          ctx.fillText(String(x), px, 8);
        }
        ctx.textAlign = 'right';
        for (let y = 0; y < this._rows; y += 8) {
          const py = gap + y * (ls + gap) + ls / 2 + 3;
          ctx.fillText(String(y), this._canvas.width - 1, py);
        }
      }
    }

    _roundRect(ctx, x, y, w, h, r) {
      ctx.beginPath();
      ctx.moveTo(x + r, y);
      ctx.lineTo(x + w - r, y);
      ctx.quadraticCurveTo(x + w, y, x + w, y + r);
      ctx.lineTo(x + w, y + h - r);
      ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
      ctx.lineTo(x + r, y + h);
      ctx.quadraticCurveTo(x, y + h, x, y + h - r);
      ctx.lineTo(x, y + r);
      ctx.quadraticCurveTo(x, y, x + r, y);
      ctx.closePath();
    }

    // ----------------------------------------------------------------
    // Screenshot
    // ----------------------------------------------------------------

    screenshot() {
      const link = document.createElement('a');
      link.download = `matrix-${Date.now()}.png`;
      link.href = this._canvas.toDataURL('image/png');
      link.click();
    }

    exportPNG() { this.screenshot(); }

    // ----------------------------------------------------------------
    // SocketIO integration
    // ----------------------------------------------------------------

    connectSocket(namespace) {
      if (typeof io === 'undefined') {
        console.warn('MatrixPreview: socket.io not loaded');
        return;
      }
      this._socket = io(namespace, { transports: ['websocket'] });
      this._socket.on('frame_update', (data) => {
        if (!data || !data.frame) return;
        if (data.matrix_width && data.matrix_height) {
          this.setSize(data.matrix_width, data.matrix_height);
        }
        this.renderFrame(data.frame);
      });
      return this._socket;
    }

    // ----------------------------------------------------------------
    // Static factory
    // ----------------------------------------------------------------

    static createWithSocket(canvasId, namespace = '/matrix', opts = {}) {
      const preview = new MatrixPreview(canvasId, opts);
      preview.connectSocket(namespace);
      return preview;
    }
  }

  return MatrixPreview;
})();
