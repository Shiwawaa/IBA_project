/* WhatsApp help bubble: offers a human when the visitor seems stuck.
 *
 * Shown when (1) the server says so (e.g. a search found no flight: data-now),
 * (2) a form failed twice on the same page (errors are counted in this tab only), or
 * (3) nothing was done for data-idle seconds on a page where customers fill things in.
 * Closing it hides it for the rest of the visit. Nothing is sent to IBA's server, and the WhatsApp
 * message contains only the page title (no name, e-mail, phone or document).
 */
(function () {
  "use strict";
  var box = document.getElementById("iba-help");
  if (!box) return;

  var store = (function () {
    try { var s = window.sessionStorage; s.setItem("iba-help-test", "1"); s.removeItem("iba-help-test"); return s; }
    catch (e) { return null; }
  })();
  function get(key) { return store ? store.getItem(key) : null; }
  function set(key, value) { if (store) store.setItem(key, value); }

  if (get("iba-help-closed") === "1") return;

  // Message pre-filled in WhatsApp (only with a plain wa.me/<number> link).
  var link = box.querySelector(".iba-help-go");
  if (box.getAttribute("data-text") === "1") {
    var title = document.title.replace(/\s+—\s+IBA$/, "");
    var text = box.getAttribute("data-greeting") + " " + title;
    link.href = box.getAttribute("data-wa") + "?text=" + encodeURIComponent(text);
  }

  var shown = false;
  function show() {
    if (shown) return;
    shown = true;
    box.hidden = false;
  }

  box.querySelector(".iba-help-close").addEventListener("click", function () {
    box.hidden = true;
    set("iba-help-closed", "1");
  });

  // (1) The server asked for it.
  if (box.getAttribute("data-now") === "1") { show(); return; }

  // (2) A form failed twice on this page.
  var errors = document.querySelectorAll(".ct-error, .pay-error, .bkp-errors li, .pg-flash--err, .login-err");
  if (errors.length) {
    var key = "iba-help-errors:" + window.location.pathname;
    var count = parseInt(get(key) || "0", 10) + 1;
    set(key, String(count));
    if (count >= 2) { show(); return; }
  }

  // (3) Idle on a page where customers fill things in.
  var idle = parseInt(box.getAttribute("data-idle") || "0", 10);
  if (idle > 0) {
    var timer = null;
    var reset = function () {
      if (shown) return;
      window.clearTimeout(timer);
      timer = window.setTimeout(show, idle * 1000);
    };
    ["input", "change", "click", "keydown", "scroll", "touchstart"].forEach(function (name) {
      window.addEventListener(name, reset, { passive: true });
    });
    reset();
  }
})();
