async function loadMonthlySeries() {
    const canvas = document.getElementById("lineChart");
    if (!canvas) return;

    const response = await fetch("/api/dashboard/serie-mensal");
    if (!response.ok) return;

    const payload = await response.json();

    new Chart(canvas, {
        type: "line",
        data: {
            labels: payload.labels,
            datasets: [
                {
                    label: "Receitas",
                    data: payload.receitas,
                    borderColor: "#15803d",
                    backgroundColor: "rgba(21, 128, 61, 0.12)",
                    fill: true,
                    tension: 0.3
                },
                {
                    label: "Despesas",
                    data: payload.despesas,
                    borderColor: "#b91c1c",
                    backgroundColor: "rgba(185, 28, 28, 0.12)",
                    fill: true,
                    tension: 0.3
                }
            ]
        },
        options: {
            responsive: true,
            plugins: {
                legend: { position: "bottom" }
            }
        }
    });
}

function loadCategoryPie() {
    const canvas = document.getElementById("pieChart");
    const jsonNode = document.getElementById("pie-data");
    if (!canvas || !jsonNode) return;

    let categoryRows = [];
    try {
        categoryRows = JSON.parse(jsonNode.textContent || "[]");
    } catch (err) {
        return;
    }

    const labels = categoryRows.map((row) => row.nome);
    const values = categoryRows.map((row) => Number(row.total || 0));
    const colors = categoryRows.map((row) => row.cor || "#808080");

    new Chart(canvas, {
        type: "doughnut",
        data: {
            labels,
            datasets: [{
                data: values,
                backgroundColor: colors,
                hoverOffset: 8
            }]
        },
        options: {
            responsive: true,
            plugins: {
                legend: { position: "bottom" }
            }
        }
    });
}

loadMonthlySeries();
loadCategoryPie();
