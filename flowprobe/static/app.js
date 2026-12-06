"use strict";
const options = new URLSearchParams(location.search);
const embedded = options.has("embedded");
document.body.classList.toggle("embedded", embedded);
const memory = new Map();
const transient = {setItem:(k,v)=>memory.set(k,v), getItem:k=>memory.get(k), removeItem:k=>memory.delete(k)};
const fixture = OrchardFixture.createFixture({
  family:Number(options.get("family") || 0), variant:Number(options.get("variant") || 0),
  faulty:options.get("faulty") === "1", workflow:options.get("workflow"),
}, transient);
const contents = document.querySelector("#contents");
const heading = document.querySelector("h1");
const notice = document.querySelector("#notice");

function section(title) {
  const box = document.createElement("section");
  box.setAttribute("aria-label", title);
  const h = document.createElement("h2");
  h.textContent = title;
  box.append(h);
  contents.append(box);
  return box;
}

function render() {
  const observation = fixture.observe();
  heading.textContent = fixture.title();
  heading.dataset.screen = observation.screen;
  notice.textContent = fixture.notice();
  contents.replaceChildren();
  const instructions = {
    orders:"Create a purchase order or manage an existing order for your account.",
    "order-detail":"Order 108 · Reusable produce crates · USD 25.00 per unit.",
    "draft-editor":"Enter the buyer’s purchase reference to save a draft or submit the order.",
    "quantity-editor":"Enter the number of units for order 108.",
    "hold-editor":"Record the reason for pausing fulfillment."
  };
  document.querySelector("#description").textContent = instructions[observation.screen] || "Order confirmation and recorded values.";
  renderRegister();
  if (customer) renderMetrics();
  const sections = new Map();
  for (const action of observation.actions) {
    const isFill = action.kind === "fill";
    const node = document.createElement(isFill ? "input" : "button");
    node.dataset.action = action.key;
    node.dataset.kind = action.kind;
    let parent = contents;
    if (action.area !== "Page navigation") {
      if (!sections.has(action.area)) sections.set(action.area, section(action.area));
      parent = sections.get(action.area);
    }
    if (isFill) {
      const label = document.createElement("label");
      label.textContent = action.label;
      node.type = "text";
      node.maxLength = 60;
      node.setAttribute("aria-label", action.label);
      node.value = action.value;
      node.addEventListener("input", () => fixture.perform(action.key, "fill", node.value));
      label.append(node);
      parent.append(label);
    } else {
      node.textContent = action.label;
      node.addEventListener("click", () => {
        fixture.perform(action.key, "click", "");
        const next = fixture.observe();
        if (next.screen !== observation.screen) {
          updateRegister(next);
          if (customer && next.screen === "order-detail") fixture.openRecord(register.find(r => r.order === 108));
        }
        if (next.screen === "draft-editor" && next.screen !== observation.screen) lastReference = "";
        render();
        if (next.screen !== observation.screen) heading.focus();
        else (contents.querySelector("input") || contents.querySelector("button")).focus();
      });
      parent.append(node);
    }
  }
  if (Object.keys(observation.fields).length) {
    const list = document.createElement("dl");
    list.className = "fields";
    for (const [key,value] of Object.entries(observation.fields)) {
      const term = document.createElement("dt");
      term.textContent = key[0].toUpperCase() + key.slice(1);
      const result = document.createElement("dd");
      result.dataset.field = key;
      result.textContent = value;
      list.append(term,result);
    }
    contents.append(list);
  }
}
heading.tabIndex = -1;
const customer = !embedded && !options.has("workflow");
const registryKey = "orchard.orders.v1";
const seed = [
  {order:108,reference:"NM-4208",status:"Processing",amount:25},
  {order:107,reference:"NM-4196",status:"Shipped",amount:150},
  {order:106,reference:"NM-4172",status:"Delivered",amount:225}
];
let register = structuredClone(seed);
if (customer) {
  try {
    const saved = JSON.parse(localStorage.getItem(registryKey));
    if (Array.isArray(saved) && saved.some(r=>r?.order===108) &&
        saved.every(r=>Number.isInteger(r?.order) && typeof r.reference==="string" &&
        typeof r.status==="string" && Number.isFinite(r.amount))) register = saved;
  } catch { /* Start with the sample register when browser storage is unavailable. */ }
}
let lastReference = "";
contents.addEventListener("input", event => {
  if (fixture.observe().screen==="draft-editor") lastReference=event.target.value.trim();
});
function updateRegister(snapshot) {
  const {screen, fields} = snapshot;
  const order = register.find(r=>r.order===108);
  if (screen==="draft-saved" || (screen==="validation-detail" && fields.status==="Submitted")) {
    register.unshift({order:Math.max(...register.map(r=>r.order))+1, reference:lastReference,
      status:screen==="draft-saved"?"Draft":"Submitted", amount:0});
    lastReference="";
  } else if (screen==="hold-detail") Object.assign(order, {status:fields.status, reason:fields.reason});
  else if (screen==="quantity-detail") Object.assign(order, {amount:Number(fields.total), quantity:Number(fields.quantity)});
  else return;
  if (customer) {
    try {localStorage.setItem(registryKey, JSON.stringify(register));}
    catch {notice.textContent="Browser storage is unavailable for this order register.";}
  }
}
function renderRegister() {
  const rows=document.querySelector("#rows");
  const term=document.querySelector("#search").value.toLowerCase().trim();
  rows.replaceChildren();
  for (const row of register.filter(r=>[r.order,r.reference,r.status].join(" ").toLowerCase().includes(term))) {
    const tr=document.createElement("tr");
    for (const [index,value] of [String(row.order),row.reference||"—",row.status,
        row.amount?new Intl.NumberFormat("en-US",{style:"currency",currency:"USD"}).format(row.amount):"—"].entries()) {
      const cell=document.createElement("td");
      const openable = customer && index === 0;
      const text=document.createElement(openable ? "button" : "span");
      if (openable) {
        text.setAttribute("aria-label", "Open order " + row.order);
        text.onclick = () => {fixture.openRecord(row); render(); heading.focus();};
      }
      if(index===2) text.className="badge";
      text.textContent=value; cell.append(text); tr.append(cell);
    }
    rows.append(tr);
  }
  if(!rows.children.length) {
    const cell=document.createElement("td");
    cell.colSpan=4; cell.textContent="No matching orders.";
    const tr=document.createElement("tr"); tr.append(cell); rows.append(tr);
  }
}
document.querySelector("#search").addEventListener("input",renderRegister);
render();

