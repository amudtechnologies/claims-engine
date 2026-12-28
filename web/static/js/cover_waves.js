/* The site's drawing (D46, D55): lines that roll like waves behind a page's
   opening (`data-field="light"`) and its closing search (`"dark"`), with the
   points riding on them. It keeps clear of the text, calms down a little with
   each digit typed, and pauses while out of view. Still when the visitor
   prefers less motion; without JavaScript the background is plain. */
(function () {
  "use strict";

  var still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!("ResizeObserver" in window) || !("IntersectionObserver" in window)) return;

  var GAP = 21; // between lines
  var STEP = 20; // between a line's points
  var SPEED = 0.5; // of the speeds in height()
  var DOTS = [[7, 1080], [12, 1290], [17, 990], [24, 1170], [29, 1350]];
  var CLEAR = "h1, h2, .lede, .topics li, .radar-breadcrumb"; // text the lines never cross

  // Two swells at different speeds, so the shape never repeats visibly, plus
  // a slow rise and fall offset from line to line.
  function height(line, x, t) {
    var size = 34 + 10 * Math.sin(line * 0.7);
    return line * GAP - 6 +
      size * Math.sin(x / 230 + line * 0.32 - t * 0.55) +
      size * 0.45 * Math.sin(x / 97 + line * 0.544 - t * 0.8) +
      5 * (Math.sin(t * 0.6 + line * 0.25) - Math.sin(line * 0.25));
  }

  function start(canvas) {
    var host = canvas.parentElement;
    var dark = canvas.dataset.field === "dark";
    var ctx = canvas.getContext("2d");
    var hole = document.createElement("canvas"), holeCtx = hole.getContext("2d");
    var ratio, width, scale, shift, clear = [];
    var time = 0, last = 0, request = 0, typed = 0, shown = 0;

    function resize() {
      var box = host.getBoundingClientRect();
      ratio = Math.min(window.devicePixelRatio || 1, 2);
      width = box.width;
      hole.width = canvas.width = Math.round(width * ratio);
      hole.height = canvas.height = Math.round(box.height * ratio);
      scale = Math.max(1, width / 1440);
      // Narrower than the drawing: its right side, except on phones.
      shift = width > 760 && width < 1440 ? width - 1440 : 0;

      clear = [];
      host.querySelectorAll(CLEAR).forEach(function (node) {
        if (node.closest(".console, .latest, .write")) return;
        if (width <= 760) {
          // On a phone the text takes the whole width: its block stays clear.
          var block = node.getBoundingClientRect();
          clear.push([0, block.top - box.top, width, block.height]);
          return;
        }
        var range = document.createRange();
        range.selectNodeContents(node);
        Array.prototype.forEach.call(range.getClientRects(), function (r) {
          if (r.width > 2) clear.push([r.left - box.left, r.top - box.top, r.width, r.height]);
        });
      });
      // The blurred shadow of each line of text, drawn once per size (the
      // shapes themselves stay out of the canvas).
      var pad = width > 760 ? 34 : 24;
      holeCtx.setTransform(ratio, 0, 0, ratio, 0, 0);
      holeCtx.shadowColor = holeCtx.fillStyle = "#000";
      holeCtx.shadowBlur = (width > 760 ? 80 : 24) * ratio;
      holeCtx.shadowOffsetX = 9000 * ratio;
      clear.forEach(function (r) {
        holeCtx.fillRect(r[0] - pad - 9000, r[1] - pad * 0.4, r[2] + pad * 2, r[3] + pad * 0.8);
      });
      draw();
    }

    function draw() {
      if (!canvas.width || !canvas.height) return; // no size yet
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.setTransform(ratio * scale, 0, 0, ratio * scale, ratio * shift, 0);
      ctx.lineWidth = 1.5;
      var lines = Math.ceil(canvas.height / ratio / scale / GAP) + 4;
      var calm = 1 - shown * 0.06;
      for (var line = -3; line < lines; line++) {
        if (((line % 4) + 4) % 4 === 1) ctx.strokeStyle = "rgba(41, 174, 157, " + (dark ? 0.75 : 0.85) + ")";
        else ctx.strokeStyle = dark ? "rgba(255, 255, 255, " + 0.2 * calm + ")" : "rgba(43, 71, 102, " + 0.24 * calm + ")";
        ctx.beginPath();
        for (var x = 0; x <= 1440; x += STEP) ctx.lineTo(x, height(line, x, time));
        ctx.stroke();
      }
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.globalCompositeOperation = "destination-out";
      ctx.drawImage(hole, 0, 0);
      ctx.globalCompositeOperation = "source-over";
      if (width <= 760) return;
      ctx.setTransform(ratio * scale, 0, 0, ratio * scale, ratio * shift, 0);
      ctx.fillStyle = "#29ae9d";
      DOTS.forEach(function (dot) {
        var y = height(dot[0], dot[1], time);
        var px = dot[1] * scale + shift, py = y * scale;
        var onText = clear.some(function (r) {
          return px > r[0] - 40 && px < r[0] + r[2] + 40 && py > r[1] - 30 && py < r[1] + r[3] + 30;
        });
        if (onText) return;
        ctx.beginPath();
        ctx.arc(dot[1], y, 7, 0, Math.PI * 2);
        ctx.fill();
      });
    }

    function tick(now) {
      request = requestAnimationFrame(tick);
      if (now - last < 31) return; // about 30 frames a second
      time += (SPEED * Math.min(now - last, 100)) / 1000;
      last = now;
      shown += (typed - shown) * 0.12;
      draw();
    }

    new ResizeObserver(resize).observe(host);
    if (document.fonts) document.fonts.ready.then(resize);
    host.addEventListener("input", function (event) {
      if (event.target.name !== "nit") return;
      typed = Math.min(10, event.target.value.replace(/\D/g, "").length);
      if (still) { shown = typed; draw(); }
    });
    if (still) return;
    new IntersectionObserver(function (entries) {
      cancelAnimationFrame(request);
      if (!entries[entries.length - 1].isIntersecting) return;
      last = performance.now();
      request = requestAnimationFrame(tick);
    }).observe(host);
  }

  document.querySelectorAll("canvas[data-field]").forEach(start);
})();
