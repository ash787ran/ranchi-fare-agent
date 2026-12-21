import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX_PATH = ROOT / "index.html"
CSS_PATH = ROOT / "web" / "styles" / "boarding-pass.css"


def sync_hero_script() -> str:
    return """<script id="bp-hero-sync">
(function () {
  function getBudgetNumber() {
    var el = document.querySelector('input[id*="budget" i], input[name*="budget" i], input[placeholder*="budget" i]');
    if (!el) {
      var nums = Array.from(document.querySelectorAll('input[type="number"]'));
      el = nums.find(function (n) { return Number(n.value) >= 100; }) || null;
    }
    if (!el || !el.value) return 5400;
    var val = Number(el.value);
    return (!Number.isNaN(val) && val >= 100) ? Math.round(val) : 5400;
  }

  function parseCadNumber(text) {
    var m = (text || "").match(/CA\\$\\s*([0-9,]+)/);
    if (!m) return null;
    var n = Number(m[1].replace(/,/g, ""));
    return Number.isNaN(n) ? null : Math.round(n);
  }

  function extractVerdict() {
    var nodes = Array.from(document.querySelectorAll("h1, h2, h3, h4, div, span, p"));
    var label = nodes.find(function (n) {
      return n.children.length === 0 && /^agent verdict$/i.test((n.textContent || "").trim());
    });
    if (label && label.parentElement) {
      var m = label.parentElement.innerText.match(/\\b(HOLD & VERIFY|BUY|HOLD|WAIT)\\b/);
      if (m) return m[1];
    }
    var tail = (document.body ? document.body.innerText : "").split("Run AI Check on My Dates").pop() || "";
    var m2 = tail.match(/\\b(HOLD & VERIFY|BUY|HOLD|WAIT)\\b/);
    return m2 ? m2[1] : "READY";
  }

  function extractGate() {
    var txt = document.body ? document.body.innerText : "";
    var m = txt.match(/\\(Gate:\\s*([A-Z_]+)\\)/);
    return m ? m[1] : "LIVE";
  }

  function extractTopPickAndFare() {
    var txt = document.body ? document.body.innerText : "";
    var hubMatch = txt.match(/Top Pick\\s+([A-Z]{3})\\s*\\(([^)]+)\\)/i);
    var fareMatch = txt.match(/Effective Cost \\(Bags Incl\\.\\)\\s*CA\\$([0-9,]+)/i);
    return {
      pick: hubMatch ? (hubMatch[1] + " · " + hubMatch[2]) : "CCU · CCU-I1D1",
      fare: fareMatch ? Number(fareMatch[1].replace(/,/g, "")) : null
    };
  }

  function renderBoardingPassSync() {
    var ticket = document.getElementById("bpHeroTicket");
    if (!ticket) return;

    var budget = getBudgetNumber();
    var verdict = extractVerdict();
    var gate = extractGate();
    var info = extractTopPickAndFare();

    ticket.setAttribute("data-verdict", verdict);
    ticket.setAttribute("data-gate", gate);

    var stampEl = document.getElementById("bpVerdictStamp");
    if (stampEl && stampEl.textContent !== verdict) stampEl.textContent = verdict;

    var gateEl = document.getElementById("bpGatePill");
    if (gateEl) {
      var gText = "GATE: " + gate;
      if (gateEl.textContent !== gText) gateEl.textContent = gText;
    }

    var pickEl = document.getElementById("bpPickPill");
    if (pickEl) {
      var pText = "PICK: " + info.pick;
      if (pickEl.textContent !== pText) pickEl.textContent = pText;
    }

    var fareEl = document.getElementById("bpFareAmount");
    var deltaEl = document.getElementById("bpTargetDelta");
    if (fareEl && info.fare !== null) {
      var formattedFare = "CA$" + Math.round(info.fare).toLocaleString();
      if (fareEl.textContent !== formattedFare) fareEl.textContent = formattedFare;

      if (deltaEl) {
        var diff = Math.round(info.fare) - budget;
        var deltaText = diff <= 0
          ? ("CA$" + Math.abs(diff).toLocaleString() + " UNDER CA$" + budget.toLocaleString() + " TARGET")
          : ("+CA$" + diff.toLocaleString() + " OVER CA$" + budget.toLocaleString() + " TARGET");
        if (deltaEl.textContent !== deltaText) deltaEl.textContent = deltaText;
      }
    } else if (deltaEl) {
      var baseDelta = "TARGET BUDGET: CA$" + budget.toLocaleString();
      if (deltaEl.textContent !== baseDelta) deltaEl.textContent = baseDelta;
    }
  }

  document.addEventListener("input", renderBoardingPassSync, true);
  document.addEventListener("change", renderBoardingPassSync, true);
  window.addEventListener("load", renderBoardingPassSync);
  setTimeout(renderBoardingPassSync, 250);
  setInterval(renderBoardingPassSync, 2000);
})();
</script>"""


