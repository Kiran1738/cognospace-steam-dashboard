import html
import time
import streamlit as st
import streamlit.components.v1 as components


def _compact_html(raw: str) -> str:
    """Strips leading indentation and blank lines so st.markdown never triggers CommonMark code blocks."""
    return "\n".join(line.lstrip() for line in raw.splitlines() if line.strip())


class SteamPipelineLoader:
    """
    Drop-in CognoQuest Studio replacement for `st.status(...)` during the 3-step report build.
    Renders bespoke GPU-accelerated CSS/SVG animations inside a single `st.empty()` slot
    with zero iframe flicker across all 3 stages:
      1/3: Workbook & Curriculum Validation (Animated Spreadsheet Laser Scanner)
      2/3: Master Google Sheet Sync (Orbital Cloud Telemetry Packet Stream)
      3/3: A3 Executive PDF Rendering (Live A3 Landscape Blueprint & Chart Composer)
    """

    STEPS = [
        {
            "num": "01",
            "short": "Validate Workbook",
            "title": "Validating Excel Logs & Curriculum Spellings",
            "pct": 34,
            "captions": [
                "Scanning Feedback session rows & Grade tabs (I–X)...",
                "Verifying DD/MM/YYYY dates & Done completion cells...",
                "Cross-checking Module & Sub-Module names against master catalog...",
            ],
        },
        {
            "num": "02",
            "short": "Sync Master DB",
            "title": "Syncing Monthly Telemetry to Master Google Sheet",
            "pct": 68,
            "captions": [
                "Packaging validated monthly sessions & curriculum progress...",
                "Streaming anonymized insights to Cross-School Execution Advisor...",
                "Confirming Google Sheets cloud uplink & row checksums...",
            ],
        },
        {
            "num": "03",
            "short": "Render A3 PDF",
            "title": "Composing A3 Landscape Executive PDF & Gallery",
            "pct": 94,
            "captions": [
                "Drawing high-DPI grade velocity, trend & STEAM donut charts...",
                "Assembling A3 landscape executive layout & photo showcase grid...",
                "Printing crisp vector PDF via headless Chromium engine...",
            ],
        },
    ]

    def __init__(self, school_name: str = "", min_step_seconds: float = 0.55) -> None:
        self.school_name = html.escape((school_name or "").strip() or "School Workbook")
        self.min_step_seconds = min_step_seconds
        self.slot = st.empty()
        self._step_started_at: float | None = None

    def __enter__(self) -> "SteamPipelineLoader":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        if exc_type is not None:
            self.clear()
        return False

    def _wait_min_beat(self) -> None:
        """Lets ultra-fast cached steps glide smoothly without adding delay to slower steps."""
        if self._step_started_at is not None:
            elapsed = time.perf_counter() - self._step_started_at
            remaining = self.min_step_seconds - elapsed
            if remaining > 0:
                time.sleep(remaining)

    def show_step(self, step_num: int, custom_title: str = "") -> None:
        """Advances the animated Studio pipeline card to step 1, 2, or 3."""
        if step_num > 1:
            self._wait_min_beat()
        self._step_started_at = time.perf_counter()
        idx = max(0, min(2, step_num - 1))
        self.slot.markdown(
            self._build_step_html(idx, custom_title=custom_title),
            unsafe_allow_html=True,
        )

    def write(self, message: str) -> None:
        """Drop-in compatibility with `status_box.write('1/3 ...')`."""
        msg = str(message or "").strip()
        if msg.startswith("1/3"):
            self.show_step(1)
        elif msg.startswith("2/3"):
            self.show_step(2)
        elif msg.startswith("3/3"):
            self.show_step(3)
        else:
            self.show_step(1, custom_title=msg)

    def update(self, label: str = "", state: str = "running", expanded: bool = True) -> None:
        """Drop-in compatibility with `status_box.update(label=..., state=...)`."""
        if state == "complete":
            self.complete()
        elif state == "error":
            self.clear()
        elif label:
            self.show_step(1, custom_title=label)

    def complete(self, summary_text: str = "Workbook Validated · Master DB Synced · A3 Executive PDF Ready") -> None:
        """Flashes 100% completion, then collapses into a sleek Studio status pill."""
        self._wait_min_beat()
        self.slot.markdown(self._build_step_html(2, force_done=True), unsafe_allow_html=True)
        time.sleep(0.42)
        safe_summary = html.escape(summary_text)
        pill_html = _compact_html(f"""
        <div style="background:#ffffff; border:1.5px solid #bbf7d0; border-radius:16px; padding:10px 16px;
                    margin:4px 0 12px 0; display:flex; align-items:center; justify-content:space-between;
                    flex-wrap:wrap; gap:10px; box-shadow:0 6px 18px rgba(22,163,74,0.07);">
          <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
            <span style="width:26px; height:26px; border-radius:50%; background:#dcfce7; color:#15803d;
                         display:inline-flex; align-items:center; justify-content:center; font-weight:800; font-size:13px;">✓</span>
            <span style="font-size:13px; font-weight:800; color:#171821;">STEAM Studio Pipeline Complete</span>
            <span style="font-size:12px; font-weight:600; color:#57534e;">{safe_summary}</span>
          </div>
          <span style="background:#ecfdf5; color:#15803d; border:1px solid #bbf7d0; border-radius:999px;
                       padding:3px 11px; font-size:11px; font-weight:800; letter-spacing:0.04em;">100% VERIFIED</span>
        </div>
        """)
        self.slot.markdown(pill_html, unsafe_allow_html=True)

    def clear(self) -> None:
        """Clears the loader slot immediately when blocking errors are displayed below."""
        self.slot.empty()

    @staticmethod
    def _scene_svg(idx: int) -> str:
        if idx == 0:
            return """
            <div class="cs-ldr-visual">
              <div class="cs-ldr-orb"></div>
              <div class="cs-ldr-sheet">
                <div class="cs-ldr-sheet-hdr">
                  <span class="cs-dot r"></span><span class="cs-dot y"></span><span class="cs-dot g"></span>
                  <span class="cs-sheet-tag">XLSX SCAN</span>
                </div>
                <div class="cs-ldr-rows">
                  <div class="cs-ldr-laser"></div>
                  <div class="cs-srow"><span class="cs-spill o"></span><span class="cs-sbar w1"></span><span class="cs-schk c1">✓</span></div>
                  <div class="cs-srow"><span class="cs-spill i"></span><span class="cs-sbar w2"></span><span class="cs-schk c2">✓</span></div>
                  <div class="cs-srow"><span class="cs-spill o"></span><span class="cs-sbar w3"></span><span class="cs-schk c3">✓</span></div>
                  <div class="cs-srow"><span class="cs-spill g"></span><span class="cs-sbar w1"></span><span class="cs-schk c4">✓</span></div>
                </div>
              </div>
              <div class="cs-float-tag">DD/MM/YYYY ✓</div>
            </div>
            """
        if idx == 1:
            return """
            <div class="cs-ldr-visual">
              <div class="cs-ldr-orb"></div>
              <div class="cs-sync-stage">
                <div class="cs-node-box src">
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#e86a17" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
                    <polyline points="14 2 14 8 20 8"/>
                    <line x1="8" y1="13" x2="16" y2="13"/>
                    <line x1="8" y1="17" x2="13" y2="17"/>
                  </svg>
                  <span>XLSX</span>
                </div>
                <div class="cs-stream-track">
                  <div class="cs-stream-line"></div>
                  <span class="cs-pkt p1"></span>
                  <span class="cs-pkt p2"></span>
                  <span class="cs-pkt p3"></span>
                </div>
                <div class="cs-node-box dst">
                  <span class="cs-radar r1"></span>
                  <span class="cs-radar r2"></span>
                  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#16a34a" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>
                  </svg>
                  <span>MASTER</span>
                </div>
              </div>
              <div class="cs-float-tag mint">CLOUD UPLINK</div>
            </div>
            """
        return """
        <div class="cs-ldr-visual">
          <div class="cs-ldr-orb"></div>
          <div class="cs-a3-card">
            <div class="cs-a3-shimmer"></div>
            <div class="cs-a3-top">
              <span class="cs-a3-title-bar"></span>
              <span class="cs-a3-badge">● A3 PDF</span>
            </div>
            <div class="cs-a3-kpis">
              <span></span><span></span><span></span>
            </div>
            <div class="cs-a3-charts">
              <div class="cs-a3-bars">
                <i class="b1"></i><i class="b2"></i><i class="b3"></i><i class="b4"></i><i class="b5"></i>
              </div>
              <div class="cs-a3-donut">
                <svg width="34" height="34" viewBox="0 0 36 36">
                  <circle cx="18" cy="18" r="12" fill="none" stroke="#ece6df" stroke-width="5"/>
                  <circle class="cs-d-ring" cx="18" cy="18" r="12" fill="none" stroke="#e86a17" stroke-width="5" stroke-dasharray="48 80" stroke-linecap="round"/>
                </svg>
              </div>
            </div>
          </div>
          <div class="cs-float-tag indigo">1587×1122 HD</div>
        </div>
        """

    def _build_step_html(self, active_idx: int, custom_title: str = "", force_done: bool = False) -> str:
        st_meta = self.STEPS[active_idx]
        pct = 100 if force_done else st_meta["pct"]
        heading = (
            "Executive STEAM Dashboard Ready!"
            if force_done
            else html.escape(custom_title or st_meta["title"])
        )
        c1, c2, c3 = tuple(html.escape(c) for c in st_meta["captions"])

        nodes_html_parts: list[str] = []
        for i, s_info in enumerate(self.STEPS):
            if force_done or i < active_idx:
                state_cls = "done"
                badge_txt = "✓"
            elif i == active_idx:
                state_cls = "active"
                badge_txt = s_info["num"]
            else:
                state_cls = "pending"
                badge_txt = s_info["num"]

            nodes_html_parts.append(f"""
            <div class="cs-step-node {state_cls}">
              <span class="cs-step-circle">{badge_txt}</span>
              <span class="cs-step-lbl">{html.escape(s_info["short"])}</span>
            </div>
            """)
            if i < 2:
                conn_cls = "done" if (force_done or i < active_idx) else ("active" if i == active_idx else "")
                nodes_html_parts.append(f'<div class="cs-step-conn {conn_cls}"></div>')

        stepper_html = "".join(nodes_html_parts)
        scene_html = self._scene_svg(active_idx)
        step_badge_lbl = "COMPLETE · 03 OF 03" if force_done else f"STEP {st_meta['num']} OF 03 · IN PROGRESS"
        bar_bg = (
            "linear-gradient(90deg, #16a34a 0%, #22c55e 55%, #15803d 100%)"
            if force_done
            else "linear-gradient(90deg, #f97316 0%, #ea580c 55%, #fb923c 100%)"
        )
        pct_color = "#16a34a" if force_done else "#e86a17"

        caption_block = (
            '<div class="cs-caption-rotator"><span class="cs-cap-static">✓ All checks passed — rendering interactive report preview!</span></div>'
            if force_done
            else f"""
            <div class="cs-caption-rotator">
              <span class="cs-cap-item k1">✦ {c1}</span>
              <span class="cs-cap-item k2">✦ {c2}</span>
              <span class="cs-cap-item k3">✦ {c3}</span>
            </div>
            """
        )

        raw = f"""
        <style>
        .cs-ldr-card {{
          background: linear-gradient(180deg, #ffffff 0%, #fffcf8 100%);
          border: 1.5px solid #fed7aa;
          border-radius: 22px;
          padding: 20px 24px;
          margin: 8px 0 14px 0;
          box-shadow: 0 14px 36px rgba(23, 24, 33, 0.06), 0 0 0 4px rgba(234, 88, 12, 0.07);
          position: relative;
          overflow: hidden;
        }}
        .cs-ldr-top {{
          display: flex;
          align-items: center;
          justify-content: space-between;
          flex-wrap: wrap;
          gap: 10px;
          margin-bottom: 16px;
        }}
        .cs-ldr-eyebrow {{
          display: inline-flex;
          align-items: center;
          gap: 8px;
          background: #fff9f2;
          border: 1px solid #fed7aa;
          color: #d95d16;
          padding: 4px 13px;
          border-radius: 999px;
          font-size: 11px;
          font-weight: 800;
          letter-spacing: 0.08em;
          text-transform: uppercase;
        }}
        .cs-ldr-pulse {{
          width: 7px;
          height: 7px;
          border-radius: 50%;
          background: #ea580c;
          animation: csBeacon 1.4s infinite;
        }}
        @keyframes csBeacon {{
          0% {{ box-shadow: 0 0 0 0 rgba(234, 88, 12, 0.6); }}
          75% {{ box-shadow: 0 0 0 7px rgba(234, 88, 12, 0); }}
          100% {{ box-shadow: 0 0 0 0 rgba(234, 88, 12, 0); }}
        }}
        .cs-ldr-school {{
          background: #171821;
          color: #ffffff;
          font-size: 11px;
          font-weight: 700;
          padding: 4px 12px;
          border-radius: 999px;
        }}
        .cs-stepper-row {{
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          background: #faf6f1;
          border: 1px solid #efe4d8;
          border-radius: 15px;
          padding: 10px 16px;
          margin-bottom: 18px;
        }}
        .cs-step-node {{
          display: flex;
          align-items: center;
          gap: 8px;
          flex-shrink: 0;
        }}
        .cs-step-circle {{
          width: 26px;
          height: 26px;
          border-radius: 50%;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          font-size: 11px;
          font-weight: 800;
          transition: all 0.25s ease;
        }}
        .cs-step-node.done .cs-step-circle {{
          background: #16a34a;
          color: #ffffff;
          box-shadow: 0 2px 8px rgba(22, 163, 74, 0.28);
        }}
        .cs-step-node.active .cs-step-circle {{
          background: linear-gradient(180deg, #f97316, #ea580c);
          color: #ffffff;
          box-shadow: 0 0 0 4px rgba(234, 88, 12, 0.2), 0 4px 10px rgba(234, 88, 12, 0.3);
          animation: csBeacon 1.5s infinite;
        }}
        .cs-step-node.pending .cs-step-circle {{
          background: #e7dfd6;
          color: #78716c;
        }}
        .cs-step-lbl {{
          font-size: 12px;
          font-weight: 700;
          color: #78716c;
        }}
        .cs-step-node.active .cs-step-lbl {{ color: #171821; font-weight: 800; }}
        .cs-step-node.done .cs-step-lbl {{ color: #15803d; }}
        .cs-step-conn {{
          flex: 1;
          height: 2.5px;
          background: #e5dcd2;
          border-radius: 99px;
          position: relative;
          overflow: hidden;
          min-width: 18px;
        }}
        .cs-step-conn.done {{ background: #16a34a; }}
        .cs-step-conn.active::after {{
          content: "";
          position: absolute;
          inset: 0;
          width: 45%;
          background: linear-gradient(90deg, transparent, #f97316, transparent);
          animation: csConnSweep 1.15s linear infinite;
        }}
        @keyframes csConnSweep {{
          0% {{ transform: translateX(-100%); }}
          100% {{ transform: translateX(240%); }}
        }}
        .cs-ldr-body {{
          display: flex;
          align-items: center;
          gap: 24px;
          flex-wrap: wrap;
        }}
        .cs-ldr-visual {{
          position: relative;
          width: 196px;
          height: 128px;
          flex-shrink: 0;
          display: flex;
          align-items: center;
          justify-content: center;
          animation: csStageIn 0.35s cubic-bezier(0.22, 1, 0.36, 1);
        }}
        @keyframes csStageIn {{
          from {{ opacity: 0; transform: scale(0.94) translateY(6px); }}
          to {{ opacity: 1; transform: scale(1) translateY(0); }}
        }}
        .cs-ldr-orb {{
          position: absolute;
          width: 118px;
          height: 118px;
          border-radius: 50%;
          background: radial-gradient(circle, #fde6cc 0%, #fbd5ab 72%, rgba(251,213,171,0) 100%);
          border: 1.5px dashed rgba(232, 106, 23, 0.35);
          animation: csSpinSlow 18s linear infinite;
        }}
        @keyframes csSpinSlow {{
          to {{ transform: rotate(360deg); }}
        }}
        .cs-float-tag {{
          position: absolute;
          bottom: 4px;
          right: 2px;
          background: #ffffff;
          border: 1px solid #fed7aa;
          color: #c2410c;
          font-size: 9.5px;
          font-weight: 800;
          padding: 3px 8px;
          border-radius: 999px;
          box-shadow: 0 4px 10px rgba(23, 24, 33, 0.08);
          animation: csBob 2.2s ease-in-out infinite;
          z-index: 4;
        }}
        .cs-float-tag.mint {{ border-color: #bbf7d0; color: #15803d; }}
        .cs-float-tag.indigo {{ border-color: #ddd6fe; color: #4c4975; }}
        @keyframes csBob {{
          0%, 100% {{ transform: translateY(0); }}
          50% {{ transform: translateY(-4px); }}
        }}
        .cs-ldr-sheet {{
          position: relative;
          z-index: 2;
          width: 136px;
          background: #ffffff;
          border: 1.5px solid #e7ded4;
          border-radius: 12px;
          box-shadow: 0 10px 22px rgba(23, 24, 33, 0.09);
          overflow: hidden;
        }}
        .cs-ldr-sheet-hdr {{
          background: #171821;
          height: 20px;
          padding: 0 8px;
          display: flex;
          align-items: center;
          gap: 4px;
        }}
        .cs-dot {{ width: 5px; height: 5px; border-radius: 50%; }}
        .cs-dot.r {{ background: #ef4444; }}
        .cs-dot.y {{ background: #f59e0b; }}
        .cs-dot.g {{ background: #22c55e; }}
        .cs-sheet-tag {{
          margin-left: auto;
          color: #fdba74;
          font-size: 7.5px;
          font-weight: 800;
          letter-spacing: 0.05em;
        }}
        .cs-ldr-rows {{
          position: relative;
          padding: 7px 8px;
          display: flex;
          flex-direction: column;
          gap: 5px;
        }}
        .cs-ldr-laser {{
          position: absolute;
          left: 0;
          right: 0;
          height: 2.5px;
          background: linear-gradient(90deg, transparent, #f97316, #ea580c, transparent);
          box-shadow: 0 0 8px rgba(249, 115, 22, 0.75);
          animation: csLaserMove 1.6s ease-in-out infinite;
          z-index: 3;
        }}
        @keyframes csLaserMove {{
          0%, 100% {{ top: 4px; }}
          50% {{ top: calc(100% - 6px); }}
        }}
        .cs-srow {{
          display: flex;
          align-items: center;
          gap: 6px;
          background: #fafaf9;
          border-radius: 5px;
          padding: 3px 5px;
        }}
        .cs-spill {{ width: 12px; height: 6px; border-radius: 3px; flex-shrink: 0; }}
        .cs-spill.o {{ background: #fdba74; }}
        .cs-spill.i {{ background: #c4b5fd; }}
        .cs-spill.g {{ background: #86efac; }}
        .cs-sbar {{ height: 5px; border-radius: 3px; background: #e7e5e4; }}
        .cs-sbar.w1 {{ width: 62px; }}
        .cs-sbar.w2 {{ width: 48px; }}
        .cs-sbar.w3 {{ width: 56px; }}
        .cs-schk {{
          margin-left: auto;
          font-size: 9px;
          font-weight: 900;
          color: #16a34a;
          animation: csCheckPop 1.6s ease-in-out infinite;
        }}
        .cs-schk.c1 {{ animation-delay: 0.0s; }}
        .cs-schk.c2 {{ animation-delay: 0.3s; }}
        .cs-schk.c3 {{ animation-delay: 0.6s; }}
        .cs-schk.c4 {{ animation-delay: 0.9s; }}
        @keyframes csCheckPop {{
          0%, 100% {{ opacity: 0.35; transform: scale(0.85); }}
          50% {{ opacity: 1; transform: scale(1.2); }}
        }}
        .cs-sync-stage {{
          position: relative;
          z-index: 2;
          display: flex;
          align-items: center;
          gap: 6px;
          width: 178px;
          justify-content: space-between;
        }}
        .cs-node-box {{
          position: relative;
          width: 52px;
          height: 58px;
          border-radius: 13px;
          background: #ffffff;
          border: 1.5px solid #efe4d8;
          box-shadow: 0 8px 18px rgba(23, 24, 33, 0.08);
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          gap: 3px;
          font-size: 8px;
          font-weight: 800;
          color: #171821;
        }}
        .cs-node-box.dst {{ border-color: #bbf7d0; }}
        .cs-radar {{
          position: absolute;
          inset: -4px;
          border-radius: 15px;
          border: 1.5px solid #22c55e;
          opacity: 0;
          animation: csRadarOut 1.8s ease-out infinite;
        }}
        .cs-radar.r2 {{ animation-delay: 0.9s; }}
        @keyframes csRadarOut {{
          0% {{ transform: scale(0.92); opacity: 0.65; }}
          100% {{ transform: scale(1.25); opacity: 0; }}
        }}
        .cs-stream-track {{
          position: relative;
          flex: 1;
          height: 20px;
          display: flex;
          align-items: center;
          overflow: hidden;
        }}
        .cs-stream-line {{
          width: 100%;
          border-top: 2px dashed #fdba74;
        }}
        .cs-pkt {{
          position: absolute;
          left: -10px;
          width: 8px;
          height: 8px;
          border-radius: 50%;
          background: #ea580c;
          box-shadow: 0 0 8px rgba(234, 88, 12, 0.65);
          animation: csPktFly 1.35s cubic-bezier(0.4, 0, 0.2, 1) infinite;
        }}
        .cs-pkt.p2 {{ background: #4c4975; animation-delay: 0.45s; }}
        .cs-pkt.p3 {{ background: #16a34a; animation-delay: 0.9s; }}
        @keyframes csPktFly {{
          0% {{ left: -8px; opacity: 0; transform: scale(0.7); }}
          20% {{ opacity: 1; transform: scale(1); }}
          85% {{ opacity: 1; transform: scale(1); }}
          100% {{ left: calc(100% - 4px); opacity: 0; transform: scale(0.7); }}
        }}
        .cs-a3-card {{
          position: relative;
          z-index: 2;
          width: 148px;
          height: 98px;
          background: #ffffff;
          border: 1.5px solid #e5dcd2;
          border-radius: 12px;
          box-shadow: 0 10px 24px rgba(23, 24, 33, 0.1);
          overflow: hidden;
          display: flex;
          flex-direction: column;
        }}
        .cs-a3-shimmer {{
          position: absolute;
          inset: 0;
          background: linear-gradient(115deg, transparent 30%, rgba(251, 146, 60, 0.22) 50%, transparent 70%);
          animation: csPageSweep 1.7s ease-in-out infinite;
          z-index: 4;
          pointer-events: none;
        }}
        @keyframes csPageSweep {{
          0% {{ transform: translateX(-110%); }}
          100% {{ transform: translateX(110%); }}
        }}
        .cs-a3-top {{
          background: #1f3c68;
          height: 20px;
          padding: 0 8px;
          display: flex;
          align-items: center;
          justify-content: space-between;
          border-bottom: 2px solid #f58220;
        }}
        .cs-a3-title-bar {{ width: 58px; height: 5px; border-radius: 3px; background: rgba(255,255,255,0.85); }}
        .cs-a3-badge {{
          background: #ea580c;
          color: #ffffff;
          font-size: 7px;
          font-weight: 800;
          padding: 1.5px 5px;
          border-radius: 99px;
        }}
        .cs-a3-kpis {{
          display: grid;
          grid-template-columns: repeat(3, 1fr);
          gap: 4px;
          padding: 5px 7px 3px 7px;
        }}
        .cs-a3-kpis span {{
          height: 14px;
          border-radius: 4px;
          background: #fff7ed;
          border: 1px solid #fed7aa;
        }}
        .cs-a3-charts {{
          flex: 1;
          display: grid;
          grid-template-columns: 1.45fr 1fr;
          gap: 5px;
          padding: 2px 7px 6px 7px;
        }}
        .cs-a3-bars {{
          background: #fafaf9;
          border: 1px solid #ece6df;
          border-radius: 6px;
          padding: 4px 5px;
          display: flex;
          align-items: flex-end;
          justify-content: space-between;
          gap: 3px;
        }}
        .cs-a3-bars i {{
          display: block;
          flex: 1;
          border-radius: 2px 2px 0 0;
          background: #e86a17;
          transform-origin: bottom;
          animation: csBarPulse 1.3s ease-in-out infinite alternate;
        }}
        .cs-a3-bars i.b1 {{ height: 55%; background: #4c4975; animation-delay: 0.0s; }}
        .cs-a3-bars i.b2 {{ height: 82%; background: #e86a17; animation-delay: 0.2s; }}
        .cs-a3-bars i.b3 {{ height: 66%; background: #4c4975; animation-delay: 0.4s; }}
        .cs-a3-bars i.b4 {{ height: 95%; background: #e86a17; animation-delay: 0.6s; }}
        .cs-a3-bars i.b5 {{ height: 74%; background: #4c4975; animation-delay: 0.8s; }}
        @keyframes csBarPulse {{
          from {{ transform: scaleY(0.52); }}
          to {{ transform: scaleY(1); }}
        }}
        .cs-a3-donut {{
          background: #fafaf9;
          border: 1px solid #ece6df;
          border-radius: 6px;
          display: flex;
          align-items: center;
          justify-content: center;
        }}
        .cs-d-ring {{
          transform-origin: 18px 18px;
          animation: csSpinSlow 2.4s linear infinite;
        }}
        .cs-ldr-info {{
          flex: 1;
          min-width: 250px;
          display: flex;
          flex-direction: column;
          gap: 8px;
        }}
        .cs-ldr-title {{
          font-size: 18px;
          font-weight: 800;
          color: #171821;
          letter-spacing: -0.02em;
          line-height: 1.25;
        }}
        .cs-caption-rotator {{
          position: relative;
          height: 22px;
          overflow: hidden;
        }}
        .cs-cap-static {{
          font-size: 13px;
          font-weight: 700;
          color: #15803d;
        }}
        .cs-cap-item {{
          position: absolute;
          left: 0;
          top: 0;
          font-size: 13px;
          font-weight: 600;
          color: #57534e;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
          max-width: 100%;
          opacity: 0;
        }}
        .cs-cap-item.k1 {{ animation: csCapCycle 5.4s infinite 0s; }}
        .cs-cap-item.k2 {{ animation: csCapCycle 5.4s infinite 1.8s; }}
        .cs-cap-item.k3 {{ animation: csCapCycle 5.4s infinite 3.6s; }}
        @keyframes csCapCycle {{
          0% {{ opacity: 0; transform: translateY(8px); }}
          8%, 28% {{ opacity: 1; transform: translateY(0); }}
          36%, 100% {{ opacity: 0; transform: translateY(-8px); }}
        }}
        .cs-prog-wrap {{
          display: flex;
          align-items: center;
          gap: 12px;
          margin-top: 4px;
        }}
        .cs-prog-track {{
          flex: 1;
          height: 10px;
          background: #f3eae0;
          border-radius: 999px;
          overflow: hidden;
          position: relative;
        }}
        .cs-prog-fill {{
          height: 100%;
          width: {pct}%;
          border-radius: 999px;
          background: {bar_bg};
          background-size: 200% 100%;
          animation: csBarShimmer 1.4s linear infinite;
          transition: width 0.45s cubic-bezier(0.22, 1, 0.36, 1);
        }}
        @keyframes csBarShimmer {{
          0% {{ background-position: 200% 0; }}
          100% {{ background-position: -200% 0; }}
        }}
        .cs-prog-pct {{
          font-size: 13px;
          font-weight: 800;
          color: {pct_color};
          min-width: 40px;
          text-align: right;
          font-variant-numeric: tabular-nums;
        }}
        @media (max-width: 720px) {{
          .cs-step-lbl {{ display: none; }}
          .cs-ldr-visual {{ margin: 0 auto; }}
        }}
        </style>
        <div class="cs-ldr-card">
          <div class="cs-ldr-top">
            <span class="cs-ldr-eyebrow"><span class="cs-ldr-pulse"></span>{step_badge_lbl}</span>
            <span class="cs-ldr-school">🏫 {self.school_name}</span>
          </div>
          <div class="cs-stepper-row">
            {stepper_html}
          </div>
          <div class="cs-ldr-body">
            {scene_html}
            <div class="cs-ldr-info">
              <div class="cs-ldr-title">{heading}</div>
              {caption_block}
              <div class="cs-prog-wrap">
                <div class="cs-prog-track"><div class="cs-prog-fill"></div></div>
                <span class="cs-prog-pct">{pct}%</span>
              </div>
            </div>
          </div>
        </div>
        """
        return _compact_html(raw)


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
    <div class="orb-wrap" id="orbWrap">
      <div class="orb-inner-ring"></div>
      <svg class="orb-dashed-svg" viewBox="0 0 260 260">
        <circle cx="130" cy="130" r="124" fill="none" stroke="#ea580c" stroke-opacity="0.32" stroke-width="1.6" stroke-dasharray="6 6" />
      </svg>
      <div class="orbit-dot-track">
        <div class="orbit-dot"></div>
      </div>
    </div>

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
