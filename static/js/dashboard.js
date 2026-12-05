/* ============================================================
   SalesSense AI – Dashboard Charts & KPI Loader
   ============================================================ */

// ── Palette ──────────────────────────────────────────────────
const COLORS = {
  blue:   '#3b82f6', indigo: '#6366f1', green:  '#22c55e',
  cyan:   '#06b6d4', red:    '#ef4444', amber:  '#f59e0b',
  purple: '#8b5cf6', pink:   '#ec4899', orange: '#f97316',
  teal:   '#14b8a6', rose:   '#f43f5e', lime:   '#84cc16',
};

const PALETTE = Object.values(COLORS);

const DOUGHNUT_COLORS = [
  '#3b82f6','#6366f1','#22c55e','#f59e0b',
  '#ef4444','#06b6d4','#8b5cf6','#ec4899','#f97316',
];

// ── Helper: hide the loading overlay ─────────────────────────
// The CSS now makes .chart-loading an absolute overlay on top of the
// canvas.  We just add the .hidden class – the canvas was always visible.
function showChart(loaderId) {
  const loader = document.getElementById(loaderId);
  if (loader) loader.classList.add('hidden');
}

function showEmpty(loaderId, msg = 'No data available') {
  const loader = document.getElementById(loaderId);
  if (loader) {
    loader.classList.remove('hidden');   // keep visible as error state
    loader.innerHTML = `<div style="font-size:28px;margin-bottom:4px">📭</div><span>${msg}</span>`;
  }
}

// ── Helper: safe fetch ────────────────────────────────────────
async function fetchJSON(url) {
  try {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return await r.json();
  } catch (e) {
    console.error(`fetchJSON(${url}):`, e);
    return null;
  }
}

// ── Helper: format currency ───────────────────────────────────
function fmtINR(val) {
  if (val >= 1e7)  return '\u20b9' + (val / 1e7).toFixed(1) + 'Cr';
  if (val >= 1e5)  return '\u20b9' + (val / 1e5).toFixed(1) + 'L';
  if (val >= 1000) return '\u20b9' + (val / 1000).toFixed(1) + 'K';
  return '\u20b9' + val.toFixed(2);
}

// Common options applied to every chart:
// maintainAspectRatio:false tells Chart.js to fill the CSS container
// rather than enforcing a fixed aspect ratio from a 0-height canvas.
const BASE = { responsive: true, maintainAspectRatio: false };

// ── KPI Loader ────────────────────────────────────────────────
async function loadKPIs() {
  const data = await fetchJSON('/api/kpis');
  if (!data) return;

  const set = (id, val) => {
    const el = document.getElementById(id);
    if (el) { el.textContent = val; el.classList.remove('loading'); }
  };
  // SalesSense AI: Jan 2025 – Nov 2026 (23 months, sourced from bbd_sales)
  set('kpi-customers',   data.total_customers.toLocaleString('en-IN'));   // unique buyers
  set('kpi-orders',      data.total_orders.toLocaleString('en-IN'));       // all 5,000 orders
  set('kpi-revenue',     fmtINR(data.total_revenue));                      // recognized revenue
  set('kpi-success-pay', data.successful_payments.toLocaleString('en-IN')); // active orders
  set('kpi-failed-pay',  data.failed_payments.toLocaleString('en-IN'));    // cancelled
  set('kpi-complaints',  data.total_complaints.toLocaleString('en-IN'));   // returned
  set('kpi-products',    data.total_products.toLocaleString('en-IN'));     // unique products
  set('kpi-aov',         fmtINR(data.avg_order_value));
}

// ── Chart: Orders by Status (Doughnut) ───────────────────────
async function loadOrdersStatus() {
  const d = await fetchJSON('/api/charts/orders_by_status');
  if (!d || !d.labels.length) { showEmpty('load-orders-status'); return; }

  const statusColors = {
    Delivered:  '#22c55e',
    Cancelled:  '#ef4444',
    Returned:   '#f59e0b',
    Processing: '#06b6d4',
    Shipped:    '#3b82f6',
  };
  const colors = d.labels.map(l => statusColors[l] || '#8b5cf6');

  showChart('load-orders-status');
  new Chart(document.getElementById('chart-orders-status'), {
    type: 'doughnut',
    data: {
      labels: d.labels,
      datasets: [{
        data: d.data,
        backgroundColor: colors,
        borderWidth: 3,
        borderColor: '#fff',
        hoverOffset: 6,
      }]
    },
    options: {
      ...BASE,
      cutout: '62%',
      plugins: {
        legend: { position: 'bottom', labels: { font: { size: 11 }, padding: 12, boxWidth: 13 } },
        tooltip: { callbacks: { label: ctx => ` ${ctx.label}: ${ctx.raw.toLocaleString('en-IN')} orders` } },
      },
    }
  });
}

