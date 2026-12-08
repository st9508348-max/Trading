(() => {
  "use strict";

  const page = document.body.dataset.page;
  const charts = {};
  let selectedCategory = "all";
  let tradeSelection = null;
  let countdownSeconds = null;
  let clockPaused = false;
  let selectedAsset = null;

  const currency = value => value == null || !Number.isFinite(Number(value))
    ? "Unavailable"
    : new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 }).format(Number(value));
  const percent = value => value == null || !Number.isFinite(Number(value))
    ? "—"
    : `${Number(value) >= 0 ? "+" : ""}${Number(value).toFixed(2)}%`;
  const number = value => Number(value).toLocaleString("en-US", { maximumFractionDigits: 6 });
  const safe = value => String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
  const byId = id => document.getElementById(id);

  async function api(url, options = {}) {
    const response = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
    return data;
  }

  function showError(message) {
    let node = byId("global-error");
    if (!node) {
      node = document.createElement("div");
      node.id = "global-error";
      node.setAttribute("role", "status");
      node.style.cssText = "position:fixed;z-index:30;right:16px;bottom:16px;max-width:360px;padding:12px 16px;border:1px solid #743947;border-radius:7px;background:#28171d;color:#ff9aaa;font-size:12px";
      document.body.appendChild(node);
    }
    node.textContent = message;
    node.hidden = false;
    clearTimeout(node._timeout);
    node._timeout = setTimeout(() => { node.hidden = true; }, 7000);
  }

  function setMetric(id, value, cls) {
    const node = byId(id);
    if (!node) return;
    node.textContent = value;
    if (cls) node.className = cls;
  }

  function applyClock(clock) {
    countdownSeconds = clock.seconds_until_next_day;
    clockPaused = Boolean(clock.paused);
    document.querySelectorAll("#nav-day").forEach(el => { el.textContent = `Day ${clock.simulated_day}`; });
    const simDay = byId("sim-day");
    if (simDay) simDay.textContent = `Simulated day ${clock.simulated_day}`;
    renderCountdown();
  }

  function renderCountdown() {
    if (countdownSeconds == null) return;
    const target = byId("countdown");
    if (target) {
      if (clockPaused) {
        const minutes = Math.floor(countdownSeconds / 60);
        const seconds = countdownSeconds % 60;
        target.textContent = `PAUSED ${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
        return;
      }
      const minutes = Math.floor(countdownSeconds / 60);
      const seconds = countdownSeconds % 60;
      target.textContent = `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
    }
    countdownSeconds = Math.max(0, countdownSeconds - 1);
  }

  function drawChart(id, labels, datasets, emptyId) {
    const canvas = byId(id);
    if (!canvas || typeof Chart === "undefined") {
      if (typeof Chart === "undefined" && canvas) canvas.parentElement.classList.add("chart-unavailable");
      return;
    }
    const empty = emptyId && byId(emptyId);
    if (empty) empty.hidden = labels.length > 0;
    if (charts[id]) charts[id].destroy();
    charts[id] = new Chart(canvas, {
      type: "line",
      data: { labels, datasets },
      options: {
        responsive: true, maintainAspectRatio: false, interaction: { intersect: false, mode: "index" },
        plugins: {
          legend: { display: datasets.length > 1, labels: { color: "#9aa7b7", boxWidth: 9, usePointStyle: true } },
          tooltip: { callbacks: { label: item => `${item.dataset.label}: ${currency(item.parsed.y)}` } }
        },
        scales: {
          x: { grid: { display: false }, ticks: { color: "#758294", maxTicksLimit: 7, maxRotation: 0 } },
          y: { grid: { color: "#222b36" }, ticks: { color: "#758294", callback: value => currency(value) } }
        },
        elements: { point: { radius: 0, hitRadius: 8 }, line: { tension: .22, borderWidth: 2 } }
      }
    });
  }

  function drawPortfolio(history) {
    const labels = history.map(point => new Date(point.timestamp).toLocaleString());
    drawChart("portfolio-chart", labels, [{
      label: "Simulated portfolio value", data: history.map(point => point.value),
      borderColor: "#28c98b", backgroundColor: "#28c98b18", fill: true
    }], "portfolio-chart-empty");
  }

  function updateMarkets(summary) {
    for (const [name, quote] of Object.entries(summary.markets || {})) {
      const priceNode = document.querySelector(`[data-market="${CSS.escape(name)}"]`);
      const changeNode = document.querySelector(`[data-market-change="${CSS.escape(name)}"]`);
      if (priceNode) priceNode.textContent = currency(quote.price);
      if (changeNode) {
        changeNode.textContent = quote.change_pct == null ? "Quote unavailable" : `${percent(quote.change_pct)} today`;
        changeNode.className = quote.change_pct > 0 ? "positive" : quote.change_pct < 0 ? "negative" : "";
      }
    }
    renderMovers("top-gainers", summary.gainers || []);
    renderMovers("top-losers", summary.losers || []);
  }

  function renderMovers(id, assets) {
    const node = byId(id);
    if (!node) return;
    if (!assets.length) {
      node.innerHTML = '<p class="muted">Waiting for verified prices…</p>';
      return;
    }
    node.innerHTML = assets.slice(0, 10).map(asset => `
      <div class="mover-row">
        <div><div class="mover-symbol">${safe(asset.symbol)}</div><div class="mover-name">${safe(asset.name)}</div></div>
        <strong class="${asset.daily_change_pct >= 0 ? "positive" : "negative"}">${percent(asset.daily_change_pct)}</strong>
      </div>`).join("");
  }

  function renderDashboardNews(articles) {
    const node = byId("dashboard-news");
    if (!node) return;
    if (!articles.length) {
      node.innerHTML = '<p class="muted">New fictional stories arrive as simulated days advance.</p>';
      return;
    }
    node.innerHTML = articles.map(article => `
      <article class="news-item">
        <div class="news-meta"><span class="simulated-badge">SIMULATED NEWS</span><span>${safe(article.category)}</span><span>${new Date(article.timestamp).toLocaleString()}</span></div>
        <h3>${safe(article.headline)}</h3><p>${safe(article.body)}</p>
      </article>`).join("");
  }

  function applyPortfolio(summary) {
    setMetric("total-value", currency(summary.total_value));
    setMetric("cash-value", currency(summary.cash));
    setMetric("invested-value", currency(summary.invested));
    const pnlNode = byId("pnl-value");
    if (pnlNode) {
      pnlNode.textContent = currency(summary.profit_loss);
      pnlNode.classList.toggle("positive", summary.profit_loss != null && summary.profit_loss >= 0);
      pnlNode.classList.toggle("negative", summary.profit_loss != null && summary.profit_loss < 0);
    }
    const returnNode = byId("pnl-percent");
    if (returnNode) {
      returnNode.textContent = summary.percentage_return == null
        ? "Portfolio return unavailable until all positions have verified marks"
        : `${percent(summary.percentage_return)} overall return`;
      returnNode.className = summary.percentage_return == null
        ? "muted"
        : summary.percentage_return >= 0 ? "positive" : "negative";
    }
    setMetric("portfolio-return", `${percent(summary.percentage_return)} overall return`,
      summary.percentage_return == null ? "muted" : summary.percentage_return >= 0 ? "positive" : "negative");
  }

  async function loadSummary() {
    try {
      const summary = await api("/api/summary");
      applyPortfolio(summary.portfolio);
      applyClock(summary.clock);
      updateMarkets(summary);
      renderDashboardNews(summary.news || []);
      if (page === "dashboard" || page === "portfolio") {
        const history = await api("/api/portfolio/history");
        drawPortfolio(history.history || []);
      }
    } catch (error) {
      showError(`Dashboard data could not be loaded: ${error.message}`);
    }
  }

  async function loadAssets() {
    const query = byId("asset-search")?.value || "";
    const params = new URLSearchParams();
    if (selectedCategory !== "all") params.set("category", selectedCategory);
    if (query) params.set("q", query);
    try {
      const [assetData, portfolio] = await Promise.all([
        api(`/api/assets?${params}`), api("/api/portfolio")
      ]);
      setMetric("cash-value", currency(portfolio.cash));
      renderAssets(assetData.assets || [], portfolio.positions || []);
    } catch (error) {
      showError(`Market data could not be loaded: ${error.message}`);
    }
  }

  function renderAssets(assets, positions) {
    const body = byId("asset-table");
    if (!body) return;
    if (!assets.length) {
      body.innerHTML = '<tr><td colspan="7" class="empty-cell">No matching investments.</td></tr>';
      return;
    }
    const owned = new Map(positions.map(position => [position.symbol, position.quantity]));
    body.innerHTML = assets.map(asset => {
      const available = asset.price_available;
      const change = asset.daily_change_pct;
      return `<tr>
        <td><div class="asset-name"><strong>${safe(asset.name)}</strong><small>${safe(asset.symbol)}</small></div></td>
        <td>${safe(asset.category.replace("_", " "))}</td>
        <td>${currency(asset.real_price)}</td>
        <td><strong>${currency(asset.simulated_price)}</strong><div class="table-sub">Simulated</div></td>
        <td class="${change > 0 ? "positive" : change < 0 ? "negative" : ""}">${percent(change)}</td>
        <td class="table-sub">${asset.price_timestamp ? new Date(asset.price_timestamp).toLocaleTimeString() : "Unavailable"}</td>
        <td><div class="asset-actions">
          <button class="small-button chart-button" data-chart="${safe(asset.symbol)}">Chart</button>
          <button class="small-button buy" data-trade="buy" data-symbol="${safe(asset.symbol)}" ${available ? "" : "disabled"}>Buy</button>
          ${owned.has(asset.symbol) ? `<button class="small-button sell" data-trade="sell" data-symbol="${safe(asset.symbol)}" data-owned="${owned.get(asset.symbol)}">Sell</button>` : ""}
        </div></td>
      </tr>`;
    }).join("");
  }

  async function loadAssetHistory(symbol) {
    try {
      const data = await api(`/api/history/${encodeURIComponent(symbol)}`);
      const simulated = data.simulated || [];
      const real = data.real || [];
      if (data.real_history_error) showError(data.real_history_error);
      const all = [...simulated, ...real];
      const labels = all.map(item => new Date(item.timestamp).toLocaleString());
      const datasets = [];
      if (simulated.length) datasets.push({
        label: "Simulated price", data: simulated.map(item => item.price),
        borderColor: "#28c98b", backgroundColor: "#28c98b18", fill: false
      });
      if (real.length) datasets.push({
        label: "Real historical price", data: real.map(item => item.price),
        borderColor: "#70a7ff", borderDash: [5, 4], fill: false
      });
      const timeline = [...new Set(all.map(item => item.timestamp))].sort();
      const mergedLabels = timeline.map(timestamp => new Date(timestamp).toLocaleString());
      const simulatedPrices = new Map(simulated.map(item => [item.timestamp, item.price]));
      const realPrices = new Map(real.map(item => [item.timestamp, item.price]));
      if (datasets[0] && simulated.length) {
        datasets[0].data = timeline.map(timestamp => simulatedPrices.get(timestamp) ?? null);
      }
      const realDataset = datasets.find(dataset => dataset.label === "Real historical price");
      if (realDataset) realDataset.data = timeline.map(timestamp => realPrices.get(timestamp) ?? null);
      selectedAsset = symbol;
      const title = byId("asset-chart-title");
      if (title) title.textContent = `${symbol} price history`;
      const empty = byId("asset-chart-empty");
      if (empty) empty.hidden = all.length > 0;
      drawChart("asset-chart", mergedLabels, datasets, "asset-chart-empty");
      if (!datasets.length) {
        const msg = byId("asset-chart-empty");
        if (msg) msg.textContent = "Verified history is not available yet.";
      }
    } catch (error) {
      showError(`Price history could not be loaded: ${error.message}`);
    }
  }

  async function loadPositions() {
    try {
      const [summary, transactionData, historyData] = await Promise.all([
        api("/api/portfolio"), api("/api/transactions"), api("/api/portfolio/history")
      ]);
      applyPortfolio(summary);
      renderPositions(summary.positions || []);
      renderTransactions(transactionData.transactions || []);
      drawPortfolio(historyData.history || []);
    } catch (error) {
      showError(`Portfolio could not be loaded: ${error.message}`);
    }

    async function loadPositionHistory(symbol) {
      try {
        const data = await api(`/api/history/${encodeURIComponent(symbol)}?since_purchase=true`);
        const points = data.simulated || [];
        const title = byId("position-chart-title");
        if (title) title.textContent = `${symbol} performance since purchase`;
        const empty = byId("position-chart-empty");
        if (empty) {
          empty.hidden = points.length > 0;
          empty.textContent = points.length
            ? ""
            : "No saved simulated prices since the first purchase are available yet.";
        }
        drawChart("position-chart", points.map(item => new Date(item.timestamp).toLocaleString()), [{
          label: "Simulated price since purchase",
          data: points.map(item => item.price),
          borderColor: "#70a7ff",
          backgroundColor: "#70a7ff18",
          fill: true
        }], "position-chart-empty");
        byId("position-chart-panel")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
      } catch (error) {
        showError(`Investment performance could not be loaded: ${error.message}`);
      }
    }
  }

  function renderPositions(positions) {
    const body = byId("positions-table");
    if (!body) return;
    if (!positions.length) {
      body.innerHTML = '<tr><td colspan="8" class="empty-cell">You do not own any investments yet. Visit the marketplace to place a simulated trade.</td></tr>';
      return;
    }
    body.innerHTML = positions.map(position => `
      <tr>
        <td><div class="asset-name"><strong>${safe(position.name)}</strong><small>${safe(position.symbol)}</small></div></td>
        <td>${number(position.quantity)}</td><td>${currency(position.average_cost)}</td>
        <td>${currency(position.current_price)}</td><td>${currency(position.market_value)}</td>
        <td class="${position.profit_loss == null ? "" : position.profit_loss >= 0 ? "positive" : "negative"}">${currency(position.profit_loss)}</td>
        <td class="${position.percentage_return == null ? "" : position.percentage_return >= 0 ? "positive" : "negative"}">${percent(position.percentage_return)}</td>
        <td><button class="table-button" data-position-history="${safe(position.symbol)}">Performance</button></td>
      </tr>`).join("");
  }

  function renderTransactions(transactions) {
    const body = byId("transactions-table");
    if (!body) return;
    if (!transactions.length) {
      body.innerHTML = '<tr><td colspan="6" class="empty-cell">No transactions yet.</td></tr>';
      return;
    }
    body.innerHTML = transactions.map(item => `
      <tr><td>${new Date(item.timestamp).toLocaleString()}</td>
        <td><strong>${safe(item.symbol)}</strong><div class="table-sub">${safe(item.name)}</div></td>
        <td class="${item.side === "buy" ? "positive" : "negative"}">${safe(item.side.toUpperCase())}</td>
        <td>${number(item.quantity)}</td><td>${currency(item.price)}</td>
        <td class="${item.realized_pnl >= 0 ? "positive" : "negative"}">${item.side === "sell" ? currency(item.realized_pnl) : "—"}</td>
      </tr>`).join("");
  }

  async function loadNews() {
    const params = new URLSearchParams();
    if (byId("news-category")?.value) params.set("category", byId("news-category").value);
    if (byId("news-sentiment")?.value) params.set("sentiment", byId("news-sentiment").value);
    if (byId("news-company")?.value) params.set("company", byId("news-company").value);
    if (byId("news-search")?.value) params.set("q", byId("news-search").value);
    try {
      const data = await api(`/api/news?${params}`);
      const feed = byId("news-feed");
      if (!feed) return;
      if (!data.articles.length) {
        feed.innerHTML = '<article class="panel"><p class="muted">No simulated stories match these filters.</p></article>';
        return;
      }
      feed.innerHTML = data.articles.map(article => `
        <article class="news-item">
          <div class="news-meta"><span class="simulated-badge">SIMULATED NEWS</span>
            <span class="sentiment ${safe(article.sentiment)}">${safe(article.sentiment)}</span>
            <span class="impact ${safe(article.impact_level)}">${safe(article.impact_level)} impact</span>
            <span>${safe(article.category)}</span><time>${new Date(article.timestamp).toLocaleString()}</time></div>
          <h3>${safe(article.headline)}</h3><p>${safe(article.body)}</p>
          <div class="news-meta" style="margin-top:11px">Affected: ${safe((article.affected_symbols || []).join(", ") || "Broad market")}</div>
        </article>`).join("");
    } catch (error) {
      showError(`Simulated news could not be loaded: ${error.message}`);
    }
  }

  function openTrade(symbol, side, owned) {
    const asset = document.getElementById("asset-table")?.querySelector(`[data-symbol="${CSS.escape(symbol)}"]`);
    const row = asset?.closest("tr");
    const title = byId("trade-title");
    const desc = byId("trade-description");
    const input = byId("trade-quantity");
    tradeSelection = { symbol, side };
    if (title) title.textContent = `${side === "buy" ? "Buy" : "Sell"} ${symbol}`;
    if (desc) desc.textContent = side === "sell"
      ? `Current owned quantity: ${number(owned)}. The order uses the latest simulated price.`
      : "Enter an amount to purchase at the latest simulated price.";
    if (input) {
      input.value = side === "sell" ? owned : "";
      input.max = side === "sell" ? owned : "";
    }
    if (row && desc && side === "buy") {
      const quote = row.children[3]?.innerText || "";
      desc.textContent = `Latest simulated price: ${quote}. Enter a quantity to purchase.`;
    }
    const error = byId("trade-error");
    if (error) error.textContent = "";
    const modal = byId("trade-modal");
    if (modal) modal.hidden = false;
    input?.focus();
  }

  async function submitTrade() {
    if (!tradeSelection) return;
    const button = byId("submit-trade");
    const errorNode = byId("trade-error");
    const quantity = Number(byId("trade-quantity")?.value);
    if (!Number.isFinite(quantity) || quantity <= 0) {
      if (errorNode) errorNode.textContent = "Enter a quantity greater than zero.";
      return;
    }
    if (button) { button.disabled = true; button.textContent = "Processing…"; }
    try {
      const result = await api("/api/trade", {
        method: "POST",
        body: JSON.stringify({ ...tradeSelection, quantity })
      });
      const modal = byId("trade-modal");
      if (modal) modal.hidden = true;
      showError(`${result.side.toUpperCase()} ${number(result.quantity)} ${result.symbol} at ${currency(result.price)} completed.`);
      await Promise.all([loadSummary(), loadAssets(), loadPositions()]);
    } catch (error) {
      if (errorNode) errorNode.textContent = error.message;
    } finally {
      if (button) { button.disabled = false; button.textContent = "Confirm trade"; }
    }
  }

  function bindEvents() {
    document.addEventListener("keydown", event => {
      if (event.key !== "Escape" || event.repeat) return;
      event.preventDefault();
      api("/api/clock/toggle", { method: "POST", body: "{}" })
        .then(clock => {
          applyClock(clock);
          showError(clock.paused ? "Progress paused." : "Progress resumed.");
        })
        .catch(error => showError(`Progress could not be changed: ${error.message}`));
    });
    byId("asset-search")?.addEventListener("input", debounce(loadAssets, 250));
    byId("category-tabs")?.addEventListener("click", event => {
      const button = event.target.closest("[data-category]");
      if (!button) return;
      selectedCategory = button.dataset.category;
      document.querySelectorAll("#category-tabs button").forEach(node => node.classList.toggle("selected", node === button));
      loadAssets();
    });
    document.addEventListener("click", event => {
      const tradeButton = event.target.closest("[data-trade]");
      if (tradeButton) openTrade(tradeButton.dataset.symbol, tradeButton.dataset.trade, Number(tradeButton.dataset.owned));
      const chartButton = event.target.closest("[data-chart]");
      if (chartButton) loadAssetHistory(chartButton.dataset.chart);
      const positionButton = event.target.closest("[data-position-history]");
      if (positionButton) loadPositionHistory(positionButton.dataset.positionHistory);
    });
    byId("close-trade")?.addEventListener("click", () => { byId("trade-modal").hidden = true; });
    byId("trade-modal")?.addEventListener("click", event => {
      if (event.target === byId("trade-modal")) byId("trade-modal").hidden = true;
    });
    byId("submit-trade")?.addEventListener("click", submitTrade);
    byId("news-category")?.addEventListener("change", loadNews);
    byId("news-sentiment")?.addEventListener("change", loadNews);
    byId("news-company")?.addEventListener("change", loadNews);
    byId("news-search")?.addEventListener("input", debounce(loadNews, 250));
  }

  function debounce(callback, delay) {
    let timer;
    return (...args) => { clearTimeout(timer); timer = setTimeout(() => callback(...args), delay); };
  }

  bindEvents();
  loadSummary();
  if (page === "marketplace") loadAssets();
  if (page === "portfolio") loadPositions();
  if (page === "news") {
    api("/api/assets").then(data => {
      const select = byId("news-company");
      if (!select) return;
      for (const asset of data.assets || []) {
        const option = document.createElement("option");
        option.value = asset.symbol;
        option.textContent = `${asset.name} (${asset.symbol})`;
        select.appendChild(option);
      }
    }).catch(error => showError(`Company filters could not be loaded: ${error.message}`));
    loadNews();
  }
  setInterval(renderCountdown, 1000);
  setInterval(loadSummary, 60_000);
  if (page === "marketplace") setInterval(loadAssets, 60_000);
  if (page === "portfolio") setInterval(loadPositions, 60_000);
  if (page === "news") setInterval(loadNews, 60_000);
})();