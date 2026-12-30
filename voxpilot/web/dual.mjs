const $ = id => document.querySelector("#" + id);

const pPanel = $("personal-panel");
const bPanel = $("business-panel");

$("choose-personal").addEventListener("click", () => {
  $("choose-personal").dataset.active = "true";
  $("choose-business").dataset.active = "false";
  pPanel.hidden = false;
  bPanel.hidden = true;
});

$("choose-business").addEventListener("click", () => {
  $("choose-personal").dataset.active = "false";
  $("choose-business").dataset.active = "true";
  pPanel.hidden = true;
  bPanel.hidden = false;
  void loadOutbox();
});

function setBox(el, text, cls = "") {
  el.className = "status-box" + (cls ? " " + cls : "");
  el.textContent = text;
}

async function loadAlerts() {
  const r = await fetch("/v1/dual/alerts");
  if (!r.ok) return;
  const data = await r.json();
  const list = $("alerts-list");
  if (!data.items.length) {
    list.innerHTML = '<div class="item">No alerts scheduled yet.</div>';
    return;
  }
  list.replaceChildren(
    ...data.items.map(a => {
      const div = document.createElement("div");
      div.className = "item";
      const s = document.createElement("strong");
      s.textContent = `${a.mode.toUpperCase()} · ${a.notify_at} · ${a.channel}`;
      div.append(s, document.createTextNode(a.title));
      return div;
    })
  );
}

async function loadOutbox() {
  const r = await fetch("/v1/dual/business/outbox");
  if (!r.ok) return;
  const data = await r.json();
  const box = $("b-outbox");
  if (!data.whatsapp_outbox.length) {
    box.innerHTML = '<div class="item">No WhatsApp reminders queued yet.</div>';
    return;
  }
  box.replaceChildren(
    ...data.whatsapp_outbox.map(m => {
      const div = document.createElement("div");
      div.className = "item";
      const s = document.createElement("strong");
      s.textContent = `TO ${m.to} · ${m.channel} (${m.status})`;
      div.append(s, document.createTextNode(m.body));
      return div;
    })
  );
}

$("p-check").addEventListener("click", async () => {
  const r = await fetch("/v1/dual/personal/check", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({
      shop_id: $("p-shop").value,
      requested_iso: $("p-dt").value,
      contact_permission: $("p-contact").checked,
      web_search_enabled: true,
    }),
  });
  const data = await r.json();
  const extra = data.suggested_times?.length ? ` Suggested: ${data.suggested_times.join(", ")}.` : "";
  setBox($("p-result"), data.reason + extra, data.allowed ? "ok" : "warn");
});

let lastBooked = null;
$("p-book").addEventListener("click", async () => {
  $("p-alert").hidden = true;
  const r = await fetch("/v1/dual/personal/call", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({
      shop_id: $("p-shop").value,
      requested_iso: $("p-dt").value,
      customer_name: $("p-name").value || "Customer",
      call_permission: $("p-call").checked,
      contact_permission: $("p-contact").checked,
    }),
  });
  const data = await r.json();
  const extra = data.suggested_times?.length ? ` Suggested: ${data.suggested_times.join(", ")}.` : "";
  setBox($("p-result"), data.message + extra, data.booked ? "ok" : "err");
  if (data.booked) {
    lastBooked = data;
    $("p-alert").hidden = false;
  }
});

$("p-alert").addEventListener("click", async () => {
  if (!lastBooked) return;
  const r = await fetch("/v1/dual/alerts", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({
      mode: "personal",
      title: `Service appointment at ${lastBooked.shop_name}`,
      notify_at: lastBooked.slot,
      channel: "in_app",
    }),
  });
  if (r.ok) {
    $("p-alert").hidden = true;
    setBox($("p-result"), `Reminder alert scheduled for ${lastBooked.slot}.`, "ok");
    void loadAlerts();
  }
});

$("b-sync").addEventListener("click", async () => {
  const r = await fetch("/v1/dual/business/sync", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({
      customer_name: $("b-name").value || "Customer",
      customer_phone: $("b-phone").value || "+91-90000-00000",
      slot_iso: $("b-dt").value,
      service: $("b-service").value || "Standard Bike Service",
    }),
  });
  const data = await r.json();
  if (r.status === 409) {
    setBox($("b-result"), data.message, "err");
    return;
  }
  setBox($("b-result"), `Synced ${data.slot}. WhatsApp reminder queued & owner alert created.`, "ok");
  void loadOutbox();
  void loadAlerts();
});

void loadAlerts();