// ── Chart: Payment Status (Doughnut) ─────────────────────────
async function loadPaymentStatus() {
  const d = await fetchJSON('/api/charts/payment_status');
  if (!d || !d.labels.length) { showEmpty('load-payment-status'); return; }

  const colors = d.labels.map(l =>
    l === 'Success' ? COLORS.green : l === 'Failed' ? COLORS.red : COLORS.amber
  );
  showChart('load-payment-status');
  new Chart(document.getElementById('chart-payment-status'), {
    type: 'doughnut',
    data: {
      labels: d.labels,
      datasets: [{ data: d.data, backgroundColor: colors, borderWidth: 3, borderColor: '#fff', hoverOffset: 6 }]
    },
    options: {
      ...BASE,
      cutout: '62%',
      plugins: {
        legend: { position: 'bottom', labels: { font: { size: 11 }, padding: 12 } },
        tooltip: { callbacks: { label: ctx => ` ${ctx.label}: ${ctx.raw.toLocaleString('en-IN')}` } },
      },
    }
  });
}

// ── Chart: Complaints by Type (Pie) ──────────────────────────
async function loadComplaintsType() {
  const d = await fetchJSON('/api/charts/complaints_by_type');
  if (!d || !d.labels.length) { showEmpty('load-complaints-type'); return; }

  showChart('load-complaints-type');
  new Chart(document.getElementById('chart-complaints-type'), {
    type: 'pie',
    data: {
      labels: d.labels,
      datasets: [{ data: d.data, backgroundColor: DOUGHNUT_COLORS, borderWidth: 3, borderColor: '#fff', hoverOffset: 5 }]
    },
    options: {
      ...BASE,
      plugins: {
        legend: { position: 'bottom', labels: { font: { size: 11 }, padding: 8, boxWidth: 12 } },
      }
    }
  });
}

// ── Chart: Monthly Sales (line) ───────────────────────────────
async function loadMonthlySales() {
  const d = await fetchJSON('/api/charts/monthly_sales');
  if (!d || !d.labels.length) { showEmpty('load-monthly-sales', 'No sales data'); return; }

  showChart('load-monthly-sales');
  new Chart(document.getElementById('chart-monthly-sales'), {
    type: 'line',
    data: {
      labels: d.labels,
      datasets: [{
        label: 'Revenue (\u20b9)',
        data: d.data,
        borderColor: COLORS.blue,
        backgroundColor: 'rgba(59,130,246,0.08)',
        borderWidth: 2.5,
        pointRadius: 4,
        pointBackgroundColor: COLORS.blue,
        fill: true,
        tension: 0.4,
      }]
    },
    options: {
      ...BASE,
      plugins: { legend: { display: false } },
      scales: {
        y: {
          beginAtZero: true,
          grid: { color: '#f1f5f9' },
          ticks: { callback: v => fmtINR(v), font: { size: 11 } }
        },
        x: { grid: { display: false }, ticks: { font: { size: 11 } } }
      }
    }
  });
}

// ── Chart: Top 5 Products (Horizontal Bar) ────────────────────
async function loadTopProducts() {
  const d = await fetchJSON('/api/charts/top_products');
  if (!d || !d.labels.length) { showEmpty('load-top-products'); return; }

  showChart('load-top-products');
  new Chart(document.getElementById('chart-top-products'), {
    type: 'bar',
    data: {
      labels: d.labels,
      datasets: [{
        label: 'Revenue (\u20b9)',
        data: d.data,
        backgroundColor: [COLORS.blue, COLORS.indigo, COLORS.purple, COLORS.cyan, COLORS.teal],
        borderRadius: 6,
      }]
    },
    options: {
      ...BASE,
      indexAxis: 'y',
      plugins: { legend: { display: false } },
      scales: {
        x: {
          grid: { color: '#f1f5f9' },
          ticks: { callback: v => fmtINR(v), font: { size: 11 } }
        },
        y: { grid: { display: false }, ticks: { font: { size: 11 } } }
      }
    }
  });
}

