(function () {
  "use strict";

  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* Reveal sections as they enter the viewport. */
  var items = document.querySelectorAll(".reveal");
  function revealAll() {
    items.forEach(function (el) { el.classList.add("in"); });
  }
  if (reduceMotion || !("IntersectionObserver" in window)) {
    revealAll();
  } else {
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("in");
          observer.unobserve(entry.target);
        }
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    items.forEach(function (el) { observer.observe(el); });
    /* Safety net: never leave content invisible if the observer does not fire. */
    setTimeout(revealAll, 1400);
  }

  /* Live API badge: ask the public health endpoint for the scheme count. */
  var badge = document.getElementById("apiStatus");
  if (!badge) return;

  var endpoint = "https://scheme-saathi-production.up.railway.app/api/v1/health";
  var controller = "AbortController" in window ? new AbortController() : null;
  var timer = controller ? setTimeout(function () { controller.abort(); }, 8000) : null;

  fetch(endpoint, {
    method: "GET",
    mode: "cors",
    cache: "no-store",
    signal: controller ? controller.signal : undefined
  })
    .then(function (response) {
      if (!response.ok) throw new Error("HTTP " + response.status);
      return response.json();
    })
    .then(function (data) {
      if (timer) clearTimeout(timer);
      if (data && data.ok) {
        badge.textContent = "Live API · " + data.schemes + " schemes loaded";
      } else {
        badge.textContent = "Live API · reachable";
      }
    })
    .catch(function () {
      if (timer) clearTimeout(timer);
      badge.textContent = "Live API · hosted on Railway";
    });
})();
