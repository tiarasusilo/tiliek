/* ==================================================
   TILIEK
   PETA ISU JAVASCRIPT
================================================== */

document.addEventListener("DOMContentLoaded", function () {

    /* ==============================================
       DATA DARI FLASK / SQLITE
    ============================================== */

    const petaIsuData = window.petaIsuData || {};

    const sentimentData = petaIsuData.sentiment || {};
    const trendLabels = petaIsuData.trendLabels || [];
    const trendData = petaIsuData.trend || {};

    const defaultSentiment = {
        positif: 0,
        netral: 0,
        negatif: 0,
        total: 0,
        persentase: [0, 0, 0]
    };


    /* ==============================================
       ELEMENT
    ============================================== */

    const sentimentSelect = document.getElementById("sentimentTopic");
    const trendSelect = document.getElementById("trendTopic");

    const sentimentTotal = document.getElementById("sentimentTotal");

    const positiveValue = document.getElementById("positiveValue");
    const neutralValue = document.getElementById("neutralValue");
    const negativeValue = document.getElementById("negativeValue");


    /* ==============================================
       FORMAT ANGKA
    ============================================== */

    function formatNumber(value) {
        return Number(value || 0).toLocaleString("id-ID");
    }


    /* ==============================================
       SENTIMENT CHART
    ============================================== */

    const sentimentCanvas = document.getElementById("sentimentChart");

    let sentimentChart = null;

    if (sentimentCanvas && typeof Chart !== "undefined") {

        const initialSentiment = sentimentData.all || defaultSentiment;

        sentimentChart = new Chart(sentimentCanvas, {
            type: "doughnut",

            data: {
                labels: ["Positif", "Netral", "Negatif"],

                datasets: [{
                    data: initialSentiment.persentase,

                    backgroundColor: [
                        "#2E7D5B",
                        "#5F6C85",
                        "#C2412D"
                    ],

                    borderWidth: 0,
                    hoverOffset: 7
                }]
            },

            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "72%",

                plugins: {
                    legend: {
                        display: false
                    },

                    tooltip: {
                        backgroundColor: "#14213D",
                        padding: 12,

                        callbacks: {
                            label: function (context) {
                                return context.label + ": " +
                                    context.parsed + "%";
                            }
                        }
                    }
                }
            }
        });

        updateSentimentDisplay(initialSentiment);
    }


    /* ==============================================
       TREND CHART
    ============================================== */

    const trendCanvas = document.getElementById("trendChart");

    let trendChart = null;

    if (trendCanvas && typeof Chart !== "undefined") {

        trendChart = new Chart(trendCanvas, {
            type: "line",

            data: {
                labels: trendLabels,

                datasets: [{
                    label: "Jumlah Berita",
                    data: trendData.all || [],

                    borderColor: "#D7261E",
                    backgroundColor: "rgba(215, 38, 30, 0.08)",

                    borderWidth: 2,
                    pointRadius: 3,
                    pointHoverRadius: 6,
                    pointBackgroundColor: "#D7261E",
                    pointBorderColor: "#FFFFFF",
                    pointBorderWidth: 2,

                    fill: true,
                    tension: 0.35
                }]
            },

            options: {
                responsive: true,
                maintainAspectRatio: false,

                interaction: {
                    intersect: false,
                    mode: "index"
                },

                plugins: {
                    legend: {
                        display: false
                    },

                    tooltip: {
                        backgroundColor: "#14213D",
                        padding: 12,

                        callbacks: {
                            label: function (context) {
                                return context.parsed.y + " berita";
                            }
                        }
                    }
                },

                scales: {
                    x: {
                        grid: {
                            display: false
                        },

                        ticks: {
                            color: "#747B88",
                            maxTicksLimit: 10
                        },

                        border: {
                            display: false
                        }
                    },

                    y: {
                        beginAtZero: true,

                        ticks: {
                            precision: 0,
                            color: "#747B88"
                        },

                        grid: {
                            color: "#E8E8E8"
                        },

                        border: {
                            display: false
                        }
                    }
                }
            }
        });
    }


    /* ==============================================
       UPDATE SENTIMENT DISPLAY
    ============================================== */

    function updateSentimentDisplay(data) {

        if (!data) {
            data = defaultSentiment;
        }

        const percentages = data.persentase || [0, 0, 0];

        if (sentimentTotal) {
            sentimentTotal.textContent = formatNumber(data.total);
        }

        if (positiveValue) {
            positiveValue.textContent = percentages[0] + "%";
        }

        if (neutralValue) {
            neutralValue.textContent = percentages[1] + "%";
        }

        if (negativeValue) {
            negativeValue.textContent = percentages[2] + "%";
        }
    }


    /* ==============================================
       UPDATE SENTIMENT
    ============================================== */

    function updateSentiment(topicId) {

        const selectedData = sentimentData[topicId] || defaultSentiment;

        if (sentimentChart) {

            sentimentChart.data.datasets[0].data =
                selectedData.persentase || [0, 0, 0];

            sentimentChart.update();
        }

        updateSentimentDisplay(selectedData);
    }


    /* ==============================================
       UPDATE TREND
    ============================================== */

    function updateTrend(topicId) {

        const selectedTrend = trendData[topicId] || [];

        if (!trendChart) return;

        trendChart.data.datasets[0].data = selectedTrend;

        trendChart.update();
    }


    /* ==============================================
       EVENT LISTENERS
    ============================================== */

    if (sentimentSelect) {

        sentimentSelect.addEventListener("change", function () {
            updateSentiment(this.value);
        });
    }

    if (trendSelect) {

        trendSelect.addEventListener("change", function () {
            updateTrend(this.value);
        });
    }

});
