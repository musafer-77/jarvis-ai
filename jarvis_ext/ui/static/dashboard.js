(() => {
  "use strict";

  const BIAS_LABELS = {
    buy_bias: "BUY BIAS",
    sell_bias: "SELL BIAS",
    wait: "WAIT",
    no_clear_direction: "NO CLEAR DIRECTION",
  };
  const MIN_SPAN = 4;

  function css(name, fallback) {
    const value = getComputedStyle(document.documentElement)
      .getPropertyValue(name)
      .trim();
    return value || fallback;
  }

  function clamp(value, low, high) {
    return Math.max(low, Math.min(high, value));
  }

  function parseDate(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? null : date;
  }

  function formatPrice(value) {
    return value.toLocaleString(undefined, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
  }

  function formatDelta(value) {
    const sign = value > 0 ? "+" : "";
    return sign + formatPrice(value);
  }

  function formatAxisDate(date, spanMs) {
    if (!date) {
      return "";
    }
    const options =
      spanMs < 36 * 60 * 60 * 1000
        ? {
            month: "short",
            day: "numeric",
            hour: "2-digit",
            minute: "2-digit",
          }
        : { month: "short", day: "numeric" };
    return date.toLocaleString(undefined, options);
  }

  function formatFullDate(date) {
    if (!date) {
      return "unknown time";
    }
    return date.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function labelBias(value) {
    return BIAS_LABELS[value] || String(value || "unknown").toUpperCase();
  }

  class PriceChart {
    constructor(frame, points) {
      this.frame = frame;
      this.points = points;
      this.svg = frame.querySelector("svg.price-chart");
      this.canvas = frame.querySelector("canvas.price-canvas");
      this.tip = frame.querySelector(".chart-tip");
      this.start = 0;
      this.end = points.length - 1;
      this.hover = null;
      this.dragging = false;
      this.dragX = 0;
      this.dragStart = 0;
      this.dragEnd = 0;
      this.width = 0;
      this.height = 0;
      this.dpr = 1;
      this.raf = 0;
      this._onWheel = this.onWheel.bind(this);
      this._onPointerDown = this.onPointerDown.bind(this);
      this._onPointerMove = this.onPointerMove.bind(this);
      this._onPointerUp = this.onPointerUp.bind(this);
      this._onKeyDown = this.onKeyDown.bind(this);
    }

    init() {
      if (!this.svg || !this.canvas || !this.tip) {
        return false;
      }
      const description = this.svg.getAttribute("aria-label") || "Gold price path";
      this.canvas.removeAttribute("aria-hidden");
      this.canvas.setAttribute("role", "application");
      this.canvas.setAttribute(
        "aria-label",
        description +
          " Interactive chart: scroll or use the plus and minus buttons to " +
          "zoom, drag or use arrow keys to pan, double-click or Home to reset."
      );
      this.canvas.tabIndex = 0;
      this.svg.setAttribute("aria-hidden", "true");
      this.buildControls();
      this.bind();
      this.frame.classList.add("is-interactive");
      this.resize();
      return true;
    }

    buildControls() {
      const group = document.createElement("div");
      group.className = "chart-actions";
      group.setAttribute("role", "group");
      group.setAttribute("aria-label", "Chart zoom");
      const make = (label, text, action) => {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = text;
        button.setAttribute("aria-label", label);
        button.dataset.chartAction = action;
        button.addEventListener("click", () => {
          if (action === "in") {
            this.zoom(0.8, this.centerIndex());
          } else if (action === "out") {
            this.zoom(1.25, this.centerIndex());
          } else {
            this.reset();
          }
          this.canvas.focus({ preventScroll: true });
        });
        group.appendChild(button);
      };
      make("Zoom out", "\u2212", "out");
      make("Reset zoom", "Reset", "reset");
      make("Zoom in", "+", "in");
      this.frame.appendChild(group);
    }

    bind() {
      this.canvas.addEventListener("wheel", this._onWheel, { passive: false });
      this.canvas.addEventListener("pointerdown", this._onPointerDown);
      this.canvas.addEventListener("pointermove", this._onPointerMove);
      this.canvas.addEventListener("pointerup", this._onPointerUp);
      this.canvas.addEventListener("pointercancel", this._onPointerUp);
      this.canvas.addEventListener("pointerleave", () => {
        if (!this.dragging) {
          this.hover = null;
          this.hideTip();
          this.draw();
        }
      });
      this.canvas.addEventListener("dblclick", () => this.reset());
      this.canvas.addEventListener("keydown", this._onKeyDown);
      if (typeof ResizeObserver === "function") {
        new ResizeObserver(() => this.resize()).observe(this.canvas);
      } else {
        window.addEventListener("resize", () => this.resize());
      }
    }

    centerIndex() {
      return (this.start + this.end) / 2;
    }

    plot() {
      const right = this.width - (this.width < 560 ? 104 : 96);
      return {
        left: 12,
        top: 16,
        right: Math.max(32, right),
        bottom: Math.max(40, this.height - 30),
      };
    }

    visibleRange() {
      return {
        start: Math.round(this.start),
        end: Math.round(this.end),
        span: Math.max(1, Math.round(this.end - this.start)),
      };
    }

    values(range) {
      let low = Infinity;
      let high = -Infinity;
      for (let index = range.start; index <= range.end; index += 1) {
        const value = this.points[index].close;
        low = Math.min(low, value);
        high = Math.max(high, value);
      }
      if (!Number.isFinite(low) || !Number.isFinite(high)) {
        return null;
      }
      const raw = high - low;
      const padding = raw > 0 ? raw * 0.08 : Math.max(Math.abs(high) * 0.01, 1);
      return { low: low - padding, high: high + padding, raw };
    }

    x(index, range, plot) {
      return (
        plot.left +
        ((index - range.start) / range.span) * (plot.right - plot.left)
      );
    }

    y(value, values, plot) {
      return (
        plot.top +
        ((values.high - value) / (values.high - values.low)) *
          (plot.bottom - plot.top)
      );
    }

    resize() {
      const rect = this.canvas.getBoundingClientRect();
      if (rect.width < 40 || rect.height < 40) {
        return;
      }
      this.dpr = Math.min(window.devicePixelRatio || 1, 2);
      this.width = rect.width;
      this.height = rect.height;
      this.canvas.width = Math.round(rect.width * this.dpr);
      this.canvas.height = Math.round(rect.height * this.dpr);
      this.draw();
    }

    draw() {
      if (this.raf) {
        return;
      }
      this.raf = requestAnimationFrame(() => {
        this.raf = 0;
        this.paint();
      });
    }

    paint() {
      if (this.width < 40 || this.height < 40) {
        return;
      }
      const context = this.canvas.getContext("2d");
      if (!context) {
        return;
      }
      const range = this.visibleRange();
      const values = this.values(range);
      if (!values) {
        return;
      }
      const plot = this.plot();
      const width = this.width;
      const height = this.height;
      const gold = css("--gold", "#d9a441");
      const line = css("--line", "#243140");
      const faint = css("--faint", "#617185");
      const text = css("--muted", "#8b9bb0");
      const mono = css("--mono", "ui-monospace, monospace");

      context.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
      context.clearRect(0, 0, width, height);
      context.lineWidth = 1;

      context.font = "10px " + mono;
      context.textBaseline = "middle";
      context.textAlign = "left";
      for (let step = 0; step <= 4; step += 1) {
        const value =
          values.high - (step / 4) * (values.high - values.low);
        const y = this.y(value, values, plot);
        context.strokeStyle = line;
        context.beginPath();
        context.moveTo(plot.left, y);
        context.lineTo(plot.right, y);
        context.stroke();
        context.fillStyle = text;
        context.fillText(formatPrice(value), plot.right + 8, y);
      }

      const startDate = parseDate(this.points[range.start].at);
      const endDate = parseDate(this.points[range.end].at);
      const middleDate = parseDate(
        this.points[Math.round((range.start + range.end) / 2)].at
      );
      const spanMs =
        startDate && endDate
          ? Math.max(0, endDate.getTime() - startDate.getTime())
          : 0;
      context.fillStyle = faint;
      context.textBaseline = "alphabetic";
      context.textAlign = "left";
      context.fillText(
        formatAxisDate(startDate, spanMs),
        plot.left,
        height - 8
      );
      context.textAlign = "center";
      context.fillText(
        formatAxisDate(middleDate, spanMs),
        (plot.left + plot.right) / 2,
        height - 8
      );
      context.textAlign = "right";
      context.fillText(
        formatAxisDate(endDate, spanMs),
        plot.right,
        height - 8
      );

      const points = [];
      for (let index = range.start; index <= range.end; index += 1) {
        points.push({
          x: this.x(index, range, plot),
          y: this.y(this.points[index].close, values, plot),
        });
      }

      const area = context.createLinearGradient(
        0,
        plot.top,
        0,
        plot.bottom
      );
      area.addColorStop(0, "rgba(217, 164, 65, 0.16)");
      area.addColorStop(1, "rgba(217, 164, 65, 0.01)");
      context.beginPath();
      context.moveTo(points[0].x, plot.bottom);
      points.forEach((point) => context.lineTo(point.x, point.y));
      context.lineTo(points[points.length - 1].x, plot.bottom);
      context.closePath();
      context.fillStyle = area;
      context.fill();

      context.beginPath();
      points.forEach((point, index) => {
        if (index === 0) {
          context.moveTo(point.x, point.y);
        } else {
          context.lineTo(point.x, point.y);
        }
      });
      context.strokeStyle = gold;
      context.lineWidth = 2;
      context.lineJoin = "round";
      context.lineCap = "round";
      context.stroke();

      const last = points[points.length - 1];
      context.beginPath();
      context.arc(last.x, last.y, 4, 0, Math.PI * 2);
      context.fillStyle = gold;
      context.fill();
      context.strokeStyle = css("--panel-2", "#151f2a");
      context.lineWidth = 2;
      context.stroke();

      if (
        this.hover !== null &&
        this.hover >= range.start &&
        this.hover <= range.end
      ) {
        const hoverX = this.x(this.hover, range, plot);
        const hoverY = this.y(
          this.points[this.hover].close,
          values,
          plot
        );
        context.setLineDash([4, 5]);
        context.strokeStyle = "rgba(230, 237, 243, 0.38)";
        context.lineWidth = 1;
        context.beginPath();
        context.moveTo(hoverX, plot.top);
        context.lineTo(hoverX, plot.bottom);
        context.stroke();
        context.beginPath();
        context.moveTo(plot.left, hoverY);
        context.lineTo(plot.right, hoverY);
        context.stroke();
        context.setLineDash([]);
        context.beginPath();
        context.arc(hoverX, hoverY, 5, 0, Math.PI * 2);
        context.fillStyle = gold;
        context.fill();
        context.strokeStyle = css("--panel-2", "#151f2a");
        context.lineWidth = 2;
        context.stroke();
        this.positionTip(hoverX, hoverY);
      }
    }

    indexAt(clientX) {
      const rect = this.canvas.getBoundingClientRect();
      const pointX = clientX - rect.left;
      const plot = this.plot();
      const ratio = (pointX - plot.left) / (plot.right - plot.left);
      if (ratio < 0 || ratio > 1) {
        return null;
      }
      const range = this.visibleRange();
      return Math.round(range.start + ratio * range.span);
    }

    pointAt(index) {
      return this.points[index] || null;
    }

    setHover(index) {
      if (index === null) {
        this.hover = null;
        this.hideTip();
        return;
      }
      const point = this.pointAt(index);
      if (!point) {
        this.hover = null;
        this.hideTip();
        return;
      }
      const previous = index > 0 ? this.pointAt(index - 1) : null;
      const date = parseDate(point.at);
      const lines = [];
      lines.push(
        (point.id !== null && point.id !== undefined ? "#" + point.id + " · " : "") +
          formatFullDate(date)
      );
      let priceLine = "Gold " + formatPrice(point.close);
      if (previous) {
        priceLine += " (" + formatDelta(point.close - previous.close) + ")";
      }
      lines.push(priceLine);
      lines.push(
        labelBias(point.bias) +
          " · " +
          String(point.confidence || "unknown") +
          " · " +
          String(point.regime || "unknown").replaceAll("_", " ")
      );
      this.tip.textContent = lines.join("\n");
      this.tip.hidden = false;
      this.hover = index;
    }

    positionTip(x, y) {
      if (this.tip.hidden) {
        return;
      }
      const rect = this.canvas;
      const pad = 12;
      const tipWidth = this.tip.offsetWidth;
      const tipHeight = this.tip.offsetHeight;
      let left = rect.offsetLeft + x + 14;
      let top = rect.offsetTop + y - tipHeight - 12;
      if (left + tipWidth > this.frame.clientWidth - pad) {
        left = rect.offsetLeft + x - tipWidth - 14;
      }
      if (left < pad) {
        left = pad;
      }
      if (top < pad) {
        top = rect.offsetTop + y + 16;
      }
      top = Math.min(
        top,
        Math.max(pad, this.frame.clientHeight - tipHeight - pad)
      );
      this.tip.style.left = left + "px";
      this.tip.style.top = top + "px";
    }

    hideTip() {
      this.tip.hidden = true;
    }

    zoom(factor, anchor) {
      const last = this.points.length - 1;
      const span = this.end - this.start;
      const minimum = Math.min(MIN_SPAN, last);
      let next = Math.round(span * factor);
      next = clamp(next, minimum, last);
      if (next === span) {
        return;
      }
      const anchorIndex = anchor === null ? this.centerIndex() : anchor;
      const ratio = span > 0 ? (anchorIndex - this.start) / span : 0.5;
      let start = Math.round(anchorIndex - ratio * next);
      let end = start + next;
      if (start < 0) {
        start = 0;
        end = next;
      }
      if (end > last) {
        end = last;
        start = end - next;
      }
      this.start = clamp(start, 0, last);
      this.end = clamp(end, this.start + 1, last);
      this.hover = null;
      this.hideTip();
      this.draw();
    }

    panBy(delta) {
      const last = this.points.length - 1;
      const span = this.end - this.start;
      const maxStart = last - span;
      this.start = clamp(this.start + delta, 0, maxStart);
      this.end = this.start + span;
      this.hover = null;
      this.hideTip();
      this.draw();
    }

    reset() {
      this.start = 0;
      this.end = this.points.length - 1;
      this.hover = null;
      this.hideTip();
      this.draw();
    }

    onWheel(event) {
      if (event.deltaY === 0) {
        return;
      }
      event.preventDefault();
      const factor = event.deltaY > 0 ? 1.25 : 0.8;
      this.zoom(factor, this.indexAt(event.clientX));
    }

    onPointerDown(event) {
      if (event.button !== 0) {
        return;
      }
      this.dragging = true;
      this.dragX = event.clientX;
      this.dragStart = this.start;
      this.dragEnd = this.end;
      this.hover = null;
      this.hideTip();
      this.frame.classList.add("is-dragging");
      if (event.pointerType !== "touch") {
        event.preventDefault();
        this.canvas.setPointerCapture(event.pointerId);
      }
      this.canvas.focus({ preventScroll: true });
      this.draw();
    }

    onPointerMove(event) {
      if (this.dragging) {
        const plot = this.plot();
        const span = this.dragEnd - this.dragStart;
        const width = Math.max(1, plot.right - plot.left);
        const delta = Math.round(
          (-(event.clientX - this.dragX) / width) * span
        );
        const last = this.points.length - 1;
        const maxStart = last - span;
        this.start = clamp(this.dragStart + delta, 0, maxStart);
        this.end = this.start + span;
        this.draw();
        return;
      }
      const index = this.indexAt(event.clientX);
      if (index === null) {
        if (this.hover !== null) {
          this.hover = null;
          this.hideTip();
          this.draw();
        }
        return;
      }
      if (index !== this.hover) {
        this.setHover(index);
      }
      this.draw();
    }

    onPointerUp(event) {
      if (!this.dragging) {
        return;
      }
      this.dragging = false;
      this.frame.classList.remove("is-dragging");
      if (
        this.canvas.hasPointerCapture &&
        this.canvas.hasPointerCapture(event.pointerId)
      ) {
        this.canvas.releasePointerCapture(event.pointerId);
      }
      this.draw();
    }

    onKeyDown(event) {
      let handled = true;
      if (event.key === "ArrowLeft") {
        this.panBy(-1);
      } else if (event.key === "ArrowRight") {
        this.panBy(1);
      } else if (event.key === "+" || event.key === "=") {
        this.zoom(0.8, this.centerIndex());
      } else if (event.key === "-" || event.key === "_") {
        this.zoom(1.25, this.centerIndex());
      } else if (event.key === "Home" || event.key === "0") {
        this.reset();
      } else {
        handled = false;
      }
      if (handled) {
        event.preventDefault();
      }
    }
  }

  function setupAutoRefresh() {
    const interval = 60 * 1000;
    let lastActive = Date.now();
    const markActive = () => {
      lastActive = Date.now();
    };
    document.addEventListener("pointermove", markActive, { passive: true });
    document.addEventListener("pointerdown", markActive, { passive: true });
    document.addEventListener("keydown", markActive, { passive: true });
    document.addEventListener("wheel", markActive, { passive: true });
    const tick = () => {
      if (!document.hidden && Date.now() - lastActive >= interval) {
        location.reload();
        return;
      }
      window.setTimeout(tick, 5000);
    };
    window.setTimeout(tick, 5000);
  }

  function start() {
    setupAutoRefresh();
    document.querySelectorAll(".chart-frame[data-chart-points]").forEach((frame) => {
      let raw;
      try {
        raw = JSON.parse(frame.dataset.chartPoints || "[]");
      } catch (error) {
        return;
      }
      if (!Array.isArray(raw)) {
        return;
      }
      const points = raw.filter(
        (item) =>
          item &&
          typeof item.close === "number" &&
          Number.isFinite(item.close) &&
          typeof item.at === "string"
      );
      if (points.length < 2) {
        return;
      }
      const chart = new PriceChart(frame, points);
      chart.init();
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start, { once: true });
  } else {
    start();
  }
})();