def build_hero_block() -> str:
    return """<div class="bp-wrap" id="bpHeroContainer">
  <section id="bpHeroTicket" class="bp-ticket" data-verdict="READY" data-gate="LIVE">
    <div class="bp-main-stub">
      <div class="bp-eyebrow">
        <span class="bp-live-tag"><span class="bp-live-dot"></span> Boarding Pass · YYZ &rarr; IXR</span>
        <span>Split-Hub Decision Sheet</span>
      </div>
      <h1 class="bp-route-line">
        YYZ <span class="bp-route-arrow">&rarr;</span> DEL / CCU / BLR <span class="bp-route-arrow">&rarr;</span> IXR
      </h1>
      <p class="bp-subline">
        Google Flights and Expedia show raw fares and leave layover risk and family bag totals to you. This sheet pairs international hubs with domestic IXR legs, factors checked baggage, scores transfer buffers, and flags <strong>DATA_DRIFT</strong>.
      </p>
      <div class="bp-meta-strip">
        <span class="bp-pill" id="bpPickPill">PICK: CCU &middot; CCU-I1D1</span>
        <span class="bp-pill" id="bpGatePill">GATE: LIVE</span>
        <span class="bp-pill">PAX: 2 ADT + 1 CHD</span>
      </div>
    </div>
    <div class="bp-price-stub">
      <div class="bp-verdict-row">
        <span class="bp-eyebrow" style="margin:0;">Verdict</span>
        <span id="bpVerdictStamp" class="bp-stamp">READY</span>
      </div>
      <div>
        <div class="bp-fare-big" id="bpFareAmount">CA$5,847</div>
        <div class="bp-fare-sub">ALL-IN ESTIMATE &middot; BAGS INCL.</div>
      </div>
      <div class="bp-delta" id="bpTargetDelta">TARGET BUDGET: CA$5,400</div>
    </div>
  </section>

  <div class="bp-why-not-ota" aria-label="Why this goes beyond standard travel sites">
    <div class="bp-edge" data-accent="yellow">
      <div class="bp-edge-k">Beyond OTAs &middot; 01</div>
      <div class="bp-edge-v">Pairs YYZ&rarr;DEL/CCU/BLR + IXR legs that single-PNR search hides.</div>
    </div>
    <div class="bp-edge" data-accent="teal">
      <div class="bp-edge-k">Beyond OTAs &middot; 02</div>
      <div class="bp-edge-v">All-in CAD bag math upfront so checkout fees don&rsquo;t surprise you.</div>
    </div>
    <div class="bp-edge" data-accent="amber">
      <div class="bp-edge-k">Beyond OTAs &middot; 03</div>
      <div class="bp-edge-v">Outbound/return buffer scoring + DATA_DRIFT baseline guard.</div>
    </div>
    <div class="bp-edge" data-accent="red">
      <div class="bp-edge-k">Beyond OTAs &middot; 04</div>
      <div class="bp-edge-v">Ready-to-send brief for consolidator, VFR &amp; NDC quoting.</div>
    </div>
  </div>
</div>"""


def main() -> None:
    stamp = datetime.now(timezone.utc).strftime("v%Y.%m.%d-%H%M")
    html = INDEX_PATH.read_text(encoding="utf-8")
    css = CSS_PATH.read_text(encoding="utf-8")

    style_block = f'<style id="bp-boarding-pass-style">\n{css}\n</style>'
    if 'id="bp-boarding-pass-style"' in html:
        html = re.sub(r'<style id="bp-boarding-pass-style">.*?</style>', lambda _: style_block, html, flags=re.S)
    else:
        html = html.replace("</head>", style_block + "\n</head>", 1)

    hero_block = build_hero_block()
    if 'id="bpHeroContainer"' in html:
        html = re.sub(r'<div class="bp-wrap" id="bpHeroContainer">.*?</div>\s*</div>', lambda _: hero_block, html, flags=re.S)
    else:
        html = re.sub(r'(<body[^>]*>)', lambda m: m.group(1) + "\n" + hero_block, html, count=1)

    script_block = sync_hero_script()
    if 'id="bp-hero-sync"' in html:
        html = re.sub(r'<script id="bp-hero-sync">.*?</script>', lambda _: script_block, html, flags=re.S)
    else:
        html = html.replace("</body>", script_block + "\n</body>", 1)

    html, n_ver = re.subn(r'UI\s+v\d{4}\.\d{2}\.\d{2}-\d{4}', lambda _, s=stamp: f'UI {s}', html)

    INDEX_PATH.write_text(html, encoding="utf-8")
    print(f"Built UI {stamp} ({n_ver} version tag(s) updated) from web/styles/boarding-pass.css")


if __name__ == "__main__":
    main()