// ── Chart: Complaints by Severity (Bar) ──────────────────────
async function loadComplaintsSeverity() {
  const d = await fetchJSON('/api/charts/complaints_by_severity');
  if (!d || !d.labels.length) { showEmpty('load-complaints-severity'); return; }

  const sevColors = d.labels.map(l => {
    if (l === 'High')   return COLORS.red;
    if (l === 'Medium') return COLORS.amber;
    return COLORS.green;
  });
  showChart('load-complaints-severity');
  new Chart(document.getElementById('chart-complaints-severity'), {
    type: 'bar',
    data: {
      labels: d.labels,
      datasets: [{ label: 'Count', data: d.data, backgroundColor: sevColors, borderRadius: 6 }]
    },
    options: {
      ...BASE,
      plugins: { legend: { display: false } },
      scales: {
        y: { grid: { color: '#f1f5f9' }, ticks: { font: { size: 11 } } },
        x: { grid: { display: false }, ticks: { font: { size: 11 } } }
      }
    }
  });
}

// ── Chart: Revenue by Region (Bar) ───────────────────────────
async function loadRegion() {
  const d = await fetchJSON('/api/charts/revenue_by_region');
  if (!d || !d.labels.length) { showEmpty('load-region'); return; }

  showChart('load-region');
  new Chart(document.getElementById('chart-region'), {
    type: 'bar',
    data: {
      labels: d.labels,
      datasets: [{
        label: 'Revenue (\u20b9)',
        data: d.data,
        backgroundColor: COLORS.indigo,
        borderRadius: 6,
        hoverBackgroundColor: COLORS.blue,
      }]
    },
    options: {
      ...BASE,
      plugins: { legend: { display: false } },
      scales: {
        y: {
          grid: { color: '#f1f5f9' },
          ticks: { callback: v => fmtINR(v), font: { size: 11 } }
        },
        x: { grid: { display: false }, ticks: { font: { size: 10 }, maxRotation: 35 } }
      }
    }
  });
}

// ── Chart: Customer Purchase Analysis (Bar) ───────────────────
async function loadCustPurchase() {
  const d = await fetchJSON('/api/charts/customer_purchase');
  if (!d || !d.labels.length) { showEmpty('load-cust-purchase'); return; }

  showChart('load-cust-purchase');
  new Chart(document.getElementById('chart-cust-purchase'), {
    type: 'bar',
    data: {
      labels: d.labels,
      datasets: [{
        label: 'Orders',
        data: d.data,
        backgroundColor: PALETTE.slice(0, d.labels.length),
        borderRadius: 6,
      }]
    },
    options: {
      ...BASE,
      plugins: { legend: { display: false } },
      scales: {
        y: { grid: { color: '#f1f5f9' }, ticks: { font: { size: 11 } } },
        x: { grid: { display: false }, ticks: { font: { size: 11 } } }
      }
    }
  });
}

// ── Init: stagger so each chart gets a full browser paint cycle ──
// All loaders fire simultaneously without staggering → Chart.js
// measures doughnut canvases at 0×0 before the browser repaints the
// newly-visible element.  60 ms between each loader guarantees one
// paint cycle per chart on any device.
document.addEventListener('DOMContentLoaded', () => {
  // KPIs have no canvas sizing issue – fetch immediately
  loadKPIs();

  const chartLoaders = [
    loadOrdersStatus,       // doughnut – most sensitive, now loads first with guaranteed space
    loadPaymentStatus,      // doughnut
    loadComplaintsType,     // pie
    loadMonthlySales,       // line
    loadTopProducts,        // horizontal bar
    loadComplaintsSeverity, // bar
    loadRegion,             // bar
    loadCustPurchase,       // bar
  ];
  chartLoaders.forEach((fn, i) => setTimeout(fn, i * 60));
});
