/* Dharti operator app. Works offline: every action is saved on the phone first and sent in order
   when the network returns. The server repeats nothing it already has, so a replay is safe. */
(() => {
  "use strict";

  const $app = document.getElementById("app");
  const LS = {
    get: (k, d) => { try { const v = localStorage.getItem("dharti." + k); return v ? JSON.parse(v) : d; } catch { return d; } },
    set: (k, v) => { try { localStorage.setItem("dharti." + k, JSON.stringify(v)); } catch (e) { toast("फ़ोन में जगह कम है", true); } },
    del: (k) => localStorage.removeItem("dharti." + k),
  };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const num = (v) => { const n = parseFloat(String(v).replace(",", ".")); return Number.isFinite(n) ? n : null; };
  const fmt = (n, d = 1) => (n ?? 0).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
  const money = (n) => "₹" + Math.round(n || 0).toLocaleString("en-IN");
  const uid = () => (crypto.randomUUID ? crypto.randomUUID() : Date.now().toString(36) + Math.random().toString(36).slice(2));
  const UNIT = { hour: "घंटे", acre: "एकड़", day: "दिन" };
  const IDLE_REASONS = ["गीली मिट्टी में फँसा", "किसान ने रोका", "रास्ता / गाड़ी नहीं पहुँची", "अन्य"];

  /* English for every Hindi phrase on screen. The app is written in Hindi; in English mode each render is
     passed through this table (longest phrase first), so a new Hindi string never breaks, it just stays Hindi. */
  const EN = {
    "गीली मिट्टी में फँसा": "Stuck in wet soil", "किसान ने रोका": "Farmer stopped it", "रास्ता / गाड़ी नहीं पहुँची": "Road / vehicle didn't reach", "अन्य": "Other",
    "रुका हुआ है, दोबारा चलने पर दबाएं": "Stopped. Press again when running", "मशीन रुकी / फँसी? यहाँ दबाएं": "Machine stopped or stuck? Press here",
    "कोड किसान के फ़ोन पर भेजा": "Code sent to the farmer's phone", "कोड नहीं गया, हस्ताक्षर करवाएं": "Code not sent, take a signature",
    "ऑफ़लाइन हैं: कोड नहीं जा सकता, किसान से हस्ताक्षर करवाएं।": "Offline: the code can't be sent, take the farmer's signature.",
    "रुका हुआ समय बिल में नहीं जुड़ता, जब तक मालिक तय न करे।": "Stopped time is not billed unless the owner decides.",
    "मैकेनिक और इंतज़ार कर रहे किसानों को तुरंत संदेश जाएगा।": "The mechanic and waiting farmers are told straight away.",
    "कोड लिखें या किसान से हस्ताक्षर करवाएं": "Enter the code or take the farmer's signature",
    "बिल ऑफ़िस से किसान के फ़ोन पर जाएगा।": "The office sends the bill to the farmer's phone.",
    "बिल UPI के साथ किसान के फ़ोन पर भेज दिया गया।": "The bill, with the UPI ID, has been sent to the farmer's phone.", "बिल गया": "Billed",
    "ऑफ़िस से काम मिलते ही यहाँ दिखेगा।": "Jobs from the office show up here.",
    "या किसान यहाँ हस्ताक्षर करें": "or the farmer signs here", "फिर से नापें": "Measure again", "नापना शुरू": "Start measuring",
    "से कम है। फिर भी आगे बढ़ें?": "is lower than the last reading. Go ahead anyway?",
    "ट्रैक्टर का घंटा मीटर (अभी)": "Tractor hour meter (now)", "या उससे ज़्यादा होना चाहिए": "or more",
    "तैयार खेत की फ़ोटो (ज़रूरी)": "Photo of the finished field (required)", "कम से कम 3 कोनों पर चलें": "Walk at least 3 corners",
    "किसान सहमत, काम बंद करें": "Farmer agrees, close the job", "किसान के फ़ोन पर आया कोड": "Code on the farmer's phone",
    "फिर भेजें": "Send again", "कोड भेजें": "Send code", "तैयार खेत की फ़ोटो लें": "Take a photo of the finished field",
    "खेती की मशीन किराये पर GST नहीं लगता।": "No GST on hiring farm machinery.", "कितने एकड़ हुए, लिखें": "Enter the acres done",
    "काम शुरू करने से पहले": "Before you start", "पुष्टि बाकी": "To confirm", "चालू": "Running", "रुका समय (नहीं जुड़ा)": "Stopped time (not billed)",
    "काम पूरा, बिल दिखाएं": "Work done, show the bill", "खेत की सीमा पर चलें": "Walk the field boundary",
    "जैसे: बेल्ट टूट गया": "e.g. belt snapped", "कितना खेत हुआ (एकड़)": "Area done (acres)", "फ़ोन में जगह कम है": "Phone storage is full",
    "किसान ने बताया था": "Farmer said", "मीटर की फ़ोटो (अब)": "Meter photo (now)", "अभी कोई काम नहीं": "No jobs right now",
    "काम खत्म होने पर": "When the work is done", "किसान को दिखाएं": "Show the farmer", "क्या हुआ, लिखें": "Write what happened",
    "फ़ोटो नहीं खुली": "Photo didn't open", "ऑफ़िस को खबर दी": "Office told", "नेटवर्क नहीं है": "No network",
    "घंटा मीटर लिखें": "Enter the hour meter", "पर्ची की फ़ोटो": "Receipt photo", "किसान की सहमति": "Farmer's agreement",
    "काम शुरू करें": "Start the job", "सूची पर लौटें": "Back to the list", "घंटा मीटर (अब)": "Hour meter (now)",
    "मीटर की फ़ोटो": "Meter photo", "रास्ता देखें": "Directions", "पिछली रीडिंग": "Last reading", "यही एकड़ लें": "Use these acres",
    "काम बंद हुआ": "Job closed", "खेत की सीमा": "Field boundary", "कौन सी मशीन": "Which machine", "भेज रहे हैं…": "Sending…",
    "धरती ऑपरेटर": "Dharti operator", "इस फ़ोन में GPS नहीं है": "This phone has no GPS", "काम के चरण": "Job steps",
    "लीटर लिखें": "Enter litres", "से ज़्यादा": "or more", "ताज़ा करें": "Refresh", "प्रति लीटर": "per litre", "डीज़ल दर्ज": "Diesel saved",
    "घंटा मीटर": "Hour meter", "आज के काम": "My jobs", "शुरू मीटर": "Start meter", "डीज़ल भरा": "Diesel filled", "मशीन खराब": "Machine broke down",
    "काम पूरा": "Job done", "काम शुरू": "Job started", "क्या हुआ": "What happened", "वैकल्पिक": "optional", "कॉल करें": "Call",
    "रहने दें": "Cancel", "मिटाएं": "Clear", "रुकावट": "Stoppage", "रुकें": "Stop", "भेजें": "Send", "बताया": "Told", "बिंदु": "points",
    "‹ सूची": "‹ List", "सूची": "List", "वापस": "Back", "घंटे": "hours", "लीटर": "Litres", "बाकी": "pending", "ऑनलाइन": "Online", "ऑफ़लाइन": "Offline",
    "मीटर": "Meter", "एकड़": "acres", "पूरा": "Done", "कारण": "Reason", "मि.": "min", "सेव": "Save", "कुल": "Total", "दिन": "days",
    "दर": "Rate", "ए.": "ac", "शुरू": "Start", "खेत में": "In field", "पुष्टि": "Confirm",
    "काम स्वीकार करें": "Accept the job", "स्वीकार किया": "Accepted", "नया काम": "New job", "काम स्वीकार हुआ, ऑफ़िस को पता चल गया": "Accepted. The office can see it.",
    "स्वीकार करने के बाद मीटर लिखकर काम शुरू करें।": "After accepting, enter the meter and start the job.",
  };
  const EN_KEYS = Object.keys(EN).sort((a, b) => b.length - a.length);
  const EN_RE = new RegExp(EN_KEYS.map((k) => k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|"), "g");
  let lang = (() => { try { return localStorage.getItem("dharti.lang") || $app.dataset.lang || "hi"; } catch { return $app.dataset.lang || "hi"; } })();
  const tr = (s) => (lang === "en" && s ? String(s).replace(EN_RE, (m) => EN[m]) : s);
  function localize(root) {
    document.documentElement.lang = lang;
    if (lang !== "en") return;
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) if (/[\u0900-\u097F]/.test(n.nodeValue)) n.nodeValue = tr(n.nodeValue);
    root.querySelectorAll("[placeholder],[aria-label]").forEach((el) => {
      for (const a of ["placeholder", "aria-label"]) if (el.hasAttribute(a)) el.setAttribute(a, tr(el.getAttribute(a)));
    });
  }
  const svc = (j) => (lang === "en" ? j.service : j.service_hi);
  const told = (j) => (lang === "en" ? (j.told_en || j.told) : j.told);

  const state = {
    operator: $app.dataset.operator || "",
    jobs: LS.get("jobs", []),
    queue: LS.get("queue", []),
    view: "list",
    jobId: null,
    online: navigator.onLine,
    syncing: false,
    walk: null,
  };

  /* ---------------------------------------------------------------- server */
  async function rpc(path, params = {}) {
    let res;
    try {
      res = await fetch(path, {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jsonrpc: "2.0", method: "call", params }),
      });
    } catch (e) {
      const err = new Error("offline"); err.offline = true; throw err;
    }
    if (res.redirected && res.url.includes("/web/login")) { location.href = "/web/login?redirect=/dharti/app"; throw new Error("login"); }
    if (!res.ok) { const err = new Error("HTTP " + res.status); err.offline = res.status >= 500; throw err; }
    const data = await res.json();
    if (data.error) {
      const msg = data.error.data?.message || data.error.message || "Error";
      if (/Session expired|SessionExpired/i.test(msg)) { location.href = "/web/login?redirect=/dharti/app"; }
      throw new Error(msg);
    }
    return data.result;
  }

  async function loadJobs() {
    try {
      const r = await rpc("/dharti/api/jobs");
      state.operator = r.operator;
      // keep the phone's own unsent changes on top of what the server knows
      state.jobs = r.jobs.map((j) => Object.assign(j, pendingPatch(j.id)));
      LS.set("jobs", state.jobs);
      state.online = true;
    } catch (e) {
      if (!e.offline) toast(e.message, true);
      state.online = false;
    }
    render();
  }

  function pendingPatch(jobId) {
    const patch = {};
    for (const a of state.queue.filter((q) => q.jobId === jobId)) Object.assign(patch, a.patch || {});
    return patch;
  }

  function enqueue(jobId, path, params, patch) {
    const job = getJob(jobId);
    if (job && patch) Object.assign(job, patch);
    state.queue.push({ id: uid(), jobId, path, params, patch, at: Date.now() });
    LS.set("queue", state.queue);
    LS.set("jobs", state.jobs);
    render();
    flush();
  }

  async function flush() {
    if (state.syncing || !state.queue.length) return;
    state.syncing = true; renderSync();
    let changed = false;
    while (state.queue.length) {
      const a = state.queue[0];
      try {
        const result = await rpc(a.path, a.params);
        state.queue.shift();
        LS.set("queue", state.queue);
        if (result && result.id) { replaceJob(result); changed = true; }
        state.online = true;
      } catch (e) {
        if (e.offline) { state.online = false; break; }
        // the server refused it: drop it and show why, then reload the real state
        state.queue.shift();
        LS.set("queue", state.queue);
        toast(e.message, true);
        await loadJobs();
      }
    }
    state.syncing = false;
    if (changed) render(); else renderSync();
  }

  function replaceJob(j) {
    const i = state.jobs.findIndex((x) => x.id === j.id);
    const merged = Object.assign(j, pendingPatch(j.id));
    if (i >= 0) state.jobs[i] = merged; else state.jobs.push(merged);
    LS.set("jobs", state.jobs);
  }
  const getJob = (id) => state.jobs.find((j) => j.id === id);

  /* ---------------------------------------------------------------- helpers */
  let toastTimer;
  function toast(text, bad = false) {
    let el = document.querySelector(".toast");
    if (!el) { el = document.createElement("div"); el.className = "toast"; el.setAttribute("role", "status"); document.body.appendChild(el); }
    el.textContent = tr(text); el.classList.toggle("bad", bad);
    requestAnimationFrame(() => el.classList.add("show"));
    clearTimeout(toastTimer); toastTimer = setTimeout(() => el.classList.remove("show"), 3600);
  }

  function compress(file, max = 1280, quality = 0.72) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => {
        const s = Math.min(1, max / Math.max(img.width, img.height));
        const c = document.createElement("canvas");
        c.width = Math.round(img.width * s); c.height = Math.round(img.height * s);
        c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(img.src);
        resolve(c.toDataURL("image/jpeg", quality));
      };
      img.onerror = reject;
      img.src = URL.createObjectURL(file);
    });
  }

  const draft = (id) => LS.get("draft." + id, {});
  const saveDraft = (id, d) => LS.set("draft." + id, d);

  function idleMinutes(d) {
    let ms = d.idleMs || 0;
    if (d.idleSince) ms += Date.now() - d.idleSince;
    return Math.round(ms / 60000);
  }

  function computeBill(job, d) {
    const idle = job.ended ? job.idle : idleMinutes(d);
    let qty = 0;
    if (job.unit === "hour") {
      const end = job.ended ? job.meter_end : num(d.meterEnd);
      if (end != null && end >= job.meter_start) qty = Math.max(end - job.meter_start - (idle || 0) / 60, 0);
    } else if (job.unit === "acre") {
      qty = job.ended ? job.area_done : num(d.area) || 0;
    }
    qty = Math.round(qty * 100) / 100;
    return { qty, amount: Math.round(qty * job.rate * 100) / 100, idle };
  }

  /* GPS boundary: equirectangular projection around the first point, shoelace area */
  function polygonAcres(pts) {
    if (pts.length < 3) return 0;
    const R = 6371008.8, lat0 = (pts[0].lat * Math.PI) / 180;
    const xy = pts.map((p) => [((p.lon * Math.PI) / 180) * R * Math.cos(lat0), ((p.lat * Math.PI) / 180) * R]);
    let a = 0;
    for (let i = 0; i < xy.length; i++) { const [x1, y1] = xy[i], [x2, y2] = xy[(i + 1) % xy.length]; a += x1 * y2 - x2 * y1; }
    return Math.abs(a / 2) / 4046.8564224;
  }
  function metersBetween(a, b) {
    const R = 6371008.8, dLat = ((b.lat - a.lat) * Math.PI) / 180, dLon = ((b.lon - a.lon) * Math.PI) / 180;
    const x = Math.sin(dLat / 2) ** 2 + Math.cos((a.lat * Math.PI) / 180) * Math.cos((b.lat * Math.PI) / 180) * Math.sin(dLon / 2) ** 2;
    return 2 * R * Math.asin(Math.sqrt(x));
  }
  function walkSvg(pts) {
    if (pts.length < 2) return `<svg viewBox="0 0 100 50" aria-hidden="true"></svg>`;
    const lats = pts.map((p) => p.lat), lons = pts.map((p) => p.lon);
    const minLa = Math.min(...lats), maxLa = Math.max(...lats), minLo = Math.min(...lons), maxLo = Math.max(...lons);
    const w = maxLo - minLo || 1e-6, h = maxLa - minLa || 1e-6, s = Math.min(90 / w, 40 / h);
    const pt = (p) => `${(5 + (p.lon - minLo) * s).toFixed(2)},${(45 - (p.lat - minLa) * s).toFixed(2)}`;
    return `<svg viewBox="0 0 100 50" aria-label="खेत की सीमा"><polygon points="${pts.map(pt).join(" ")}" fill="rgba(46,94,78,.18)" stroke="#2E5E4E" stroke-width=".8" stroke-linejoin="round"/></svg>`;
  }

  /* ---------------------------------------------------------------- render */
  function renderSync() {
    const el = document.querySelector(".sync");
    if (!el) return;
    const n = state.queue.length;
    el.className = "sync" + (state.syncing ? " busy" : state.online ? "" : " off");
    el.innerHTML = `<i></i>${tr(state.syncing ? "भेज रहे हैं…" : state.online ? (n ? n + " बाकी" : "ऑनलाइन") : "ऑफ़लाइन" + (n ? " · " + n + " बाकी" : ""))}`;
  }

  function topBar(back) {
    return `<header class="top">
      ${back ? `<button class="back" data-act="home" aria-label="वापस">‹ सूची</button>` : `<div class="who"><small>धरती ऑपरेटर</small><strong>${esc(state.operator)}</strong></div>`}
      <span class="top-r"><span class="sync"></span>
        <span class="lang" role="group" aria-label="Language">
          <button data-act="lang" data-lang="en" class="${lang === "en" ? "on" : ""}">EN</button><button data-act="lang" data-lang="hi" class="${lang === "hi" ? "on" : ""}">हिं</button>
        </span></span></header>`;
  }

  function render() {
    if (state.view === "job" && getJob(state.jobId)) renderJob(getJob(state.jobId));
    else { state.view = "list"; renderList(); }
    localize($app);
    renderSync();
  }

  function renderList() {
    const today = new Date().toLocaleDateString(lang === "en" ? "en-IN" : "hi-IN", { weekday: "long", day: "numeric", month: "long" });
    const order = { in_progress: 0, scheduled: 1, done: 2 };
    const jobs = [...state.jobs].sort((a, b) => (order[a.state] - order[b.state]) || a.start_iso.localeCompare(b.start_iso));
    const tag = (j) => j.state === "in_progress" ? `<span class="tag live">${j.ended ? "पुष्टि बाकी" : "चालू"}</span>`
      : j.state === "done" ? `<span class="tag done">पूरा</span>`
      : j.state === "billed" ? `<span class="tag done">बिल गया</span>`
      : !j.accepted ? `<span class="tag new">नया काम</span>` : `<span class="tag">${esc(j.date)}</span>`;
    $app.innerHTML = `${topBar(false)}
      <main class="page">
        <div class="day-head"><h1>आज के काम</h1><span>${esc(today)}</span></div>
        ${jobs.length ? `<ul class="ledger-list">${jobs.map((j) => `
          <li><button class="job-row" data-open="${j.id}">
            <span class="time">${esc(j.start)}<small>${esc(j.date)}</small></span>
            <span class="what"><strong>${esc(j.farmer)}</strong><span>${esc(svc(j))} · ${esc(j.village)} · ${esc(told(j))}</span></span>
            ${tag(j)}
          </button></li>`).join("")}</ul>`
        : `<div class="empty"><h1>अभी कोई काम नहीं</h1><p>ऑफ़िस से काम मिलते ही यहाँ दिखेगा।</p></div>`}
      </main>
      <div class="dock"><div class="inner"><button class="btn ghost" data-act="refresh">ताज़ा करें</button></div></div>`;
  }

  function header(j) {
    const maps = j.lat && j.lon ? `https://www.google.com/maps/dir/?api=1&destination=${j.lat},${j.lon}` : null;
    return `<section class="job-head">
      <h1>${esc(j.farmer)}</h1>
      <div class="meta">
        <span><b>${esc(svc(j))}</b></span>
        <span>${esc(j.village)} · ${esc(j.field)}</span>
        <span>बताया: <b class="mono">${esc(told(j))}</b> = <b class="mono">${fmt(j.acres, 2)}</b> एकड़</span>
        <span>${esc(j.machines.map((m) => m.name).join(" + "))}</span>
      </div>
      <div class="meta">
        ${j.phone ? `<a class="call" href="tel:${esc(j.phone)}">कॉल करें</a>` : ""}
        ${maps ? `<a class="call" href="${maps}" target="_blank" rel="noopener">रास्ता देखें</a>` : ""}
      </div>
      ${j.note ? `<p class="muted" style="margin:8px 0 0;font-size:15px">“${esc(j.note)}”</p>` : ""}
    </section>`;
  }

  function steps(j) {
    const i = j.state === "scheduled" ? 0 : j.state === "in_progress" && !j.ended ? 1 : j.state === "in_progress" ? 3 : 4;
    const names = ["शुरू", "खेत में", "पूरा", "पुष्टि"];
    return `<nav class="steps" aria-label="काम के चरण">${names.map((n, k) => {
      const cls = k < i ? "done" : k === i ? "on" : "";
      return `<span class="${cls}">${k + 1}. ${n}</span>`;
    }).join("")}</nav>`;
  }

  function photoSlot(key, label, value) {
    return `<label class="photo ${value ? "has" : ""}">
      <span class="thumb" style="${value ? `background-image:url(${value})` : ""}">${value ? "" : "+"}</span>
      <span>${esc(label)}</span>
      <input type="file" accept="image/*" capture="environment" data-photo="${key}">
    </label>`;
  }

  function renderJob(j) {
    const d = draft(j.id);
    let body = "", dock = "";
    if (j.state === "scheduled") {
      const lastHours = Math.max(0, ...j.machines.map((m) => m.hours || 0));
      body = `<section class="section"><h2>काम शुरू करने से पहले</h2>
        <div class="field"><label for="ms">ट्रैक्टर का घंटा मीटर (अभी)</label>
          <input id="ms" inputmode="decimal" data-d="meterStart" value="${esc(d.meterStart ?? "")}" placeholder="${fmt(lastHours)}">
          <div class="hint">पिछली रीडिंग: <span class="mono">${fmt(lastHours)}</span></div></div>
        <div class="field">${photoSlot("meterStartPhoto", "मीटर की फ़ोटो", d.meterStartPhoto)}</div></section>`;
      dock = j.accepted ? `<button class="btn" data-act="start">काम शुरू करें</button>`
        : `<button class="btn" data-act="accept">काम स्वीकार करें</button>`;
      if (!j.accepted) body = `<section class="section"><p class="hint" style="margin:0">स्वीकार करने के बाद मीटर लिखकर काम शुरू करें।</p></section>` + body;
    } else if (j.state === "in_progress" && !j.ended) {
      const idle = idleMinutes(d), running = !!d.idleSince;
      const pts = state.walk?.jobId === j.id ? state.walk.points : d.walkPoints || [];
      const acresGps = polygonAcres(pts);
      body = `<section class="clock"><span class="big mono" data-clock>${elapsed(j)}</span><span class="muted">शुरू मीटर <span class="mono">${fmt(j.meter_start)}</span></span></section>
        <section class="section"><h2>रुकावट</h2>
          <button class="toggle-idle ${running ? "on" : ""}" data-act="idle">
            <span>${running ? "रुका हुआ है, दोबारा चलने पर दबाएं" : "मशीन रुकी / फँसी? यहाँ दबाएं"}</span>
            <span class="mono">${idle} मि.</span></button>
          ${idle || running ? `<div class="field" style="margin-top:10px"><label for="ir">कारण</label>
            <select id="ir" data-d="idleReason">${IDLE_REASONS.map((r) => `<option ${d.idleReason === r ? "selected" : ""}>${r}</option>`).join("")}</select>
            <div class="hint">रुका हुआ समय बिल में नहीं जुड़ता, जब तक मालिक तय न करे।</div></div>` : ""}
        </section>
        <section class="section"><h2>काम खत्म होने पर</h2>
          <div class="field"><label for="me">घंटा मीटर (अब)</label>
            <input id="me" inputmode="decimal" data-d="meterEnd" value="${esc(d.meterEnd ?? "")}" placeholder="${fmt(j.meter_start)} से ज़्यादा"></div>
          <div class="field"><label for="ar">कितना खेत हुआ (एकड़)${j.unit === "acre" ? "" : " · वैकल्पिक"}</label>
            <input id="ar" inputmode="decimal" data-d="area" value="${esc(d.area ?? "")}" placeholder="${fmt(j.acres, 2)}">
            <div class="hint">किसान ने बताया था <span class="mono">${fmt(j.acres, 2)}</span> एकड़${acresGps ? ` · GPS से <span class="mono">${fmt(acresGps, 2)}</span> एकड़` : ""}</div></div>
          <div class="walk field">
            <div class="nums"><span>खेत की सीमा पर चलें</span><span class="mono">${fmt(acresGps, 2)} ए.</span></div>
            ${walkSvg(pts)}
            <div class="row2">
              ${state.walk?.jobId === j.id
                ? `<button class="btn small ghost" data-act="walk-stop">रुकें (${pts.length} बिंदु)</button>`
                : `<button class="btn small ghost" data-act="walk-start">${pts.length ? "फिर से नापें" : "नापना शुरू"}</button>`}
              ${acresGps && state.walk?.jobId !== j.id ? `<button class="btn small ghost" data-act="use-gps">यही एकड़ लें</button>` : `<span></span>`}
            </div>
          </div>
          <div class="field">${photoSlot("meterEndPhoto", "मीटर की फ़ोटो (अब)", d.meterEndPhoto)}</div>
          <div class="field">${photoSlot("fieldPhoto", "तैयार खेत की फ़ोटो (ज़रूरी)", d.fieldPhoto)}</div>
        </section>
        <section class="section"><div class="row2">
          <button class="btn ghost" data-act="diesel">डीज़ल भरा</button>
          <button class="btn danger" data-act="breakdown">मशीन खराब</button></div></section>`;
      dock = `<button class="btn" data-act="finish">काम पूरा, बिल दिखाएं</button>`;
    } else if (j.state === "in_progress" && j.ended) {
      const b = computeBill(j, d);
      body = `<section class="receipt"><h2>किसान को दिखाएं</h2>
          ${j.unit === "hour" ? `
            <div class="line"><span>मीटर</span><span class="dots"></span><span class="mono">${fmt(j.meter_start)} → ${fmt(j.meter_end)}</span></div>
            ${b.idle ? `<div class="line"><span>रुका समय (नहीं जुड़ा)</span><span class="dots"></span><span class="mono">− ${b.idle} मि.</span></div>` : ""}` : ""}
          <div class="line"><span>${UNIT[j.unit] || ""}</span><span class="dots"></span><span class="mono">${fmt(b.qty, 2)}</span></div>
          <div class="line"><span>दर</span><span class="dots"></span><span class="mono">${money(j.rate)} / ${UNIT[j.unit] || ""}</span></div>
          <div class="line total"><span>कुल</span><span class="dots"></span><span class="mono">${money(b.amount)}</span></div>
          <p class="muted" style="font-size:14px;margin:10px 0 0">खेती की मशीन किराये पर GST नहीं लगता।</p>
        </section>
        <section class="section"><h2>किसान की सहमति</h2>
          <div class="otp field">
            <div><label for="otp">किसान के फ़ोन पर आया कोड</label>
              <input id="otp" inputmode="numeric" maxlength="4" data-d="otp" value="${esc(d.otp ?? "")}" placeholder="••••"></div>
            <button class="btn small ghost" data-act="otp" ${state.online ? "" : "disabled"}>${d.otpSent ? "फिर भेजें" : "कोड भेजें"}</button>
          </div>
          ${state.online ? "" : `<div class="hint">ऑफ़लाइन हैं: कोड नहीं जा सकता, किसान से हस्ताक्षर करवाएं।</div>`}
          <div class="or">या किसान यहाँ हस्ताक्षर करें</div>
          <canvas class="sign" data-sign></canvas>
          <div style="margin-top:8px"><button class="btn small ghost" data-act="clear-sign">मिटाएं</button></div>
        </section>`;
      dock = `<button class="btn" data-act="confirm">किसान सहमत, काम बंद करें</button>`;
    } else {
      body = `<section class="receipt"><h2>काम पूरा</h2>
        <div class="line"><span>${UNIT[j.unit] || ""}</span><span class="dots"></span><span class="mono">${fmt(j.qty, 2)}</span></div>
        <div class="line total"><span>कुल</span><span class="dots"></span><span class="mono">${money(j.amount)}</span></div>
        <p class="muted" style="font-size:15px">${j.state === "billed" ? "बिल UPI के साथ किसान के फ़ोन पर भेज दिया गया।" : "बिल ऑफ़िस से किसान के फ़ोन पर जाएगा।"}</p></section>`;
      dock = `<button class="btn ghost" data-act="home">सूची पर लौटें</button>`;
    }
    $app.innerHTML = `${topBar(true)}<main class="page" style="padding-top:0">${header(j)}${steps(j)}${body}</main>
      <div class="dock"><div class="inner">${dock}</div></div>`;
    if (j.state === "in_progress" && j.ended) setupSignature(j.id);
  }

  function elapsed(j) {
    const start = j.started_local || j.started_ms || null;
    if (!start) return "—";
    const m = Math.floor((Date.now() - start) / 60000);
    return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`;
  }

  /* ---------------------------------------------------------------- signature pad */
  function setupSignature(id) {
    const c = document.querySelector("[data-sign]");
    if (!c) return;
    const r = c.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    c.width = r.width * dpr; c.height = r.height * dpr;
    const ctx = c.getContext("2d");
    ctx.scale(dpr, dpr); ctx.lineWidth = 2.4; ctx.lineCap = "round"; ctx.lineJoin = "round"; ctx.strokeStyle = "#1E1A15";
    let drawing = false, last = null;
    const saved = draft(id).signature;
    if (saved) {  // redraw after a re-render so the farmer never has to sign twice
      const img = new Image();
      img.onload = () => ctx.drawImage(img, 0, 0, r.width, r.height);
      img.src = saved; c.dataset.signed = "1";
    }
    const p = (e) => { const b = c.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
    c.addEventListener("pointerdown", (e) => { drawing = true; last = p(e); c.setPointerCapture(e.pointerId); });
    c.addEventListener("pointermove", (e) => {
      if (!drawing) return; const q = p(e);
      ctx.beginPath(); ctx.moveTo(...last); ctx.lineTo(...q); ctx.stroke(); last = q; c.dataset.signed = "1";
    });
    const end = () => {
      if (!drawing) return;
      drawing = false;
      if (c.dataset.signed) { const d = draft(id); d.signature = c.toDataURL("image/png"); saveDraft(id, d); }
    };
    c.addEventListener("pointerup", end); c.addEventListener("pointercancel", end);
  }

  /* ---------------------------------------------------------------- actions */
  function readDraftInputs(j) {
    const d = draft(j.id);
    document.querySelectorAll("[data-d]").forEach((el) => { d[el.dataset.d] = el.value; });
    saveDraft(j.id, d);
    return d;
  }

  const actions = {
    home() { state.view = "list"; render(); },
    lang(_j, el) {
      lang = el?.dataset.lang || (lang === "en" ? "hi" : "en");
      try { localStorage.setItem("dharti.lang", lang); } catch {}
      render();
    },
    accept(j) {
      enqueue(j.id, `/dharti/api/job/${j.id}/accept`, { client_id: uid() }, { accepted: true });
      toast("काम स्वीकार हुआ, ऑफ़िस को पता चल गया");
    },
    refresh() { loadJobs(); flush(); },

    start(j) {
      const d = readDraftInputs(j);
      const meter = num(d.meterStart);
      if (meter == null) return toast("घंटा मीटर लिखें", true);
      const lastHours = Math.max(0, ...j.machines.map((m) => m.hours || 0));
      if (meter + 0.05 < lastHours && !confirm(tr(`मीटर ${fmt(lastHours)} से कम है। फिर भी आगे बढ़ें?`))) return;
      enqueue(j.id, `/dharti/api/job/${j.id}/start`, { hour_meter: meter, photo: d.meterStartPhoto || null },
        { state: "in_progress", meter_start: meter, started_local: Date.now() });
      toast("काम शुरू");
    },

    idle(j) {
      const d = readDraftInputs(j);
      if (d.idleSince) { d.idleMs = (d.idleMs || 0) + (Date.now() - d.idleSince); d.idleSince = null; }
      else { d.idleSince = Date.now(); d.idleReason = d.idleReason || IDLE_REASONS[0]; }
      saveDraft(j.id, d); render();
    },

    "walk-start"(j) {
      if (!("geolocation" in navigator)) return toast("इस फ़ोन में GPS नहीं है", true);
      stopWalk();
      state.walk = { jobId: j.id, points: [], watch: null };
      state.walk.watch = navigator.geolocation.watchPosition((pos) => {
        const { latitude: lat, longitude: lon, accuracy } = pos.coords;
        if (accuracy > 25) return;  // too rough to measure a field with
        const pts = state.walk.points, last = pts[pts.length - 1];
        if (!last || metersBetween(last, { lat, lon }) >= 3) { pts.push({ lat, lon }); render(); }
      }, (err) => toast("GPS: " + err.message, true), { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 });
      render();
    },
    "walk-stop"(j) {
      const pts = state.walk?.points || [];
      stopWalk();
      const d = readDraftInputs(j); d.walkPoints = pts; saveDraft(j.id, d);
      if (pts.length < 3) toast("कम से कम 3 कोनों पर चलें", true);
      render();
    },
    "use-gps"(j) {
      const d = readDraftInputs(j); d.area = polygonAcres(d.walkPoints || []).toFixed(2); saveDraft(j.id, d); render();
    },

    finish(j) {
      if (state.walk?.jobId === j.id) actions["walk-stop"](j);
      const d = readDraftInputs(j);
      if (d.idleSince) { d.idleMs = (d.idleMs || 0) + (Date.now() - d.idleSince); d.idleSince = null; saveDraft(j.id, d); }
      const end = num(d.meterEnd), area = num(d.area);
      if (end == null || end < j.meter_start) return toast(`मीटर ${fmt(j.meter_start)} या उससे ज़्यादा होना चाहिए`, true);
      if (j.unit === "acre" && !(area > 0)) return toast("कितने एकड़ हुए, लिखें", true);
      if (!d.fieldPhoto) return toast("तैयार खेत की फ़ोटो लें", true);
      const pts = d.walkPoints || [];
      const gps = pts.length >= 3 ? Math.round(polygonAcres(pts) * 100) / 100 : null;
      const idle = idleMinutes(d);
      const params = {
        hour_meter_end: end, area_done_acres: area || 0, idle_minutes: idle, idle_reason: idle ? d.idleReason : null,
        meter_end_photo: d.meterEndPhoto || null, field_photo: d.fieldPhoto,
        gps_acres: gps, boundary: gps ? { type: "Polygon", coordinates: [[...pts, pts[0]].map((p) => [p.lon, p.lat])] } : null,
      };
      enqueue(j.id, `/dharti/api/job/${j.id}/finish`, params,
        { ended: true, meter_end: end, area_done: area || 0, idle });
    },

    async otp(j) {
      try {
        const r = await rpc(`/dharti/api/job/${j.id}/otp`);
        const d = draft(j.id); d.otpSent = true; saveDraft(j.id, d);
        toast(r.sent ? "कोड किसान के फ़ोन पर भेजा" : "कोड नहीं गया, हस्ताक्षर करवाएं", !r.sent);
        render();
      } catch (e) { toast(e.offline ? "नेटवर्क नहीं है" : e.message, true); }
    },
    "clear-sign"() {
      const c = document.querySelector("[data-sign]");
      if (c) { c.getContext("2d").clearRect(0, 0, c.width, c.height); delete c.dataset.signed; }
      const d = draft(state.jobId); delete d.signature; saveDraft(state.jobId, d);
    },
    confirm(j) {
      const d = readDraftInputs(j);
      const c = document.querySelector("[data-sign]");
      const signature = d.signature || (c?.dataset.signed ? c.toDataURL("image/png") : null);
      const otp = (d.otp || "").trim();
      if (!signature && otp.length !== 4) return toast("कोड लिखें या किसान से हस्ताक्षर करवाएं", true);
      const b = computeBill(j, d);
      enqueue(j.id, `/dharti/api/job/${j.id}/confirm`, signature ? { signature } : { otp },
        { state: "done", confirmed: true, qty: b.qty, amount: b.amount });
      LS.del("draft." + j.id);
      toast("काम बंद हुआ");
    },

    diesel(j) {
      sheet(`<h2>डीज़ल भरा</h2>
        <div class="field"><label for="dm">मशीन</label><select id="dm">${j.machines.map((m) => `<option value="${m.id}">${esc(m.name)}</option>`).join("")}</select></div>
        <div class="row2">
          <div class="field"><label for="dl">लीटर</label><input id="dl" inputmode="decimal"></div>
          <div class="field"><label for="dp">₹ प्रति लीटर</label><input id="dp" inputmode="decimal"></div></div>
        <div class="field"><label for="dh">घंटा मीटर</label><input id="dh" inputmode="decimal"></div>
        <div class="field">${photoSlot("dieselReceipt", "पर्ची की फ़ोटो", null)}</div>
        <div class="row2"><button class="btn ghost" data-sheet="close">रहने दें</button><button class="btn" data-sheet="save">सेव</button></div>`,
        (root) => {
          const litres = num(root.querySelector("#dl").value);
          if (!(litres > 0)) { toast("लीटर लिखें", true); return false; }
          enqueue(j.id, `/dharti/api/job/${j.id}/diesel`, {
            equipment_id: +root.querySelector("#dm").value, litres,
            price_per_litre: num(root.querySelector("#dp").value) || 0, hour_meter: num(root.querySelector("#dh").value) || 0,
            receipt: root.dataset.dieselReceipt || null, client_id: uid(),
          });
          toast("डीज़ल दर्ज"); return true;
        });
    },

    breakdown(j) {
      sheet(`<h2>मशीन खराब</h2>
        <div class="field"><label for="bm">कौन सी मशीन</label><select id="bm">${j.machines.map((m) => `<option value="${m.id}">${esc(m.name)}</option>`).join("")}</select></div>
        <div class="field"><label for="bw">क्या हुआ</label><textarea id="bw" placeholder="जैसे: बेल्ट टूट गया"></textarea></div>
        <p class="muted" style="font-size:14px">मैकेनिक और इंतज़ार कर रहे किसानों को तुरंत संदेश जाएगा।</p>
        <div class="row2"><button class="btn ghost" data-sheet="close">रहने दें</button><button class="btn" data-sheet="save">भेजें</button></div>`,
        (root) => {
          const what = root.querySelector("#bw").value.trim();
          if (what.length < 3) { toast("क्या हुआ, लिखें", true); return false; }
          enqueue(j.id, `/dharti/api/breakdown`, { job_id: j.id, what, equipment_id: +root.querySelector("#bm").value });
          toast("ऑफ़िस को खबर दी"); return true;
        });
    },
  };

  function stopWalk() {
    if (state.walk?.watch != null) navigator.geolocation.clearWatch(state.walk.watch);
    state.walk = null;
  }

  function sheet(html, onSave) {
    const bg = document.createElement("div");
    bg.className = "sheet-bg";
    bg.innerHTML = `<div class="sheet-panel" role="dialog" aria-modal="true">${html}</div>`;
    document.body.appendChild(bg);
    localize(bg);
    const panel = bg.firstElementChild;
    const close = () => bg.remove();
    bg.addEventListener("click", async (e) => {
      if (e.target === bg || e.target.closest('[data-sheet="close"]')) return close();
      if (e.target.closest('[data-sheet="save"]') && onSave(panel)) close();
    });
    panel.addEventListener("change", async (e) => {
      const key = e.target.dataset.photo;
      if (!key || !e.target.files[0]) return;
      panel.dataset[key] = await compress(e.target.files[0]);
      const slot = e.target.closest(".photo");
      slot.classList.add("has"); slot.querySelector(".thumb").style.backgroundImage = `url(${panel.dataset[key]})`;
      slot.querySelector(".thumb").textContent = "";
    });
  }

  /* ---------------------------------------------------------------- events */
  $app.addEventListener("click", (e) => {
    const open = e.target.closest("[data-open]");
    if (open) { state.view = "job"; state.jobId = +open.dataset.open; window.scrollTo(0, 0); render(); return; }
    const act = e.target.closest("[data-act]");
    if (act && actions[act.dataset.act]) { e.preventDefault(); actions[act.dataset.act](getJob(state.jobId), act); }
  });
  $app.addEventListener("input", (e) => {
    if (e.target.dataset.d && state.jobId) { const d = draft(state.jobId); d[e.target.dataset.d] = e.target.value; saveDraft(state.jobId, d); }
  });
  $app.addEventListener("change", async (e) => {
    const key = e.target.dataset.photo;
    if (!key || !e.target.files[0] || !state.jobId) return;
    try {
      const d = draft(state.jobId); d[key] = await compress(e.target.files[0]); saveDraft(state.jobId, d); render();
    } catch { toast("फ़ोटो नहीं खुली", true); }
  });
  window.addEventListener("online", () => { state.online = true; renderSync(); flush(); loadJobs(); });
  window.addEventListener("offline", () => { state.online = false; render(); });
  setInterval(() => { const el = document.querySelector("[data-clock]"); if (el && getJob(state.jobId)) el.textContent = elapsed(getJob(state.jobId)); }, 30000);
  setInterval(() => { if (state.online && state.view === "list") loadJobs(); }, 120000);

  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/dharti/app/sw.js", { scope: "/dharti/" }).catch(() => {});
  render();
  loadJobs().then(flush);
})();
