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

  const OHLC_DEFAULT_VISIBLE = 60;
  const MIN_OHLC_SPAN = 4;

  function formatOhlcDate(value) {
    if (typeof value !== "string" || !value.trim()) {
      return "unknown date";
    }
    const text = value.trim();
    const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(text);
    if (match) {
      const date = new Date(
        Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
      );
      if (!Number.isNaN(date.getTime())) {
        return date.toLocaleDateString(undefined, {
          month: "short",
          day: "numeric",
          year: "numeric",
          timeZone: "UTC",
        });
      }
    }
    const parsed = parseDate(text);
    return parsed ? formatFullDate(parsed) : text;
  }

  const OHLC_MONTHS = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
  ];

  function formatOhlcAxisDate(value, compact) {
    if (typeof value !== "string" || !value.trim()) {
      return "";
    }
    const text = value.trim().slice(0, 10);
    if (!compact) {
      return text;
    }
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
    if (!match) {
      return text;
    }
    const month = OHLC_MONTHS[Number(match[2]) - 1];
    return month ? month + " " + Number(match[3]) : text;
  }

  function formatOhlcVolume(value) {
    if (typeof value !== "number" || !Number.isFinite(value)) {
      return "n/a";
    }
    return value.toLocaleString(undefined, { maximumFractionDigits: 0 });
  }

  function parseOhlcBars(raw) {
    if (!Array.isArray(raw) || raw.length < 2) {
      return [];
    }
    const bars = [];
    for (const item of raw) {
      if (!item || typeof item !== "object") {
        return [];
      }
      if (typeof item.datetime !== "string" || !item.datetime.trim()) {
        return [];
      }
      const { open, high, low, close } = item;
      const prices = [open, high, low, close];
      if (
        !prices.every(
          (value) =>
            typeof value === "number" && Number.isFinite(value) && value > 0
        )
      ) {
        return [];
      }
      if (
        high < Math.max(open, close) ||
        low > Math.min(open, close) ||
        high < low
      ) {
        return [];
      }
      let volume = null;
      if (item.volume !== null && item.volume !== undefined) {
        if (
          typeof item.volume !== "number" ||
          !Number.isFinite(item.volume) ||
          item.volume < 0
        ) {
          return [];
        }
        volume = item.volume;
      }
      bars.push({
        datetime: item.datetime.trim(),
        open,
        high,
        low,
        close,
        volume,
      });
    }
    return bars;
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

  class OhlcChart {
    constructor(frame, bars) {
      this.frame = frame;
      this.bars = bars;
      this.svg = frame.querySelector("svg.ohlc-chart");
      this.canvas = frame.querySelector("canvas.ohlc-canvas");
      this.tip = frame.querySelector(".chart-tip");
      this.initialStart = Math.max(0, bars.length - OHLC_DEFAULT_VISIBLE);
      this.initialEnd = bars.length - 1;
      this.start = this.initialStart;
      this.end = this.initialEnd;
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
      if (!this.canvas || !this.tip) {
        return false;
      }
      const description = this.svg
        ? this.svg.getAttribute("aria-label") || "Gold daily OHLC"
        : "Gold daily OHLC";
      this.canvas.removeAttribute("aria-hidden");
      this.canvas.setAttribute("role", "application");
      this.canvas.setAttribute(
        "aria-label",
        description +
          " Interactive candlestick chart: scroll or use the plus and minus " +
          "buttons to zoom, drag or use arrow keys to pan, double-click or " +
          "Home to reset."
      );
      this.canvas.tabIndex = 0;
      if (this.svg) {
        this.svg.setAttribute("aria-hidden", "true");
      }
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
      group.setAttribute("aria-label", "OHLC chart zoom");
      const make = (label, text, action) => {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = text;
        button.setAttribute("aria-label", label);
        button.dataset.ohlcAction = action;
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
      const right = this.width - (this.width < 560 ? 72 : 96);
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
        const bar = this.bars[index];
        low = Math.min(low, bar.low);
        high = Math.max(high, bar.high);
      }
      if (!Number.isFinite(low) || !Number.isFinite(high)) {
        return null;
      }
      const raw = high - low;
      const padding = raw > 0 ? raw * 0.06 : Math.max(Math.abs(high) * 0.01, 1);
      return { low: low - padding, high: high + padding, raw };
    }

    x(index, range, plot) {
      const count = range.end - range.start + 1;
      const step = (plot.right - plot.left) / Math.max(1, count);
      return plot.left + (index - range.start + 0.5) * step;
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
      const line = css("--line", "#243140");
      const faint = css("--faint", "#617185");
      const text = css("--muted", "#8b9bb0");
      const mono = css("--mono", "ui-monospace, monospace");
      const up = css("--positive", "#5ac8a0");
      const down = css("--negative", "#ff7a7a");
      const flat = css("--neutral", "#9fb3c8");

      context.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
      context.clearRect(0, 0, width, height);
      context.lineWidth = 1;

      context.font = "10px " + mono;
      context.textBaseline = "middle";
      context.textAlign = "left";
      for (let step = 0; step <= 4; step += 1) {
        const value = values.high - (step / 4) * (values.high - values.low);
        const y = this.y(value, values, plot);
        context.strokeStyle = line;
        context.beginPath();
        context.moveTo(plot.left, y);
        context.lineTo(plot.right, y);
        context.stroke();
        context.fillStyle = text;
        context.fillText(formatPrice(value), plot.right + 8, y);
      }

      const compactAxis = plot.right - plot.left < 320;
      const startLabel = formatOhlcAxisDate(
        this.bars[range.start].datetime,
        compactAxis
      );
      const middleIndex = Math.round((range.start + range.end) / 2);
      const middleLabel = formatOhlcAxisDate(
        this.bars[middleIndex].datetime,
        compactAxis
      );
      const endLabel = formatOhlcAxisDate(
        this.bars[range.end].datetime,
        compactAxis
      );
      context.fillStyle = faint;
      context.textBaseline = "alphabetic";
      context.textAlign = "left";
      context.fillText(startLabel, plot.left, height - 8);
      context.textAlign = "center";
      context.fillText(
        middleLabel,
        (plot.left + plot.right) / 2,
        height - 8
      );
      context.textAlign = "right";
      context.fillText(endLabel, plot.right, height - 8);

      const count = range.end - range.start + 1;
      const step = (plot.right - plot.left) / Math.max(1, count);
      const bodyWidth = clamp(step * 0.62, 1.5, 18);
      for (let index = range.start; index <= range.end; index += 1) {
        const bar = this.bars[index];
        const x = this.x(index, range, plot);
        let color = flat;
        if (bar.close > bar.open) {
          color = up;
        } else if (bar.close < bar.open) {
          color = down;
        }
        context.strokeStyle = color;
        context.lineWidth = 1.2;
        context.beginPath();
        context.moveTo(x, this.y(bar.high, values, plot));
        context.lineTo(x, this.y(bar.low, values, plot));
        context.stroke();
        const openY = this.y(bar.open, values, plot);
        const closeY = this.y(bar.close, values, plot);
        let top = Math.min(openY, closeY);
        let bottom = Math.max(openY, closeY);
        if (bottom - top < 1) {
          bottom = top + 1;
        }
        context.fillStyle = color;
        context.fillRect(x - bodyWidth / 2, top, bodyWidth, bottom - top);
      }

      if (
        this.hover !== null &&
        this.hover >= range.start &&
        this.hover <= range.end
      ) {
        const bar = this.bars[this.hover];
        const hoverX = this.x(this.hover, range, plot);
        const hoverY = this.y(bar.close, values, plot);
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
      const count = range.end - range.start + 1;
      return Math.min(
        range.end,
        range.start + Math.floor(ratio * count)
      );
    }

    pointAt(index) {
      return this.bars[index] || null;
    }

    setHover(index) {
      if (index === null) {
        this.hover = null;
        this.hideTip();
        return;
      }
      const bar = this.pointAt(index);
      if (!bar) {
        this.hover = null;
        this.hideTip();
        return;
      }
      const change = bar.close - bar.open;
      const changePct = bar.open ? (change / bar.open) * 100 : 0;
      const sign = changePct > 0 ? "+" : "";
      const lines = [
        formatOhlcDate(bar.datetime),
        "O " + formatPrice(bar.open) + "  H " + formatPrice(bar.high),
        "L " + formatPrice(bar.low) + "  C " + formatPrice(bar.close),
        "Change " +
          formatDelta(change) +
          " (" +
          sign +
          changePct.toFixed(2) +
          "%)",
        "Volume " + formatOhlcVolume(bar.volume),
      ];
      this.tip.textContent = lines.join("\n");
      this.tip.hidden = false;
      this.hover = index;
    }

    positionTip(x, y) {
      if (this.tip.hidden) {
        return;
      }
      const pad = 12;
      const tipWidth = this.tip.offsetWidth;
      const tipHeight = this.tip.offsetHeight;
      let left = this.canvas.offsetLeft + x + 14;
      let top = this.canvas.offsetTop + y - tipHeight - 12;
      if (left + tipWidth > this.frame.clientWidth - pad) {
        left = this.canvas.offsetLeft + x - tipWidth - 14;
      }
      if (left < pad) {
        left = pad;
      }
      if (top < pad) {
        top = this.canvas.offsetTop + y + 16;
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
      const last = this.bars.length - 1;
      const span = this.end - this.start;
      const minimum = Math.min(MIN_OHLC_SPAN, last);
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
      const last = this.bars.length - 1;
      const span = this.end - this.start;
      const maxStart = last - span;
      this.start = clamp(this.start + delta, 0, maxStart);
      this.end = this.start + span;
      this.hover = null;
      this.hideTip();
      this.draw();
    }

    reset() {
      this.start = this.initialStart;
      this.end = this.initialEnd;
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
        const last = this.bars.length - 1;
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
      } else if (event.key === "Escape") {
        this.hover = null;
        this.hideTip();
        this.draw();
      } else {
        handled = false;
      }
      if (handled) {
        event.preventDefault();
      }
    }
  }

  function qaStatus(status, text, kind) {
    status.textContent = text;
    status.dataset.state = kind || "neutral";
  }

  function qaBadge(text, kind, title) {
    const badge = document.createElement("span");
    badge.className = "badge " + (kind || "neutral");
    badge.textContent = text;
    if (title) {
      badge.title = title;
    }
    return badge;
  }

  function parsePositiveInt(value, fallback) {
    const parsed = Number(value);
    return Number.isInteger(parsed) && parsed > 0 ? parsed : fallback;
  }

  function actionFailureMessage(error) {
    if (error && error.name === "AbortError") {
      return "The dashboard request timed out. Try again.";
    }
    if (
      error &&
      error.dashboardMessage &&
      typeof error.message === "string"
    ) {
      return error.message;
    }
    return "Could not reach the local dashboard. Try again.";
  }

  async function requestDashboardAction(path, marker, payload, options) {
    const settings = options && typeof options === "object" ? options : {};
    const failedText =
      typeof settings.failed === "string"
        ? settings.failed
        : "Dashboard request failed.";
    const unreadableText =
      typeof settings.unreadable === "string"
        ? settings.unreadable
        : "The dashboard returned an unreadable response.";
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), 10000);
    try {
      const response = await fetch(path, {
        method: "POST",
        mode: "same-origin",
        credentials: "same-origin",
        cache: "no-store",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          "X-JARVIS-Request": marker,
        },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
      const raw = await response.text();
      let parsed = null;
      try {
        parsed = raw ? JSON.parse(raw) : null;
      } catch (error) {
        parsed = null;
      }
      if (!response.ok) {
        const message =
          typeof raw === "string" && raw.trim()
            ? raw.trim().slice(0, 300)
            : failedText;
        const failure = new Error(message);
        failure.dashboardMessage = true;
        throw failure;
      }
      if (
        !parsed ||
        typeof parsed !== "object" ||
        Array.isArray(parsed)
      ) {
        const failure = new Error(unreadableText);
        failure.dashboardMessage = true;
        throw failure;
      }
      return parsed;
    } finally {
      window.clearTimeout(timer);
    }
  }

  function createPanelBusy(panel, controls) {
    let busy = false;
    const isBusy = () => busy;
    const setBusy = (value) => {
      busy = value;
      controls().forEach((control) => {
        control.disabled = value;
      });
      if (value) {
        panel.setAttribute("aria-busy", "true");
      } else {
        panel.removeAttribute("aria-busy");
      }
    };
    return { isBusy, setBusy };
  }

  function bindConfirmAction(options) {
    const {
      container,
      selector,
      isBusy,
      getValue,
      confirmLabel,
      prompt,
      setStatus,
      onConfirm,
    } = options;
    const originalLabels = new WeakMap();
    const originalLabel = (button) => {
      if (!originalLabels.has(button)) {
        originalLabels.set(button, button.textContent);
      }
      return originalLabels.get(button);
    };
    const resetButton = (button) => {
      if (button.dataset.confirm !== "yes") {
        return;
      }
      button.dataset.confirm = "";
      button.textContent = originalLabel(button);
    };
    const resetConfirm = () => {
      container.querySelectorAll(selector).forEach(resetButton);
    };
    container.addEventListener("click", (event) => {
      const target = event.target;
      if (!(target instanceof Element)) {
        return;
      }
      const button = target.closest(selector);
      if (!button || !container.contains(button) || isBusy()) {
        return;
      }
      const value = getValue(button);
      if (value === null || value === undefined) {
        return;
      }
      if (button.dataset.confirm !== "yes") {
        resetConfirm();
        originalLabel(button);
        button.dataset.confirm = "yes";
        button.textContent = confirmLabel(button, value);
        setStatus(prompt(button, value), "warning");
        return;
      }
      onConfirm(button, value);
    });
    return { resetConfirm };
  }

  function bindConfirmDelete(options) {
    const {
      container,
      selector,
      idAttribute,
      noun,
      isBusy,
      setStatus,
      onDelete,
    } = options;
    bindConfirmAction({
      container,
      selector,
      isBusy,
      getValue: (button) => {
        const id = Number(button.getAttribute(idAttribute));
        return Number.isInteger(id) && id >= 1 ? id : null;
      },
      confirmLabel: () => "Confirm delete",
      prompt: (button, id) =>
        "Click Confirm delete to remove " +
        noun +
        " #" +
        String(id) +
        ".",
      setStatus,
      onConfirm: (button, id) => onDelete(id),
    });
  }

  function renderQaAnswer(panel, payload) {
    const status = panel.querySelector("[data-qa-status]");
    const meta = panel.querySelector("[data-qa-meta]");
    const answer = panel.querySelector("[data-qa-answer]");
    if (!status || !meta || !answer) {
      return;
    }
    const route =
      payload.route && typeof payload.route === "object" ? payload.route : {};
    const sources = Array.isArray(payload.sources) ? payload.sources : [];
    const cited = Array.isArray(payload.cited_source_ids)
      ? payload.cited_source_ids
      : [];
    const uncited = Array.isArray(payload.uncited_source_ids)
      ? payload.uncited_source_ids
      : [];
    const unknown = Array.isArray(payload.unknown_citations)
      ? payload.unknown_citations
      : [];
    const snapshotId =
      payload.snapshot_id !== null && payload.snapshot_id !== undefined
        ? "#" + String(payload.snapshot_id)
        : "unknown";
    const latency = Number(payload.latency_ms);
    const badges = [
      qaBadge("snapshot " + snapshotId, "neutral"),
      qaBadge("route " + String(route.agent || "master"), "neutral", route.reason),
      qaBadge("model " + String(payload.model || "unknown"), "neutral"),
      qaBadge(
        "cited " + cited.length + "/" + sources.length,
        unknown.length ? "negative" : "neutral"
      ),
      qaBadge("sources " + sources.length, "neutral"),
      qaBadge(
        "latency " + (Number.isFinite(latency) ? Math.round(latency) + " ms" : "n/a"),
        "neutral"
      ),
    ];
    if (payload.fallback) {
      badges.push(qaBadge("fallback", "warning"));
    }
    if (payload.error) {
      badges.push(qaBadge("error", "negative"));
    }
    if (unknown.length) {
      badges.push(qaBadge("unknown citations " + unknown.length, "negative"));
    }
    if (uncited.length) {
      badges.push(qaBadge("uncited " + uncited.length, "muted"));
    }
    meta.replaceChildren(...badges);
    meta.hidden = false;
    answer.replaceChildren();
    const text = String(payload.answer).replace(/\r\n/g, "\n");
    text.split(/\n\s*\n/).forEach((block) => {
      const paragraph = document.createElement("p");
      block.split("\n").forEach((line, index) => {
        if (index > 0) {
          paragraph.appendChild(document.createElement("br"));
        }
        paragraph.appendChild(document.createTextNode(line));
      });
      answer.appendChild(paragraph);
    });
    answer.hidden = false;
    if (payload.error) {
      qaStatus(
        status,
        "Local model fallback shown for snapshot " + snapshotId + ".",
        "negative"
      );
    } else if (payload.fallback) {
      qaStatus(
        status,
        "Local model fallback shown for snapshot " + snapshotId + ".",
        "warning"
      );
    } else {
      qaStatus(
        status,
        "Answered from snapshot " + snapshotId + " by the local model.",
        "positive"
      );
    }
  }

  function setupQa() {
    const panel = document.querySelector("[data-qa]");
    if (!panel) {
      return () => false;
    }
    const input = panel.querySelector("[data-qa-input]");
    const button = panel.querySelector("[data-qa-submit]");
    const status = panel.querySelector("[data-qa-status]");
    const count = panel.querySelector("[data-qa-count]");
    const meta = panel.querySelector("[data-qa-meta]");
    const answer = panel.querySelector("[data-qa-answer]");
    if (!input || !button || !status || !meta || !answer) {
      return () => false;
    }
    const snapshotId = String(panel.dataset.qaSnapshotId || "").trim();
    let busy = false;
    let hasAnswer = false;
    const updateCount = () => {
      if (count) {
        count.textContent = input.value.length + " / 500";
      }
    };
    const clearAnswer = () => {
      meta.replaceChildren();
      meta.hidden = true;
      answer.replaceChildren();
      answer.hidden = true;
      hasAnswer = false;
    };
    const setBusy = (value) => {
      busy = value;
      const disabled = value || !snapshotId;
      input.disabled = disabled;
      button.disabled = disabled;
      button.textContent = value ? "Asking local model..." : "Ask local model";
      if (value) {
        panel.setAttribute("aria-busy", "true");
      } else {
        panel.removeAttribute("aria-busy");
      }
    };
    const ask = async () => {
      if (busy) {
        return;
      }
      if (!snapshotId) {
        qaStatus(
          status,
          "Save a snapshot to enable local snapshot Q&A.",
          "warning"
        );
        return;
      }
      const question = input.value.trim();
      if (!question) {
        qaStatus(status, "Enter a question first.", "warning");
        input.focus();
        return;
      }
      if (question.length > 500) {
        qaStatus(status, "Keep the question to 500 characters or fewer.", "warning");
        input.focus();
        return;
      }
      clearAnswer();
      setBusy(true);
      qaStatus(
        status,
        "Asking the local model about the latest saved snapshot...",
        "neutral"
      );
      const controller = new AbortController();
      const timer = window.setTimeout(() => controller.abort(), 300000);
      try {
        const response = await fetch("/api/qa", {
          method: "POST",
          mode: "same-origin",
          credentials: "same-origin",
          cache: "no-store",
          headers: {
            Accept: "application/json",
            "Content-Type": "application/json",
            "X-JARVIS-Request": "qa",
          },
          body: JSON.stringify({ question }),
          signal: controller.signal,
        });
        const raw = await response.text();
        let payload = null;
        try {
          payload = raw ? JSON.parse(raw) : null;
        } catch (error) {
          payload = null;
        }
        if (!response.ok) {
          const fallbackMessage = "Snapshot Q&A failed.";
          const message =
            typeof raw === "string" && raw.trim()
              ? raw.trim().slice(0, 300)
              : fallbackMessage;
          qaStatus(status, message, "negative");
          return;
        }
        if (!payload || typeof payload.answer !== "string") {
          qaStatus(
            status,
            "The dashboard returned an unreadable answer.",
            "negative"
          );
          return;
        }
        renderQaAnswer(panel, payload);
        hasAnswer = true;
      } catch (error) {
        if (error && error.name === "AbortError") {
          qaStatus(
            status,
            "The local model timed out. Try again.",
            "warning"
          );
        } else {
          qaStatus(
            status,
            "Could not reach the local dashboard. Try again.",
            "negative"
          );
        }
      } finally {
        window.clearTimeout(timer);
        setBusy(false);
        updateCount();
      }
    };
    input.addEventListener("input", updateCount);
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        void ask();
      }
    });
    button.addEventListener("click", () => {
      void ask();
    });
    updateCount();
    setBusy(false);
    return () =>
      busy ||
      input.value.trim().length > 0 ||
      hasAnswer;
  }

  function setupMemoryActions() {
    const panel = document.querySelector("[data-memory]");
    if (!panel) {
      return () => false;
    }
    const content = panel.querySelector("[data-memory-content]");
    const kind = panel.querySelector("[data-memory-kind]");
    const tags = panel.querySelector("[data-memory-tags]");
    const addButton = panel.querySelector("[data-memory-add]");
    const count = panel.querySelector("[data-memory-count]");
    const listButton = panel.querySelector("[data-memory-list]");
    const status = panel.querySelector("[data-memory-status]");
    const entries = panel.querySelector("[data-memory-entries]");
    if (
      !content ||
      !kind ||
      !tags ||
      !addButton ||
      !count ||
      !listButton ||
      !status ||
      !entries
    ) {
      return () => false;
    }
    let loaded = false;
    const maxContent = parsePositiveInt(
      content.dataset.memoryMaxContent,
      1000
    );
    const maxTags = parsePositiveInt(tags.dataset.memoryMaxTags, 8);
    const maxTagChars = parsePositiveInt(
      tags.dataset.memoryMaxTagChars,
      32
    );

    const updateCount = () => {
      count.textContent = content.value.length + " / " + String(maxContent);
    };
    const setStatus = (message, state) => {
      qaStatus(status, message, state);
    };
    const { isBusy, setBusy } = createPanelBusy(panel, () => [
      content,
      kind,
      tags,
      addButton,
      listButton,
    ]);
    const parseTags = () => {
      const raw = tags.value
        .split(",")
        .map((tag) => tag.trim())
        .filter(Boolean);
      if (raw.length > maxTags) {
        return { error: "Use at most " + String(maxTags) + " tags." };
      }
      if (raw.some((tag) => tag.length > maxTagChars)) {
        return {
          error:
            "Keep each tag to " +
            String(maxTagChars) +
            " characters or fewer.",
        };
      }
      return { tags: raw };
    };
    const memoryRequest = (path, marker, payload) =>
      requestDashboardAction(path, marker, payload, {
        failed: "Companion memory request failed.",
        unreadable:
          "The dashboard returned an unreadable memory response.",
      });
    const renderEntries = (payload) => {
      const memories = Array.isArray(payload.memories)
        ? payload.memories
        : [];
      entries.replaceChildren();
      const list = document.createElement("ul");
      list.className = "memory-list";
      let shown = 0;
      memories.forEach((entry) => {
        if (
          !entry ||
          typeof entry !== "object" ||
          !Number.isInteger(entry.id) ||
          entry.id < 1 ||
          typeof entry.content !== "string"
        ) {
          return;
        }
        const item = document.createElement("li");
        item.className = "memory-entry";
        const head = document.createElement("div");
        head.className = "memory-entry-head";
        const title = document.createElement("strong");
        title.textContent =
          "#" + String(entry.id) + " " + String(entry.kind || "fact");
        const created = document.createElement("span");
        created.className = "memory-created";
        created.textContent =
          typeof entry.created_at === "string" ? entry.created_at : "";
        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "memory-delete";
        remove.dataset.memoryDeleteId = String(entry.id);
        remove.textContent = "Delete";
        head.append(title, created, remove);
        item.appendChild(head);
        const tagValues = Array.isArray(entry.tags)
          ? entry.tags.filter(
              (tag) => typeof tag === "string" && tag.trim()
            )
          : [];
        if (tagValues.length) {
          const tagLine = document.createElement("p");
          tagLine.className = "memory-tags";
          tagLine.textContent = "tags: " + tagValues.join(", ");
          item.appendChild(tagLine);
        }
        const text = document.createElement("p");
        text.className = "memory-content";
        text.textContent = entry.content;
        item.appendChild(text);
        list.appendChild(item);
        shown += 1;
      });
      if (shown) {
        entries.appendChild(list);
      } else {
        const empty = document.createElement("p");
        empty.className = "empty";
        empty.textContent = "No companion memories saved.";
        entries.appendChild(empty);
      }
      entries.hidden = false;
      const total =
        Number.isInteger(payload.total) && payload.total >= 0
          ? payload.total
          : shown;
      return { shown, total };
    };
    const resetEntries = () => {
      loaded = false;
      entries.replaceChildren();
      entries.hidden = true;
    };
    const fetchEntries = async () => {
      const payload = await memoryRequest(
        "/api/companion/memory/list",
        "companion-memory-list",
        {}
      );
      const info = renderEntries(payload);
      loaded = true;
      return info;
    };
    const addMemory = async () => {
      if (isBusy()) {
        return;
      }
      const text = content.value.trim();
      if (!text) {
        setStatus("Enter memory content first.", "warning");
        content.focus();
        return;
      }
      if (text.length > maxContent) {
        setStatus(
          "Keep memory content to " +
            String(maxContent) +
            " characters or fewer.",
          "warning"
        );
        content.focus();
        return;
      }
      const parsedTags = parseTags();
      if (parsedTags.error) {
        setStatus(parsedTags.error, "warning");
        tags.focus();
        return;
      }
      setBusy(true);
      setStatus("Adding companion memory...", "neutral");
      try {
        const payload = { content: text, kind: kind.value };
        if (parsedTags.tags.length) {
          payload.tags = parsedTags.tags;
        }
        const result = await memoryRequest(
          "/api/companion/memory/add",
          "companion-memory-add",
          payload
        );
        const entry =
          result.memory && typeof result.memory === "object"
            ? result.memory
            : null;
        const entryId =
          entry && Number.isInteger(entry.id) ? entry.id : null;
        content.value = "";
        tags.value = "";
        updateCount();
        if (loaded) {
          try {
            await fetchEntries();
          } catch (error) {
            resetEntries();
          }
        }
        setStatus(
          entryId !== null
            ? "Added companion memory #" + String(entryId) + "."
            : "Added companion memory.",
          "positive"
        );
      } catch (error) {
        setStatus(actionFailureMessage(error), "negative");
      } finally {
        setBusy(false);
      }
    };
    const loadMemories = async () => {
      if (isBusy()) {
        return;
      }
      setBusy(true);
      setStatus("Loading saved companion memories...", "neutral");
      try {
        const info = await fetchEntries();
        if (info.shown === 0 && info.total === 0) {
          setStatus("No companion memories are saved.", "neutral");
        } else if (info.total > info.shown) {
          setStatus(
            "Showing the newest " +
              String(info.shown) +
              " of " +
              String(info.total) +
              " memories.",
            "neutral"
          );
        } else {
          setStatus(
            "Showing " + String(info.shown) + " saved memories.",
            "positive"
          );
        }
      } catch (error) {
        setStatus(actionFailureMessage(error), "negative");
      } finally {
        setBusy(false);
      }
    };
    const deleteMemory = async (id) => {
      if (isBusy()) {
        return;
      }
      setBusy(true);
      setStatus("Deleting companion memory #" + String(id) + "...", "neutral");
      try {
        await memoryRequest(
          "/api/companion/memory/delete",
          "companion-memory-delete",
          { id }
        );
        try {
          const info = await fetchEntries();
          setStatus(
            "Deleted companion memory #" +
              String(id) +
              ". Showing " +
              String(info.shown) +
              " of " +
              String(info.total) +
              ".",
            "positive"
          );
        } catch (error) {
          resetEntries();
          setStatus(
            "Deleted companion memory #" + String(id) + ". Reload to refresh the list.",
            "positive"
          );
        }
      } catch (error) {
        setStatus(actionFailureMessage(error), "negative");
      } finally {
        setBusy(false);
      }
    };

    bindConfirmDelete({
      container: entries,
      selector: "button[data-memory-delete-id]",
      idAttribute: "data-memory-delete-id",
      noun: "memory",
      isBusy,
      setStatus,
      onDelete: (id) => {
        void deleteMemory(id);
      },
    });
    content.addEventListener("input", updateCount);
    content.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        void addMemory();
      }
    });
    addButton.addEventListener("click", () => {
      void addMemory();
    });
    listButton.addEventListener("click", () => {
      void loadMemories();
    });
    updateCount();
    setBusy(false);
    return () =>
      isBusy() ||
      content.value.trim().length > 0 ||
      tags.value.trim().length > 0 ||
      loaded;
  }

  function setupTranscriptActions() {
    const panel = document.querySelector("[data-transcripts]");
    if (!panel) {
      return () => false;
    }
    const query = panel.querySelector("[data-transcript-query]");
    const searchButton = panel.querySelector("[data-transcript-search]");
    const listButton = panel.querySelector("[data-transcript-list]");
    const status = panel.querySelector("[data-transcript-status]");
    const entries = panel.querySelector("[data-transcript-entries]");
    if (!query || !searchButton || !listButton || !status || !entries) {
      return () => false;
    }
    let loaded = false;
    let activeQuery = "";
    const maxQuery = parsePositiveInt(
      query.dataset.transcriptMaxQuery,
      200
    );
    const maxTokens = parsePositiveInt(
      query.dataset.transcriptMaxTokens,
      8
    );
    const setStatus = (message, state) => {
      qaStatus(status, message, state);
    };
    const { isBusy, setBusy } = createPanelBusy(panel, () => [
      query,
      searchButton,
      listButton,
    ]);
    const transcriptRequest = (path, marker, payload) =>
      requestDashboardAction(path, marker, payload, {
        failed: "Companion transcript request failed.",
        unreadable:
          "The dashboard returned an unreadable transcript response.",
      });
    const renderEntries = (payload, emptyMessage) => {
      const transcripts = Array.isArray(payload.transcripts)
        ? payload.transcripts
        : [];
      entries.replaceChildren();
      const list = document.createElement("ul");
      list.className = "transcript-list";
      let shown = 0;
      transcripts.forEach((entry) => {
        if (
          !entry ||
          typeof entry !== "object" ||
          !Number.isInteger(entry.id) ||
          entry.id < 1 ||
          typeof entry.user_text !== "string" ||
          typeof entry.assistant_text !== "string"
        ) {
          return;
        }
        const item = document.createElement("li");
        item.className = "transcript-entry";
        const head = document.createElement("div");
        head.className = "transcript-entry-head";
        const title = document.createElement("strong");
        const agent =
          typeof entry.agent === "string" && entry.agent.trim()
            ? entry.agent
            : "unknown";
        title.textContent = "#" + String(entry.id) + " " + agent;
        const created = document.createElement("span");
        created.className = "transcript-created";
        created.textContent =
          typeof entry.created_at === "string" ? entry.created_at : "";
        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "transcript-delete";
        remove.dataset.transcriptDeleteId = String(entry.id);
        remove.textContent = "Delete";
        head.append(title, created, remove);
        item.appendChild(head);
        const route =
          typeof entry.route === "string" && entry.route.trim()
            ? entry.route
            : "unknown";
        const meta = document.createElement("p");
        meta.className = "transcript-meta";
        meta.textContent = "route: " + route;
        item.appendChild(meta);
        const appendMessage = (role, text) => {
          const block = document.createElement("div");
          block.className = "transcript-message";
          const label = document.createElement("span");
          label.className = "transcript-role";
          label.textContent = role;
          const body = document.createElement("p");
          body.className = "transcript-text";
          body.textContent = text;
          block.append(label, body);
          item.appendChild(block);
        };
        appendMessage("user", entry.user_text);
        appendMessage("assistant", entry.assistant_text);
        list.appendChild(item);
        shown += 1;
      });
      if (shown) {
        entries.appendChild(list);
      } else {
        const empty = document.createElement("p");
        empty.className = "empty";
        empty.textContent = emptyMessage;
        entries.appendChild(empty);
      }
      entries.hidden = false;
      const total =
        Number.isInteger(payload.total) && payload.total >= 0
          ? payload.total
          : shown;
      return { shown, total };
    };
    const resetEntries = () => {
      loaded = false;
      activeQuery = "";
      entries.replaceChildren();
      entries.hidden = true;
    };
    const fetchEntries = async (path, marker, payload, emptyMessage) => {
      const result = await transcriptRequest(path, marker, payload);
      const info = renderEntries(result, emptyMessage);
      loaded = true;
      return info;
    };
    const loadTranscripts = async () => {
      if (isBusy()) {
        return;
      }
      setBusy(true);
      setStatus("Loading newest companion transcripts...", "neutral");
      try {
        const info = await fetchEntries(
          "/api/companion/transcript/list",
          "companion-transcript-list",
          {},
          "No companion transcripts saved."
        );
        activeQuery = "";
        if (info.shown === 0 && info.total === 0) {
          setStatus("No companion transcripts are saved.", "neutral");
        } else if (info.total > info.shown) {
          setStatus(
            "Showing the newest " +
              String(info.shown) +
              " of " +
              String(info.total) +
              " transcripts.",
            "neutral"
          );
        } else {
          setStatus(
            "Showing " + String(info.shown) + " saved transcripts.",
            "positive"
          );
        }
      } catch (error) {
        setStatus(actionFailureMessage(error), "negative");
      } finally {
        setBusy(false);
      }
    };
    const searchTranscripts = async () => {
      if (isBusy()) {
        return;
      }
      const raw = query.value.trim();
      if (!raw) {
        setStatus("Enter a search query first.", "warning");
        query.focus();
        return;
      }
      if (raw.length > maxQuery) {
        setStatus(
          "Keep the search query to " +
            String(maxQuery) +
            " characters or fewer.",
          "warning"
        );
        query.focus();
        return;
      }
      const terms = raw.split(/\s+/).filter(Boolean);
      const distinct = new Set(
        terms.map((term) => term.toLocaleLowerCase())
      );
      if (distinct.size > maxTokens) {
        setStatus(
          "Use at most " + String(maxTokens) + " distinct search terms.",
          "warning"
        );
        query.focus();
        return;
      }
      setBusy(true);
      setStatus("Searching companion transcripts...", "neutral");
      try {
        const info = await fetchEntries(
          "/api/companion/transcript/search",
          "companion-transcript-search",
          { query: raw },
          "No matching companion transcripts."
        );
        activeQuery = raw;
        if (info.shown === 0) {
          setStatus("No companion transcripts matched that search.", "neutral");
        } else {
          setStatus(
            "Showing " +
              String(info.shown) +
              " matching transcript" +
              (info.shown === 1 ? "" : "s") +
              ".",
            "positive"
          );
        }
      } catch (error) {
        setStatus(actionFailureMessage(error), "negative");
      } finally {
        setBusy(false);
      }
    };
    const deleteTranscript = async (id) => {
      if (isBusy()) {
        return;
      }
      setBusy(true);
      setStatus(
        "Deleting companion transcript #" + String(id) + "...",
        "neutral"
      );
      try {
        await transcriptRequest(
          "/api/companion/transcript/delete",
          "companion-transcript-delete",
          { id }
        );
        try {
          if (activeQuery) {
            const info = await fetchEntries(
              "/api/companion/transcript/search",
              "companion-transcript-search",
              { query: activeQuery },
              "No matching companion transcripts."
            );
            setStatus(
              "Deleted companion transcript #" +
                String(id) +
                ". Showing " +
                String(info.shown) +
                " matching transcript" +
                (info.shown === 1 ? "" : "s") +
                ".",
              "positive"
            );
          } else {
            const info = await fetchEntries(
              "/api/companion/transcript/list",
              "companion-transcript-list",
              {},
              "No companion transcripts saved."
            );
            setStatus(
              "Deleted companion transcript #" +
                String(id) +
                ". Showing " +
                String(info.shown) +
                " of " +
                String(info.total) +
                ".",
              "positive"
            );
          }
        } catch (error) {
          resetEntries();
          setStatus(
            "Deleted companion transcript #" +
              String(id) +
              ". Reload to refresh the list.",
            "positive"
          );
        }
      } catch (error) {
        setStatus(actionFailureMessage(error), "negative");
      } finally {
        setBusy(false);
      }
    };

    bindConfirmDelete({
      container: entries,
      selector: "button[data-transcript-delete-id]",
      idAttribute: "data-transcript-delete-id",
      noun: "transcript",
      isBusy,
      setStatus,
      onDelete: (id) => {
        void deleteTranscript(id);
      },
    });
    query.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        void searchTranscripts();
      }
    });
    searchButton.addEventListener("click", () => {
      void searchTranscripts();
    });
    listButton.addEventListener("click", () => {
      void loadTranscripts();
    });
    setBusy(false);
    return () =>
      isBusy() ||
      query.value.trim().length > 0 ||
      loaded;
  }

  function setupApprovalActions() {
    const panel = document.querySelector("[data-approvals]");
    if (!panel) {
      return () => false;
    }
    const listButton = panel.querySelector("[data-approval-list]");
    const status = panel.querySelector("[data-approval-status]");
    const entries = panel.querySelector("[data-approval-entries]");
    if (!listButton || !status || !entries) {
      return () => false;
    }
    let loaded = false;
    const setStatus = (message, state) => {
      qaStatus(status, message, state);
    };
    const approvalControls = () =>
      entries.querySelectorAll(
        "button[data-approval-approve-id], " +
          "button[data-approval-deny-id], " +
          "input[data-approval-remember-id]" +
          ":not([data-approval-remember-locked])"
      );
    const { isBusy, setBusy } = createPanelBusy(panel, () => [
      listButton,
      ...approvalControls(),
    ]);
    const approvalRequest = (path, marker, payload) =>
      requestDashboardAction(path, marker, payload, {
        failed: "Companion approval request failed.",
        unreadable:
          "The dashboard returned an unreadable approval response.",
      });
    const resetEntries = () => {
      loaded = false;
      entries.replaceChildren();
      entries.hidden = true;
    };
    const renderEntries = (payload) => {
      const approvals = Array.isArray(payload.approvals)
        ? payload.approvals
        : [];
      entries.replaceChildren();
      const list = document.createElement("ul");
      list.className = "approval-list";
      let shown = 0;
      approvals.forEach((entry) => {
        if (
          !entry ||
          typeof entry !== "object" ||
          !Number.isInteger(entry.id) ||
          entry.id < 1 ||
          typeof entry.action_type !== "string" ||
          typeof entry.tier !== "string" ||
          typeof entry.permission_key !== "string" ||
          typeof entry.summary !== "string"
        ) {
          return;
        }
        const item = document.createElement("li");
        item.className = "approval-entry";
        const head = document.createElement("div");
        head.className = "approval-entry-head";
        const title = document.createElement("strong");
        title.textContent =
          "#" + String(entry.id) + " " + entry.action_type;
        const tier = qaBadge(
          "tier " + entry.tier,
          entry.tier === "high"
            ? "negative"
            : entry.tier === "medium"
            ? "warning"
            : "neutral"
        );
        const expires = document.createElement("span");
        expires.className = "approval-expires";
        expires.textContent =
          "expires: " +
          (typeof entry.expires_at === "string" ? entry.expires_at : "");
        const approve = document.createElement("button");
        approve.type = "button";
        approve.className = "approval-approve";
        approve.dataset.approvalApproveId = String(entry.id);
        approve.textContent = "Approve";
        approve.disabled = isBusy();
        const deny = document.createElement("button");
        deny.type = "button";
        deny.className = "approval-deny";
        deny.dataset.approvalDenyId = String(entry.id);
        deny.textContent = "Deny";
        deny.disabled = isBusy();
        const rememberable =
          entry.tier === "low" || entry.tier === "medium";
        const rememberLabel = document.createElement("label");
        rememberLabel.className = "approval-remember";
        const remember = document.createElement("input");
        remember.type = "checkbox";
        remember.dataset.approvalRememberId = String(entry.id);
        remember.disabled = !rememberable || isBusy();
        if (!rememberable) {
          remember.dataset.approvalRememberLocked = "true";
          remember.title =
            "Only low and medium tier approvals can be remembered.";
        }
        rememberLabel.append(
          remember,
          document.createTextNode(" Remember decision")
        );
        head.append(
          title,
          tier,
          expires,
          rememberLabel,
          approve,
          deny
        );
        item.appendChild(head);
        const permission = document.createElement("p");
        permission.className = "approval-meta";
        permission.textContent = "permission: " + entry.permission_key;
        item.appendChild(permission);
        if (typeof entry.created_at === "string" && entry.created_at) {
          const created = document.createElement("p");
          created.className = "approval-meta";
          created.textContent = "created: " + entry.created_at;
          item.appendChild(created);
        }
        const summary = document.createElement("p");
        summary.className = "approval-summary";
        summary.textContent = entry.summary;
        item.appendChild(summary);
        const payloadLabel = document.createElement("span");
        payloadLabel.className = "approval-payload-label";
        payloadLabel.textContent = "payload";
        const payloadBlock = document.createElement("pre");
        payloadBlock.className = "approval-payload";
        const rawPayload =
          entry.payload &&
          typeof entry.payload === "object" &&
          !Array.isArray(entry.payload)
            ? entry.payload
            : {};
        try {
          payloadBlock.textContent = JSON.stringify(rawPayload, null, 2);
        } catch (error) {
          payloadBlock.textContent = "{}";
        }
        const payloadWrap = document.createElement("div");
        payloadWrap.className = "approval-payload-wrap";
        payloadWrap.append(payloadLabel, payloadBlock);
        item.appendChild(payloadWrap);
        list.appendChild(item);
        shown += 1;
      });
      if (shown) {
        entries.appendChild(list);
      } else {
        const empty = document.createElement("p");
        empty.className = "empty";
        empty.textContent = "No pending companion approvals.";
        entries.appendChild(empty);
      }
      entries.hidden = false;
      const total =
        Number.isInteger(payload.total) && payload.total >= 0
          ? payload.total
          : shown;
      return { shown, total };
    };
    const fetchEntries = async () => {
      const payload = await approvalRequest(
        "/api/companion/approval/list",
        "companion-approval-list",
        {}
      );
      const info = renderEntries(payload);
      loaded = true;
      return info;
    };
    const loadApprovals = async () => {
      if (isBusy()) {
        return;
      }
      setBusy(true);
      setStatus("Loading pending companion approvals...", "neutral");
      try {
        const info = await fetchEntries();
        if (info.shown === 0 && info.total === 0) {
          setStatus("No companion approvals are pending.", "neutral");
        } else if (info.total > info.shown) {
          setStatus(
            "Showing the soonest-expiring " +
              String(info.shown) +
              " of " +
              String(info.total) +
              " pending approvals.",
            "neutral"
          );
        } else {
          setStatus(
            "Showing " +
              String(info.shown) +
              " pending approval" +
              (info.shown === 1 ? "" : "s") +
              ".",
            "positive"
          );
        }
      } catch (error) {
        setStatus(actionFailureMessage(error), "negative");
      } finally {
        setBusy(false);
      }
    };
    const decideApproval = async (id, kind, remember) => {
      if (isBusy()) {
        return;
      }
      const approving = kind === "approve";
      const done = approving ? "Approved" : "Denied";
      setBusy(true);
      setStatus(
        (approving ? "Approving" : "Denying") +
          " companion approval #" +
          String(id) +
          "...",
        "neutral"
      );
      try {
        const payload = remember ? { id, remember: true } : { id };
        const remembered = remember
          ? " and remembered the permission"
          : "";
        await approvalRequest(
          approving
            ? "/api/companion/approval/approve"
            : "/api/companion/approval/deny",
          approving
            ? "companion-approval-approve"
            : "companion-approval-deny",
          payload
        );
        try {
          const info = await fetchEntries();
          setStatus(
            done +
              " companion approval #" +
              String(id) +
              remembered +
              ". Showing " +
              String(info.shown) +
              " of " +
              String(info.total) +
              " pending. Actions are not executed here.",
            "positive"
          );
        } catch (error) {
          resetEntries();
          setStatus(
            done +
              " companion approval #" +
              String(id) +
              remembered +
              ". Reload to refresh the list.",
            "positive"
          );
        }
      } catch (error) {
        setStatus(actionFailureMessage(error), "negative");
      } finally {
        resetConfirm();
        setBusy(false);
      }
    };
    const { resetConfirm } = bindConfirmAction({
      container: entries,
      selector:
        "button[data-approval-approve-id], button[data-approval-deny-id]",
      isBusy,
      getValue: (button) => {
        const approving = button.hasAttribute(
          "data-approval-approve-id"
        );
        const id = Number(
          button.getAttribute(
            approving
              ? "data-approval-approve-id"
              : "data-approval-deny-id"
          )
        );
        if (!Number.isInteger(id) || id < 1) {
          return null;
        }
        const item = button.closest(".approval-entry");
        const rememberBox = item
          ? item.querySelector("input[data-approval-remember-id]")
          : null;
        const remember =
          rememberBox instanceof HTMLInputElement &&
          !rememberBox.disabled &&
          rememberBox.checked;
        return {
          kind: approving ? "approve" : "deny",
          id,
          remember,
        };
      },
      confirmLabel: (_, value) =>
        value.kind === "approve" ? "Confirm approve" : "Confirm deny",
      prompt: (_, value) =>
        "Click Confirm " +
        value.kind +
        " for companion approval #" +
        String(value.id) +
        (value.remember
          ? " and remember the " +
            (value.kind === "approve" ? "allow" : "deny") +
            " permission"
          : "") +
        ". This records the decision only and never executes the action.",
      setStatus,
      onConfirm: (_, value) => {
        void decideApproval(
          value.id,
          value.kind,
          value.remember
        );
      },
    });
    entries.addEventListener("change", (event) => {
      const target = event.target;
      if (
        target instanceof HTMLInputElement &&
        target.hasAttribute("data-approval-remember-id") &&
        !target.disabled
      ) {
        resetConfirm();
        setStatus(
          "Remember selection changed. Click Approve or Deny to confirm.",
          "neutral"
        );
      }
    });
    listButton.addEventListener("click", () => {
      void loadApprovals();
    });
    setBusy(false);
    return () => isBusy() || loaded;
  }

  function setupPermissionActions() {
    const panel = document.querySelector("[data-permissions]");
    if (!panel) {
      return () => false;
    }
    const listButton = panel.querySelector("[data-permission-list]");
    const status = panel.querySelector("[data-permission-status]");
    const entries = panel.querySelector("[data-permission-entries]");
    if (!listButton || !status || !entries) {
      return () => false;
    }
    let loaded = false;
    const setStatus = (message, state) => {
      qaStatus(status, message, state);
    };
    const revokeButtons = () =>
      entries.querySelectorAll("button[data-permission-revoke-key]");
    const { isBusy, setBusy } = createPanelBusy(panel, () => [
      listButton,
      ...revokeButtons(),
    ]);
    const permissionRequest = (path, marker, payload) =>
      requestDashboardAction(path, marker, payload, {
        failed: "Companion permission request failed.",
        unreadable:
          "The dashboard returned an unreadable permission response.",
      });
    const resetEntries = () => {
      loaded = false;
      entries.replaceChildren();
      entries.hidden = true;
    };
    const tierBadge = (tier) =>
      qaBadge(
        "tier " + tier,
        tier === "high"
          ? "negative"
          : tier === "medium"
          ? "warning"
          : "neutral"
      );
    const renderEntries = (payload) => {
      entries.replaceChildren();
      const rawAllowlist =
        payload.allowlist &&
        typeof payload.allowlist === "object" &&
        !Array.isArray(payload.allowlist)
          ? payload.allowlist
          : {};
      const allowlisted = Object.entries(rawAllowlist).filter(
        ([action, tier]) =>
          typeof action === "string" && typeof tier === "string"
      );
      const permissions = Array.isArray(payload.permissions)
        ? payload.permissions
        : [];
      const allowlistTitle = document.createElement("h3");
      allowlistTitle.className = "subhead";
      allowlistTitle.textContent = "Allowlist (read-only)";
      entries.appendChild(allowlistTitle);
      if (allowlisted.length) {
        const allowlist = document.createElement("ul");
        allowlist.className = "permission-list";
        allowlisted.forEach(([action, tier]) => {
          const item = document.createElement("li");
          item.className = "permission-entry";
          const head = document.createElement("div");
          head.className = "permission-entry-head";
          const title = document.createElement("strong");
          title.textContent = action;
          head.append(title, tierBadge(tier));
          item.appendChild(head);
          allowlist.appendChild(item);
        });
        entries.appendChild(allowlist);
      } else {
        const emptyAllowlist = document.createElement("p");
        emptyAllowlist.className = "empty";
        emptyAllowlist.textContent =
          "No allowlisted companion actions.";
        entries.appendChild(emptyAllowlist);
      }
      const rememberedTitle = document.createElement("h3");
      rememberedTitle.className = "subhead";
      rememberedTitle.textContent = "Remembered permissions";
      entries.appendChild(rememberedTitle);
      const list = document.createElement("ul");
      list.className = "permission-list";
      let shown = 0;
      permissions.forEach((entry) => {
        if (
          !entry ||
          typeof entry !== "object" ||
          typeof entry.permission_key !== "string" ||
          typeof entry.action_type !== "string" ||
          typeof entry.tier !== "string" ||
          typeof entry.decision !== "string"
        ) {
          return;
        }
        const item = document.createElement("li");
        item.className = "permission-entry";
        const head = document.createElement("div");
        head.className = "permission-entry-head";
        const title = document.createElement("strong");
        title.textContent = entry.action_type;
        const decision = qaBadge(
          entry.decision,
          entry.decision === "allow" ? "positive" : "negative"
        );
        const revoke = document.createElement("button");
        revoke.type = "button";
        revoke.className = "permission-revoke";
        revoke.dataset.permissionRevokeKey = entry.permission_key;
        revoke.textContent = "Revoke";
        revoke.disabled = isBusy();
        head.append(title, tierBadge(entry.tier), decision, revoke);
        item.appendChild(head);
        const key = document.createElement("p");
        key.className = "permission-meta";
        key.textContent = "permission: " + entry.permission_key;
        item.appendChild(key);
        if (typeof entry.updated_at === "string" && entry.updated_at) {
          const updated = document.createElement("p");
          updated.className = "permission-meta";
          updated.textContent = "updated: " + entry.updated_at;
          item.appendChild(updated);
        }
        list.appendChild(item);
        shown += 1;
      });
      if (shown) {
        entries.appendChild(list);
      } else {
        const empty = document.createElement("p");
        empty.className = "empty";
        empty.textContent = "No remembered companion permissions.";
        entries.appendChild(empty);
      }
      entries.hidden = false;
      const total =
        Number.isInteger(payload.total) && payload.total >= 0
          ? payload.total
          : shown;
      return { shown, total, allowlisted: allowlisted.length };
    };
    const fetchEntries = async () => {
      const payload = await permissionRequest(
        "/api/companion/permission/list",
        "companion-permission-list",
        {}
      );
      const info = renderEntries(payload);
      loaded = true;
      return info;
    };
    const loadPermissions = async () => {
      if (isBusy()) {
        return;
      }
      setBusy(true);
      setStatus("Loading companion permissions...", "neutral");
      try {
        const info = await fetchEntries();
        const allowText =
          String(info.allowlisted) +
          " allowlisted action" +
          (info.allowlisted === 1 ? "" : "s");
        if (info.shown === 0) {
          setStatus(
            "Showing " +
              allowText +
              "; no remembered companion permissions.",
            "neutral"
          );
        } else if (info.total > info.shown) {
          setStatus(
            "Showing the newest " +
              String(info.shown) +
              " of " +
              String(info.total) +
              " remembered permissions plus " +
              allowText +
              ".",
            "neutral"
          );
        } else {
          setStatus(
            "Showing " +
              String(info.shown) +
              " remembered permission" +
              (info.shown === 1 ? "" : "s") +
              " plus " +
              allowText +
              ".",
            "positive"
          );
        }
      } catch (error) {
        setStatus(actionFailureMessage(error), "negative");
      } finally {
        setBusy(false);
      }
    };
    const revokePermission = async (permissionKey) => {
      if (isBusy()) {
        return;
      }
      setBusy(true);
      setStatus(
        "Revoking permission " + permissionKey + "...",
        "neutral"
      );
      try {
        await permissionRequest(
          "/api/companion/permission/revoke",
          "companion-permission-revoke",
          { permission_key: permissionKey }
        );
        try {
          const info = await fetchEntries();
          setStatus(
            "Revoked permission " +
              permissionKey +
              ". Showing " +
              String(info.shown) +
              " of " +
              String(info.total) +
              " remembered permissions.",
            "positive"
          );
        } catch (error) {
          resetEntries();
          setStatus(
            "Revoked permission " +
              permissionKey +
              ". Reload to refresh the list.",
            "positive"
          );
        }
      } catch (error) {
        setStatus(actionFailureMessage(error), "negative");
      } finally {
        resetConfirm();
        setBusy(false);
      }
    };
    const { resetConfirm } = bindConfirmAction({
      container: entries,
      selector: "button[data-permission-revoke-key]",
      isBusy,
      getValue: (button) => {
        const permissionKey = button.getAttribute(
          "data-permission-revoke-key"
        );
        return permissionKey ? permissionKey : null;
      },
      confirmLabel: () => "Confirm revoke",
      prompt: (_, permissionKey) =>
        "Click Confirm revoke for permission " +
        permissionKey +
        ". Revoking removes the remembered decision.",
      setStatus,
      onConfirm: (_, permissionKey) => {
        void revokePermission(permissionKey);
      },
    });
    listButton.addEventListener("click", () => {
      void loadPermissions();
    });
    setBusy(false);
    return () => isBusy() || loaded;
  }

  function setupAutoRefresh(shouldPause) {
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
      const paused =
        typeof shouldPause === "function" && shouldPause();
      if (
        !document.hidden &&
        !paused &&
        Date.now() - lastActive >= interval
      ) {
        location.reload();
        return;
      }
      window.setTimeout(tick, 5000);
    };
    window.setTimeout(tick, 5000);
  }

  function start() {
    const qaPaused = setupQa();
    const memoryPaused = setupMemoryActions();
    const transcriptsPaused = setupTranscriptActions();
    const approvalsPaused = setupApprovalActions();
    const permissionsPaused = setupPermissionActions();
    const shouldPause = () =>
      qaPaused() ||
      memoryPaused() ||
      transcriptsPaused() ||
      approvalsPaused() ||
      permissionsPaused();
    setupAutoRefresh(shouldPause);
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
    document
      .querySelectorAll(".ohlc-frame[data-ohlc-bars]")
      .forEach((frame) => {
        let raw;
        try {
          raw = JSON.parse(frame.dataset.ohlcBars || "[]");
        } catch (error) {
          return;
        }
        const bars = parseOhlcBars(raw);
        if (bars.length < 2) {
          return;
        }
        const chart = new OhlcChart(frame, bars);
        chart.init();
      });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start, { once: true });
  } else {
    start();
  }
})();
