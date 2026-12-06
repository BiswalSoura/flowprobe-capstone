"use strict";

(function (root) {
  const vocab = [
    ["New order","Open existing order","Customer reference","Save draft","Reopen draft","Place order","Place on hold","Hold reason","Confirm hold","Edit quantity","Quantity","Save quantity"],
    ["Create an order","View order #108","Customer order reference","Keep draft","View saved draft","Submit order","Pause order","Reason for pause","Apply hold","Change quantity","Unit count","Update quantity"],
    ["Add order","Open order #108","Reference for this order","Save as draft","Open saved order draft","Send order","Hold this order","Hold note","Activate hold","Adjust order quantity","Units","Apply quantity"],
    ["Create order","View existing order","Client reference","Save pending draft","Reopen saved draft","Submit new order","Suspend order","Suspension reason","Confirm pause","Change units","Quantity requested","Save unit quantity"],
    ["Add a new order","View sample order","Order reference","Keep as draft","View latest draft","Place this order","Pause fulfillment","Reason note","Confirm fulfillment hold","Edit unit count","Units ordered","Apply unit change"],
    ["Start an order","Review order #108","Customer PO reference","Store order draft","Resume saved draft","Send for fulfillment","Suspend fulfillment","Note for review","Confirm suspension","Modify item count","Number of units","Update item count"],
    ["Prepare order entry","Inspect existing order","Buyer reference","Keep order for later","Retrieve stored draft","Dispatch order","Put order on hold","Why is this paused?","Apply suspension","Amend ordered quantity","Unit quantity","Record revised quantity"],
  ];
  const keys = ["new","existing","reference","saveDraft","reopen","submit","hold","reason","confirmHold","adjust","quantity","saveQuantity"];
  const titles = {
    orders:"Orders", "draft-editor":"New order", "draft-saved":"Draft saved",
    "draft-detail":"Draft details", "order-detail":"Order #108",
    "hold-editor":"Order hold", "hold-detail":"Hold details",
    "quantity-editor":"Adjust quantity", "quantity-detail":"Updated order",
    "validation-detail":"Order validation",
  };
  const steps = {
    orders:[["existing","order-detail"],["new","draft-editor"]],
    "draft-editor":[["reference",null],["saveDraft","draft-saved"],["submit","validation-detail"]],
    "draft-saved":[["reopen","draft-detail"]],
    "order-detail":[["hold","hold-editor"],["adjust","quantity-editor"]],
    "hold-editor":[["reason",null],["confirmHold","hold-detail"]],
    "quantity-editor":[["quantity",null],["saveQuantity","quantity-detail"]],
  };
  const utilities = [
    ["guide", "Draft order guide"], ["preview", "Preview order changes"],
    ["lookup", "Search previous orders"], ["summary", "Order status overview"],
  ];
  const draftKey = "orchard-demo-draft";

  function createFixture(config, storage) {
    const {family, variant, faulty, workflow} = config;
    if (!vocab[family] || !Number.isInteger(variant) || variant < 0 || variant > 4) {
      throw new Error("Invalid fixture layout.");
    }
    const labels = Object.fromEntries(keys.map((key, index) => [key, vocab[family][index]]));
    storage.removeItem(draftKey);
    let screen = "orders";
    let input = "";
    let fields = {};
    let notice = "";

    function actionHandle(key) {
      return keys.includes(key)
        ? "control-" + ((keys.indexOf(key) + 2 + 17 * family + 23 * variant) % 101)
        : "utility-" + key;
    }
    function visibleControls() {
      const primary = (steps[screen] || []).map(([key, to]) => ({
        id:key, to, label:labels[key], area:"Order actions",
        kind:to === null ? "fill" : "click", value:to === null ? input : "",
      }));
      if ((family + 2 * variant) % 3 === 0) primary.reverse();
      const decoys = [utilities[variant % 4], utilities[(variant + 2) % 4]].map(([key,label]) =>
        ({id:key, label, area:"Help and lookup", kind:"click", value:""}));
      const controls = (family + variant) % 2 === 0 ? [...primary, ...decoys] : [...decoys, ...primary];
      if (screen !== "orders") {
        controls.push({id:"back", to:"orders", label:"Return to orders", area:"Page navigation", kind:"click", value:""});
      }
      return controls;
    }
    function observe() {
      return {screen, fields:{...fields}, actions:visibleControls().map(({id,label,area,kind,value}) =>
        ({key:actionHandle(id),label,area,kind,value}))};
    }
    function perform(key, kind, value) {
      const candidate = visibleControls().find(action => actionHandle(action.id) === key && action.kind === kind);
      if (!candidate || typeof value !== "string" || value.length > 60) throw new Error("Action is unavailable.");
      if (kind === "fill") {
        input = value;
        return;
      }
      if (!candidate.to) {
        const help = {
          guide:"Enter a customer reference, save the draft, then reopen it to confirm the reference.",
          preview:"Changes take effect when you save the order or confirm a hold.",
          lookup:"Use the order register below to search by order number or customer reference.",
          summary:"Processing orders can be updated. Placing an order on hold pauses fulfillment."
        };
        notice = help[candidate.id];
        return;
      }
      if (candidate.id === "saveQuantity" && (!/^\d+$/.test(input) || Number(input)<1 || Number(input)>9999)) {
        notice = "Enter a whole quantity from 1 to 9,999."; return;
      }
      if (candidate.id === "confirmHold" && !input.trim()) {
        notice = "Enter a reason before confirming the hold."; return;
      }
      fields = {};
      if (candidate.id === "saveDraft") {
        storage.setItem(draftKey, JSON.stringify({
          reference:faulty && workflow === "draft" ? "" : input, status:"Draft",
        }));
      }
      if (candidate.id === "reopen") fields = JSON.parse(storage.getItem(draftKey));
      if (candidate.id === "submit") {
        const accepted = Boolean(input.trim()) || (faulty && workflow === "validation");
        fields = {message:accepted ? "Order submitted." : "Enter a customer reference.",
                  status:accepted ? "Submitted" : "Unsaved"};
      }
      if (candidate.id === "confirmHold") {
        fields = {reason:faulty && workflow === "hold" ? "" : input, status:"On hold"};
      }
      if (candidate.id === "saveQuantity") {
        const count = Number(input);
        fields = {quantity:String(count), total:(count * (faulty && workflow === "quantity" ? 20 : 25)).toFixed(2)};
      }
      screen = candidate.to;
      input = "";
      notice = "";
    }
    function openRecord(record) {
      input = "";
      notice = "";
      screen = record.order === 108 ? "order-detail" :
        record.status === "Draft" ? "draft-detail" : "register-detail";
      fields = {order: String(record.order), reference: record.reference, status: record.status};
      if (record.amount) fields.total = record.amount.toFixed(2);
      if (record.quantity) fields.quantity = String(record.quantity);
      if (record.reason) fields.reason = record.reason;
    }
    return {observe, perform, openRecord, title:() => titles[screen] || "Order details", notice:() => notice};
  }

  if (typeof module === "object" && module.exports) module.exports = {createFixture};
  else root.OrchardFixture = {createFixture};
})(globalThis);
