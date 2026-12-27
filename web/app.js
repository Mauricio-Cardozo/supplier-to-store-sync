const MAX_MB = 10;
const TYPES = ["xlsx", "csv", "tsv"];
const $ = (id) => document.getElementById(id);

let worker;
let job = 0;
let csvUrl;
let current;

const STORES = { shopify: "Shopify", woocommerce: "WooCommerce" };

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const extensionOf = (name) => name.split(".").pop().toLowerCase();

function status(text, kind = "") {
  $("status").textContent = text;
  $("status").className = kind;
  $("sheets").setAttribute("aria-busy", String(kind === "busy"));
  $("download").hidden = kind !== "";
  if (kind) $("notes").replaceChildren();
  if (kind) $("status").scrollIntoView({ block: "nearest" });
}

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function table(target, columns, rows, numbers, decorate) {
  const head = el("tr");
  head.append(
    el("th", "#", "n"),
    ...columns.map(({ name, note }) => {
      const th = el("th", name);
      if (note) th.append(el("span", note, "from"));
      return th;
    }),
  );
  head.childNodes.forEach((th) => (th.scope = "col"));
  const thead = el("thead");
  thead.append(head);
  const tbody = el("tbody");
  rows.forEach((row, i) => {
    const tr = el("tr");
    tr.append(el("td", numbers[i], "n"), ...row.map((value) => el("td", value)));
    decorate(tr, i);
    tbody.append(tr);
  });
  target.replaceChildren(thead, tbody);
}

function show(result, name) {
  current = { result, name };
  render();
}

function render() {
  const { result, name } = current;
  const { raw, total } = result;
  const key = document.querySelector("[name=store]:checked").value;
  const store = result.stores[key];
  const label = STORES[key];
  const leftOut = Object.keys(store.skipped).length;
  const zeroed = store.stock_set_to_zero;

  table($("raw"), raw.columns.map((c) => ({ name: c })), raw.rows, raw.rows.map((_, i) => i + 1), (tr, i) => {
    if (!(i in store.skipped)) return;
    tr.className = "left-out";
    tr.children[1].append(el("span", `Left out: ${store.skipped[i]}`, "note"));
  });

  const stock = store.columns.findIndex((c) => c.name === "Stock" || c.name === "Inventory quantity");
  const columns = store.columns.map((c) => ({ name: c.name, note: c.from ? `from ${c.from}` : `added for ${label}` }));
  table($("clean"), columns, store.rows, store.row_numbers, (tr, i) => {
    if (!zeroed.includes(store.row_numbers[i])) return;
    const original = raw.rows[store.row_numbers[i] - 1][raw.columns.indexOf(store.columns[stock].from)];
    tr.children[stock + 1].append(el("span", original ? `was “${original}”` : "was empty", "note"));
  });

  status(
    `${plural(store.rows.length, "product")} ready for ${label}.` +
      (leftOut ? ` ${plural(leftOut, "row")} left out.` : ""),
  );
  const notes = [...store.warnings];
  if (zeroed.length) notes.unshift(`Stock wasn’t a number in ${plural(zeroed.length, "product")}, so it was set to 0`);
  if (total > raw.rows.length) {
    notes.push(`This demo reads the first ${raw.rows.length} of ${total} rows; the full tool has no limit`);
  }
  $("notes").replaceChildren(...notes.map((text) => el("li", `${text}.`)));
  $("raw-name").textContent = name;

  URL.revokeObjectURL(csvUrl);
  csvUrl = URL.createObjectURL(new Blob([store.csv], { type: "text/csv" }));
  $("download").hidden = !store.rows.length;
  $("download").href = csvUrl;
  $("download").textContent = `Download ${label} CSV`;
  $("clean-name").textContent = $("download").download = `${name.replace(/\.[^.]+$/, "")}_${key}.csv`;
}

function run(name, bytes) {
  const id = ++job;
  worker ??= new Worker("worker.js", { type: "module" });
  worker.onmessage = ({ data }) => {
    if (data.id !== job) return;
    if (data.step) return status(data.step, "busy");
    if (data.result) {
      show(data.result, name);
      return reveal();
    }
    console.error(data.detail);
    status(
      data.error
        ? `${data.error}. Check that the first row has the column names.`
        : `Couldn’t read ${name}. Check that it opens and has the column names in the first row.`,
      "error",
    );
  };
  worker.onerror = () => {
    worker = undefined;
    status("The tool didn’t load. Check your connection and choose the file again.", "error");
  };
  status("Loading the tool. The first file takes a few seconds longer.", "busy");
  worker.postMessage({ id, extension: extensionOf(name), bytes }, [bytes]);
}

async function open(file) {
  if (!file) return;
  if (!TYPES.includes(extensionOf(file.name))) {
    return status("Choose an XLSX, CSV or TSV file.", "error");
  }
  if (file.size > MAX_MB * 1024 * 1024) {
    return status(`This demo accepts files up to ${MAX_MB} MB.`, "error");
  }
  run(file.name, await file.arrayBuffer());
}

async function showSample() {
  job++;
  const response = await fetch("samples/supplier_inventory.json");
  show(await response.json(), "supplier_inventory.csv");
}

const reveal = () => $("result").scrollIntoView({ block: "start" });

$("file").addEventListener("change", (event) => {
  open(event.target.files[0]);
  event.target.value = "";
});
$("sample").addEventListener("click", async () => {
  await showSample();
  reveal();
});
$("store").addEventListener("change", () => {
  if (current && $("sheets").getAttribute("aria-busy") !== "true") render();
});

let depth = 0;
const dragging = (on) => document.body.classList.toggle("dragging", on);
addEventListener("dragenter", () => dragging(++depth > 0));
addEventListener("dragleave", () => dragging(--depth > 0));
addEventListener("dragover", (event) => event.preventDefault());
addEventListener("drop", (event) => {
  event.preventDefault();
  depth = 0;
  dragging(false);
  open(event.dataTransfer.files[0]);
});

showSample();
