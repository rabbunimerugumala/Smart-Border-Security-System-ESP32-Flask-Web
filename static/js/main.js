// main.js - small shared helpers used by every page (no frameworks, works offline).

const $ = (sel, root = document) => root.querySelector(sel);

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function toast(msg, type = "") {
  let box = $(".toast-box");
  if (!box) { box = document.createElement("div"); box.className = "toast-box"; document.body.appendChild(box); }
  const t = document.createElement("div");
  t.className = "toast " + type;
  t.textContent = msg;
  box.appendChild(t);
  setTimeout(() => t.remove(), 3200);
}

// JSON fetch helper. Always resolves to an object with ok + msg.
async function api(url, body) {
  try {
    const opt = body === undefined ? {} :
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    const r = await fetch(url, opt);
    const d = await r.json().catch(() => ({}));
    if (d.ok === undefined) d.ok = r.ok;
    return d;
  } catch (e) {
    return { ok: false, msg: "Server not reachable" };
  }
}

// ---------- Laptop webcam ----------
const Cam = {
  async start(video) {
    if (video.srcObject) return true;
    if (!navigator.mediaDevices?.getUserMedia) {
      toast("Camera needs http://localhost (open the site on the laptop itself)", "error");
      return false;
    }
    try {
      video.srcObject = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: "user" }, audio: false });
      await video.play();
      return true;
    } catch (e) {
      toast("Camera blocked: " + e.message, "error");
      return false;
    }
  },
  stop(video) {
    (video.srcObject?.getTracks() || []).forEach(t => t.stop());
    video.srcObject = null;
  },
  frame(video) {
    const c = document.createElement("canvas");
    c.width = video.videoWidth || 640;
    c.height = video.videoHeight || 480;
    c.getContext("2d").drawImage(video, 0, 0, c.width, c.height);
    return c.toDataURL("image/jpeg", 0.9);
  },
  async burst(video, n, gapMs) {
    const out = [];
    for (let i = 0; i < n; i++) {
      out.push(this.frame(video));
      if (i < n - 1) await new Promise(r => setTimeout(r, gapMs));
    }
    return out;
  },
  async countdown(el, from = 3) {
    for (let i = from; i > 0; i--) {
      el.textContent = i;
      await new Promise(r => setTimeout(r, 800));
    }
    el.textContent = "";
  },
};

// Hardware status chips (used on several pages)
function renderDevices(el, devs) {
  if (!el || !devs) return;
  const chip = (on, label, extra = "") =>
    `<span class="dev ${on ? "on" : "off"}"><i></i>${label}${extra}</span>`;
  const m = devs.main, c = devs.cam;
  el.innerHTML =
    chip(m.online, "ESP32 Controller") +
    chip(m.online && m.fp_ok, "Fingerprint Sensor", m.online && m.fp_ok === false ? " (not found)" : "") +
    chip(c.online, "ESP32-CAM (QR)");
}

// UID entry mode button: false = typed on the laptop, true = ESP32 keypad
async function setUidMode(hardware) {
  const r = await api("/api/settings/keypad", { hardware });
  toast(r.msg || "Saved", r.ok ? "success" : "error");
  if (r.ok) setTimeout(() => location.reload(), 500);
}