function renderMetrics() {
  const metrics = document.getElementById("metrics");
  metrics.hidden = false;
  metrics.replaceChildren();
  for (const [label, filter] of [["All orders", ""], ["Draft orders", "Draft"], ["Orders on hold", "On hold"]]) {
    const button = document.createElement("button");
    const count = filter ? register.filter(row => row.status === filter).length : register.length;
    const number = document.createElement("strong");
    number.textContent = count;
    button.append(label, number);
    button.onclick = () => {
      const search = document.getElementById("search");
      search.value = filter;
      renderRegister();
      search.focus();
    };
    metrics.append(button);
  }
}

if (customer) {
  const nav = document.getElementById("workspace-nav");
  nav.hidden = false;
  const products = [
    ["CR-108", "Reusable produce crate", "Handling", 25, "Ventilated, stackable crate for fresh produce."],
    ["PK-212", "Insulated liner pack", "Packaging", 18, "Reusable liner for chilled deliveries."],
    ["WH-310", "Shelf label set", "Warehouse", 12, "Write-on labels for shelf and bin locations."]
  ];
  function showProducts() {
    const list = document.getElementById("products");
    const term = document.getElementById("catalog-search").value.trim().toLowerCase();
    list.replaceChildren();
    for (const [sku, name, category, price, description] of products) {
      if (![sku, name, category].join(" ").toLowerCase().includes(term)) continue;
      const card = document.createElement("article");
      card.className = "card";
      for (const [tag, value] of [["small", sku + " / " + category], ["h2",name], ["p",description], ["strong","$" + price.toFixed(2) + " / unit"]]) {
        const node = document.createElement(tag);
        node.textContent = value;
        card.append(node);
      }
      list.append(card);
    }
    document.getElementById("catalog-count").textContent = list.children.length ? "" : "No products match your search.";
  }
  function showView() {
    const hash = location.hash.slice(1);
    const active = ["catalog", "account"].includes(hash) ? hash : "orders";
    for (const link of nav.querySelectorAll("a")) {
      const view = link.hash.slice(1);
      document.getElementById(view + "-view").hidden = view !== active;
      if (view === active) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    document.title = (active === "orders" ? "Orders" : active === "account" ? "Account" : "Catalog & pricing") + " · Orchard Supply Co.";
  }
  document.getElementById("catalog-search").addEventListener("input", showProducts);
  showProducts();
  const note = document.getElementById("delivery-note");
  const status = document.getElementById("delivery-status");
  try { note.value = localStorage.getItem("orchard.receiving.v1") || ""; }
  catch { status.textContent = "Browser storage is unavailable."; }
  document.getElementById("receiving").onsubmit = event => {
    event.preventDefault();
    try {
      localStorage.setItem("orchard.receiving.v1", note.value.trim());
      status.textContent = "Receiving instructions saved.";
    } catch {status.textContent = "Unable to save instructions in this browser.";}
  };
  window.addEventListener("hashchange", showView);
  showView();
}
