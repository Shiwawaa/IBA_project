(() => {
  "use strict";

  // --- Nav : fond solide au scroll --------------------------------------
  const nav = document.querySelector(".nav");
  const onScroll = () => {
    if (window.scrollY > 40) nav.classList.add("is-scrolled");
    else nav.classList.remove("is-scrolled");
  };
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  // --- Menu mobile ---------------------------------------------------
  const burger = document.querySelector(".nav-burger");
  const mobileMenu = document.querySelector(".nav-mobile-menu");
  if (burger && mobileMenu) {
    burger.addEventListener("click", () => {
      const open = mobileMenu.classList.toggle("is-open");
      burger.textContent = open ? "close" : "menu";
    });
    mobileMenu.querySelectorAll("a").forEach((link) =>
      link.addEventListener("click", () => {
        mobileMenu.classList.remove("is-open");
        burger.textContent = "menu";
      })
    );
  }

  // --- Reveal au scroll --------------------------------------------------
  const revealEls = document.querySelectorAll(".reveal, .reveal-stagger");
  if ("IntersectionObserver" in window) {
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            io.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.15, rootMargin: "0px 0px -60px 0px" }
    );
    revealEls.forEach((el) => io.observe(el));
  } else {
    revealEls.forEach((el) => el.classList.add("is-visible"));
  }

  // --- Compteurs animes (stats) -------------------------------------------
  const counters = document.querySelectorAll("[data-count-to]");
  const animateCount = (el) => {
    const target = parseFloat(el.dataset.countTo);
    const decimals = el.dataset.countDecimals ? parseInt(el.dataset.countDecimals, 10) : 0;
    const duration = 1400;
    const start = performance.now();
    const step = (now) => {
      const progress = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      const value = target * eased;
      el.textContent = decimals ? value.toFixed(decimals) : Math.round(value).toLocaleString("fr-FR");
      if (progress < 1) requestAnimationFrame(step);
      else el.textContent = decimals ? target.toFixed(decimals) : target.toLocaleString("fr-FR");
    };
    requestAnimationFrame(step);
  };

  if ("IntersectionObserver" in window && counters.length) {
    const counterIo = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            animateCount(entry.target);
            counterIo.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.6 }
    );
    counters.forEach((el) => counterIo.observe(el));
  }

  // --- Video hero : ne l'affiche qu'une fois chargee (sinon fond degrade) --
  const heroVideo = document.querySelector(".hero-video");
  if (heroVideo) {
    // Si la video est deja en cache navigateur (retour sur la page,
    // navigation rapide), "canplaythrough" peut s'etre declenche avant
    // qu'on attache l'ecouteur ci-dessous : on verifie donc aussi l'etat
    // courant (readyState) pour ne pas rater l'evenement deja passe.
    if (heroVideo.readyState >= 4) heroVideo.classList.add("is-ready");
    heroVideo.addEventListener("canplaythrough", () => heroVideo.classList.add("is-ready"));
    heroVideo.addEventListener("error", () => heroVideo.remove());
  }
})();
