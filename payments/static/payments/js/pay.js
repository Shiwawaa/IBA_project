/* Payment pages: the transaction reference and proof are only needed for manual methods.
   For an online method (data-online="1") the customer is sent to the provider's secure page. */
(function () {
  "use strict";
  var radios = document.querySelectorAll('input[name="method"]');
  var proof = document.querySelector(".pay-proof--manual");
  if (!radios.length || !proof) return;
  function update() {
    var chosen = document.querySelector('input[name="method"]:checked');
    proof.hidden = Boolean(chosen && chosen.getAttribute("data-online") === "1");
  }
  radios.forEach(function (r) { r.addEventListener("change", update); });
  update();
})();
