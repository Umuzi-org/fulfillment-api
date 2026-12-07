const notice = document.querySelector("#notice");
const loginPanel = document.querySelector("#login-panel");
const desk = document.querySelector("#desk");
const session = document.querySelector("#session");
const who = document.querySelector("#who");
let token = sessionStorage.getItem("token") || "";
let me = null;

function showNotice(message, ok) {
  notice.textContent = message || "";
  notice.className = ok ? "ok" : "";
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const response = await fetch(path, { ...options, headers });
  if (response.status === 204) {
    return null;
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const error = body && body.error;
    const details = error && error.details
      ? ` ${JSON.stringify(error.details)}`
      : "";
    const code = error ? `${error.code}: ${error.message}` : response.status;
    throw new Error(`${code}${details}`);
  }
  return body;
}

function rows(body) {
  return body && body.results ? body.results : [];
}

function isAdmin() {
  return me && me.role === "ADMIN";
}

function table(headers, records, render) {
  const head = headers.map((header) => `<th>${header}</th>`).join("");
  const body = records.map(render).join("");
  return `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
}

async function loadWarehouses() {
  const panel = document.querySelector("#warehouses");
  const listing = await api("/api/warehouses/");
  const form = isAdmin() ? `
    <form data-create="warehouse" class="inline">
      <label>Name <input name="name" required></label>
      <label>Location <input name="location" required></label>
      <label>Capacity <input name="capacity" type="number" min="1" required></label>
      <button type="submit">Add warehouse</button>
    </form>` : "";
  panel.innerHTML = `<h2>Warehouses</h2>${form}${table(
    ["Name", "Location", "Capacity", ""],
    rows(listing),
    (warehouse) => `<tr>
      <td>${warehouse.name}</td>
      <td>${warehouse.location}</td>
      <td>${warehouse.capacity}</td>
      <td>${isAdmin() ? `<button type="button" data-delete="/api/warehouses/${warehouse.id}/">Delete</button>` : ""}</td>
    </tr>`
  )}`;
}

async function loadProducts() {
  const panel = document.querySelector("#products");
  const listing = await api("/api/products/");
  const form = isAdmin() ? `
    <form data-create="product" class="inline">
      <label>SKU <input name="sku" required></label>
      <label>Name <input name="name" required></label>
      <label>Price <input name="unit_price" required></label>
      <button type="submit">Add product</button>
    </form>` : "";
  panel.innerHTML = `<h2>Products</h2>${form}${table(
    ["SKU", "Name", "Price", "Stock", ""],
    rows(listing),
    (product) => `<tr>
      <td>${product.sku}</td>
      <td>${product.name}</td>
      <td>${product.unit_price}</td>
      <td>${product.stock_quantity}</td>
      <td>${isAdmin() ? `<button type="button" data-delete="/api/products/${product.id}/">Delete</button>` : ""}</td>
    </tr>`
  )}`;
}

async function loadMovements() {
  const panel = document.querySelector("#movements");
  const listing = await api("/api/stock-movements/");
  const form = isAdmin() ? `
    <form data-create="movement" class="inline">
      <label>Product <input name="product" type="number" min="1" required></label>
      <label>Warehouse <input name="warehouse" type="number" min="1" required></label>
      <label>Direction
        <select name="direction"><option>IN</option><option>OUT</option></select>
      </label>
      <label>Quantity <input name="quantity" type="number" min="1" required></label>
      <label>Note <input name="note"></label>
      <button type="submit">Record movement</button>
    </form>` : "";
  panel.innerHTML = `<h2>Stock movements</h2>${form}${table(
    ["Product", "Direction", "Quantity", "Note", ""],
    rows(listing),
    (movement) => `<tr>
      <td>${movement.product}</td>
      <td>${movement.direction}</td>
      <td>${movement.quantity}</td>
      <td>${movement.note || ""}</td>
      <td>${isAdmin() ? `<button type="button" data-delete="/api/stock-movements/${movement.id}/">Delete</button>` : ""}</td>
    </tr>`
  )}`;
}

async function loadOrders() {
  const panel = document.querySelector("#orders");
  const listing = await api("/api/orders/");
  panel.innerHTML = `<h2>Orders</h2>
    <form data-create="order" class="inline">
      <label>Product <input name="product" type="number" min="1" required></label>
      <label>Quantity <input name="quantity" type="number" min="1" required></label>
      <button type="submit">Place order</button>
    </form>
    ${table(
      ["Id", "Status", "Lines", ""],
      rows(listing),
      (order) => `<tr>
        <td>${order.id}</td>
        <td>${order.status}</td>
        <td>${order.lines.map((line) => `${line.product} × ${line.quantity}`).join(", ")}</td>
        <td>
          ${order.status === "PENDING" ? `<button type="button" data-cancel="${order.id}">Cancel</button>` : ""}
          ${order.status === "PENDING" ? `<button type="button" data-delete="/api/orders/${order.id}/">Delete</button>` : ""}
        </td>
      </tr>`
    )}`;
}

async function loadAccounts() {
  const panel = document.querySelector("#accounts");
  if (!isAdmin()) {
    panel.innerHTML = "";
    return;
  }
  const listing = await api("/api/accounts/");
  panel.innerHTML = `<h2>Accounts</h2>
    <form data-create="account" class="inline">
      <label>Email <input name="email" type="email" required></label>
      <label>Password <input name="password" required></label>
      <label>Role
        <select name="role"><option>STANDARD</option><option>ADMIN</option></select>
      </label>
      <button type="submit">Add account</button>
    </form>
    ${table(
      ["Email", "Role", ""],
      rows(listing),
      (account) => `<tr>
        <td>${account.email}</td>
        <td>${account.role}</td>
        <td><button type="button" data-delete="/api/accounts/${account.id}/">Delete</button></td>
      </tr>`
    )}`;
}

const loaders = {
  warehouses: loadWarehouses,
  products: loadProducts,
  movements: loadMovements,
  orders: loadOrders,
  accounts: loadAccounts,
};

async function showPanel(name) {
  document.querySelectorAll(".panel").forEach((panel) => {
    panel.hidden = panel.id !== name;
  });
  document.querySelectorAll("nav button").forEach((button) => {
    button.setAttribute("aria-current", button.dataset.panel === name);
  });
  try {
    await loaders[name]();
    showNotice("");
  } catch (error) {
    showNotice(error.message);
  }
}

async function enterDesk() {
  me = await api("/api/accounts/me/");
  loginPanel.hidden = true;
  desk.hidden = false;
  session.hidden = false;
  who.textContent = `${me.email} · ${me.role}`;
  document.querySelectorAll(".admin-only").forEach((element) => {
    element.hidden = !isAdmin();
  });
  await showPanel("warehouses");
}

document.querySelector("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    const body = await api("/api/auth/token/", {
      method: "POST",
      body: JSON.stringify({
        email: form.get("email"),
        password: form.get("password"),
      }),
    });
    token = body.access;
    sessionStorage.setItem("token", token);
    await enterDesk();
  } catch (error) {
    showNotice(error.message);
  }
});

document.querySelector("#logout").addEventListener("click", () => {
  token = "";
  me = null;
  sessionStorage.removeItem("token");
  desk.hidden = true;
  session.hidden = true;
  loginPanel.hidden = false;
});

document.querySelector("nav").addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (button) {
    showPanel(button.dataset.panel);
  }
});

desk.addEventListener("submit", async (event) => {
  const form = event.target.closest("form");
  if (!form) {
    return;
  }
  event.preventDefault();
  const data = Object.fromEntries(new FormData(form).entries());
  try {
    if (form.dataset.create === "warehouse") {
      data.capacity = Number(data.capacity);
      await api("/api/warehouses/", { method: "POST", body: JSON.stringify(data) });
    } else if (form.dataset.create === "product") {
      await api("/api/products/", { method: "POST", body: JSON.stringify(data) });
    } else if (form.dataset.create === "movement") {
      data.product = Number(data.product);
      data.warehouse = Number(data.warehouse);
      data.quantity = Number(data.quantity);
      await api("/api/stock-movements/", { method: "POST", body: JSON.stringify(data) });
    } else if (form.dataset.create === "order") {
      await api("/api/orders/", {
        method: "POST",
        body: JSON.stringify({
          lines: [{ product: Number(data.product), quantity: Number(data.quantity) }],
        }),
      });
    } else if (form.dataset.create === "account") {
      await api("/api/accounts/", { method: "POST", body: JSON.stringify(data) });
    }
    showNotice("Saved.", true);
    await showPanel(document.querySelector(".panel:not([hidden])").id);
  } catch (error) {
    showNotice(error.message);
  }
});

desk.addEventListener("click", async (event) => {
  const button = event.target.closest("button");
  if (!button) {
    return;
  }
  try {
    if (button.dataset.delete) {
      await api(button.dataset.delete, { method: "DELETE" });
      showNotice("Removed.", true);
    } else if (button.dataset.cancel) {
      await api(`/api/orders/${button.dataset.cancel}/`, {
        method: "PATCH",
        body: JSON.stringify({ status: "CANCELLED" }),
      });
      showNotice("Order cancelled.", true);
    } else {
      return;
    }
    await showPanel(document.querySelector(".panel:not([hidden])").id);
  } catch (error) {
    showNotice(error.message);
  }
});

if (token) {
  enterDesk().catch(() => {
    token = "";
    sessionStorage.removeItem("token");
  });
}
