/* Графіки статистики читання (Chart.js). Одна серія на графік — одна коричнева гама,
 * без легенди; сітка приглушена; підказка при наведенні; дані дубльовані таблицею. */
(function () {
    "use strict";
    const source = document.getElementById("reading-stats");
    if (!source || !window.Chart) return;
    const stats = JSON.parse(source.textContent);

    const BROWN = "#684b35";
    const RUST = "#a45c25";
    const GRID = "#eee8df";
    const MUTED = "#8b7565";

    Chart.defaults.font.family = '"Nunito", "Segoe UI", Arial, sans-serif';
    Chart.defaults.color = MUTED;

    const common = {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
            legend: { display: false },
            tooltip: {
                backgroundColor: "#302b27",
                padding: 10,
                cornerRadius: 8,
                displayColors: false,
                callbacks: { label: (ctx) => `${ctx.parsed[ctx.chart.options.indexAxis === "y" ? "x" : "y"]} кн.` },
            },
        },
    };
    const bar = {
        backgroundColor: BROWN,
        hoverBackgroundColor: RUST,
        borderRadius: 4,          // заокруглений лише кінець стовпчика (borderSkipped = start)
        maxBarThickness: 28,
    };
    const countAxis = { beginAtZero: true, ticks: { precision: 0 }, grid: { color: GRID }, border: { display: false } };
    const categoryAxis = { grid: { display: false }, border: { color: GRID } };

    const monthly = document.getElementById("chart-monthly");
    if (monthly) {
        new Chart(monthly, {
            type: "bar",
            data: { labels: stats.months, datasets: [{ label: "Прочитано", data: stats.monthly, ...bar }] },
            options: { ...common, scales: { x: categoryAxis, y: countAxis } },
        });
    }

    const genres = document.getElementById("chart-genres");
    if (genres && stats.genres.length) {
        new Chart(genres, {
            type: "bar",
            data: {
                labels: stats.genres.map((g) => g.name),
                datasets: [{ label: "Прочитано", data: stats.genres.map((g) => g.count), ...bar }],
            },
            options: { ...common, indexAxis: "y", scales: { x: countAxis, y: categoryAxis } },
        });
    }
})();
