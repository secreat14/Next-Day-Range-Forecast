'use strict';

// History files load when the History tab is selected.
// The server writes them in the background; 503 means they are still being built.
async function loadHistory() {
  for (;;) {
    const responses = await Promise.all(['backtest', 'quotes', 'models'].map(name => fetch(`/static/history/${name}.json`)));
    if (responses.every(response => response.ok)) return Promise.all(responses.map(response => response.json()));
    if (!responses.some(response => response.status === 503)) throw new Error('history_unavailable');
    await new Promise(resolve => setTimeout(resolve, 5000));
  }
}

function startDashboard() {
    const hasLocalAPI = location.protocol === 'http:' || location.protocol === 'https:';
    const years = ['2015', '2016', '2017'];
    let data = null;
    let quotes;
    let historicalModels;
    let dates = [];
    let symbols = [];
    let monthsByYear;
    let historyPending = false;
    const instrumentNames = {
      'zh-CN': { AAPL: '苹果公司', MSFT: '微软', AMZN: '亚马逊', SPY: '标普 500 ETF', QQQ: '纳斯达克 100 ETF', IWM: '罗素 2000 ETF' },
      en: { AAPL: 'Apple', MSFT: 'Microsoft', AMZN: 'Amazon', SPY: 'S&P 500 ETF', QQQ: 'Nasdaq-100 ETF', IWM: 'Russell 2000 ETF' },
    };
    const strings = {
      'zh-CN': {
        historyLoading: '正在加载历史回测…', historyUnavailable: '历史回测暂不可用。再次点击「历史回测」重试。',
        open: '开盘', high: '最高', low: '最低', close: '收盘', volume: '成交量',
        actual: '实际值', forest: '随机森林', fiveDay: '5 日平均振幅', priorDay: '上一日振幅',
        shares: ' 股', points: ' 个百分点', baselineComparison: ' 相对 5 日基线',
        monthPlaceholder: '按月份', fullYear: '全年', dailyRange: '日度振幅（%）',
        dateSeparator: ' 至 ', sampleSummary: (symbol, period, count) => symbol + '，' + period + '，' + count + ' 个样本',
        heatScope: month => (month ? '各年 ' + month : '全年') + ' · 随机森林 MAE（百分点） · 点击单元格筛选',
        heatDate: (year, month) => year + ' 年' + (month ? ' ' + month : ''),
        heatMissing: '，无数据', heatSeparator: '，MAE ',
        chooseSymbol: '请选择证券', noSymbol: '无匹配证券', offline: '打开本地服务即可同步行情并生成预测。',
        loading: '正在同步行情与计算预测…', current: '已取得最新完整日线', cached: '行情同步失败，显示本地缓存。',
        delayed: date => '等待 ' + date + ' 的完整日线，当前显示上次预测。',
        previousPrediction: '上次生成的振幅预测',
        provider_unavailable: '行情源暂不可用，稍后可点击刷新重试。',
        invalid_api_keys: 'Alpaca 拒绝了 API 密钥，请检查 .env 中的 ALPACA_API_KEY_ID 和 ALPACA_API_SECRET_KEY。',
        api_access_denied: '当前 Alpaca 账号没有此次 SIP 请求的权限。',
        invalid_provider_data: '行情源未返回可用的完整日线。', symbol_not_found: '找不到此证券代码。',
        unsupported_symbol: '请选择以美元交易的美国股票或 ETF。', invalid_symbol: '请输入有效的股票或 ETF 代码。',
        missing_sessions: '近期日线有缺失，本次暂无法生成预测。', insufficient_history: '可用历史日线不足，暂无法生成预测。',
        addPending: '正在核对证券及行情…',
        tree: '树', displayTrees: '展示前 3 棵', leaf: '叶节点预测', noTree: '有可用预测后显示模型节点。',
        rootNote: '高亮连线为本次预测路径。',
        treeViz: {
          overview: '概览', full: '全树', split: '分裂节点', terminal: '叶节点', path: '预测路径',
          visible: (shown, total) => '显示 ' + shown + ' / ' + total + ' 个节点',
          scroll: '横向滑动查看', diagram: '可交互决策树', inspect: '节点详情',
          samples: '样本数', average: '节点均值', output: '叶节点预测',
          usage: '分裂特征使用次数', distribution: '叶节点预测分布',
          depth: (count, leaves, depth) => count + ' 个节点 · ' + leaves + ' 个叶节点 · 深度 ' + depth,
          interval: (low, high, count) => low + '% 至 ' + high + '% · ' + count + ' 个叶节点',
          window: { range1: '1日', range5: '5日', range22: '22日' },
        },
        historicalTree: year => '显示所选区间末日使用的 ' + year + ' 年模型。',
        modelSummary: model => model.estimators + ' 棵树 · 训练样本 ' + model.trainingRows.toLocaleString('zh-CN') + ' 条 · ' + model.trainingStart + ' 至 ' + model.trainingEnd,
        features: { range1: '最近一日振幅', range5: '5 日平均振幅', range22: '22 日平均振幅' },
        residual: '残差 (预测−实际)', absError: '绝对误差', deltaRange: '振幅变化 ΔR', count: '交易日数', binRange: '误差区间', residualSeries: '随机森林残差',
        rangeTo: ' 至 ', beyondRange: edge => '超出 ' + edge + ' pp',
        residualSummary: (mean, within) => '均值偏差 ' + (mean >= 0 ? '+' : '') + mean.toFixed(3) + ' pp · ' + within.toFixed(1) + '% 样本误差在 ±0.50 pp 内',
        tableInfo: (total, shown) => '共 ' + total + ' 条回测记录，当前显示第 ' + shown + ' 条 · 点击表头排序',
      },
      en: {
        historyLoading: 'Loading the historical backtest…', historyUnavailable: 'History is unavailable. Select Historical backtest again to retry.',
        open: 'Open', high: 'High', low: 'Low', close: 'Close', volume: 'Volume',
        actual: 'Actual', forest: 'Random forest', fiveDay: '5-day average range', priorDay: 'Previous-day range',
        shares: ' shares', points: ' pp', baselineComparison: ' vs. 5-day baseline',
        monthPlaceholder: 'By month', fullYear: 'Full year', dailyRange: 'Daily range (%)',
        dateSeparator: ' to ', sampleSummary: (symbol, period, count) => symbol + ', ' + period + ', ' + count + ' observations',
        heatScope: month => (month ? month + ' across years' : 'Full year') + ' · Random forest MAE (pp) · Select a cell to filter',
        heatDate: (year, month) => month ? month + ' ' + year : year,
        heatMissing: ', no data', heatSeparator: ', MAE ',
        chooseSymbol: 'Select a ticker', noSymbol: 'No matching ticker', offline: 'Start the local server to sync prices and generate a forecast.',
        loading: 'Syncing prices and calculating the forecast…', current: 'Latest completed daily bar available',
        cached: 'Price sync failed. Showing the local cache.', delayed: date => 'Waiting for a complete bar for ' + date + '. Showing the last forecast.',
        previousPrediction: 'Last generated range forecast',
        provider_unavailable: 'The price feed is temporarily unavailable. Refresh to retry.',
        invalid_api_keys: 'Alpaca rejected the API keys. Check ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY in .env.',
        api_access_denied: 'This Alpaca account does not have access to the SIP request.',
        invalid_provider_data: 'The price feed did not return usable completed daily bars.', symbol_not_found: 'Ticker not found.',
        unsupported_symbol: 'Choose a USD-denominated U.S. stock or ETF.', invalid_symbol: 'Enter a valid stock or ETF ticker.',
        missing_sessions: 'Recent daily bars are missing. Forecast unavailable.', insufficient_history: 'There is insufficient history for a forecast.',
        addPending: 'Checking ticker and market data…',
        tree: 'Tree', displayTrees: 'First 3 shown', leaf: 'Leaf prediction', noTree: 'Decision nodes appear once a forecast is available.',
        rootNote: 'Highlighted links trace the current prediction.',
        treeViz: {
          overview: 'Overview', full: 'Full tree', split: 'Split node', terminal: 'Leaf', path: 'Decision path',
          visible: (shown, total) => 'Showing ' + shown + ' of ' + total + ' nodes',
          scroll: 'Scroll horizontally', diagram: 'Interactive decision tree', inspect: 'Node details',
          samples: 'Samples', average: 'Node mean', output: 'Leaf prediction',
          usage: 'Splits by feature', distribution: 'Leaf prediction distribution',
          depth: (count, leaves, depth) => count + ' nodes · ' + leaves + ' leaves · depth ' + depth,
          interval: (low, high, count) => low + '% to ' + high + '% · ' + count + ' leaves',
          window: { range1: '1D', range5: '5D', range22: '22D' },
        },
        historicalTree: year => 'Showing the ' + year + ' model used on the last day of the selected period.',
        modelSummary: model => model.estimators + ' trees · ' + model.trainingRows.toLocaleString('en') + ' training samples · ' + model.trainingStart + ' to ' + model.trainingEnd,
        features: { range1: 'Most recent daily range', range5: '5-day average range', range22: '22-day average range' },
        residual: 'Residual (Pred−Act)', absError: 'Abs error', deltaRange: 'Range change ΔR', count: 'Sessions', binRange: 'Residual bin', residualSeries: 'RF residual',
        rangeTo: ' to ', beyondRange: edge => 'Beyond ' + edge + ' pp',
        residualSummary: (mean, within) => 'Mean bias ' + (mean >= 0 ? '+' : '') + mean.toFixed(3) + ' pp · ' + within.toFixed(1) + '% within ±0.50 pp',
        tableInfo: (total, shown) => total + ' observations · showing ' + shown + ' · click headers to sort',
      },
    };
    const englishMonth = new Intl.DateTimeFormat('en-US', { month: 'short', timeZone: 'UTC' });
    let language = 'en';

    function monthText(month) {
      if (language === 'zh-CN') return Number(month) + ' 月';
      return englishMonth.format(new Date(Date.UTC(2000, Number(month) - 1, 1)));
    }
    const state = {
      view: hasLocalAPI ? 'live' : 'history', liveSymbol: 'AAPL', symbol: 'AAPL',
      year: '2017', month: 'all', range: 'calendar', metric: 'mae',
    };
    const live = {
      catalog: Object.entries(instrumentNames.en).map(([symbol, name]) => ({symbol, name})),
      results: new Map(), request: 0, pending: null, error: null, adding: false, catalogMessage: null,
    };
    const models = [
      { key: 'forest', index: 1 },
      { key: 'fiveDay', index: 2 },
      { key: 'priorDay', index: 3 },
    ];
    const theme = getComputedStyle(document.documentElement);
    const color = Object.fromEntries(
      ['accent', 'actual', 'grid', 'border', 'muted', 'up', 'down', 'panel-inset'].map(key => [key, theme.getPropertyValue('--' + key).trim()])
    );
    const views = Array.from(document.querySelectorAll('[data-view]'));
    const symbolSearch = document.getElementById('symbol-search');
    const symbolSelect = document.getElementById('symbol-select');
    const addSymbol = document.getElementById('add-symbol');
    const refreshButton = document.getElementById('live-refresh');
    const languageButtons = Array.from(document.querySelectorAll('[data-language]'));
    const textTranslations = Array.from(document.querySelectorAll('[data-zh]'), element => ({
      element, chinese: element.dataset.zh, english: element.textContent,
    }));
    const ariaTranslations = Array.from(document.querySelectorAll('[data-zh-aria]'), element => ({
      element, chinese: element.dataset.zhAria, english: element.getAttribute('aria-label'),
    }));
    const searchPlaceholders = { en: symbolSearch.placeholder, 'zh-CN': symbolSearch.dataset.zhPlaceholder };
    const liveTitleText = document.getElementById('live-prediction-title');
    const liveTitleTranslations = { en: liveTitleText.textContent, 'zh-CN': liveTitleText.dataset.zh };
    const rangeButtons = Array.from(document.querySelectorAll('[data-range]'));
    const yearFilter = document.getElementById('year-filter');
    const monthFilter = document.getElementById('month-filter');
    const metricButtons = Array.from(document.querySelectorAll('[data-metric]'));
    const volumeCompact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 2 });
    const volumeExact = new Intl.NumberFormat('en-US');
    const plotOptions = {
      quote: {
        candlesticks: true,
        unit: ' USD',
        onPoint: updateQuote,
        series: [
          { key: 'open' }, { key: 'high' }, { key: 'low' }, { key: 'close' },
          { key: 'volume', format: value => volumeExact.format(value) + strings[language].shares },
        ],
      },
      forecast: {
        unit: '%',
        series: [{ key: 'actual', stroke: color.actual, width: 1.15 }, { key: 'forest', stroke: color.accent, width: 2 }],
      },
      error: {
        unit: 'pp',
        series: [{ key: 'forest', stroke: color.accent, width: 2 }, { key: 'fiveDay', stroke: color.actual, width: 1.5, dash: [5, 3] }],
      },
    };

    function errors(rows, modelIndex) {
      let absolute = 0;
      let squared = 0;
      for (const row of rows) {
        const delta = row[modelIndex] - row[0];
        absolute += Math.abs(delta);
        squared += delta * delta;
      }
      return { mae: absolute / rows.length, rmse: Math.sqrt(squared / rows.length) };
    }

    function niceStep(value) {
      const magnitude = 10 ** Math.floor(Math.log10(value));
      const fraction = value / magnitude;
      return ([1, 2, 2.5, 5, 10].find(step => step >= fraction) || 10) * magnitude;
    }

    function dateTicks(first, last, width) {
      const start = new Date(first);
      const end = new Date(last);
      const startMonth = start.getUTCFullYear() * 12 + start.getUTCMonth();
      const endMonth = end.getUTCFullYear() * 12 + end.getUTCMonth();
      if (startMonth === endMonth) {
        const days = Math.round((last - first) / 86400000);
        const divisions = Math.max(1, Math.min(days, width > 420 ? 5 : 3));
        return Array.from({ length: divisions + 1 }, (_, index) => {
          const time = first + Math.round(days * index / divisions) * 86400000;
          return { time, label: new Date(time).toISOString().slice(5, 10).replace('-', '/') };
        });
      }

      const showYear = start.getUTCFullYear() !== end.getUTCFullYear();
      const labelWidth = showYear ? 65 : 40;
      const maxLabels = Math.max(2, Math.floor(width / labelWidth));
      const interval = Math.max(1, Math.ceil((endMonth - startMonth) / (maxLabels - 1)));
      const endGap = (last - first) * labelWidth / width * .75;
      const markers = [first];
      for (let month = startMonth + interval; month < endMonth; month += interval) {
        const time = Date.UTC(Math.floor(month / 12), month % 12, 1);
        if (time - first > endGap && last - time > endGap) markers.push(time);
      }
      markers.push(last);
      return markers.map(time => {
        const date = new Date(time);
        const label = showYear ? date.toISOString().slice(0, 7) : monthText(date.getUTCMonth() + 1);
        return { time, label };
      });
    }

    function rollingErrors(rows, modelIndex) {
      const windowSize = 30;
      const absolute = rows.map(row => Math.abs(row[modelIndex] - row[0]));
      let sum = 0;
      return absolute.map((value, index) => {
        sum += value;
        if (index >= windowSize) sum -= absolute[index - windowSize];
        return index >= windowSize - 1 ? sum / windowSize : null;
      });
    }

    class TimePlot {
      constructor(id, options) {
        this.host = document.getElementById(id);
        this.canvas = this.host.querySelector('canvas');
        this.tooltip = this.host.querySelector('.tooltip');
        this.context = this.canvas.getContext('2d');
        this.options = options;
        this.points = [];
        this.active = null;
        this.observer = new ResizeObserver(() => this.draw());
        this.observer.observe(this.host);
        this.canvas.addEventListener('pointermove', event => this.move(event));
        this.canvas.addEventListener('pointerdown', event => this.move(event));
        this.canvas.addEventListener('pointerleave', event => {
          if (event.pointerType !== 'touch') this.highlight(null);
        });
        this.canvas.addEventListener('blur', () => this.highlight(null));
        this.canvas.addEventListener('keydown', event => {
          if (!['ArrowLeft', 'ArrowRight', 'Escape'].includes(event.key)) return;
          event.preventDefault();
          if (event.key === 'Escape') {
            this.highlight(null);
            return;
          }
          const direction = event.key === 'ArrowLeft' ? -1 : 1;
          const next = this.active === null ? 0 : this.active + direction;
          this.highlight(Math.max(0, Math.min(this.points.length - 1, next)));
        });
      }

      setPoints(points) {
        this.points = points;
        this.active = null;
        this.tooltip.hidden = true;
        this.draw();
        this.options.onPoint?.(this.points.at(-1));
      }

      move(event) {
        if (!this.geometry) return;
        const horizontal = event.clientX - this.canvas.getBoundingClientRect().left;
        const { left, right, x } = this.geometry;
        if (horizontal < left || horizontal > right) {
          this.highlight(null);
          return;
        }
        let nearest = 0;
        for (let index = 1; index < this.points.length; index++) {
          if (Math.abs(x(this.points[index]) - horizontal) >= Math.abs(x(this.points[nearest]) - horizontal)) break;
          nearest = index;
        }
        this.highlight(nearest);
      }

      highlight(index) {
        if (this.active === index) return;
        this.active = index;
        this.draw();
        this.tooltip.hidden = index === null;
        this.options.onPoint?.(index === null ? this.points.at(-1) : this.points[index]);
        if (index === null || !this.geometry) return;
        const point = this.points[index];
        const heading = document.createElement('strong');
        heading.textContent = point.date.text;
        this.tooltip.replaceChildren(heading);
        const labels = strings[language];
        const unit = this.options.unit === 'pp' ? labels.points : this.options.unit;
        this.options.series.forEach((series, seriesIndex) => {
          const line = document.createElement('span');
          const value = document.createElement('b');
          const number = point.values[seriesIndex];
          value.textContent = number === null ? '—' : series.format ? series.format(number) : number.toFixed(2) + unit;
          line.append(labels[series.key], value);
          this.tooltip.append(line);
        });
        const tooltipLeft = this.geometry.x(point) + 10;
        this.tooltip.style.left = Math.max(2, Math.min(this.host.clientWidth - this.tooltip.offsetWidth - 2, tooltipLeft)) + 'px';
        this.tooltip.style.top = '13px';
      }

      draw() {
        const width = this.host.clientWidth;
        const height = this.host.clientHeight;
        if (!this.points.length || width < 40 || height < 40) return;
        const pixelRatio = Math.min(window.devicePixelRatio || 1, 2);
        const projectedWidth = Math.round(width * pixelRatio);
        const projectedHeight = Math.round(height * pixelRatio);
        if (this.canvas.width !== projectedWidth || this.canvas.height !== projectedHeight) {
          this.canvas.width = projectedWidth;
          this.canvas.height = projectedHeight;
        }
        const context = this.context;
        context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
        context.clearRect(0, 0, width, height);
        const left = this.options.candlesticks ? 5 : 41;
        const right = width - (this.options.candlesticks ? 59 : 12);
        const top = 11;
        const bottom = height - 26;
        const first = this.points[0].date.time;
        const last = this.points.at(-1).date.time;
        const timeX = time => left + (right - left) * (time - first) / Math.max(last - first, 1);
        const x = point => timeX(point.date.time);
        this.geometry = { left, right, x };

        context.font = '11px ui-monospace, Menlo, monospace';
        context.textBaseline = 'middle';
        context.lineWidth = 1;
        const ticks = dateTicks(first, last, right - left);
        if (this.options.candlesticks) this.drawCandlesticks({ left, right, top, bottom, x, timeX, ticks });
        else this.drawLines({ left, right, top, bottom, x });

        context.fillStyle = color.muted;
        ticks.forEach(({ time, label }, index) => {
          context.textAlign = index === 0 ? 'left' : index === ticks.length - 1 ? 'right' : 'center';
          context.fillText(label, timeX(time), bottom + 15);
        });
      }

      drawLines({ left, right, top, bottom, x }) {
        const context = this.context;
        const maximum = Math.max(...this.points.flatMap(point => point.values.filter(value => value !== null)), 0.1);
        const tick = niceStep(maximum / 4);
        const ceiling = Math.ceil(maximum / tick) * tick;
        const y = value => bottom - (bottom - top) * value / ceiling;
        context.textAlign = 'right';
        context.fillStyle = color.muted;
        for (let step = 0; step <= Math.round(ceiling / tick); step++) {
          const value = step * tick;
          const mark = Math.round(y(value)) + .5;
          context.strokeStyle = step === 0 ? color.border : color.grid;
          context.beginPath();
          context.moveTo(left, mark);
          context.lineTo(right, mark);
          context.stroke();
          context.fillText(value === 0 ? '0' : Number(value.toFixed(2)) + (this.options.unit === '%' ? '%' : ''), left - 7, mark);
        }
        this.options.series.forEach((series, seriesIndex) => {
          context.strokeStyle = series.stroke;
          context.lineWidth = series.width;
          context.lineJoin = 'round';
          context.setLineDash(series.dash || []);
          context.beginPath();
          let started = false;
          this.points.forEach(point => {
            const value = point.values[seriesIndex];
            if (value === null) {
              started = false;
            } else if (started) {
              context.lineTo(x(point), y(value));
            } else {
              context.moveTo(x(point), y(value));
              started = true;
            }
          });
          context.stroke();
        });
        context.setLineDash([]);
        if (this.active === null) return;
        const point = this.points[this.active];
        const anchor = x(point);
        this.drawCrosshair(anchor, top, bottom);
        point.values.forEach((value, index) => {
          if (value === null) return;
          context.beginPath();
          context.arc(anchor, y(value), 3, 0, 2 * Math.PI);
          context.fillStyle = this.options.series[index].stroke;
          context.fill();
        });
      }

      drawCrosshair(x, top, bottom) {
        const context = this.context;
        context.strokeStyle = color.actual;
        context.lineWidth = 1;
        context.setLineDash([3, 3]);
        context.beginPath();
        context.moveTo(x, top);
        context.lineTo(x, bottom);
        context.stroke();
        context.setLineDash([]);
      }

      drawCandlesticks({ left, right, top, bottom, x, timeX, ticks }) {
        const context = this.context;
        const high = Math.max(...this.points.map(point => point.values[1]));
        const low = Math.min(...this.points.map(point => point.values[2]));
        const tick = niceStep(Math.max(high - low, .025) / 4);
        const floor = Math.floor(low / tick) * tick;
        const ceiling = Math.max(floor + tick, Math.ceil(high / tick) * tick);
        const priceBottom = bottom - 67;
        const volumeTop = priceBottom + 12;
        const largestVolume = Math.max(...this.points.map(point => point.values[4]));
        const candleWidth = Math.min(11, Math.max(.45, (right - left) * .52 / this.points.length));
        const priceY = value => priceBottom - (priceBottom - top) * (value - floor) / (ceiling - floor);
        const lastValues = this.points.at(-1).values;
        const close = lastValues[3];
        const closeMark = Math.max(top + 8, priceY(close));
        const closeColor = close >= lastValues[0] ? color.up : color.down;

        context.strokeStyle = color.grid;
        context.beginPath();
        for (const { time } of ticks.slice(1, -1)) {
          const mark = Math.round(timeX(time)) + .5;
          context.moveTo(mark, top);
          context.lineTo(mark, bottom);
        }
        context.moveTo(left, bottom + .5);
        context.lineTo(right, bottom + .5);
        context.stroke();

        context.textAlign = 'left';
        context.fillStyle = color.muted;
        for (let step = 0; step <= Math.round((ceiling - floor) / tick); step++) {
          const value = floor + step * tick;
          const mark = Math.round(priceY(value)) + .5;
          context.beginPath();
          context.moveTo(left, mark);
          context.lineTo(right, mark);
          context.stroke();
          if (Math.abs(mark - closeMark) > 12) context.fillText(Number(value.toFixed(2)), right + 8, mark);
        }
        context.fillText(volumeCompact.format(largestVolume), right + 8, volumeTop + 2);

        for (const point of this.points) {
          const [open, dailyHigh, dailyLow, dailyClose, volume] = point.values;
          const horizontal = x(point);
          const tone = dailyClose >= open ? color.up : color.down;
          const openY = priceY(open);
          const closeY = priceY(dailyClose);
          context.strokeStyle = tone;
          context.lineWidth = candleWidth < 1 ? .65 : 1;
          context.beginPath();
          context.moveTo(horizontal, priceY(dailyHigh));
          context.lineTo(horizontal, priceY(dailyLow));
          context.stroke();
          context.fillStyle = tone;
          context.fillRect(horizontal - candleWidth / 2, Math.min(openY, closeY), candleWidth, Math.max(1, Math.abs(openY - closeY)));

          const volumeHeight = (bottom - volumeTop) * volume / largestVolume;
          context.globalAlpha = .55;
          context.fillRect(horizontal - candleWidth / 2, bottom - volumeHeight, candleWidth, Math.max(.5, volumeHeight));
          context.globalAlpha = 1;
        }

        context.lineWidth = 1;
        context.strokeStyle = closeColor;
        context.setLineDash([3, 4]);
        context.globalAlpha = .68;
        context.beginPath();
        context.moveTo(left, priceY(close));
        context.lineTo(right, priceY(close));
        context.stroke();
        context.globalAlpha = 1;
        context.setLineDash([]);
        context.fillStyle = closeColor;
        context.fillRect(right + 2, closeMark - 8, 53, 16);
        context.fillStyle = color['panel-inset'];
        context.textAlign = 'center';
        context.fillText(close.toFixed(2), right + 28, closeMark);

        if (this.active !== null) this.drawCrosshair(x(this.points[this.active]), top, bottom);
      }
    }

    function updateQuote(point) {
      const [open, high, low, close, volume, priorClose] = point.values;
      const change = 100 * (close / priorClose - 1);
      const priceDate = document.getElementById('quote-date');
      priceDate.dateTime = point.date.text;
      priceDate.textContent = point.date.text;
      const changeLabel = document.getElementById('quote-change');
      changeLabel.textContent = (change > 0 ? '+' : change < 0 ? '−' : '') + Math.abs(change).toFixed(2) + '%';
      changeLabel.classList.toggle('negative', change < 0);
      changeLabel.classList.toggle('flat', change === 0);
      const fields = { price: close, open, high, low, close };
      for (const [field, value] of Object.entries(fields)) {
        document.getElementById('quote-' + field).textContent = value.toFixed(2);
      }
      const volumeLabel = document.getElementById('quote-volume');
      volumeLabel.textContent = volumeCompact.format(volume);
      volumeLabel.title = volumeExact.format(volume) + strings[language].shares;
    }

    function renderBars(rows) {
      const scores = models.map(model => ({ ...model, value: errors(rows, model.index)[state.metric] }));
      const maximum = Math.ceil(Math.max(...scores.map(score => score.value)) * 10) / 10;
      const bars = document.getElementById('model-bars');
      bars.replaceChildren();
      for (const score of scores) {
        const bar = document.createElement('div');
        bar.className = 'bar-entry';
        bar.setAttribute('role', 'listitem');
        bar.innerHTML = '<div class="bar-label"><span></span><b></b></div><div class="bar-track" aria-hidden="true"><i class="bar-fill"></i></div>';
        bar.querySelector('span').textContent = strings[language][score.key];
        bar.querySelector('b').textContent = score.value.toFixed(3);
        bar.querySelector('i').style.width = (100 * score.value / maximum) + '%';
        bars.append(bar);
      }
      document.getElementById('bar-limit').textContent = maximum.toFixed(1);
      const delta = 100 * (scores[0].value / scores[1].value - 1);
      const chip = document.getElementById('difference-value');
      chip.textContent = (delta < 0 ? '−' : '+') + Math.abs(delta).toFixed(1) + '%';
      chip.classList.toggle('higher', delta > 0);
      document.getElementById('difference-label').textContent = state.metric.toUpperCase() + strings[language].baselineComparison;
    }

    let heatmapKey;

    function dateIndices(year, month) {
      if (year === 'all') return dates.map((_, index) => index);
      const prefix = month === 'all' ? year : year + '-' + month;
      return dates.flatMap((date, index) => date.text.startsWith(prefix) ? [index] : []);
    }

    function setYear(year) {
      state.year = year;
      state.range = year === 'all' ? 'ALL' : 'calendar';
      if (!monthsByYear[year]?.includes(state.month)) state.month = 'all';
    }

    function rangeIndices() {
      if (state.range === 'calendar') return dateIndices(state.year, state.month);
      if (state.range === 'ALL') return dateIndices('all', 'all');

      const last = new Date(dates.at(-1).time);
      const year = last.getUTCFullYear();
      const month = last.getUTCMonth();
      let cutoff = Date.UTC(year, 0, 1);
      if (state.range !== 'YTD') {
        const offset = Number.parseInt(state.range, 10);
        const lastDay = new Date(Date.UTC(year, month - offset + 1, 0)).getUTCDate();
        cutoff = Date.UTC(year, month - offset, Math.min(last.getUTCDate(), lastDay));
      }
      return dates.flatMap((date, index) => date.time >= cutoff ? [index] : []);
    }

    function renderMonthFilter() {
      const optionsKey = state.year + '-' + language;
      if (monthFilter.dataset.optionsKey !== optionsKey) {
        const labels = strings[language];
        const months = monthsByYear[state.year] || [];
        monthFilter.replaceChildren(
          new Option(state.year === 'all' ? labels.monthPlaceholder : labels.fullYear, 'all'),
          ...months.map(month => new Option(monthText(month), month)),
        );
        monthFilter.dataset.optionsKey = optionsKey;
        monthFilter.disabled = state.year === 'all';
      }
      monthFilter.value = state.month;
    }

    function tint(fraction) {
      const low = [18, 33, 39];
      const high = [30, 98, 85];
      return 'rgb(' + low.map((value, index) => Math.round(value + fraction * (high[index] - value))).join(',') + ')';
    }

    function buildHeatmap() {
      const scopeKey = state.month + '-' + language;
      if (heatmapKey === scopeKey) return;
      heatmapKey = scopeKey;
      const labels = strings[language];
      const monthLabel = state.month === 'all' ? '' : monthText(state.month);
      document.getElementById('heat-scope').textContent = labels.heatScope(monthLabel);
      const indicesByYear = years.map(year => dateIndices(year, state.month));
      const matrix = symbols.map(symbol => indicesByYear.map(indices =>
        indices.length ? errors(indices.map(index => data.symbols[symbol][index]), 1).mae : null
      ));
      const values = matrix.flat().filter(value => value !== null);
      const minimumHeat = Math.min(...values);
      const maximumHeat = Math.max(...values);
      const heatRange = maximumHeat - minimumHeat || 1;
      const body = document.getElementById('heat-body');
      body.replaceChildren();
      for (const [symbolIndex, symbol] of symbols.entries()) {
        const row = document.createElement('tr');
        const name = document.createElement('th');
        name.scope = 'row';
        name.dataset.heatSymbol = symbol;
        name.textContent = symbol;
        row.append(name);
        for (const [yearIndex, year] of years.entries()) {
          const value = matrix[symbolIndex][yearIndex];
          const dateLabel = labels.heatDate(year, monthLabel);
          const cell = document.createElement('td');
          if (value === null) {
            cell.className = 'no-data';
            cell.textContent = '—';
            cell.setAttribute('aria-label', symbol + ' ' + dateLabel + labels.heatMissing);
            row.append(cell);
            continue;
          }
          const button = document.createElement('button');
          button.type = 'button';
          button.dataset.heatSymbol = symbol;
          button.dataset.heatYear = year;
          button.textContent = value.toFixed(3);
          button.setAttribute('aria-label', symbol + ' ' + dateLabel + labels.heatSeparator + value.toFixed(3) + labels.points);
          button.style.background = tint((value - minimumHeat) / heatRange);
          button.addEventListener('click', () => {
            state.symbol = symbol;
            setYear(year);
            render();
          });
          cell.append(button);
          row.append(cell);
        }
        body.append(row);
      }
      const key = document.getElementById('heat-key');
      key.replaceChildren();
      for (let index = 0; index < 5; index++) {
        const swatch = document.createElement('i');
        swatch.style.background = tint(index / 4);
        key.append(swatch);
      }
      document.getElementById('heat-min').textContent = minimumHeat.toFixed(3);
      document.getElementById('heat-max').textContent = maximumHeat.toFixed(3);
    }

    const quotePlot = new TimePlot('quote-plot', plotOptions.quote);
    const livePlot = new TimePlot('live-quote-plot', { ...plotOptions.quote, onPoint: null });
    const modelPanels = Object.fromEntries(['live','history'].map(view => {
      const panel = document.getElementById(view + '-model');
      return [view, {
        summary: panel.querySelector('[data-model-summary]'),
        context: panel.querySelector('[data-model-context]'),
        select: panel.querySelector('[data-tree-select]'),
        treeBody: panel.querySelector('[data-tree-body]'),
        selected: 1, model: null,
      }];
    }));
    const forecastPlot = new TimePlot('forecast-plot', plotOptions.forecast);
    const errorPlot = new TimePlot('error-plot', plotOptions.error);

    class ScatterPlot {
      constructor(id, options) {
        this.host = document.getElementById(id);
        this.canvas = this.host.querySelector('canvas');
        this.tooltip = this.host.querySelector('.tooltip');
        this.context = this.canvas.getContext('2d');
        this.options = options;
        this.points = [];
        this.active = null;
        this.observer = new ResizeObserver(() => this.draw());
        this.observer.observe(this.host);
        this.canvas.addEventListener('pointermove', event => this.move(event));
        this.canvas.addEventListener('pointerdown', event => this.move(event));
        this.canvas.addEventListener('pointerleave', event => {
          if (event.pointerType !== 'touch') this.highlight(null);
        });
        this.canvas.addEventListener('blur', () => this.highlight(null));
        this.canvas.addEventListener('keydown', event => {
          if (!['ArrowLeft', 'ArrowRight', 'Escape'].includes(event.key) || !this.points.length) return;
          event.preventDefault();
          if (event.key === 'Escape') { this.highlight(null); return; }
          const direction = event.key === 'ArrowLeft' ? -1 : 1;
          const next = this.active === null ? 0 : this.active + direction;
          this.highlight(Math.max(0, Math.min(this.points.length - 1, next)));
        });
      }

      setPoints(points) {
        this.points = points;
        this.active = null;
        this.tooltip.hidden = true;
        this.draw();
      }

      move(event) {
        if (!this.geometry || !this.points.length) return;
        const rect = this.canvas.getBoundingClientRect();
        const mx = event.clientX - rect.left;
        const my = event.clientY - rect.top;
        const { left, right, top, bottom, mapX, mapY } = this.geometry;
        if (mx < left || mx > right || my < top || my > bottom) { this.highlight(null); return; }
        let best = 0;
        let bestDist = Infinity;
        for (let i = 0; i < this.points.length; i++) {
          const dx = mapX(this.points[i].x) - mx;
          const dy = mapY(this.points[i].y) - my;
          const d = dx * dx + dy * dy;
          if (d < bestDist) { bestDist = d; best = i; }
        }
        this.highlight(bestDist <= 625 ? best : null);
      }

      highlight(index) {
        if (this.active === index) return;
        this.active = index;
        this.draw();
        this.tooltip.hidden = index === null;
        if (index === null || !this.geometry) return;
        const p = this.points[index];
        const heading = document.createElement('strong');
        heading.textContent = p.date;
        this.tooltip.replaceChildren(heading);
        for (const [label, val] of this.options.tooltipRows(p)) {
          const line = document.createElement('span');
          const b = document.createElement('b');
          b.textContent = val;
          line.append(label, b);
          this.tooltip.append(line);
        }
        const px = this.geometry.mapX(p.x) + 10;
        const py = Math.max(8, Math.min(this.host.clientHeight - 90, this.geometry.mapY(p.y) - 18));
        this.tooltip.style.left = Math.max(2, Math.min(this.host.clientWidth - this.tooltip.offsetWidth - 2, px)) + 'px';
        this.tooltip.style.top = py + 'px';
      }

      draw() {
        const width = this.host.clientWidth;
        const height = this.host.clientHeight;
        if (!this.points.length || width < 40 || height < 40) return;
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        if (this.canvas.width !== Math.round(width * dpr) || this.canvas.height !== Math.round(height * dpr)) {
          this.canvas.width = Math.round(width * dpr);
          this.canvas.height = Math.round(height * dpr);
        }
        const ctx = this.context;
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, width, height);
        const left = 44;
        const right = width - 14;
        const top = 12;
        const bottom = height - 28;
        const rawMax = Math.max(...this.points.flatMap(p => [p.x, p.y]), 0.5);
        const tick = niceStep(rawMax / 4);
        const ceiling = Math.ceil(rawMax / tick) * tick;
        const mapX = v => left + (right - left) * v / ceiling;
        const mapY = v => bottom - (bottom - top) * v / ceiling;
        this.geometry = { left, right, top, bottom, mapX, mapY };

        ctx.font = '11px ui-monospace, Menlo, monospace';
        ctx.lineWidth = 1;
        for (let step = 0; step <= Math.round(ceiling / tick); step++) {
          const val = step * tick;
          const yPos = Math.round(mapY(val)) + 0.5;
          const xPos = Math.round(mapX(val)) + 0.5;
          ctx.strokeStyle = step === 0 ? color.border : color.grid;
          ctx.beginPath(); ctx.moveTo(left, yPos); ctx.lineTo(right, yPos); ctx.stroke();
          ctx.beginPath(); ctx.moveTo(xPos, top); ctx.lineTo(xPos, bottom); ctx.stroke();
          ctx.fillStyle = color.muted;
          ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
          ctx.fillText(val === 0 ? '0' : Number(val.toFixed(2)) + '%', left - 6, yPos);
          ctx.textAlign = 'center'; ctx.textBaseline = 'top';
          if (step > 0) ctx.fillText(Number(val.toFixed(2)) + '%', xPos, bottom + 7);
        }
        ctx.strokeStyle = color.muted;
        ctx.setLineDash([4, 4]);
        ctx.beginPath(); ctx.moveTo(mapX(0), mapY(0)); ctx.lineTo(mapX(ceiling), mapY(ceiling)); ctx.stroke();
        if (this.options.medians) {
          const xs = [...this.points.map(p => p.x)].sort((a, b) => a - b);
          const ys = [...this.points.map(p => p.y)].sort((a, b) => a - b);
          const mx = xs[Math.floor(xs.length / 2)];
          const my = ys[Math.floor(ys.length / 2)];
          ctx.strokeStyle = color.actual;
          ctx.beginPath();
          ctx.moveTo(mapX(mx), top); ctx.lineTo(mapX(mx), bottom);
          ctx.moveTo(left, mapY(my)); ctx.lineTo(right, mapY(my));
          ctx.stroke();
        }
        ctx.setLineDash([]);

        for (let i = 0; i < this.points.length; i++) {
          const p = this.points[i];
          const isAct = i === this.active;
          ctx.beginPath();
          ctx.arc(mapX(p.x), mapY(p.y), isAct ? 5.5 : 3.1, 0, 2 * Math.PI);
          ctx.fillStyle = p.color;
          ctx.globalAlpha = isAct ? 1 : 0.72;
          ctx.fill();
          if (isAct) {
            ctx.lineWidth = 1.5; ctx.strokeStyle = '#edf5f7'; ctx.stroke();
          }
        }
        ctx.globalAlpha = 1;
      }
    }

    class HistogramPlot {
      constructor(id) {
        this.host = document.getElementById(id);
        this.canvas = this.host.querySelector('canvas');
        this.tooltip = this.host.querySelector('.tooltip');
        this.context = this.canvas.getContext('2d');
        this.bins = [];
        this.active = null;
        this.observer = new ResizeObserver(() => this.draw());
        this.observer.observe(this.host);
        this.canvas.addEventListener('pointermove', event => this.move(event));
        this.canvas.addEventListener('pointerdown', event => this.move(event));
        this.canvas.addEventListener('pointerleave', event => { if (event.pointerType !== 'touch') this.highlight(null); });
        this.canvas.addEventListener('blur', () => this.highlight(null));
        this.canvas.addEventListener('keydown', event => {
          if (!['ArrowLeft', 'ArrowRight', 'Escape'].includes(event.key) || !this.bins.length) return;
          event.preventDefault();
          if (event.key === 'Escape') { this.highlight(null); return; }
          const dir = event.key === 'ArrowLeft' ? -1 : 1;
          const next = this.active === null ? 0 : this.active + dir;
          this.highlight(Math.max(0, Math.min(this.bins.length - 1, next)));
        });
      }

      setValues(values) {
        const magnitudes = values.map(v => Math.abs(v)).sort((a, b) => a - b);
        const typical = magnitudes.length ? magnitudes[Math.floor(0.99 * (magnitudes.length - 1))] : 0;
        const bound = Math.max(0.5, Math.ceil(typical * 4) / 4);
        const numBins = 16;
        const step = (2 * bound) / numBins;
        this.bins = Array.from({ length: numBins }, (_, i) => ({ low: -bound + i * step, high: -bound + (i + 1) * step, count: 0, overflow: 0 }));
        for (const v of values) {
          const idx = Math.max(0, Math.min(numBins - 1, Math.floor((v + bound) / step)));
          this.bins[idx].count++;
          if (Math.abs(v) > bound) this.bins[idx].overflow++;
        }
        this.total = values.length;
        this.bound = bound;
        this.active = null;
        this.tooltip.hidden = true;
        this.draw();
      }

      move(event) {
        if (!this.geometry || !this.bins.length) return;
        const mx = event.clientX - this.canvas.getBoundingClientRect().left;
        const { left, right } = this.geometry;
        if (mx < left || mx > right) { this.highlight(null); return; }
        const idx = Math.max(0, Math.min(this.bins.length - 1, Math.floor((mx - left) / (right - left) * this.bins.length)));
        this.highlight(idx);
      }

      highlight(index) {
        if (this.active === index) return;
        this.active = index;
        this.draw();
        this.tooltip.hidden = index === null;
        if (index === null || !this.geometry) return;
        const bin = this.bins[index];
        const labels = strings[language];
        const signed = value => (value >= 0 ? '+' : '') + value.toFixed(2);
        const heading = document.createElement('strong');
        heading.textContent = bin.overflow && index === 0 ? '≤ ' + signed(bin.high) + ' pp'
          : bin.overflow ? '≥ ' + signed(bin.low) + ' pp'
          : signed(bin.low) + labels.rangeTo + signed(bin.high) + ' pp';
        const line = document.createElement('span');
        const b = document.createElement('b');
        b.textContent = bin.count + ' (' + (100 * bin.count / Math.max(1, this.total)).toFixed(1) + '%)';
        line.append(labels.count, b);
        const rows = [heading, line];
        if (bin.overflow) {
          const extra = document.createElement('span');
          const e = document.createElement('b');
          e.textContent = String(bin.overflow);
          extra.append(labels.beyondRange(signed(index === 0 ? bin.low : bin.high)), e);
          rows.push(extra);
        }
        this.tooltip.replaceChildren(...rows);
        const barX = this.geometry.left + (index + 0.5) * (this.geometry.right - this.geometry.left) / this.bins.length;
        this.tooltip.style.left = Math.max(2, Math.min(this.host.clientWidth - this.tooltip.offsetWidth - 2, barX + 10)) + 'px';
        this.tooltip.style.top = '12px';
      }

      draw() {
        const width = this.host.clientWidth;
        const height = this.host.clientHeight;
        if (!this.bins.length || width < 40 || height < 40) return;
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        if (this.canvas.width !== Math.round(width * dpr) || this.canvas.height !== Math.round(height * dpr)) {
          this.canvas.width = Math.round(width * dpr);
          this.canvas.height = Math.round(height * dpr);
        }
        const ctx = this.context;
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, width, height);
        const left = 36, right = width - 12, top = 12, bottom = height - 26;
        this.geometry = { left, right };
        const peak = Math.max(...this.bins.map(b => b.count), 1);
        const tick = Math.max(1, Math.ceil(peak / 4));
        const ceiling = Math.ceil(peak / tick) * tick;
        const mapY = c => bottom - (bottom - top) * c / ceiling;
        ctx.font = '11px ui-monospace, Menlo, monospace';
        ctx.lineWidth = 1;
        for (let v = 0; v <= ceiling; v += tick) {
          const yPos = Math.round(mapY(v)) + 0.5;
          ctx.strokeStyle = v === 0 ? color.border : color.grid;
          ctx.beginPath(); ctx.moveTo(left, yPos); ctx.lineTo(right, yPos); ctx.stroke();
          ctx.fillStyle = color.muted; ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
          ctx.fillText(String(v), left - 6, yPos);
        }
        const barW = (right - left) / this.bins.length;
        this.bins.forEach((bin, i) => {
          const x = left + i * barW + 1.5;
          const w = Math.max(2, barW - 3);
          const h = bottom - mapY(bin.count);
          ctx.fillStyle = i === this.active ? color['accent-dark'] || '#a0f7e5' : (Math.abs((bin.low + bin.high) / 2) <= 0.5 ? color.accent : color.actual);
          ctx.globalAlpha = i === this.active ? 1 : 0.78;
          ctx.fillRect(x, mapY(bin.count), w, h);
        });
        ctx.globalAlpha = 1;
        const zeroX = Math.round((left + right) / 2) + 0.5;
        ctx.strokeStyle = color.muted; ctx.setLineDash([4, 4]);
        ctx.beginPath(); ctx.moveTo(zeroX, top); ctx.lineTo(zeroX, bottom); ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = color.muted; ctx.textBaseline = 'top';
        const lowEdge = this.bins[0].overflow ? '≤ -' : '-';
        const highEdge = this.bins.at(-1).overflow ? '≥ +' : '+';
        ctx.textAlign = 'left'; ctx.fillText(lowEdge + this.bound.toFixed(2), left, bottom + 7);
        ctx.textAlign = 'center'; ctx.fillText('0 pp', zeroX, bottom + 7);
        ctx.textAlign = 'right'; ctx.fillText(highEdge + this.bound.toFixed(2), right, bottom + 7);
      }
    }

    const calibrationPlot = new ScatterPlot('calibration-plot', {
      tooltipRows: p => {
        const l = strings[language];
        return [
          [l.actual, p.x.toFixed(2) + '%'],
          [l.forest, p.y.toFixed(2) + '%'],
          [l.residual, (p.y - p.x >= 0 ? '+' : '') + (p.y - p.x).toFixed(3) + ' pp'],
        ];
      },
    });
    const phasePlot = new ScatterPlot('phase-plot', {
      medians: true,
      tooltipRows: p => {
        const l = strings[language];
        return [
          [l.priorDay, p.x.toFixed(2) + '%'],
          [l.actual, p.y.toFixed(2) + '%'],
          [l.deltaRange, (p.y - p.x >= 0 ? '+' : '') + (p.y - p.x).toFixed(3) + ' pp'],
        ];
      },
    });
    const residualPlot = new HistogramPlot('residual-plot');

    const tableState = { sortKey: 'date', sortDir: 'desc', page: 0, pageSize: 12, records: [] };

    function describeArray(values) {
      const sorted = [...values].sort((a, b) => a - b);
      const n = sorted.length;
      const mean = sorted.reduce((s, v) => s + v, 0) / n;
      const variance = sorted.reduce((s, v) => s + (v - mean) ** 2, 0) / Math.max(1, n - 1);
      const mid = Math.floor(n / 2);
      const median = n % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
      return { count: n, mean, std: Math.sqrt(variance), min: sorted[0], median, max: sorted[n - 1] };
    }

    function renderSummaryTable(visible) {
      const labels = strings[language];
      const seriesDefs = [
        { name: labels.actual, vals: visible.map(r => r[0]), idx: null },
        { name: labels.forest, vals: visible.map(r => r[1]), idx: 1 },
        { name: labels.fiveDay, vals: visible.map(r => r[2]), idx: 2 },
        { name: labels.priorDay, vals: visible.map(r => r[3]), idx: 3 },
        { name: labels.residualSeries, vals: visible.map(r => r[1] - r[0]), idx: null },
      ];
      const tbody = document.getElementById('summary-table-body');
      tbody.replaceChildren();
      for (const item of seriesDefs) {
        const d = describeArray(item.vals);
        const err = item.idx !== null ? errors(visible, item.idx) : null;
        const tr = document.createElement('tr');
        const cells = [
          item.name, d.count.toLocaleString(language), d.mean.toFixed(3), d.std.toFixed(3),
          d.min.toFixed(3), d.median.toFixed(3), d.max.toFixed(3),
          err ? err.mae.toFixed(3) : '—', err ? err.rmse.toFixed(3) : '—',
        ];
        cells.forEach((text, i) => {
          const td = document.createElement(i === 0 ? 'th' : 'td');
          if (i === 0) td.scope = 'row'; else td.className = 'num';
          td.textContent = text;
          tr.append(td);
        });
        tbody.append(tr);
      }
    }

    function renderDailyTable() {
      const labels = strings[language];
      const { sortKey, sortDir, page, pageSize, records } = tableState;
      const sorted = [...records].sort((a, b) => {
        const av = a[sortKey], bv = b[sortKey];
        const cmp = typeof av === 'string' ? av.localeCompare(bv) : av - bv;
        return sortDir === 'asc' ? cmp : -cmp;
      });
      const totalPages = Math.max(1, Math.ceil(sorted.length / pageSize));
      const safePage = Math.min(page, totalPages - 1);
      tableState.page = safePage;
      const start = safePage * pageSize;
      const slice = sorted.slice(start, start + pageSize);
      const tbody = document.getElementById('daily-table-body');
      tbody.replaceChildren();
      for (const rec of slice) {
        const tr = document.createElement('tr');
        const vals = [
          rec.date, rec.close.toFixed(2), rec.actual.toFixed(2),
          rec.forest.toFixed(2), rec.fiveDay.toFixed(2), rec.priorDay.toFixed(2), rec.absError.toFixed(3),
        ];
        vals.forEach((text, i) => {
          const td = document.createElement('td');
          if (i > 0) td.className = 'num';
          if (i === 6) td.classList.add(rec.absError > 0.75 ? 'err-high' : 'err-low');
          td.textContent = text;
          tr.append(td);
        });
        tbody.append(tr);
      }
      document.getElementById('table-page-label').textContent = (safePage + 1) + ' / ' + totalPages;
      document.getElementById('table-prev').disabled = safePage === 0;
      document.getElementById('table-next').disabled = safePage >= totalPages - 1;
      document.getElementById('daily-table-info').textContent = labels.tableInfo(sorted.length, (start + 1) + '–' + (start + slice.length));
      document.querySelectorAll('#daily-table .sort-btn').forEach(btn => {
        btn.dataset.dir = btn.dataset.sort === sortKey ? sortDir : '';
      });
    }

    function selection() {
      const rows = data.symbols[state.symbol];
      const indices = rangeIndices();
      return { rows, indices, visible: indices.map(index => rows[index]) };
    }

    function renderHistory() {
      renderMonthFilter();
      buildHeatmap();
      const { rows, indices, visible } = selection();
      const labels = strings[language];
      const instrumentName = instrumentNames[language][state.symbol];
      const period = dates[indices[0]].text + labels.dateSeparator + dates[indices.at(-1)].text;
      const fit = errors(visible, 1);
      document.getElementById('mean-range').textContent = (visible.reduce((sum, row) => sum + row[0], 0) / visible.length).toFixed(2);
      document.getElementById('mae-value').textContent = fit.mae.toFixed(3);
      document.getElementById('rmse-value').textContent = fit.rmse.toFixed(3);
      document.getElementById('sample-count').textContent = visible.length.toLocaleString(language);
      document.getElementById('sample-period').textContent = period;
      document.getElementById('selection-status').textContent = labels.sampleSummary(state.symbol, period, visible.length);
      document.getElementById('forecast-scope').textContent = state.symbol + ' · ' + instrumentName + ' · ' + labels.dailyRange;
      rangeButtons.forEach(button => button.setAttribute('aria-pressed', button.dataset.range === state.range));
      yearFilter.value = state.year;
      for (const button of document.querySelectorAll('button[data-heat-year]')) {
        button.setAttribute('aria-pressed', button.dataset.heatSymbol === state.symbol && button.dataset.heatYear === state.year);
      }
      for (const header of document.querySelectorAll('th[data-heat-symbol]')) {
        header.classList.toggle('active-symbol', header.dataset.heatSymbol === state.symbol);
      }

      document.getElementById('quote-symbol').textContent = state.symbol;
      document.getElementById('quote-name').textContent = instrumentName;
      quotePlot.setPoints(indices.map(index => ({ date: dates[index], values: quotes[state.symbol][index] })));
      forecastPlot.setPoints(indices.map(index => ({ date: dates[index], values: rows[index].slice(0, 2) })));
      const rollingModel = rollingErrors(rows, 1);
      const rollingBase = rollingErrors(rows, 2);
      errorPlot.setPoints(indices.map(index => ({ date: dates[index], values: [rollingModel[index], rollingBase[index]] })));
      renderBars(visible);

      calibrationPlot.setPoints(indices.map(index => {
        const [actual, forest] = rows[index];
        const err = Math.abs(forest - actual);
        return { date: dates[index].text, x: actual, y: forest, color: err > 0.75 ? color.down : err < 0.35 ? color.accent : color.actual };
      }));
      phasePlot.setPoints(indices.map(index => {
        const [actual, forest, , priorDay] = rows[index];
        const err = Math.abs(forest - actual);
        return { date: dates[index].text, x: priorDay, y: actual, color: err > 0.75 ? color.down : color.accent };
      }));
      const residuals = visible.map(row => row[1] - row[0]);
      residualPlot.setValues(residuals);
      const meanBias = residuals.reduce((s, v) => s + v, 0) / residuals.length;
      const withinHalf = 100 * residuals.filter(v => Math.abs(v) <= 0.5).length / residuals.length;
      document.getElementById('residual-summary').textContent = labels.residualSummary(meanBias, withinHalf);

      renderSummaryTable(visible);
      tableState.records = indices.map(index => {
        const [actual, forest, fiveDay, priorDay] = rows[index];
        return { date: dates[index].text, close: quotes[state.symbol][index][3], actual, forest, fiveDay, priorDay, absError: Math.abs(forest - actual) };
      });
      tableState.page = 0;
      renderDailyTable();

      const modelYear = dates[indices.at(-1)].text.slice(0, 4);
      renderModel('history', historicalModels[state.symbol][modelYear], labels.historicalTree(modelYear));
    }

    function setText(id, value) {
      document.getElementById(id).textContent = value;
    }

    function makeNode(tag, className, text) {
      const element = document.createElement(tag);
      if (className) element.className = className;
      if (text !== undefined) element.textContent = text;
      return element;
    }

    function chooseTree(panel) {
      const labels = strings[language];
      const captions = labels.treeViz;
      const tree = panel.model?.trees.find(entry => entry.index === panel.selected);
      panel.treeObserver?.disconnect();
      panel.treeBody.replaceChildren();
      if (!tree) return;
      const nodes = new Map(tree.nodes.map(node => [node.id, node]));
      const previousNode = panel.displayedTree === tree ? nodes.get(panel.focusedNodeId) : undefined;
      panel.displayedTree = tree;
      const root = nodes.get(0);
      const leaves = tree.nodes.filter(node => node.feature === undefined);
      const featureCounts = new Map(Object.keys(labels.features).map(feature => [feature, 0]));
      const depths = new Map([[root.id, 0]]);
      let maxDepth = 0;
      function countSplits(node) {
        const depth = depths.get(node.id);
        maxDepth = Math.max(maxDepth, depth);
        if (node.feature === undefined) return;
        featureCounts.set(node.feature, featureCounts.get(node.feature) + 1);
        for (const childId of [node.left, node.right]) {
          depths.set(childId, depth + 1);
          countSplits(nodes.get(childId));
        }
      }
      countSplits(root);

      const viz = makeNode('div', 'tree-viz');
      const graph = makeNode('section', 'tree-graph');
      graph.setAttribute('aria-label', captions.diagram);
      const toolbar = makeNode('div', 'tree-toolbar');
      const stats = makeNode('div', 'tree-stats');
      const modes = makeNode('div', 'segments tree-modes');
      const overview = makeNode('button', 'segment', captions.overview);
      const full = makeNode('button', 'segment', captions.full);
      overview.type = full.type = 'button';
      modes.append(overview, full);
      toolbar.append(stats, modes);

      const viewport = makeNode('div', 'tree-viewport');
      const stage = makeNode('div', 'tree-stage');
      const canvas = makeNode('canvas');
      canvas.setAttribute('aria-hidden', 'true');
      stage.append(canvas);
      viewport.append(stage);
      const key = makeNode('div', 'tree-key');
      const keyEntries = [[captions.split, ''], [captions.terminal, 'leaf-key']];
      if (root.active) keyEntries.push([captions.path, 'path-key']);
      for (const [label, style] of keyEntries) {
        const entry = makeNode('span');
        const swatch = makeNode('i', style);
        swatch.setAttribute('aria-hidden', 'true');
        entry.append(swatch, document.createTextNode(label));
        key.append(entry);
      }
      const scrollHint = makeNode('small', 'scroll-hint', '↔ ' + captions.scroll);
      key.append(scrollHint);
      graph.append(toolbar, viewport, key);

      const side = makeNode('div', 'tree-side');
      const detail = makeNode('section', 'tree-card tree-detail');
      const detailBody = makeNode('div');
      detailBody.setAttribute('aria-live', 'polite');
      detail.append(makeNode('h3', '', captions.inspect), detailBody);
      const usage = makeNode('section', 'tree-card');
      const splitBars = makeNode('div', 'split-bars');
      for (const [feature, count] of featureCounts) {
        const row = makeNode('div', 'split-row');
        const track = makeNode('div', 'split-track');
        const fill = makeNode('i');
        fill.style.width = 100 * count / Math.max(1, tree.nodes.length - leaves.length) + '%';
        track.setAttribute('aria-hidden', 'true');
        track.append(fill);
        row.append(makeNode('span', '', labels.features[feature]), makeNode('b', '', count), track);
        splitBars.append(row);
      }
      usage.append(makeNode('h3', '', captions.usage), splitBars);

      const distribution = makeNode('section', 'tree-card');
      const histogram = makeNode('div', 'leaf-hist');
      const axis = makeNode('div', 'hist-labels');
      const min = Math.min(...leaves.map(node => node.value));
      const max = Math.max(...leaves.map(node => node.value));
      const binWidth = (max - min) / 6;
      const bins = Array(binWidth ? 6 : 1).fill(0);
      for (const leaf of leaves) {
        bins[binWidth ? Math.min(5, Math.floor((leaf.value - min) / binWidth)) : 0]++;
      }
      const peak = Math.max(...bins);
      histogram.setAttribute('role', 'list');
      histogram.setAttribute('aria-label', captions.distribution);
      bins.forEach((count, index) => {
        const bar = makeNode('div');
        const low = min + index * binWidth;
        const high = index === bins.length - 1 ? max : low + binWidth;
        bar.style.height = Math.max(2, 100 * count / peak) + '%';
        bar.style.opacity = count ? '1' : '.25';
        bar.title = captions.interval(low.toFixed(3), high.toFixed(3), count);
        bar.setAttribute('role', 'listitem');
        bar.setAttribute('aria-label', bar.title);
        histogram.append(bar);
      });
      axis.append(makeNode('span', '', min.toFixed(2) + '%'));
      if (max !== min) axis.append(makeNode('span', '', max.toFixed(2) + '%'));
      distribution.append(makeNode('h3', '', captions.distribution), histogram, axis);
      side.append(detail, usage, distribution);
      viz.append(graph, side);
      panel.treeBody.append(viz);

      const buttons = new Map();
      let selected = previousNode || leaves.find(node => node.active) || root;
      function showNode(node) {
        buttons.get(selected.id)?.setAttribute('aria-pressed', 'false');
        selected = node;
        panel.focusedNodeId = node.id;
        buttons.get(node.id)?.setAttribute('aria-pressed', 'true');
        const isLeaf = node.feature === undefined;
        const rule = isLeaf ? captions.terminal : labels.features[node.feature] + ' ≤ ' + node.threshold.toFixed(3) + '%';
        const title = makeNode('div', 'node-detail-title', 'N' + node.id + ' · ' + rule);
        const metrics = makeNode('div', 'node-detail-grid');
        for (const [name, value] of [[captions.samples, node.samples.toLocaleString(language)], [isLeaf ? captions.output : captions.average, node.value.toFixed(3) + '%']]) {
          const metric = makeNode('div');
          metric.append(makeNode('span', '', name), makeNode('strong', '', value));
          metrics.append(metric);
        }
        detailBody.replaceChildren(title, metrics);
        if (isLeaf) return;
        const left = nodes.get(node.left).samples;
        const right = nodes.get(node.right).samples;
        const branch = makeNode('div', 'node-branch-preview');
        const bar = makeNode('div', 'branch-bar');
        const fill = makeNode('i');
        fill.style.width = (100 * left / (left + right)) + '%';
        bar.setAttribute('aria-hidden', 'true');
        bar.append(fill);
        const counts = makeNode('div', 'branch-counts');
        counts.append(makeNode('span', '', '≤ ' + left.toLocaleString(language)), makeNode('span', '', '> ' + right.toLocaleString(language)));
        branch.append(bar, counts);
        detailBody.append(branch);
      }

      let showFull = Boolean(panel.showFullTree);
      let resetScroll = true;
      let slots;
      let displayed;
      let shownDepth;
      function drawTree() {
        if (!viewport.clientWidth) return;
        const width = Math.max(viewport.clientWidth, slots * 88 + 20);
        const spacing = (width - 20) / slots;
        const height = 68 + shownDepth * 72;
        stage.style.width = width + 'px';
        stage.style.height = height + 'px';
        const scale = Math.min(2, window.devicePixelRatio || 1);
        canvas.width = Math.round(width * scale);
        canvas.height = Math.round(height * scale);
        canvas.style.width = width + 'px';
        canvas.style.height = height + 'px';
        const ctx = canvas.getContext('2d');
        ctx.setTransform(scale, 0, 0, scale, 0, 0);
        const points = new Map();
        for (const entry of displayed) {
          const x = 10 + (entry.slot + .5) * spacing;
          const y = 34 + depths.get(entry.node.id) * 72;
          points.set(entry.node.id, { x, y });
          const button = buttons.get(entry.node.id);
          button.style.left = x + 'px';
          button.style.top = y + 'px';
        }
        ctx.font = '11px ' + getComputedStyle(canvas).getPropertyValue('--mono');
        ctx.textAlign = 'center';
        for (const entry of displayed) {
          if (!entry.parent) continue;
          const from = points.get(entry.parent.id);
          const to = points.get(entry.node.id);
          const y1 = from.y + 22;
          const y2 = to.y - 22;
          const middle = (y1 + y2) / 2;
          const active = entry.parent.active && entry.node.active;
          ctx.lineWidth = active ? 2.5 : 1.15;
          ctx.strokeStyle = active ? '#43d6b0' : '#45616d';
          ctx.beginPath();
          ctx.moveTo(from.x, y1);
          ctx.bezierCurveTo(from.x, middle, to.x, middle, to.x, y2);
          ctx.stroke();
          const branchX = (from.x + to.x) / 2;
          ctx.fillStyle = '#080c0f';
          ctx.fillRect(branchX - 7, middle - 7, 14, 14);
          ctx.fillStyle = active ? '#83f5d1' : '#9cb3bf';
          ctx.fillText(entry.relation, branchX, middle + 4);
        }
        scrollHint.hidden = width <= viewport.clientWidth;
        if (resetScroll) {
          viewport.scrollLeft = points.get(root.id).x - viewport.clientWidth / 2;
          resetScroll = false;
        }
      }

      function showTree() {
        slots = 0;
        displayed = [];
        shownDepth = 0;
        function place(node, parent, relation) {
          const depth = depths.get(node.id);
          shownDepth = Math.max(shownDepth, depth);
          const leaf = node.feature === undefined;
          const expanded = !leaf && (showFull || depth < 3 || node.active);
          const entry = { node, parent, relation, leaf, collapsed: !leaf && !expanded };
          displayed.push(entry);
          entry.slot = expanded
            ? (place(nodes.get(node.left), node, '≤') + place(nodes.get(node.right), node, '>')) / 2
            : slots++;
          return entry.slot;
        }
        place(root);
        if (!displayed.some(entry => entry.node.id === selected.id)) selected = root;
        stage.replaceChildren(canvas);
        buttons.clear();
        for (const { node, leaf, collapsed } of displayed) {
          const button = makeNode('button', 'tree-button');
          button.type = 'button';
          button.dataset.leaf = leaf;
          button.dataset.active = Boolean(node.active);
          button.dataset.collapsed = collapsed;
          button.setAttribute('aria-pressed', String(node.id === selected.id));
          const rule = leaf ? captions.output + ' ' + node.value.toFixed(3) + '%' : labels.features[node.feature] + ' ≤ ' + node.threshold.toFixed(3) + '%';
          button.title = 'N' + node.id + ' · ' + rule;
          button.setAttribute('aria-label', button.title);
          button.append(
            makeNode('span', 'tree-node-code', leaf ? 'N' + node.id : 'N' + node.id + ' · ' + captions.window[node.feature]),
            makeNode('span', 'tree-node-value', leaf ? node.value.toFixed(3) + '%' : '≤ ' + node.threshold.toFixed(3) + '%'),
          );
          button.addEventListener('click', () => showNode(node));
          stage.append(button);
          buttons.set(node.id, button);
        }
        stats.textContent = displayed.length < tree.nodes.length
          ? captions.visible(displayed.length, tree.nodes.length)
          : captions.depth(tree.nodes.length, leaves.length, maxDepth);
        overview.setAttribute('aria-pressed', String(!showFull));
        full.setAttribute('aria-pressed', String(showFull));
        showNode(selected);
        resetScroll = true;
        drawTree();
      }

      for (const [button, fullMode] of [[overview, false], [full, true]]) {
        button.addEventListener('click', () => {
          if (showFull === fullMode) return;
          showFull = panel.showFullTree = fullMode;
          showTree();
        });
      }
      showTree();
      panel.treeObserver = new ResizeObserver(drawTree);
      panel.treeObserver.observe(viewport);
    }

    function renderModel(view, model, context, version = model) {
      const panel = modelPanels[view];
      if (panel.version === version && panel.language === language) return;
      panel.version = version;
      panel.language = language;
      const labels = strings[language];
      panel.model = model;
      panel.select.disabled = !model;
      panel.summary.textContent = model ? labels.modelSummary(model) + ' · ' + labels.displayTrees : '';
      panel.context.textContent = context || (model ? labels.rootNote : labels.noTree);
      const trees = model?.trees || [];
      panel.select.replaceChildren(...trees.map(tree => new Option(labels.tree + ' ' + tree.index, tree.index)));
      panel.select.value = panel.selected;
      chooseTree(panel);
    }

    for (const panel of Object.values(modelPanels)) {
      panel.select.addEventListener('change', () => {
        panel.selected = Number(panel.select.value);
        chooseTree(panel);
      });
    }

    function displayName(symbol, liveName) {
      return instrumentNames[language][symbol] || liveName || symbol;
    }

    function inputTicker() {
      return symbolSearch.value.trim().toUpperCase().replaceAll('.', '-');
    }

    function renderSymbols() {
      const isLive = state.view === 'live';
      const selected = isLive ? state.liveSymbol : state.symbol;
      const entries = isLive ? live.catalog : symbols.map(symbol => ({ symbol, name: instrumentNames.en[symbol] }));
      const query = symbolSearch.value.trim().toLocaleLowerCase();
      const normalized = inputTicker();
      const matches = entries.filter(({symbol, name}) =>
        symbol.toLocaleLowerCase().includes(query) || symbol.includes(normalized) ||
        (name || '').toLocaleLowerCase().includes(query) || (instrumentNames['zh-CN'][symbol] || '').includes(query)
      );
      const labels = strings[language];
      const choices = matches.map(({symbol, name}) => new Option(symbol + ' · ' + displayName(symbol, name), symbol));
      if (!matches.some(entry => entry.symbol === selected)) {
        const placeholder = new Option(matches.length ? labels.chooseSymbol : labels.noSymbol, '');
        placeholder.disabled = true;
        choices.unshift(placeholder);
      }
      symbolSelect.replaceChildren(...choices);
      symbolSelect.value = matches.some(entry => entry.symbol === selected) ? selected : '';
      symbolSelect.disabled = !matches.length;
      addSymbol.hidden = !isLive || !hasLocalAPI || matches.length > 0 || !/^[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)?$/.test(normalized) ||
        normalized.length > 12 || entries.some(entry => entry.symbol === normalized);
      addSymbol.disabled = live.adding;
    }

    function renderCatalogStatus() {
      const status = document.getElementById('catalog-status');
      status.hidden = !live.catalogMessage;
      status.textContent = live.catalogMessage ? strings[language][live.catalogMessage] || strings[language].provider_unavailable : '';
      status.dataset.tone = live.catalogMessage === 'addPending' ? '' : 'warn';
    }

    function selectSymbol(symbol) {
      if (!symbol) return;
      symbolSearch.value = '';
      live.catalogMessage = null;
      if (state.view === 'live') {
        state.liveSymbol = symbol;
        render();
        refreshLive();
      } else {
        state.symbol = symbol;
        render();
      }
    }

    async function api(path, symbol) {
      const options = symbol === undefined ? {} : {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ symbol }),
      };
      const response = await fetch(path, options);
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || 'provider_unavailable');
      return result;
    }

    async function loadCatalog() {
      try {
        live.catalog = await api('/api/instruments');
        renderSymbols();
      } catch {
        // The embedded starting catalog remains usable if the local endpoint is unavailable.
      }
    }

    async function addFromSearch() {
      const symbol = inputTicker();
      live.adding = true;
      live.catalogMessage = 'addPending';
      renderSymbols();
      renderCatalogStatus();
      try {
        const entry = await api('/api/instruments', symbol);
        live.catalog = [...live.catalog.filter(item => item.symbol !== entry.symbol), entry].sort(
          (left, right) => left.symbol.localeCompare(right.symbol)
        );
        if (state.view === 'live' && inputTicker() === symbol) selectSymbol(entry.symbol);
        live.catalogMessage = null;
      } catch (error) {
        live.catalogMessage = error.message;
      } finally {
        live.adding = false;
        renderSymbols();
        renderCatalogStatus();
      }
    }

    async function refreshLive(force = false) {
      if (!hasLocalAPI) {
        renderLive();
        return;
      }
      const symbol = state.liveSymbol;
      if (live.pending === symbol) return;
      const serial = ++live.request;
      live.pending = symbol;
      live.error = null;
      if (state.view === 'live') renderLive();
      try {
        const result = force ? await api('/api/refresh', symbol) :
          await api('/api/forecast?symbol=' + encodeURIComponent(symbol));
        if (serial === live.request) live.results.set(symbol, result);
      } catch (error) {
        if (serial === live.request) live.error = error.message;
      } finally {
        if (serial === live.request) {
          live.pending = null;
          if (state.view === 'live') renderLive();
        }
      }
    }

    function renderLive() {
      const labels = strings[language];
      const symbol = state.liveSymbol;
      const result = live.results.get(symbol);
      const instrument = result?.instrument || live.catalog.find(item => item.symbol === symbol);
      const model = result?.forecast;
      const providerLink = document.getElementById('live-provider');
      providerLink.textContent = result?.provider || 'Yahoo Finance';
      providerLink.href = result?.provider === 'Alpaca SIP'
        ? 'https://docs.alpaca.markets/us/reference/stockbars'
        : 'https://help.yahoo.com/kb/finance/article-exchanges-data-delays-sln2310.html';
      const isPending = live.pending === symbol;
      const stale = !!result && (result.sourceState === 'delayed' || !!live.error);
      setText('live-instrument', symbol + ' · ' + displayName(symbol, instrument?.name));
      setText('live-prediction', model ? model.amplitude.toFixed(2) : '—');
      setText('live-target', result?.targetSession || '—');
      setText('live-latest', result?.latestSession || '—');
      setText('live-baseline', model ? model.baseline.toFixed(2) + '%' : '—');
      setText('live-synced', result ? new Intl.DateTimeFormat(language, {
        year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', timeZoneName: 'short',
      }).format(new Date(result.syncedAt)) : '—');

      const liveTitle = document.getElementById('live-prediction-title');
      liveTitle.textContent = stale ? labels.previousPrediction : liveTitleTranslations[language];
      let status = !hasLocalAPI ? labels.offline : result ? labels[result.sourceState] : '';
      if (result?.sourceState === 'delayed') status = labels.delayed(result.expectedSession);
      if (live.error) status = labels[live.error] || labels.provider_unavailable;
      if (isPending) status = labels.loading;
      if (!isPending && result?.reason) status = [status, labels[result.reason]].filter(Boolean).join(' ');
      const statusLine = document.getElementById('live-status');
      statusLine.textContent = status;
      statusLine.dataset.tone = !isPending && (stale || !!live.error || result?.sourceState === 'cached' || !!result?.reason) ? 'warn' : '';
      refreshButton.disabled = isPending || !hasLocalAPI;
      document.getElementById('live-launch').hidden = hasLocalAPI;

      const liveQuotes = document.getElementById('live-quotes');
      liveQuotes.hidden = !result?.quotes.length;
      if (!liveQuotes.hidden) {
        const prices = result.quotes;
        setText('live-quote-period', prices[0].date + labels.dateSeparator + prices.at(-1).date + ' · USD');
        livePlot.setPoints(prices.map(({date, values}) => ({date: {text: date, time: Date.parse(date)}, values})));
      }
      const featureSummary = model ? Object.entries(model.features).map(([feature, value]) =>
        labels.features[feature] + ' ' + value.toFixed(2) + '%'
      ).join(' · ') + ' · ' + labels.rootNote : '';
      renderModel('live', model, featureSummary, model && symbol + ':' + result.dataRevision);
    }

    async function prepareHistory() {
      if (data || historyPending) return;
      historyPending = true;
      render();
      try {
        const [loadedData, loadedQuotes, loadedModels] = await loadHistory();
        dates = loadedData.dates.map(date => ({text: date, time: Date.parse(date)}));
        symbols = Object.keys(loadedData.symbols);
        monthsByYear = Object.fromEntries(years.map(year => [
          year,
          [...new Set(dates.filter(date => date.text.startsWith(year)).map(date => date.text.slice(5, 7)))],
        ]));
        quotes = loadedQuotes;
        historicalModels = loadedModels;
        data = loadedData;
      } catch (error) {
        console.error(error);
      } finally {
        historyPending = false;
        render();
      }
    }

    function render() {
      const showLive = state.view === 'live';
      const showHistory = !showLive && Boolean(data);
      for (const button of views) button.setAttribute('aria-pressed', button.dataset.view === state.view);
      for (const id of ['history-view','history-filters','history-period']) document.getElementById(id).hidden = !showHistory;
      document.querySelector('.filters').hidden = !showLive && !showHistory;
      document.getElementById('live-view').hidden = !showLive;
      const historyStatus = document.getElementById('history-status');
      historyStatus.hidden = showLive || showHistory;
      historyStatus.textContent = historyPending ? strings[language].historyLoading : strings[language].historyUnavailable;
      if (showLive || showHistory) renderSymbols();
      renderCatalogStatus();
      if (showLive) renderLive();
      if (showHistory) renderHistory();
    }

    function applyLanguage(next, remember = false) {
      language = next;
      document.documentElement.lang = next;
      const useEnglish = next === 'en';
      for (const { element, chinese, english } of textTranslations) {
        element.textContent = useEnglish ? english : chinese;
      }
      for (const { element, chinese, english } of ariaTranslations) {
        const label = useEnglish ? english : chinese;
        element.setAttribute('aria-label', label);
        if (element.hasAttribute('title')) element.title = label;
      }
      symbolSearch.placeholder = searchPlaceholders[next];
      languageButtons.forEach(button => button.setAttribute('aria-pressed', button.dataset.language === next));
      document.title = document.getElementById('page-title').textContent;
      if (remember) {
        try { localStorage.setItem('stock-forecast-language', next); } catch {}
      }
      render();
    }

    symbolSearch.addEventListener('input', () => {
      live.catalogMessage = null;
      renderSymbols();
      renderCatalogStatus();
    });
    symbolSelect.addEventListener('change', () => selectSymbol(symbolSelect.value));
    addSymbol.addEventListener('click', () => addFromSearch());
    refreshButton.addEventListener('click', () => refreshLive(true));
    views.forEach(button => button.addEventListener('click', () => {
      state.view = button.dataset.view;
      symbolSearch.value = '';
      live.catalogMessage = null;
      render();
      if (state.view === 'live') refreshLive();
      else prepareHistory();
    }));
    languageButtons.forEach(button => button.addEventListener('click', () => {
      if (button.dataset.language !== language) applyLanguage(button.dataset.language, true);
    }));
    rangeButtons.forEach(button => button.addEventListener('click', () => {
      state.range = button.dataset.range;
      state.year = 'all';
      state.month = 'all';
      render();
    }));
    yearFilter.addEventListener('change', () => {
      setYear(yearFilter.value);
      render();
    });
    monthFilter.addEventListener('change', () => {
      state.month = monthFilter.value;
      render();
    });
    metricButtons.forEach(button => button.addEventListener('click', () => {
      state.metric = button.dataset.metric;
      metricButtons.forEach(item => item.setAttribute('aria-pressed', item === button));
      renderBars(selection().visible);
    }));
    document.querySelectorAll('#daily-table .sort-btn').forEach(btn => btn.addEventListener('click', () => {
      const key = btn.dataset.sort;
      if (tableState.sortKey === key) tableState.sortDir = tableState.sortDir === 'asc' ? 'desc' : 'asc';
      else { tableState.sortKey = key; tableState.sortDir = key === 'date' ? 'desc' : 'desc'; }
      tableState.page = 0;
      renderDailyTable();
    }));
    document.getElementById('table-prev').addEventListener('click', () => { tableState.page = Math.max(0, tableState.page - 1); renderDailyTable(); });
    document.getElementById('table-next').addEventListener('click', () => { tableState.page++; renderDailyTable(); });
    document.getElementById('export-csv').addEventListener('click', () => {
      const header = ['Date', 'Close', 'Actual_Pct', 'Forest_Pct', 'FiveDay_Avg_Pct', 'PriorDay_Pct', 'AbsError_pp'];
      const lines = [header.join(','), ...tableState.records.map(r => [r.date, r.close, r.actual, r.forest, r.fiveDay, r.priorDay, r.absError.toFixed(6)].join(','))];
      const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = state.symbol + '_backtest_' + state.year + '.csv';
      link.click();
      URL.revokeObjectURL(link.href);
    });

    let startingLanguage = 'en';
    const languageSwitchShown = !document.querySelector('.language-switch')?.hidden;
    try {
      if (languageSwitchShown && localStorage.getItem('stock-forecast-language') === 'zh-CN') startingLanguage = 'zh-CN';
    } catch {}
    applyLanguage(startingLanguage);
    if (hasLocalAPI) {
      loadCatalog();
      refreshLive();
      window.setInterval(() => {
        if (state.view === 'live' && !document.hidden && !live.pending) refreshLive();
      }, 60_000);
    } else {
      prepareHistory();
    }
}

startDashboard();
