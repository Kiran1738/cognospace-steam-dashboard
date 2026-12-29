import streamlit.components.v1 as components


def render_animated_login_hero(height: int = 385) -> None:
    """
    Renders an interactive, 60fps JavaScript-animated orbital STEAM Dashboard hero
    for the CognoSpace login screen.
    """
    html_code = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<style>
  @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap');

  * {
    box-sizing: border-box;
    margin: 0;
    padding: 0;
  }

  html, body {
    width: 100%;
    height: 100%;
    background: transparent !important;
    overflow: hidden;
    font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    user-select: none;
  }

  .stage {
    position: relative;
    width: 100%;
    max-width: 580px;
    height: 380px;
    margin: 0 auto;
    display: flex;
    align-items: center;
    justify-content: center;
    perspective: 900px;
  }

  /* Warm Apricot Orbital Backdrop */
  .orb-wrap {
    position: absolute;
    width: 306px;
    height: 306px;
    border-radius: 50%;
    background: radial-gradient(circle at 50% 45%, #fde5ca 0%, #fbd6ad 68%, #f8c997 100%);
    border: 3px solid rgba(255, 255, 255, 0.94);
    box-shadow:
      0 20px 50px rgba(232, 106, 23, 0.14),
      inset 0 0 24px rgba(255, 255, 255, 0.55);
    display: flex;
    align-items: center;
    justify-content: center;
    transition: transform 0.15s ease-out;
  }

  .orb-inner-ring {
    position: absolute;
    width: 278px;
    height: 278px;
    border-radius: 50%;
    border: 1.2px solid rgba(232, 106, 23, 0.2);
  }

  .orb-dashed-svg {
    position: absolute;
    width: 252px;
    height: 252px;
    animation: spinOrbit 34s linear infinite;
  }

  @keyframes spinOrbit {
    from { transform: rotate(0deg); }
    to { transform: rotate(360deg); }
  }

  /* Orbiting Accent Particle */
  .orbit-dot-track {
    position: absolute;
    width: 278px;
    height: 278px;
    border-radius: 50%;
    animation: spinOrbit 14s linear infinite;
    pointer-events: none;
  }
  .orbit-dot {
    position: absolute;
    top: -4.5px;
    left: 50%;
    width: 9px;
    height: 9px;
    margin-left: -4.5px;
    border-radius: 50%;
    background: #ea580c;
    box-shadow: 0 0 0 4px rgba(234, 88, 12, 0.22);
  }

  /* Central STEAM Studio Console */
  .console-card {
    position: relative;
    z-index: 5;
    width: 286px;
    background: #ffffff;
    border-radius: 18px;
    border: 1.5px solid #f1e3d3;
    box-shadow:
      0 18px 40px rgba(23, 24, 33, 0.12),
      0 4px 12px rgba(234, 88, 12, 0.08);
    overflow: hidden;
    transition: transform 0.18s ease-out, box-shadow 0.25s ease;
  }

  .console-topbar {
    background: #171821;
    height: 36px;
    padding: 0 12px;
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .win-dots {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .win-dot {
    width: 8.5px;
    height: 8.5px;
    border-radius: 50%;
  }
  .win-dot.r { background: #ef4444; }
  .win-dot.y { background: #f59e0b; }
  .win-dot.g { background: #22c55e; }

  .stage-label {
    font-size: 9.5px;
    font-weight: 700;
    color: #cbd5e1;
    letter-spacing: 0.02em;
  }

  .live-pill {
    background: linear-gradient(90deg, #f97316, #ea580c);
    color: #ffffff;
    font-size: 9px;
    font-weight: 800;
    padding: 3px 9px;
    border-radius: 999px;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    letter-spacing: 0.04em;
    box-shadow: 0 0 12px rgba(249, 115, 22, 0.45);
  }

  .live-dot {
    width: 5.5px;
    height: 5.5px;
    border-radius: 50%;
    background: #ffffff;
    animation: pulseLive 1.35s ease-in-out infinite;
  }

  @keyframes pulseLive {
    0%, 100% { opacity: 1; transform: scale(1); }
    50% { opacity: 0.32; transform: scale(0.72); }
  }

  .console-body {
    position: relative;
    padding: 12px;
    overflow: hidden;
  }

  /* Laser Scan Sweep Line */
  .scan-beam {
    position: absolute;
    left: 0;
    right: 0;
    height: 2.5px;
    background: linear-gradient(90deg, transparent 0%, rgba(249, 115, 22, 0.72) 50%, transparent 100%);
    box-shadow: 0 0 10px rgba(249, 115, 22, 0.45);
    pointer-events: none;
    opacity: 0;
    z-index: 9;
  }
  .scan-beam.active {
    animation: sweepDown 1.05s cubic-bezier(0.22, 1, 0.36, 1) forwards;
  }
  @keyframes sweepDown {
    0% { top: 0%; opacity: 0.95; }
    85% { opacity: 0.7; }
    100% { top: 100%; opacity: 0; }
  }

  .kpi-row {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    margin-bottom: 10px;
  }

  .kpi-mini {
    border-radius: 10px;
    padding: 7px 8px;
  }
  .kpi-mini.orange { background: #fff7ed; border: 1px solid #fed7aa; }
  .kpi-mini.indigo { background: #f5f3ff; border: 1px solid #ddd6fe; }
  .kpi-mini.green  { background: #ecfdf5; border: 1px solid #bbf7d0; }

  .kpi-mini-lbl {
    font-size: 7.5px;
    font-weight: 800;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    margin-bottom: 2px;
  }
  .kpi-mini.orange .kpi-mini-lbl { color: #9a3412; }
  .kpi-mini.indigo .kpi-mini-lbl { color: #4c4975; }
  .kpi-mini.green  .kpi-mini-lbl { color: #166534; }

  .kpi-mini-val {
    font-size: 15px;
    font-weight: 800;
    line-height: 1.1;
    font-variant-numeric: tabular-nums;
  }
  .kpi-mini.orange .kpi-mini-val { color: #ea580c; }
  .kpi-mini.indigo .kpi-mini-val { color: #4c4975; }
  .kpi-mini.green  .kpi-mini-val { color: #16a34a; }

  .charts-row {
    display: grid;
    grid-template-columns: 1.55fr 1fr;
    gap: 8px;
  }

  .chart-panel {
    background: #fafaf9;
    border: 1px solid #ece6df;
    border-radius: 11px;
    padding: 8px 9px;
    height: 82px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }

  .chart-panel-hdr {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 7.5px;
    font-weight: 700;
    color: #78716c;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }

  .bars-stage {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    height: 52px;
    padding: 0 2px;
    gap: 5px;
  }

  .bar-col {
    flex: 1;
    border-radius: 3.5px 3.5px 2px 2px;
    transition: height 0.65s cubic-bezier(0.22, 1, 0.36, 1), filter 0.2s ease;
    cursor: pointer;
  }
  .bar-col.indigo { background: #4c4975; }
  .bar-col.orange { background: linear-gradient(180deg, #fb923c 0%, #ea580c 100%); }
  .bar-col:hover  { filter: brightness(1.16); }

  .donut-wrap {
    position: relative;
    width: 100%;
    height: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .donut-svg {
    width: 60px;
    height: 60px;
    transform: rotate(-90deg);
  }
  .donut-seg {
    fill: none;
    stroke-width: 8.5;
    transition: stroke-dasharray 0.7s cubic-bezier(0.22, 1, 0.36, 1), stroke-dashoffset 0.7s cubic-bezier(0.22, 1, 0.36, 1);
  }

  .donut-center {
    position: absolute;
    font-size: 10px;
    font-weight: 800;
    color: #171821;
    font-variant-numeric: tabular-nums;
  }

  /* Floating Orbital Telemetry Cards */
  .float-card {
    position: absolute;
    z-index: 8;
    background: #ffffff;
    border: 1.5px solid #f2e7db;
    border-radius: 16px;
    padding: 9px 13px 9px 10px;
    display: flex;
    align-items: center;
    gap: 10px;
    box-shadow:
      0 10px 24px rgba(23, 24, 33, 0.08),
      0 2px 6px rgba(234, 88, 12, 0.04);
    cursor: pointer;
    transition: border-color 0.25s ease, box-shadow 0.25s ease;
    will-change: transform;
  }

  .float-card:hover,
  .float-card.active {
    border-color: #fb923c;
    box-shadow:
      0 0 0 4px rgba(249, 115, 22, 0.14),
      0 14px 28px rgba(23, 24, 33, 0.12);
  }

  .card-tl { top: 22px; left: 10px; }
  .card-tr { top: 16px; right: 10px; }
  .card-bl { bottom: 20px; left: 14px; }
  .card-br { bottom: 24px; right: 10px; }

  .f-icon {
    width: 34px;
    height: 34px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    position: relative;
  }
  .f-icon.sky   { background: #e0f2fe; color: #0284c7; }
  .f-icon.mint  { background: #dcfce7; color: #16a34a; }
  .f-icon.peach { background: #ffedd5; color: #ea580c; }
  .f-icon.amber { background: #fef3c7; color: #d97706; }

  .float-card.active .f-icon::after {
    content: "";
    position: absolute;
    inset: -3px;
    border-radius: 12px;
    border: 1.5px solid currentColor;
    opacity: 0.35;
    animation: iconPing 1.6s ease-out infinite;
  }

  @keyframes iconPing {
    0%   { transform: scale(0.95); opacity: 0.55; }
    100% { transform: scale(1.18); opacity: 0; }
  }

  .f-text {
    display: flex;
    flex-direction: column;
    line-height: 1.25;
  }
  .f-title {
    font-size: 11.5px;
    font-weight: 800;
    color: #171821;
    white-space: nowrap;
  }
  .f-sub {
    font-size: 9.5px;
    font-weight: 600;
    color: #78716c;
    white-space: nowrap;
    margin-top: 1px;
  }

  @media (max-width: 520px) {
    .float-card { padding: 7px 10px; border-radius: 13px; }
    .f-title { font-size: 10.5px; }
    .f-sub { font-size: 8.5px; }
    .console-card { width: 254px; }
  }
</style>
</head>
<body>
  <div class="stage" id="heroStage">
    <!-- Warm Apricot Orbital Circle + Rotating Dashed Ring -->
    <div class="orb-wrap" id="orbWrap">
      <div class="orb-inner-ring"></div>
      <svg class="orb-dashed-svg" viewBox="0 0 260 260">
        <circle cx="130" cy="130" r="124" fill="none" stroke="#ea580c" stroke-opacity="0.32" stroke-width="1.6" stroke-dasharray="6 6" />
      </svg>
      <div class="orbit-dot-track">
        <div class="orbit-dot"></div>
      </div>
    </div>

    <!-- Floating Card 0: Top-Left -->
    <div class="float-card card-tl active" data-stage="0">
      <div class="f-icon sky">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="20 6 9 17 4 12"></polyline>
        </svg>
      </div>
      <div class="f-text">
        <span class="f-title">Workbook Validated</span>
        <span class="f-sub">Grades III–IX · DD/MM/YYYY</span>
      </div>
    </div>

    <!-- Floating Card 1: Top-Right -->
    <div class="float-card card-tr" data-stage="1">
      <div class="f-icon mint">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
          <circle cx="12" cy="12" r="8"></circle>
          <path d="M12 8v4l2.5 2.5"></path>
        </svg>
      </div>
      <div class="f-text">
        <span class="f-title" id="titleTr">Curriculum · 94%</span>
        <span class="f-sub" id="subTr">All 7 grades verified</span>
      </div>
    </div>

    <!-- Central STEAM Studio Live Console -->
    <div class="console-card" id="consoleCard">
      <div class="console-topbar">
        <div class="win-dots">
          <span class="win-dot r"></span>
          <span class="win-dot y"></span>
          <span class="win-dot g"></span>
        </div>
        <span class="stage-label" id="consoleStageLabel">Grades III–IX · Validated</span>
        <span class="live-pill"><span class="live-dot"></span>LIVE A3</span>
      </div>

      <div class="console-body">
        <div class="scan-beam" id="scanBeam"></div>

        <div class="kpi-row">
          <div class="kpi-mini orange">
            <div class="kpi-mini-lbl">Sessions</div>
            <div class="kpi-mini-val" id="valSessions">142</div>
          </div>
          <div class="kpi-mini indigo">
            <div class="kpi-mini-lbl">Activities</div>
            <div class="kpi-mini-val" id="valActivities">28</div>
          </div>
          <div class="kpi-mini green">
            <div class="kpi-mini-lbl">YTD Done</div>
            <div class="kpi-mini-val" id="valDone">94%</div>
          </div>
        </div>

        <div class="charts-row">
          <div class="chart-panel">
            <div class="chart-panel-hdr">
              <span>Grade Velocity</span>
              <span id="gradeTag" style="color:#ea580c;">III–IX</span>
            </div>
            <div class="bars-stage" id="barsStage">
              <div class="bar-col indigo" style="height:54%" title="Grade III"></div>
              <div class="bar-col orange" style="height:78%" title="Grade IV"></div>
              <div class="bar-col indigo" style="height:64%" title="Grade V"></div>
              <div class="bar-col orange" style="height:90%" title="Grade VI"></div>
              <div class="bar-col indigo" style="height:70%" title="Grade VII"></div>
              <div class="bar-col orange" style="height:96%" title="Grade VIII"></div>
              <div class="bar-col indigo" style="height:80%" title="Grade IX"></div>
            </div>
          </div>

          <div class="chart-panel" style="align-items:center; justify-content:center; padding:4px;">
            <div class="donut-wrap">
              <svg class="donut-svg" viewBox="0 0 68 68">
                <circle cx="34" cy="34" r="23" fill="none" stroke="#ece6df" stroke-width="8.5" />
                <circle id="seg1" class="donut-seg" cx="34" cy="34" r="23" stroke="#4c4975" stroke-dasharray="58 145" stroke-dashoffset="0" />
                <circle id="seg2" class="donut-seg" cx="34" cy="34" r="23" stroke="#ea580c" stroke-dasharray="50 145" stroke-dashoffset="-58" />
                <circle id="seg3" class="donut-seg" cx="34" cy="34" r="23" stroke="#10b981" stroke-dasharray="37 145" stroke-dashoffset="-108" />
              </svg>
              <span class="donut-center" id="donutCenter">94%</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Floating Card 2: Bottom-Left -->
    <div class="float-card card-bl" data-stage="2">
      <div class="f-icon peach">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="17 1 21 5 17 9"></polyline>
          <path d="M3 11V9a4 4 0 0 1 4-4h14"></path>
          <polyline points="7 23 3 19 7 15"></polyline>
          <path d="M21 13v2a4 4 0 0 1-4 4H3"></path>
        </svg>
      </div>
      <div class="f-text">
        <span class="f-title">Master Sheet Synced</span>
        <span class="f-sub">Execution Advisor active</span>
      </div>
    </div>

    <!-- Floating Card 3: Bottom-Right -->
    <div class="float-card card-br" data-stage="3">
      <div class="f-icon amber">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor" stroke="none">
          <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon>
        </svg>
      </div>
      <div class="f-text">
        <span class="f-title">A3 Executive PDF</span>
        <span class="f-sub">1-Click Report + Gallery</span>
      </div>
    </div>
  </div>

  <script>
    (function () {
      const stages = [
        {
          label: "Grades III–IX · Validated",
          tag: "III–IX",
          sessions: 142,
          activities: 28,
          done: 94,
          bars: [54, 78, 64, 90, 70, 96, 80],
          donut: [58, 50, 37],
          trTitle: "Curriculum · 94%",
          trSub: "All 7 grades verified"
        },
        {
          label: "Robotics & AI · Live Mix",
          tag: "STEM",
          sessions: 164,
          activities: 32,
          done: 96,
          bars: [68, 92, 74, 84, 88, 100, 86],
          donut: [64, 52, 29],
          trTitle: "Curriculum · 96%",
          trSub: "Robotics & AI leading"
        },
        {
          label: "Cloud Master · Synced",
          tag: "SYNC",
          sessions: 186,
          activities: 35,
          done: 95,
          bars: [60, 82, 78, 94, 76, 90, 92],
          donut: [52, 56, 37],
          trTitle: "Curriculum · 95%",
          trSub: "200+ schools benchmarked"
        },
        {
          label: "A3 Executive PDF · Ready",
          tag: "PDF",
          sessions: 142,
          activities: 28,
          done: 98,
          bars: [72, 86, 80, 95, 84, 98, 90],
          donut: [60, 48, 37],
          trTitle: "Curriculum · 98%",
          trSub: "Page 1 + Photo Gallery"
        }
      ];

      const stageEl = document.getElementById("heroStage");
      const orbWrap = document.getElementById("orbWrap");
      const consoleCard = document.getElementById("consoleCard");
      const scanBeam = document.getElementById("scanBeam");
      const stageLabelEl = document.getElementById("consoleStageLabel");
      const gradeTagEl = document.getElementById("gradeTag");
      const valSessionsEl = document.getElementById("valSessions");
      const valActivitiesEl = document.getElementById("valActivities");
      const valDoneEl = document.getElementById("valDone");
      const donutCenterEl = document.getElementById("donutCenter");
      const titleTrEl = document.getElementById("titleTr");
      const subTrEl = document.getElementById("subTr");
      const barCols = Array.from(document.querySelectorAll("#barsStage .bar-col"));
      const floatCards = Array.from(document.querySelectorAll(".float-card"));
      const seg1 = document.getElementById("seg1");
      const seg2 = document.getElementById("seg2");
      const seg3 = document.getElementById("seg3");

      let currentIdx = 0;
      let isPaused = false;
      let curValues = { sessions: 142, activities: 28, done: 94 };

      function animateCounter(el, start, end, suffix, duration) {
        const startTime = performance.now();
        function tick(now) {
          const p = Math.min(1, (now - startTime) / duration);
          const eased = 1 - Math.pow(1 - p, 3);
          const val = Math.round(start + (end - start) * eased);
          el.textContent = val + (suffix || "");
          if (p < 1) requestAnimationFrame(tick);
        }
        requestAnimationFrame(tick);
      }

      function applyStage(idx) {
        currentIdx = idx;
        const st = stages[idx];

        floatCards.forEach((c, i) => {
          c.classList.toggle("active", i === idx);
        });

        scanBeam.classList.remove("active");
        void scanBeam.offsetWidth;
        scanBeam.classList.add("active");

        stageLabelEl.textContent = st.label;
        gradeTagEl.textContent = st.tag;
        titleTrEl.textContent = st.trTitle;
        subTrEl.textContent = st.trSub;

        animateCounter(valSessionsEl, curValues.sessions, st.sessions, "", 550);
        animateCounter(valActivitiesEl, curValues.activities, st.activities, "", 550);
        animateCounter(valDoneEl, curValues.done, st.done, "%", 550);
        animateCounter(donutCenterEl, curValues.done, st.done, "%", 550);
        curValues = { sessions: st.sessions, activities: st.activities, done: st.done };

        barCols.forEach((bar, i) => {
          bar.style.height = st.bars[i] + "%";
        });

        const C = 144.5;
        const [d1, d2, d3] = st.donut;
        seg1.setAttribute("stroke-dasharray", `${d1} ${C}`);
        seg1.setAttribute("stroke-dashoffset", "0");
        seg2.setAttribute("stroke-dasharray", `${d2} ${C}`);
        seg2.setAttribute("stroke-dashoffset", String(-d1));
        seg3.setAttribute("stroke-dasharray", `${d3} ${C}`);
        seg3.setAttribute("stroke-dashoffset", String(-(d1 + d2)));
      }

      floatCards.forEach((card, idx) => {
        card.addEventListener("mouseenter", () => {
          isPaused = true;
          applyStage(idx);
        });
        card.addEventListener("click", () => {
          isPaused = true;
          applyStage(idx);
        });
        card.addEventListener("mouseleave", () => {
          isPaused = false;
        });
      });

      consoleCard.addEventListener("mouseenter", () => { isPaused = true; });
      consoleCard.addEventListener("mouseleave", () => { isPaused = false; });

      setInterval(() => {
        if (!isPaused) {
          applyStage((currentIdx + 1) % stages.length);
        }
      }, 2900);

      // 60fps Sine-Wave Floating + Cursor 3D Parallax
      let targetX = 0, targetY = 0, curX = 0, curY = 0;

      stageEl.addEventListener("mousemove", (e) => {
        const rect = stageEl.getBoundingClientRect();
        targetX = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
        targetY = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
      });

      stageEl.addEventListener("mouseleave", () => {
        targetX = 0;
        targetY = 0;
      });

      const phases = [0, 1.7, 3.2, 4.8];
      const depths = [10, 13, 12, 11];

      function floatLoop(now) {
        const t = now * 0.0018;
        curX += (targetX - curX) * 0.08;
        curY += (targetY - curY) * 0.08;

        orbWrap.style.transform = `translate3d(${curX * -7}px, ${curY * -7}px, 0)`;
        consoleCard.style.transform = `translate3d(${curX * 6}px, ${curY * 5 + Math.sin(t * 0.9) * 2.5}px, 0) rotateX(${curY * -3.5}deg) rotateY(${curX * 4.5}deg)`;

        floatCards.forEach((card, i) => {
          const bobY = Math.sin(t + phases[i]) * 5.5;
          const bobX = Math.cos(t * 0.75 + phases[i]) * 2.2;
          const px = curX * depths[i];
          const py = curY * depths[i];
          const scale = card.classList.contains("active") ? 1.03 : 1.0;
          card.style.transform = `translate3d(${bobX + px}px, ${bobY + py}px, 0) scale(${scale})`;
        });

        requestAnimationFrame(floatLoop);
      }

      requestAnimationFrame(floatLoop);
    })();
  </script>
</body>
</html>
"""
    components.html(html_code, height=height, scrolling=False)
