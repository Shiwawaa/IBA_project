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
    const setMenu = (open) => {
      mobileMenu.classList.toggle("is-open", open);
      burger.textContent = open ? "close" : "menu";
      burger.setAttribute("aria-expanded", String(open));
    };
    burger.addEventListener("click", () => setMenu(!mobileMenu.classList.contains("is-open")));
    mobileMenu.querySelectorAll("a").forEach((link) => link.addEventListener("click", () => setMenu(false)));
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
      { threshold: 0, rootMargin: "0px 0px -8% 0px" }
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

  // --- Ciel : fige l'avion si l'utilisateur prefere reduire les animations --
  const skySvg = document.querySelector(".sky-svg");
  if (skySvg && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    skySvg.pauseAnimations();
  }

  // --- Services : billets empiles en vrac qui se rangent au scroll --------
  const ticketGrid = document.querySelector(".tickets-grid");
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  // Grands ecrans uniquement : sur mobile les billets forment un carrousel (voir plus bas).
  const pileMq = window.matchMedia("(min-width: 761px)");
  if (ticketGrid && !reduceMotion) {
    const tickets = Array.from(ticketGrid.querySelectorAll(".ticket"));
    // Desordre fixe [x, y, rotation] (pas aleatoire) : la pile est la meme a chaque visite.
    const messy = [[-40, 10, -9], [55, -18, 6], [-70, 24, -14], [30, -8, 11],
                   [60, 16, -4], [-25, -24, 15], [45, 6, -11], [-55, -12, 5]];
    const clamp01 = (x) => Math.min(Math.max(x, 0), 1);
    const easeInOut = (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
    let offsets = [];

    // offsetLeft/offsetTop ignorent les transforms : on mesure la place
    // "rangee" de chaque billet et l'ecart jusqu'au centre de la pile.
    const measure = () => {
      const pileX = ticketGrid.clientWidth / 2;
      const pileY = tickets[0].offsetHeight * 0.8;
      const spread = Math.min(ticketGrid.clientWidth / 1100, 1);
      offsets = tickets.map((t, i) => {
        const [jx, jy, rot] = messy[i % messy.length];
        return {
          x: pileX + jx * spread - (t.offsetLeft + t.offsetWidth / 2),
          y: pileY + jy - (t.offsetTop + t.offsetHeight / 2),
          r: rot,
        };
      });
    };

    // 0 = pile (haut de la grille a 90 % de l'ecran), 1 = range (a 15 %).
    // Le billet du dessus part en premier, les suivants avec un leger retard.
    const reset = () => {
      ticketGrid.classList.remove("is-shuffling");
      tickets.forEach((t) => {
        ["--tx", "--ty", "--tr", "--ts"].forEach((v) => t.style.removeProperty(v));
        t.style.zIndex = "";
      });
    };

    const update = () => {
      if (!pileMq.matches) return;
      const vh = window.innerHeight;
      const progress = clamp01((vh * 0.9 - ticketGrid.getBoundingClientRect().top) / (vh * 0.75));
      ticketGrid.classList.toggle("is-shuffling", progress < 1);
      tickets.forEach((t, i) => {
        const delay = (i / (tickets.length - 1)) * 0.3;
        const k = 1 - easeInOut(clamp01((progress - delay) / 0.7));
        const o = offsets[i];
        t.style.setProperty("--tx", `${(o.x * k).toFixed(1)}px`);
        t.style.setProperty("--ty", `${(o.y * k).toFixed(1)}px`);
        t.style.setProperty("--tr", `${(o.r * k).toFixed(2)}deg`);
        t.style.setProperty("--ts", (1 - 0.06 * k).toFixed(3));
        t.style.zIndex = k > 0 ? String(tickets.length - i) : "";
      });
    };

    let ticking = false;
    window.addEventListener("scroll", () => {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(() => {
        ticking = false;
        update();
      });
    }, { passive: true });
    const relayout = () => {
      if (!pileMq.matches) {
        reset();
        return;
      }
      measure();
      update();
    };
    window.addEventListener("resize", relayout);
    window.addEventListener("load", relayout);
    pileMq.addEventListener("change", relayout);
    relayout();
  }

  // --- Services (mobile) : points indicateurs du carrousel de billets -----
  // Le defilement lui-meme est natif (scroll-snap) : aucun calcul au scroll.
  if (ticketGrid && "IntersectionObserver" in window) {
    const tickets = Array.from(ticketGrid.querySelectorAll(".ticket"));
    const dots = document.createElement("div");
    dots.className = "tickets-dots";
    const dotButtons = tickets.map((t, i) => {
      const dot = document.createElement("button");
      dot.type = "button";
      dot.setAttribute("aria-label", `Billet ${i + 1} : ${t.querySelector("h3").textContent}`);
      dot.addEventListener("click", () => {
        ticketGrid.scrollTo({
          left: t.offsetLeft - (ticketGrid.clientWidth - t.offsetWidth) / 2,
          behavior: reduceMotion ? "auto" : "smooth",
        });
      });
      dots.appendChild(dot);
      return dot;
    });
    ticketGrid.after(dots);

    const dotIo = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          const i = tickets.indexOf(entry.target);
          dotButtons.forEach((d, j) => d.setAttribute("aria-current", String(i === j)));
        });
      },
      { root: ticketGrid, threshold: 0.6 }
    );
    tickets.forEach((t) => dotIo.observe(t));
  }

  // --- Reservation (mobile) : panneau qui monte depuis le bas ------------
  const bk = document.getElementById("reservation");
  const bkLaunch = document.querySelector(".bk-launch");
  const sheetMq = window.matchMedia("(max-width: 760px)");
  if (bk && bkLaunch) {
    const bkClose = bk.querySelector(".bk-sheet-close");
    const bkBackdrop = document.querySelector(".bk-backdrop");

    const setSheet = (open) => {
      bk.classList.toggle("is-open", open);
      document.body.classList.toggle("bk-sheet-open", open);
      bkLaunch.setAttribute("aria-expanded", String(open));
      if (open) {
        bk.setAttribute("role", "dialog");
        bk.setAttribute("aria-modal", "true");
        bkClose.focus({ preventScroll: true });
      } else {
        bk.removeAttribute("role");
        bk.removeAttribute("aria-modal");
      }
    };
    const closeSheet = () => {
      if (!bk.classList.contains("is-open")) return;
      setSheet(false);
      bkLaunch.focus({ preventScroll: true });
    };

    bkLaunch.addEventListener("click", () => setSheet(true));
    bkClose.addEventListener("click", closeSheet);
    bkBackdrop.addEventListener("click", closeSheet);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeSheet();
    });
    // Repasse en affichage normal si l'ecran s'elargit (rotation, fenetre).
    sheetMq.addEventListener("change", () => {
      if (!sheetMq.matches) setSheet(false);
    });

    // Liens "#reservation" (ex. "Nouvelle recherche" depuis les pages de vols).
    const openFromHash = () => {
      if (sheetMq.matches && location.hash.startsWith("#reservation")) setSheet(true);
    };
    window.addEventListener("hashchange", openFromHash);
    openFromHash();
  }

  // --- Video hero ----------------------------------------------------------
  // Visible des le depart : l'image "poster" s'affiche pendant le chargement.
  // (Avant, la video restait cachee jusqu'a "canplaythrough", c.-a-d. quasiment
  // tout le fichier telecharge : hero noir pendant plusieurs secondes.)
  const heroVideo = document.querySelector(".hero-video");
  if (heroVideo) heroVideo.addEventListener("error", () => heroVideo.remove());
})();
