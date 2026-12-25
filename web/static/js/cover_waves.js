/* The cover's lines (D46), drawn on a canvas so they roll like waves, with the
   points riding on them. Same drawing as img/cover-lines.svg, which stays as
   the background without JavaScript or when the visitor prefers less motion.
   Paused while the cover is out of view (and by the browser on hidden tabs). */
(function () {
  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  if (reduced.matches || !("IntersectionObserver" in window)) return;

  var GAP = 21; // between lines
  var STEP = 20; // between a line's points
  var FRAME = 1000 / 30;
  var SPEED = 0.5; // of the speeds in height()
  var DOTS = [[7, 1080], [12, 1290], [17, 990], [24, 1170], [29, 1350]];

  // Two swells travelling at different speeds, so the shape never repeats
  // visibly, plus a slow rise and fall that is offset from line to line.
  function height(line, x, t) {
    var size = 34 + 10 * Math.sin(line * 0.7);
    return (
      line * GAP - 6 +
      size * Math.sin(x / 230 + line * 0.32 - t * 0.55) +
      size * 0.45 * Math.sin(x / 97 + line * 0.544 - t * 0.8) +
      5 * (Math.sin(t * 0.6 + line * 0.25) - Math.sin(line * 0.25))
    );
  }

  function start(cover) {
    var canvas = document.createElement("canvas");
    var ctx = canvas.getContext("2d");
    if (!ctx) return;
    canvas.className = "cover-waves";
    canvas.setAttribute("aria-hidden", "true");
    cover.insertBefore(canvas, cover.firstChild);

    var width, tall, scale, time = 0, last = 0, request = 0;

    function resize() {
      var ratio = Math.min(window.devicePixelRatio || 1, 2);
      width = cover.clientWidth;
      tall = cover.clientHeight;
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(tall * ratio);
      scale = Math.max(1, width / 1440);
      // Narrower than the drawing: centred on it, except on phones (from its left).
      var shift = width > 760 && width < 1440 ? (width - 1440) / 2 : 0;
      ctx.setTransform(ratio * scale, 0, 0, ratio * scale, ratio * shift, 0);
      draw();
    }

    function draw() {
      ctx.clearRect(-1440, 0, 4320, tall / scale + 1);
      ctx.lineWidth = 1.5;
      var lines = Math.ceil(tall / scale / GAP) + 4;
      // The left third is hidden behind the text (site.css's mask), except on phones.
      var from = width <= 760 ? 0 : 440;
      for (var line = -3; line < lines; line++) {
        var teal = ((line % 4) + 4) % 4 === 1;
        ctx.strokeStyle = teal ? "rgba(41, 174, 157, 0.75)" : "rgba(255, 255, 255, 0.2)";
        ctx.beginPath();
        for (var x = from; x <= 1440; x += STEP) ctx.lineTo(x, height(line, x, time));
        ctx.stroke();
      }
      if (width <= 760) return;
      ctx.fillStyle = "#29ae9d";
      DOTS.forEach(function (dot) {
        ctx.beginPath();
        ctx.arc(dot[1], height(dot[0], dot[1], time), 7, 0, Math.PI * 2);
        ctx.fill();
      });
    }

    function tick(now) {
      request = requestAnimationFrame(tick);
      if (now - last < FRAME - 2) return;
      time += (SPEED * Math.min(now - last, 100)) / 1000;
      last = now;
      draw();
    }

    function stop() {
      cancelAnimationFrame(request);
      request = 0;
    }

    resize();
    cover.classList.add("cover--waves");
    if ("ResizeObserver" in window) new ResizeObserver(resize).observe(cover);
    else window.addEventListener("resize", resize);
    new IntersectionObserver(function (entries) {
      var visible = entries[entries.length - 1].isIntersecting;
      if (visible && !request && !reduced.matches) request = requestAnimationFrame(tick);
      else if (!visible) stop();
    }).observe(cover);
    if (reduced.addEventListener) reduced.addEventListener("change", stop);
  }

  document.querySelectorAll(".cover").forEach(start);
})();
