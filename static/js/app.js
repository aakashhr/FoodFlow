/* FoodFlow - shared front-end helpers (cart, API calls, toast) */
const FF = (() => {
  const KEY = "foodflow_cart_v1";

  function load() {
    try { return JSON.parse(localStorage.getItem(KEY)) || null; } catch (e) { return null; }
  }
  function save(cart) {
    try { cart && Object.keys(cart.items).length ? localStorage.setItem(KEY, JSON.stringify(cart)) : localStorage.removeItem(KEY); } catch (e) {}
    renderCount();
    document.dispatchEvent(new CustomEvent("cart:change", { detail: cart }));
  }
  function get() { return load() || { restaurant_id: null, restaurant_name: "", items: {} }; }

  function add(rest, item) {
    let cart = get();
    if (cart.restaurant_id && cart.restaurant_id !== rest.id && Object.keys(cart.items).length) {
      if (!confirm(`Your cart has items from ${cart.restaurant_name}. Start a new cart from ${rest.name}?`)) return;
      cart = { restaurant_id: null, items: {} };
    }
    cart.restaurant_id = rest.id;
    cart.restaurant_name = rest.name;
    const cur = cart.items[item.id] || { ...item, qty: 0 };
    cur.qty = Math.min(20, cur.qty + 1);
    cart.items[item.id] = cur;
    save(cart);
  }
  function setQty(itemId, qty) {
    const cart = get();
    if (!cart.items[itemId]) return;
    if (qty <= 0) delete cart.items[itemId]; else cart.items[itemId].qty = Math.min(20, qty);
    save(cart);
  }
  function clear() { save(null); }
  function count() { return Object.values(get().items).reduce((s, i) => s + i.qty, 0); }
  function subtotal() { return Object.values(get().items).reduce((s, i) => s + i.qty * i.price, 0); }
  function payload() { return Object.values(get().items).map(i => ({ item_id: i.id, qty: i.qty })); }

  function renderCount() {
    const el = document.getElementById("cartCount");
    if (!el) return;
    const n = count();
    el.textContent = n;
    el.style.display = n ? "grid" : "none";
  }

  async function api(url, body, method) {
    const opts = { method: method || (body ? "POST" : "GET"), headers: { "Content-Type": "application/json" } };
    if (body) opts.body = JSON.stringify(body);
    const res = await fetch(url, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
    return data;
  }

  let toastTimer;
  function toast(msg, kind) {
    const t = document.getElementById("toast");
    t.textContent = msg;
    t.className = "toast show " + (kind || "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (t.className = "toast"), 2600);
  }

  const money = v => v == null ? "-" : "₹" + Number(v).toLocaleString("en-IN", { maximumFractionDigits: 2 });
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  document.addEventListener("DOMContentLoaded", renderCount);
  return { get, add, setQty, clear, count, subtotal, payload, api, toast, money, esc, renderCount };
})();
