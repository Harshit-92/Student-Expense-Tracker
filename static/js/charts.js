/* Chart.js rendering for Dashboard (/dashboard) and Reports (/reports). */

(() => {
    const formatINR = (val) => {
        const num = Number(val || 0);
        return (
            "\u20b9" +
            num.toLocaleString("en-IN", {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2,
            })
        );
    };

    const PALETTE = [
        "#4f46e5",
        "#10b981",
        "#f59e0b",
        "#ef4444",
        "#06b6d4",
        "#8b5cf6",
        "#ec4899",
        "#14b8a6",
        "#64748b",
        "#f97316",
    ];

    const readJson = (id) => {
        const el = document.getElementById(id);
        if (!el) {
            return null;
        }
        try {
            return JSON.parse(el.textContent);
        } catch (_err) {
            return null;
        }
    };

    const baseTooltip = {
        callbacks: {
            label: (ctx) => {
                const raw = typeof ctx.parsed === "object" && ctx.parsed !== null ? ctx.parsed.y : ctx.parsed;
                const value = raw !== undefined ? raw : ctx.raw;
                return `${ctx.dataset.label ? ctx.dataset.label + ": " : ""}${formatINR(value)}`;
            },
        },
    };

    const baseAxisY = {
        beginAtZero: true,
        ticks: {
            callback: (value) => "\u20b9" + Number(value).toLocaleString("en-IN"),
        },
        grid: { color: "rgba(148, 163, 184, 0.18)" },
    };

    const initChart = (canvasId, config) => {
        const canvas = document.getElementById(canvasId);
        if (!canvas || typeof Chart === "undefined") {
            return null;
        }
        return new Chart(canvas, config);
    };

    document.addEventListener("DOMContentLoaded", () => {
        if (typeof Chart === "undefined") {
            return;
        }

        Chart.defaults.font.family =
            'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif';
        Chart.defaults.color = "#475569";

        // ----------------------- Dashboard Charts -----------------------
        const dashData = readJson("dashboard-chart-data");
        if (dashData) {
            initChart("dashboardMonthlyChart", {
                type: "line",
                data: {
                    labels: dashData.monthly_labels || [],
                    datasets: [
                        {
                            label: "Monthly Expenses",
                            data: dashData.monthly_expenses || [],
                            borderColor: "#4f46e5",
                            backgroundColor: "rgba(79, 70, 229, 0.12)",
                            borderWidth: 2.5,
                            fill: true,
                            tension: 0.35,
                            pointRadius: 4,
                            pointBackgroundColor: "#4f46e5",
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: false },
                        tooltip: baseTooltip,
                    },
                    scales: {
                        y: baseAxisY,
                        x: { grid: { display: false } },
                    },
                },
            });

            const catLabels = dashData.category_labels || [];
            const catValues = dashData.category_values || [];
            if (catLabels.length > 0) {
                initChart("dashboardCategoryChart", {
                    type: "doughnut",
                    data: {
                        labels: catLabels,
                        datasets: [
                            {
                                data: catValues,
                                backgroundColor: catLabels.map((_, i) => PALETTE[i % PALETTE.length]),
                                borderWidth: 2,
                                borderColor: "#ffffff",
                            },
                        ],
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        cutout: "60%",
                        plugins: {
                            legend: {
                                position: "bottom",
                                labels: { boxWidth: 12, padding: 12 },
                            },
                            tooltip: baseTooltip,
                        },
                    },
                });
            }
        }

        // ------------------------ Reports Charts ------------------------
        const repData = readJson("reports-chart-data");
        if (repData) {
            initChart("reportsIncomeExpenseChart", {
                type: "bar",
                data: {
                    labels: repData.monthly_labels || [],
                    datasets: [
                        {
                            label: "Income",
                            data: repData.monthly_income || [],
                            backgroundColor: "#10b981",
                            borderRadius: 5,
                        },
                        {
                            label: "Expenses",
                            data: repData.monthly_expense || [],
                            backgroundColor: "#ef4444",
                            borderRadius: 5,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: "bottom" },
                        tooltip: baseTooltip,
                    },
                    scales: {
                        y: baseAxisY,
                        x: { grid: { display: false } },
                    },
                },
            });

            initChart("reportsMonthlyChart", {
                type: "line",
                data: {
                    labels: repData.monthly_labels || [],
                    datasets: [
                        {
                            label: "Monthly Expenses",
                            data: repData.monthly_expense || [],
                            borderColor: "#4f46e5",
                            backgroundColor: "rgba(79, 70, 229, 0.12)",
                            borderWidth: 2.5,
                            fill: true,
                            tension: 0.35,
                            pointRadius: 3.5,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { display: false }, tooltip: baseTooltip },
                    scales: { y: baseAxisY, x: { grid: { display: false } } },
                },
            });

            initChart("reportsDailyChart", {
                type: "bar",
                data: {
                    labels: repData.daily_labels || [],
                    datasets: [
                        {
                            label: "Daily Expenses",
                            data: repData.daily_values || [],
                            backgroundColor: "#6366f1",
                            borderRadius: 4,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { display: false }, tooltip: baseTooltip },
                    scales: { y: baseAxisY, x: { grid: { display: false } } },
                },
            });

            initChart("reportsWeeklyChart", {
                type: "bar",
                data: {
                    labels: repData.weekly_labels || [],
                    datasets: [
                        {
                            label: "Weekly Expenses",
                            data: repData.weekly_values || [],
                            backgroundColor: "#06b6d4",
                            borderRadius: 5,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { display: false }, tooltip: baseTooltip },
                    scales: { y: baseAxisY, x: { grid: { display: false } } },
                },
            });

            if ((repData.category_labels || []).length > 0) {
                initChart("reportsCategoryChart", {
                    type: "doughnut",
                    data: {
                        labels: repData.category_labels,
                        datasets: [
                            {
                                data: repData.category_values || [],
                                backgroundColor: repData.category_labels.map(
                                    (_, i) => PALETTE[i % PALETTE.length]
                                ),
                                borderWidth: 2,
                                borderColor: "#ffffff",
                            },
                        ],
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        cutout: "58%",
                        plugins: {
                            legend: { position: "bottom", labels: { boxWidth: 12, padding: 12 } },
                            tooltip: baseTooltip,
                        },
                    },
                });
            }

            if ((repData.yearly_labels || []).length > 0) {
                initChart("reportsYearlyChart", {
                    type: "bar",
                    data: {
                        labels: repData.yearly_labels,
                        datasets: [
                            {
                                label: "Yearly Expenses",
                                data: repData.yearly_expense || [],
                                backgroundColor: "#f59e0b",
                                borderRadius: 6,
                                maxBarThickness: 64,
                            },
                        ],
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: { legend: { display: false }, tooltip: baseTooltip },
                        scales: { y: baseAxisY, x: { grid: { display: false } } },
                    },
                });
            }

            if ((repData.person_labels || []).length > 0) {
                initChart("reportsPersonChart", {
                    type: "bar",
                    data: {
                        labels: repData.person_labels,
                        datasets: [
                            {
                                label: "Total Given (Lent + Repaid)",
                                data: repData.person_given || [],
                                backgroundColor: "#4f46e5",
                                borderRadius: 5,
                            },
                            {
                                label: "Total Received (Borrowed + Repaid Back)",
                                data: repData.person_received || [],
                                backgroundColor: "#10b981",
                                borderRadius: 5,
                            },
                        ],
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                            legend: { position: "bottom" },
                            tooltip: baseTooltip,
                        },
                        scales: { y: baseAxisY, x: { grid: { display: false } } },
                    },
                });
            }
        }
    });
})();
