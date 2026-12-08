/* Chart.js rendering for dashboards. All data is page-provided JSON. */
(function () {
  "use strict";

  const PALETTE = ["#1657a8", "#0f9d76", "#b7791f", "#6b5bd2", "#b42318", "#0a2540", "#2b7ddb", "#d97706"];

  function parse(canvas) {
    try {
      return JSON.parse(canvas.getAttribute("data-chart") || "{}");
    } catch (error) {
      return {};
    }
  }

  function label(key) {
    return String(key || "")
      .replace(/_/g, " ")
      .replace(/\b\w/g, (char) => char.toUpperCase());
  }

  function objectToDoughnut(data) {
    const labels = Object.keys(data).map(label);
    const values = Object.keys(data).map((key) => Number(data[key]) || 0);
    return {
      type: "doughnut",
      data: {
        labels,
        datasets: [
          {
            data: values,
            backgroundColor: PALETTE.slice(0, Math.max(labels.length, 1)),
            borderWidth: 0,
            hoverOffset: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "62%",
        plugins: {
          legend: { position: "bottom", labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true, font: { size: 11, family: "Manrope" } } },
        },
      },
    };
  }

  function objectToBar(data) {
    const labels = Object.keys(data).map(label);
    const values = Object.keys(data).map((key) => Number(data[key]) || 0);
    return {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            data: values,
            backgroundColor: "rgba(22, 87, 168, 0.82)",
            borderRadius: 8,
            maxBarThickness: 38,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { grid: { display: false }, ticks: { font: { size: 10, family: "Manrope" } } },
          y: { beginAtZero: true, grid: { color: "rgba(226,232,242,0.9)" }, ticks: { precision: 0, font: { size: 10 } } },
        },
      },
    };
  }

  function timeseries(data) {
    return {
      type: "line",
      data: {
        labels: (data.labels || []).map((key) => {
          const parts = String(key).split("-");
          if (parts.length < 2) return key;
          const date = new Date(Number(parts[0]), Number(parts[1]) - 1, 1);
          return date.toLocaleDateString("en-IN", { month: "short", year: "2-digit" });
        }),
        datasets: [
          {
            label: "New citizens",
            data: data.signups || [],
            borderColor: "#1657a8",
            backgroundColor: "rgba(22, 87, 168, 0.12)",
            tension: 0.35,
            fill: true,
            pointRadius: 3,
          },
          {
            label: "Eligibility checks",
            data: data.checks || [],
            borderColor: "#0f9d76",
            backgroundColor: "rgba(15, 157, 118, 0.1)",
            tension: 0.35,
            fill: true,
            pointRadius: 3,
          },
          {
            label: "Applications",
            data: data.applications || [],
            borderColor: "#b7791f",
            backgroundColor: "rgba(183, 121, 31, 0.1)",
            tension: 0.35,
            fill: true,
            pointRadius: 3,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { position: "bottom", labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true, font: { size: 11, family: "Manrope" } } },
        },
        scales: {
          x: { grid: { display: false }, ticks: { font: { size: 10, family: "Manrope" } } },
          y: { beginAtZero: true, grid: { color: "rgba(226,232,242,0.9)" }, ticks: { precision: 0, font: { size: 10 } } },
        },
      },
    };
  }

  function eligibilityDonut(data) {
    return {
      type: "doughnut",
      data: {
        labels: ["Eligible", "Needs info", "Not eligible"],
        datasets: [
          {
            data: [Number(data.eligible) || 0, Number(data.potential) || 0, Number(data.ineligible) || 0],
            backgroundColor: ["#0f9d76", "#b7791f", "#cdd6e3"],
            borderWidth: 0,
            hoverOffset: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "66%",
        plugins: { legend: { display: false }, tooltip: { enabled: true } },
      },
    };
  }

  function build(canvas) {
    const data = parse(canvas);
    const chartType = canvas.getAttribute("data-chart-type") || "";
    const id = canvas.id || "";

    if (id === "eligibilityDonut") return eligibilityDonut(data);
    if (id === "adminActivityChart" || id === "analyticsTimeseries") return timeseries(data);
    if (id === "adminVerdictChart" || chartType === "verdict") return objectToDoughnut(data);
    if (chartType === "doughnut") return objectToDoughnut(data);
    if (chartType === "bar") return objectToBar(data);
    if (data && data.labels && data.signups) return timeseries(data);
    return objectToDoughnut(data);
  }

  function boot() {
    if (typeof window.Chart === "undefined") return;
    window.Chart.defaults.font.family = "Manrope, Segoe UI, sans-serif";
    window.Chart.defaults.color = "#5b6b82";
    document.querySelectorAll("canvas[data-chart]").forEach((canvas) => {
      if (canvas.dataset.chartReady) return;
      const config = build(canvas);
      try {
        new window.Chart(canvas.getContext("2d"), config);
        canvas.dataset.chartReady = "1";
      } catch (error) {
        /* A missing or malformed chart must never break the page. */
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
