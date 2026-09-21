(() => {
  "use strict";

  const root = document.getElementById("reservation");
  if (!root) return;

  const $ = (sel, ctx = root) => ctx.querySelector(sel);
  const $$ = (sel, ctx = root) => Array.from(ctx.querySelectorAll(sel));
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
  const pad = (n) => String(n).padStart(2, "0");
  const todayISO = () => { const d = new Date(); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; };
  const prettyDate = (iso) => new Date(iso + "T12:00:00").toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short" });

  /* ------------------------------------------------------------------ onglets */
  const tabs = $$(".bk-tab");
  const panels = { "bk-tab-flights": $("#bk-panel-flights"), "bk-tab-manage": $("#bk-panel-manage") };
  const selectTab = (tab, focus = false) => {
    tabs.forEach((t) => {
      const on = t === tab;
      t.classList.toggle("is-active", on);
      t.setAttribute("aria-selected", on);
      t.tabIndex = on ? 0 : -1;
      panels[t.id].hidden = !on;
    });
    if (focus) tab.focus();
  };
  tabs.forEach((tab, i) => {
    tab.addEventListener("click", () => selectTab(tab));
    tab.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        e.preventDefault();
        selectTab(tabs[(i + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length], true);
      }
    });
  });
  if (location.hash === "#reservation-gerer") selectTab($("#bk-tab-manage"));

  /* -------------------------------------------- champs : erreurs & boutons */
  const setError = (field, msg) => {
    const p = $(".bk-error", field);
    field.classList.toggle("has-error", !!msg);
    const input = $("input:not([type=hidden])", field);
    if (input) input.setAttribute("aria-invalid", msg ? "true" : "false");
    if (!p) return;
    p.textContent = msg || "";
    p.hidden = !msg;
  };
  const setButton = (btn, valid) => {
    btn.classList.toggle("is-disabled", !valid);
    btn.setAttribute("aria-disabled", String(!valid));
  };

  /* =============================================================== VOLS === */
  const form = $("#bk-panel-flights");
  const f = {
    origin: $('[data-field="origin"]'), destination: $('[data-field="destination"]'),
    depart: $('[data-field="depart"]'), ret: $('[data-field="return"]'),
  };
  const originCode = $('input[name="origin"]'), destCode = $('input[name="destination"]');
  const departInput = $("#bk-depart"), returnInput = $("#bk-return");
  const hint = $("#bk-hint"), submit = $(".bk-submit", form);
  const state = { touched: new Set(), routeDates: null, routeError: "", routeToken: 0 };
  const isRound = () => form.elements.trip.value === "round";

  /* -- liste d'aéroports en temps réel (autocomplétion) -- */
  let openLists = 0;
  const heroInner = root.closest(".hero-inner");
  function airportCombobox(field, otherCode, markServed) {
    const input = $(".bk-text", field), hidden = $('input[type="hidden"]', field), list = $(".bk-list", field);
    const wrap = $(".bk-input", field);
    let items = [], active = -1, ctrl = null;

    // Place la liste sous le champ (ou au-dessus s'il manque de place) et lui donne la hauteur disponible.
    const place = () => {
      const r = wrap.getBoundingClientRect();
      const below = window.innerHeight - r.bottom - 16, above = r.top - 16;
      const up = below < 240 && above > below;
      list.style.maxHeight = Math.max(160, Math.min(340, up ? above : below)) + "px";
      if (up) { list.style.top = "auto"; list.style.bottom = (field.offsetHeight - wrap.offsetTop + 4) + "px"; }
      else { list.style.bottom = "auto"; list.style.top = (wrap.offsetTop + wrap.offsetHeight + 4) + "px"; }
    };

        // S'il manque de place sous le champ, fait défiler la page pour que toute la liste soit visible.
    const ensureRoom = () => {
      const r = wrap.getBoundingClientRect();
      const below = window.innerHeight - r.bottom - 16;
      if (below >= 380) return;
      const html = document.documentElement, prev = html.style.scrollBehavior;
      html.style.scrollBehavior = "auto";                       // saut immédiat (pas d'animation) pour mesurer juste
      window.scrollBy(0, Math.min(380 - below, Math.max(0, r.top - 100)));
      html.style.scrollBehavior = prev;
    };
    const reflow = () => { if (!list.hidden) place(); };   // recalcule la hauteur pendant/après le défilement
    window.addEventListener("scroll", reflow, { passive: true });
    window.addEventListener("resize", reflow);
    
    const open = () => {
      if (list.hidden) openLists++;
      list.hidden = false;
      input.setAttribute("aria-expanded", "true");
      heroInner && heroInner.classList.add("is-picking");   // passe la liste au-dessus de la barre de statistiques
      place();
    };
    const close = () => {
      if (!list.hidden) openLists--;
      list.hidden = true;
      input.setAttribute("aria-expanded", "false");
      active = -1;
      input.removeAttribute("aria-activedescendant");
      heroInner && heroInner.classList.toggle("is-picking", openLists > 0);
    };
    const highlight = (i) => {
      $$(".bk-opt", list).forEach((li, idx) => li.classList.toggle("is-active", idx === i));
      active = i;
      if (i >= 0) { input.setAttribute("aria-activedescendant", `${list.id}-${i}`); $$(".bk-opt", list)[i].scrollIntoView({ block: "nearest" }); }
    };
    const render = () => {
      list.innerHTML = items.length
        ? items.map((a, i) => `<li role="option" id="${list.id}-${i}" class="bk-opt" data-i="${i}"><strong>${esc(a.city)}</strong><span class="bk-code">${a.served ? '<i class="bk-served">Vols</i>' : ""}${esc(a.code)}</span><small>${esc(a.name)} · ${esc(a.country)}</small></li>`).join("")
        : '<li class="bk-empty">Aucun aéroport trouvé</li>';
      open();
    };
    const load = async (q) => {
      if (ctrl) ctrl.abort();
      ctrl = new AbortController();
      const url = new URL(root.dataset.airportsUrl, location.origin);
      url.searchParams.set("q", q);
      if (otherCode.value) url.searchParams.set("exclude", otherCode.value);
      if (markServed && otherCode.value) url.searchParams.set("origin", otherCode.value);
      try {
        const r = await fetch(url, { signal: ctrl.signal, headers: { Accept: "application/json" } });
        if (!r.ok) throw new Error(r.status);
        items = (await r.json()).results;
        render();
      } catch (e) {
        if (e.name === "AbortError") return;
        list.innerHTML = '<li class="bk-empty">Service indisponible, réessayez.</li>';
        open();
      }
    };
    const choose = (i) => {
      const a = items[i];
      if (!a) return;
      input.value = `${a.city} (${a.code})`;
      hidden.value = a.code;
      close();
      onRouteChange();
    };

    input.addEventListener("focus", () => { ensureRoom(); if (!hidden.value) load(input.value.trim()); });
    input.addEventListener("input", debounce(() => {
      hidden.value = "";
      onRouteChange();
      load(input.value.trim());
    }, 180));
    input.addEventListener("keydown", (e) => {
      const n = items.length;
      if (e.key === "ArrowDown") { e.preventDefault(); if (list.hidden) load(input.value.trim()); else highlight(Math.min(active + 1, n - 1)); }
      else if (e.key === "ArrowUp") { e.preventDefault(); highlight(Math.max(active - 1, 0)); }
      else if (e.key === "Enter" && !list.hidden && active >= 0) { e.preventDefault(); choose(active); }
      else if (e.key === "Escape") close();
    });
    input.addEventListener("blur", () => {
      setTimeout(() => {
        if (!hidden.value && items.length === 1 && input.value.trim()) choose(0);
        close();
        state.touched.add(field.dataset.field);
        refresh();
      }, 120);
    });
    list.addEventListener("mousedown", (e) => {
      const li = e.target.closest("[data-i]");
      if (li) { e.preventDefault(); choose(+li.dataset.i); }
    });
    return { input, hidden, clear() { input.value = ""; hidden.value = ""; } };
  }
  const originBox = airportCombobox(f.origin, destCode, false);
  const destBox = airportCombobox(f.destination, originCode, true);

  /* -- disponibilité réelle de la ligne : jours ayant des vols vendables -- */
  async function onRouteChange() {
    const token = ++state.routeToken;
    state.routeDates = null;
    state.routeError = "";
    hint.hidden = true;
    if (originCode.value && destCode.value && originCode.value === destCode.value) {
      state.routeError = "L'arrivée doit être différente du départ";
      state.touched.add("destination");
    } else if (originCode.value && destCode.value) {
      try {
        const url = new URL(root.dataset.datesUrl, location.origin);
        url.searchParams.set("origin", originCode.value);
        url.searchParams.set("destination", destCode.value);
        const r = await fetch(url, { headers: { Accept: "application/json" } });
        const data = await r.json();
        if (token !== state.routeToken) return;
        state.routeDates = data.dates;
        if (!data.dates.length) { state.routeError = "Aucun vol programmé entre ces deux villes pour le moment"; state.touched.add("destination"); }
        else {
          hint.hidden = false;
          $("span:last-child", hint).textContent =
            "Prochains vols : " + data.dates.slice(0, 4).map(prettyDate).join(", ") + (data.dates.length > 4 ? " …" : "");
        }
      } catch (_) { /* si le service est injoignable, la page de résultats revérifie de toute façon */ }
    }
    refresh();
  }

  /* -- règles de validation -- */
  const flightErrors = () => {
    const e = {};
    const typedO = originBox.input.value.trim(), typedD = destBox.input.value.trim();
    if (!originCode.value) e.origin = typedO ? "Sélectionnez un aéroport dans la liste" : "Le champ Départ est obligatoire";
    if (!destCode.value) e.destination = typedD ? "Sélectionnez un aéroport dans la liste" : "Le champ Arrivée est obligatoire";
    else if (state.routeError) e.destination = state.routeError;
    const routeOk = originCode.value && destCode.value && !state.routeError;
    if (routeOk) {
      if (!departInput.value) e.depart = "Le champ Date de départ est obligatoire";
      else if (departInput.value < todayISO()) e.depart = "La date de départ est déjà passée";
      if (isRound()) {
        if (!returnInput.value) e.ret = "Le champ Retour est obligatoire";
        else if (departInput.value && returnInput.value < departInput.value) e.ret = "Le retour doit être après le départ";
      }
    } else {
      e.depart = "Le champ Date de départ est obligatoire";
      if (isRound()) e.ret = "Le champ Retour est obligatoire";
    }
    return e;
  };
  const keyToField = { origin: "origin", destination: "destination", depart: "depart", ret: "return" };

  function refresh(force = false) {
    const routeOk = originCode.value && destCode.value && !state.routeError;
    departInput.disabled = !routeOk;
    returnInput.disabled = !routeOk || !isRound();
    if (!isRound()) returnInput.value = "";
    departInput.min = todayISO();
    returnInput.min = departInput.value || todayISO();
    if (returnInput.value && departInput.value && returnInput.value < departInput.value) returnInput.value = "";

    const errs = flightErrors();
    Object.entries(f).forEach(([key, el]) => {
      const name = el.dataset.field;
      const msg = errs[key === "ret" ? "ret" : key];
      setError(el, force || state.touched.has(name) ? msg : "");
    });
    setButton(submit, Object.keys(errs).length === 0);
    return errs;
  }

  [departInput, returnInput].forEach((el) => {
    el.addEventListener("change", () => { state.touched.add(el === departInput ? "depart" : "return"); refresh(); });
    el.addEventListener("blur", () => { state.touched.add(el === departInput ? "depart" : "return"); refresh(); });
  });
  $$('input[name="trip"]', form).forEach((r) => r.addEventListener("change", () => refresh()));

  form.addEventListener("submit", (e) => {
    const errs = refresh(true);
    const first = Object.keys(errs)[0];
    if (first) {
      e.preventDefault();
      const target = { origin: originBox.input, destination: destBox.input, depart: departInput, ret: returnInput }[first];
      if (target && !target.disabled) target.focus();
      return;
    }
    submit.classList.add("is-loading");
  });
  refresh();

  /* ====================================================== GÉRER RÉSERVATION */
  const mform = $("#bk-panel-manage");
  const pnr = $("#bk-pnr"), lastName = $("#bk-lastname");
  const mSubmit = $(".bk-submit", mform), mError = $("#bk-manage-error");
  const mTouched = new Set();
  const mErrors = () => {
    const e = {};
    const v = pnr.value.trim();
    if (!v) e.pnr = "Le champ Numéro de réservation est obligatoire";
    else if (!/^[A-Za-z0-9]{5,50}$/.test(v)) e.pnr = "Numéro invalide : lettres et chiffres uniquement, 5 à 50 caractères";
    if (lastName.value.trim().length < 2) e.last_name = "Le champ Nom de famille est obligatoire";
    return e;
  };
  const mRefresh = (force = false) => {
    const errs = mErrors();
    $$("[data-field]", mform).forEach((el) => {
      const key = el.dataset.field;
      setError(el, force || mTouched.has(key) ? errs[key] : "");
    });
    setButton(mSubmit, !Object.keys(errs).length);
    return errs;
  };
  [pnr, lastName].forEach((el) => {
    el.addEventListener("input", () => { mError.hidden = true; mRefresh(); });
    el.addEventListener("blur", () => { mTouched.add(el === pnr ? "pnr" : "last_name"); mRefresh(); });
  });
  pnr.addEventListener("input", () => { pnr.value = pnr.value.toUpperCase(); });

  mform.addEventListener("submit", async (e) => {
    e.preventDefault();
    const errs = mRefresh(true);
    if (Object.keys(errs).length) { (errs.pnr ? pnr : lastName).focus(); return; }
    mSubmit.classList.add("is-loading");
    mError.hidden = true;
    try {
      const r = await fetch(mform.action, {
        method: "POST", body: new FormData(mform),
        headers: { "X-Requested-With": "XMLHttpRequest", Accept: "application/json" },
      });
      const data = await r.json();
      if (r.ok && data.ok) { window.location.assign(data.url); return; }
      mError.textContent = data.error || "Une erreur est survenue.";
    } catch (_) {
      mError.textContent = "Connexion impossible. Vérifiez votre réseau et réessayez.";
    }
    mError.hidden = false;
    mSubmit.classList.remove("is-loading");
  });
  mRefresh();
})();