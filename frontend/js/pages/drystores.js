/* 渥堆发酵仓 · 出堆干仓
 * 甲边单轨：干仓页只认终点已达集合；未达终点出堆在服务端硬拒，
 * 页面再前置一道终点灯，拒因同时挂 flash 与列表角标。 */
(function () {
  const api = "/api/drystores";
  const title = "出堆干仓";

  function esc(v) {
    return String(v ?? "").replace(/[&<>"']/g, (s) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[s]));
  }

  async function loadLights() {
    const data = await TP.get("/api/judges/endpoint-light");
    const map = {};
    (data.items || []).forEach((it) => { map[it.pile_no] = it; });
    return map;
  }

  function renderStoreTable(rows, lights, eligible) {
    const el = document.getElementById("data-table");
    if (!rows || !rows.length) { el.innerHTML = '<p class="muted">暂无数据</p>'; return; }
    const cols = ["id", "store_no", "pile_no", "days", "status", "note", "gate"];
    const head = "<table><thead><tr>" + cols.map((k) => `<th>${k === "gate" ? "终点闸" : k}</th>`).join("") + "</tr></thead><tbody>";
    const body = rows.map((r) => {
      const light = lights[r.pile_no];
      const reached = !!light && light.can_dry_store;
      const inTrack = eligible.includes(r.pile_no);
      let gateCell;
      if (r.status === "已干仓") {
        gateCell = reached
          ? '<span class="chip ok">已达·在轨</span>'
          : '<span class="chip warn">账实不符：未达却已干仓</span>';
      } else if (reached || inTrack) {
        gateCell = '<span class="chip ok">终点已达可出堆</span>';
      } else {
        const reason = (light && light.reason) || "发酵未达终点禁出堆干仓";
        gateCell = `<span class="chip warn" title="${esc(reason)}">拒因·${esc(reason)}</span>`;
      }
      return "<tr>" + ["id", "store_no", "pile_no", "days", "status", "note"]
        .map((k) => `<td>${esc(r[k])}</td>`).join("") + `<td>${gateCell}</td>` + "</tr>";
    }).join("");
    el.innerHTML = head + body + "</tbody></table>";
  }

  async function refresh() {
    const [rows, eligibleData, lights] = await Promise.all([
      TP.get(api),
      TP.get(api + "/eligible"),
      loadLights(),
    ]);
    const eligible = eligibleData.eligible_pile_nos || [];
    renderStoreTable(rows.items || [], lights, eligible);
    const trackEl = document.getElementById("eligible-box");
    if (trackEl) {
      trackEl.textContent = "终点已达可出堆集合（干仓页唯一读轨）：" +
        (eligible.length ? eligible.join("、") : "（空）");
    }
    const sum = await TP.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
  }

  function bind() {
    TP.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => TP.flash(e, true));
    document.getElementById("action-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { body[k] = v; });
        // 页面前置终点灯：未达直接拦，不去撞写口；服务端硬闸是最终防线
        if (body.status === "已干仓" && body.pile_no) {
          const light = await TP.get("/api/judges/endpoint-light?pile_no=" + encodeURIComponent(body.pile_no.trim()));
          if (!light.can_dry_store) {
            TP.flash("拒回：" + (light.reason || "发酵未达终点禁出堆干仓"), true);
            await refresh();
            return;
          }
        }
        await TP.post(api, body);
        TP.flash(title + "已写入", false);
        e.target.reset();
        await refresh();
      } catch (ex) {
        // 服务端硬拒（含并发占用）：拒因上 flash，列表角标同步刷新
        TP.flash(ex, true);
        await refresh().catch(() => {});
      }
    };
    document.getElementById("btn-cross").onclick = async () => {
      try {
        const pile = document.getElementById("cross-pile").value.trim();
        const out = await TP.get("/api/gate/snapshot?pile_no=" + encodeURIComponent(pile));
        document.getElementById("cross-out").textContent = JSON.stringify(out, null, 2);
        const readyBox = document.getElementById("readiness-box");
        if (readyBox) TP.renderReadiness(readyBox, out.readiness);
      } catch (ex) {
        TP.flash(ex, true);
      }
    };
  }
  function start() {
    bind();
    setTimeout(async () => {
      try {
        await TP.boot(title);
        await refresh();
      } catch (e) {
        TP.flash(e, true);
      }
    }, 50);
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
