(() => {
  "use strict";
  const form = document.getElementById("bkp-select");
  if (!form) return;
  const adults = parseInt(form.dataset.adults, 10) || 1;
  const currency = form.dataset.currency;
  const needsReturn = form.dataset.round === "round";
  const totalEl = document.getElementById("bkp-total");
  const btn = document.getElementById("bkp-continue");
  const XAF_PER_EUR = 655.957;
  const locale = document.documentElement.lang === "en" ? "en-GB" : "fr-FR";

  const fmt = (xaf) =>
    currency === "EUR"
      ? (xaf / XAF_PER_EUR).toLocaleString(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + "\u00a0€"
      : Math.round(xaf).toLocaleString(locale) + "\u00a0XAF";

  const update = () => {
    const out = form.querySelector('input[name="out"]:checked');
    const inn = form.querySelector('input[name="in"]:checked');
    const ready = !!out && (!needsReturn || !!inn);
    const sum = (out ? +out.dataset.price : 0) + (inn ? +inn.dataset.price : 0);
    totalEl.textContent = out ? fmt(sum * adults) : "—";
    btn.disabled = !ready;
  };
  form.addEventListener("change", update);
  update();
})();
