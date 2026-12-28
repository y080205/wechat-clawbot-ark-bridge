"""前端单页界面：原生 HTML/CSS/JS，跟随日出日落自动换主题，无外部依赖。"""
from __future__ import annotations


def render_page() -> str:
    return """<!doctype html>
<html lang="zh-CN" data-theme="light">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>沧溟 · 鱼书 控制台</title>
  <link rel="icon" type="image/png" href="/assets/logo/yushu-project.png" />
  <style>
    /* ---------- 主题变量：浅色（白天）· 企业级 SaaS 中性底 + 单一克制主色 ---------- */
    :root, [data-theme="light"] {
      --bg: #f5f7fa;
      --glass: rgba(255, 255, 255, 0.74);
      --glass-strong: rgba(255, 255, 255, 0.96);
      --glass-soft: rgba(248, 250, 252, 0.8);
      --border: #e6ebf1;
      --border-bright: #cdd6e1;
      --text: #0f172a;
      --muted: #64748b;
      --faint: #94a3b8;
      --accent: #2563eb;
      --accent-weak: rgba(37, 99, 235, 0.10);
      --accent-2: #7c3aed;
      --green: #16a34a;
      --green-weak: rgba(22, 163, 74, 0.12);
      --amber: #d97706;
      --amber-weak: rgba(217, 119, 6, 0.12);
      --red: #dc2626;
      --red-weak: rgba(220, 38, 38, 0.10);
      --orange: #ea580c;
      --input-bg: #ffffff;
      --log-bg: #0f172a;
      --log-text: #cbd5e1;
      --glow1: rgba(37, 99, 235, 0.10);
      --glow2: rgba(124, 58, 237, 0.08);
      --shadow: 0 1px 2px rgba(16, 24, 40, 0.06), 0 1px 3px rgba(16, 24, 40, 0.08);
      --shadow-lg: 0 8px 24px rgba(16, 24, 40, 0.12);
      --ring: 0 0 0 3px rgba(37, 99, 235, 0.16);
      --bar-cool: linear-gradient(180deg, #2563eb, rgba(37,99,235,0.35));
      --bar-hot: linear-gradient(180deg, #ea580c, rgba(234,88,12,0.4));
    }
    /* ---------- 主题变量：深色（夜晚） ---------- */
    [data-theme="dark"] {
      --bg: #0b1120;
      --glass: rgba(255, 255, 255, 0.055);
      --glass-strong: rgba(255, 255, 255, 0.10);
      --glass-soft: rgba(255, 255, 255, 0.035);
      --border: rgba(255, 255, 255, 0.10);
      --border-bright: rgba(255, 255, 255, 0.22);
      --text: #e6edf7;
      --muted: #93a4bd;
      --faint: #64748b;
      --accent: #3b82f6;
      --accent-weak: rgba(59, 130, 246, 0.16);
      --accent-2: #a78bfa;
      --green: #34d399;
      --green-weak: rgba(52, 211, 153, 0.14);
      --amber: #fbbf24;
      --amber-weak: rgba(251, 191, 36, 0.14);
      --red: #fb7185;
      --red-weak: rgba(251, 113, 133, 0.14);
      --orange: #fb923c;
      --input-bg: rgba(7, 12, 26, 0.6);
      --log-bg: #060b16;
      --log-text: #94a3b8;
      --glow1: rgba(59, 130, 246, 0.16);
      --glow2: rgba(167, 139, 250, 0.12);
      --shadow: 0 1px 2px rgba(0, 0, 0, 0.3), 0 4px 16px rgba(0, 0, 0, 0.28);
      --shadow-lg: 0 12px 32px rgba(0, 0, 0, 0.45);
      --ring: 0 0 0 3px rgba(59, 130, 246, 0.24);
      --bar-cool: linear-gradient(180deg, var(--accent), rgba(59,130,246,0.35));
      --bar-hot: linear-gradient(180deg, var(--orange), rgba(251,113,133,0.4));
    }
    * { box-sizing: border-box; }
    html, body { margin: 0; min-height: 100%; }
    body {
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", "Helvetica Neue", sans-serif;
      font-variant-numeric: tabular-nums;
      -webkit-font-smoothing: antialiased;
      background:
        radial-gradient(1100px 560px at 12% -12%, var(--glow1), transparent 60%),
        radial-gradient(900px 520px at 100% -8%, var(--glow2), transparent 58%),
        var(--bg);
      background-attachment: fixed;
      transition: background .4s ease, color .3s ease;
    }
    .glass {
      background: var(--glass);
      border: 1px solid var(--border);
      border-radius: 16px;
      backdrop-filter: blur(18px) saturate(1.5);
      -webkit-backdrop-filter: blur(18px) saturate(1.5);
      box-shadow: var(--shadow);
    }
    .wrap { max-width: 1200px; margin: 0 auto; padding: 26px 24px 60px; }

    /* ---------- 登录 ---------- */
    #login-view { min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 22px; }
    .login-card { width: 100%; max-width: 400px; padding: 34px 30px; border-radius: 20px; }
    .login-card h1 { margin: 0 0 6px; font-size: 23px; font-weight: 700; letter-spacing: -0.01em; }
    .login-card p { color: var(--muted); margin: 0 0 24px; line-height: 1.6; font-size: 13px; }

    /* ---------- 布局：品牌栏 ---------- */
    header.top { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 20px; }
    .brand { display: flex; align-items: center; gap: 13px; }
    .brand-logo {
      width: 40px; height: 40px; border-radius: 12px; flex: none;
      display: flex; align-items: center; justify-content: center;
      background: #f8fafc; border: 1px solid var(--border);
      padding: 5px;
    }
    .brand-logo img { width: 100%; height: 100%; object-fit: contain; }
    .brand-mark-main {
      width: 56px; height: 56px; border-radius: 16px; flex: none;
      display: flex; align-items: center; justify-content: center;
      background: #f8fafc; border: 1px solid var(--border); padding: 8px;
    }
    .brand-mark-main img { width: 100%; height: 100%; object-fit: contain; }
    .brand-mark-mini {
      width: 26px; height: 26px; border-radius: 8px; flex: none;
      display: inline-flex; align-items: center; justify-content: center;
      background: #f8fafc; border: 1px solid var(--border); padding: 3px;
    }
    .brand-mark-mini img { width: 100%; height: 100%; object-fit: contain; }
    [data-theme="dark"] .brand-logo,
    [data-theme="dark"] .brand-mark-main,
    [data-theme="dark"] .brand-mark-mini { background: rgba(245, 247, 250, 0.94); }
    .brand-sub-row { display: flex; align-items: center; gap: 8px; margin: -6px 0 18px; color: var(--muted); font-size: 12px; }
    .brand-about { display: flex; flex-direction: column; gap: 14px; margin: 14px 0 0; padding: 16px; border: 1px solid var(--border); border-radius: 14px; background: var(--glass-soft); }
    .brand-about-row { display: flex; align-items: center; gap: 12px; }
    .brand-about-row .brand-sub { margin-top: 2px; }
    .brand-title { font-size: 17px; font-weight: 700; letter-spacing: -0.01em; }
    .brand-sub { color: var(--muted); font-size: 12px; margin-top: 2px; }
    .env-tag { display: inline-flex; align-items: center; margin-left: 8px; padding: 2px 9px; border-radius: 6px; background: var(--accent-weak); color: var(--accent); font-size: 11px; font-weight: 600; }
    header.top h1 { margin: 0; font-size: 22px; }
    header.top .sub { color: var(--muted); font-size: 13px; margin-top: 4px; }
    .top-actions { display: flex; gap: 10px; align-items: center; }
    .badge { display: inline-flex; align-items: center; gap: 8px; padding: 7px 13px; border-radius: 10px; background: var(--glass-strong); border: 1px solid var(--border); color: var(--muted); font-size: 13px; }
    .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--muted); }
    .dot.ok { background: var(--green); box-shadow: 0 0 0 3px var(--green-weak); }
    .dot.bad { background: var(--red); box-shadow: 0 0 0 3px var(--red-weak); }
    .dot.warn { background: var(--amber); box-shadow: 0 0 0 3px var(--amber-weak); }

    /* ---------- 分段导航 ---------- */
    nav.tabs {
      display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 22px;
      padding: 4px; border-radius: 13px; background: var(--glass); border: 1px solid var(--border);
      backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
    }
    .tab {
      padding: 8px 15px; border-radius: 9px; border: 1px solid transparent;
      background: transparent; color: var(--muted); cursor: pointer; font-size: 13.5px; font-weight: 500;
      white-space: nowrap; flex: none; transition: all .15s ease;
    }
    .tab:hover { color: var(--text); background: var(--glass-soft); }
    .tab.active { color: #fff; background: var(--accent); box-shadow: 0 2px 8px rgba(37, 99, 235, 0.28); }

    section.panel { display: none; }
    section.panel.active { display: block; }

    .grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 16px; }
    .card { padding: 20px; position: relative; overflow: hidden; }
    .card:hover { box-shadow: var(--shadow-lg); }
    .card h3 { margin: 0 0 14px; font-size: 13px; color: var(--muted); font-weight: 600; letter-spacing: 0.01em; }
    .label { color: var(--muted); font-size: 12.5px; font-weight: 500; margin-bottom: 9px; }
    .value { font-size: 25px; font-weight: 700; letter-spacing: -0.02em; line-height: 1.15; }
    .value.cyan { color: var(--accent); }
    .value.magenta { color: var(--accent-2); }
    .value.orange { color: var(--orange); }
    .value.green { color: var(--green); }
    .small { color: var(--muted); font-size: 12px; margin-top: 9px; line-height: 1.5; }
    .two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 16px; }
    .stat-row { display: flex; gap: 18px; flex-wrap: wrap; margin-top: 10px; }
    .stat-row .kv { min-width: 120px; }
    .stat-row .kv .k { color: var(--muted); font-size: 12px; }
    .stat-row .kv .v { font-size: 17px; font-weight: 600; margin-top: 4px; }
    .kv-row { display: flex; justify-content: space-between; gap: 16px; padding: 9px 0; border-bottom: 1px solid var(--border); font-size: 13.5px; }
    .kv-row:last-child { border-bottom: none; }
    .kv-row .k { color: var(--muted); flex: none; }
    .kv-row .v { font-weight: 600; text-align: right; }
    .about-list { margin: 6px 0 12px; padding-left: 18px; }
    .about-list li { margin: 5px 0; font-size: 13px; color: var(--muted); }
    .two-col h4 { margin: 14px 0 6px; font-size: 13.5px; font-weight: 600; }

    /* ---------- 趋势条 ---------- */
    .trend { display: flex; align-items: flex-end; gap: 3px; height: 64px; margin-top: 14px; }
    .trend .bar { flex: 1; min-width: 4px; border-radius: 4px 4px 0 0; background: var(--bar-cool); opacity: 0.85; }
    .trend .bar.hot { background: var(--bar-hot); }

    /* ---------- 表单 ---------- */
    .field { margin-bottom: 15px; }
    .field label { display: block; font-size: 13px; color: var(--muted); margin-bottom: 7px; font-weight: 500; }
    input, select, textarea {
      width: 100%; padding: 10px 12px; border-radius: 10px;
      border: 1px solid var(--border-bright); background: var(--input-bg);
      color: var(--text); font-size: 14px; outline: none; transition: border-color .15s ease, box-shadow .15s ease;
    }
    input:focus, select:focus, textarea:focus { border-color: var(--accent); box-shadow: var(--ring); }
    textarea { resize: vertical; min-height: 72px; }
    .row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
    .hint { color: var(--muted); font-size: 12px; margin-top: 6px; }
    .toolbar { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 14px; }
    .toolbar input, .toolbar select { width: auto; }
    .toolbar .spacer { flex: 1; }

    .btn {
      padding: 9px 16px; border-radius: 10px; border: 1px solid transparent;
      background: var(--accent); color: #fff;
      font-weight: 600; font-size: 13.5px; cursor: pointer; transition: filter .15s ease, transform .1s ease, background .15s ease;
      box-shadow: 0 1px 3px rgba(37, 99, 235, 0.25);
    }
    .btn:hover { filter: brightness(1.08); }
    .btn:active { transform: scale(0.98); }
    .btn.ghost { background: var(--glass-strong); color: var(--text); border-color: var(--border-bright); box-shadow: none; }
    .btn.ghost:hover { background: var(--glass-soft); }
    .btn.danger { background: var(--red-weak); color: var(--red); border-color: transparent; box-shadow: none; }
    .btn.danger:hover { filter: brightness(1.05); }
    .btn:disabled { opacity: 0.5; cursor: not-allowed; }

    /* ---------- 表格 / 对话 ---------- */
    table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
    th, td { text-align: left; padding: 11px 10px; border-bottom: 1px solid var(--border); }
    th { color: var(--faint); font-weight: 600; font-size: 11.5px; letter-spacing: 0.04em; text-transform: uppercase; }
    tbody tr { transition: background .12s ease; }
    tbody tr:hover { background: var(--glass-soft); }
    .msg-list { display: flex; flex-direction: column; gap: 12px; margin-bottom: 16px; min-height: 180px; }
    .msg { max-width: 72%; padding: 11px 14px; border-radius: 14px; line-height: 1.6; }
    .msg.user { align-self: flex-end; background: var(--accent-weak); border: 1px solid var(--border); }
    .msg.bot { align-self: flex-start; background: var(--glass-strong); border: 1px solid var(--border); }
    .msg .meta { font-size: 11px; color: var(--muted); margin-bottom: 4px; }
    .usage-line { color: var(--muted); font-size: 12px; margin-top: 6px; }
    pre.log { background: var(--log-bg); color: var(--log-text); border: 1px solid var(--border); border-radius: 12px; padding: 14px; font-size: 12px; line-height: 1.6; overflow: auto; max-height: 360px; white-space: pre-wrap; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
    .toast { position: fixed; left: 50%; bottom: 28px; transform: translateX(-50%); padding: 11px 18px; border-radius: 12px; background: var(--glass-strong); border: 1px solid var(--border-bright); backdrop-filter: blur(16px); font-size: 13.5px; font-weight: 500; z-index: 50; opacity: 0; transition: opacity .2s ease, transform .2s ease; box-shadow: var(--shadow-lg); }
    .toast.show { opacity: 1; }
    .toast.err { color: var(--red); }
    .empty { color: var(--muted); font-size: 13px; padding: 14px 0; }
    .check { display: inline-flex; align-items: center; gap: 6px; color: var(--muted); font-size: 13px; }
    .file-dot { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--muted); }
    .file-dot .dot { width: 8px; height: 8px; }

    /* 扫码绑定 */
    .bind-body { display: flex; gap: 18px; align-items: center; flex-wrap: wrap; }
    #bind-qr { width: 180px; height: 180px; border-radius: 12px; background: #fff; padding: 8px; }
    .bind-side { display: flex; flex-direction: column; gap: 8px; font-size: 13.5px; }

    /* 活动流 */
    .act-item { display: flex; gap: 12px; align-items: flex-start; padding: 10px 0; border-bottom: 1px solid var(--border); }
    .act-time { color: var(--muted); font-size: 12px; min-width: 158px; white-space: nowrap; font-variant-numeric: tabular-nums; }
    .act-tag { font-size: 11px; font-weight: 600; padding: 3px 10px; border-radius: 7px; white-space: nowrap; }
    .act-tag.incoming { background: var(--accent-weak); color: var(--accent); }
    .act-tag.outgoing { background: var(--green-weak); color: var(--green); }
    .act-tag.usage { background: rgba(124, 58, 237, .14); color: var(--accent-2); }
    .act-tag.done { background: var(--glass-soft); color: var(--muted); }
    .act-tag.error { background: var(--red-weak); color: var(--red); }
    .act-detail { font-size: 13px; line-height: 1.5; }

    /* 表格窄屏横向滚动容器 */
    .table-wrap { overflow-x: auto; -webkit-overflow-scrolling: touch; }
    .table-wrap table { min-width: 420px; }
    .table-wrap td { white-space: normal; }

    @media (max-width: 960px) {
      .grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
      .two-col, .row-2 { grid-template-columns: 1fr; }
    }
    @media (max-width: 600px) {
      .wrap { padding: 16px 14px 40px; }
      .grid { grid-template-columns: 1fr; }
      header.top { flex-direction: column; align-items: flex-start; gap: 12px; }
      .top-actions { width: 100%; flex-wrap: wrap; }
      .top-actions .btn { flex: 1 1 auto; }
      header.top h1 { font-size: 19px; }
      .brand-logo { width: 34px; height: 34px; border-radius: 10px; }
      .brand-mark-main { width: 44px; height: 44px; border-radius: 12px; }
      .brand-title { font-size: 15px; }
      .value { font-size: 21px; }
      .card { padding: 16px; }
      th, td { padding: 8px 6px; font-size: 13px; }
      .stat-row .kv { min-width: 0; flex: 1 1 40%; }
      .msg { max-width: 88%; }
      .act-item { flex-wrap: wrap; }
      .act-time { min-width: 0; }
      .toolbar { gap: 8px; }
      .toolbar .btn { flex: 1 1 auto; }
      .login-card { padding: 26px 22px; }
      nav.tabs { overflow-x: auto; flex-wrap: nowrap; -webkit-overflow-scrolling: touch; }
      nav.tabs::-webkit-scrollbar { display: none; }
    }
  </style>
</head>
<body>
  <!-- 登录视图 -->
  <div id="login-view">
    <div class="glass login-card">
      <div class="brand" style="margin-bottom:14px">
        <div class="brand-mark-main" aria-hidden="true">
          <img src="/assets/logo/cangming-brand.png" alt="沧溟" />
        </div>
        <div>
          <div class="brand-title">沧溟 <span class="env-tag">母品牌</span></div>
          <div class="brand-sub">Cangming · 统一母品牌</div>
        </div>
      </div>
      <div class="brand-sub-row">
        <span class="brand-mark-mini" aria-hidden="true"><img src="/assets/logo/yushu-project.png" alt="鱼书" /></span>
        <span>子项目 · 鱼书（Yushu）— 本控制台所属分支</span>
      </div>
      <p>控制台登录 · 仅限本人使用<br/>Read-write control panel</p>
      <div class="field"><label>用户名</label><input id="login-user" autocomplete="username" /></div>
      <div class="field"><label>密码</label><input id="login-pass" type="password" autocomplete="current-password" /></div>
      <button class="btn" id="login-btn" style="width:100%">登 录</button>
      <div class="hint" id="login-hint"></div>
    </div>
  </div>

  <!-- 主控制台 -->
  <div id="app-view" class="wrap" style="display:none">
    <header class="top">
      <div class="brand">
        <div class="brand-logo" aria-hidden="true">
          <img src="/assets/logo/cangming-brand.png" alt="沧溟" />
        </div>
        <div>
          <div class="brand-title">沧溟 <span class="env-tag">鱼书 · 控制台</span></div>
          <div class="sub" id="geo-sub" style="margin-top:2px">子项目「鱼书」· 可操作控制台 · 配置覆盖后即时生效</div>
        </div>
        <span class="brand-mark-mini" aria-hidden="true"><img src="/assets/logo/yushu-project.png" alt="鱼书" /></span>
      </div>
      <div class="top-actions">
        <span class="badge" id="geo-badge"><span id="geo-day-dot" class="dot"></span><span id="geo-day">—</span></span>
        <span class="badge"><span id="status-dot" class="dot"></span><span id="status-text">加载中</span></span>
        <button class="btn ghost" id="theme-toggle">主题：自动</button>
        <button class="btn ghost" id="logout-btn">退出登录</button>
      </div>
    </header>

    <nav class="tabs" id="tabs">
      <button class="tab active" data-tab="dashboard">概览</button>
      <button class="tab" data-tab="activity">活动</button>
      <button class="tab" data-tab="debug">调试对话</button>
      <button class="tab" data-tab="config">配置</button>
      <button class="tab" data-tab="sessions">会话</button>
      <button class="tab" data-tab="devices">设备</button>
      <button class="tab" data-tab="audit">审计</button>
      <button class="tab" data-tab="system">系统</button>
      <button class="tab" data-tab="about">关于</button>
    </nav>

    <!-- 概览 -->
    <section class="panel active" id="panel-dashboard">
      <div class="grid">
        <div class="glass card"><div class="label">绑定状态</div><div class="value cyan" id="bound">—</div><div class="small" id="account-meta">—</div></div>
        <div class="glass card"><div class="label">模型调用</div><div class="value magenta" id="calls">0</div><div class="small" id="model">—</div></div>
        <div class="glass card"><div class="label">待发 / 死信</div><div class="value orange" id="pending">0</div><div class="small" id="deadletter">死信 0</div></div>
        <div class="glass card"><div class="label">会话 / 消息</div><div class="value green" id="session-count">0</div><div class="small" id="msg-count">消息 0</div></div>
        <div class="glass card"><div class="label">运行时长</div><div class="value" id="uptime">—</div><div class="small" id="time-zone">—</div></div>
      </div>

      <div class="two-col">
        <div class="glass card">
          <h3>用量概览 / Usage</h3>
          <div class="stat-row">
            <div class="kv"><div class="k">Prompt tokens</div><div class="v" id="prompt">0</div></div>
            <div class="kv"><div class="k">Completion</div><div class="v" id="completion">0</div></div>
            <div class="kv"><div class="k">Reasoning</div><div class="v" id="reasoning">0</div></div>
            <div class="kv"><div class="k">估算 AFP</div><div class="v" id="afp">0.00</div></div>
            <div class="kv"><div class="k">总 Token</div><div class="v" id="total-tokens">0</div></div>
            <div class="kv"><div class="k">平均 Token/调用</div><div class="v" id="avg-tokens">0</div></div>
          </div>
          <div class="hint" id="usage-updated">用量更新：—</div>
          <div class="hint" id="feishu">飞书：未配置</div>
        </div>
        <div class="glass card">
          <h3>进程心跳 / Heartbeat</h3>
          <div class="stat-row">
            <div class="kv"><div class="k">状态</div><div class="v" id="heartbeat-state">—</div></div>
            <div class="kv"><div class="k">最近轮询</div><div class="v" id="last-poll">—</div></div>
            <div class="kv"><div class="k">PID</div><div class="v" id="pid">—</div></div>
            <div class="kv"><div class="k">线程</div><div class="v" id="threads">—</div></div>
            <div class="kv"><div class="k">进程内存</div><div class="v" id="rss">—</div></div>
          </div>
        </div>
      </div>

      <div class="glass card" style="margin-top:16px">
        <div class="toolbar">
          <h3 style="margin:0">服务器资源 / Resource</h3>
          <span class="spacer"></span>
          <label class="check">自动刷新
            <select id="refresh-interval">
              <option value="0">关闭</option>
              <option value="10000" selected>10 秒</option>
              <option value="30000">30 秒</option>
              <option value="60000">60 秒</option>
            </select>
          </label>
          <span class="badge" id="last-updated">更新于 —</span>
        </div>
        <div class="stat-row">
          <div class="kv"><div class="k">CPU</div><div class="v" id="res-cpu">—</div></div>
          <div class="kv"><div class="k">内存</div><div class="v" id="res-mem">—</div></div>
          <div class="kv"><div class="k">内存余量</div><div class="v" id="res-mem-free">—</div></div>
          <div class="kv"><div class="k">负载 1/5/15</div><div class="v" id="res-load">—</div></div>
          <div class="kv"><div class="k">磁盘可用</div><div class="v" id="res-disk">—</div></div>
          <div class="kv"><div class="k">磁盘已用</div><div class="v" id="res-disk-used">—</div></div>
        </div>
        <div class="trend" id="trend-bars"></div>
      </div>

      <div class="two-col">
        <div class="glass card">
          <h3>服务信息 / Service</h3>
          <div class="kv-row"><span class="k">模型</span><span class="v" id="svc-model">—</span></div>
          <div class="kv-row"><span class="k">视觉模型</span><span class="v" id="svc-vision">—</span></div>
          <div class="kv-row"><span class="k">Mock 模式</span><span class="v" id="svc-mock">—</span></div>
          <div class="kv-row"><span class="k">白名单人数</span><span class="v" id="svc-users">—</span></div>
          <div class="kv-row"><span class="k">时区</span><span class="v" id="svc-tz">—</span></div>
          <div class="kv-row"><span class="k">飞书</span><span class="v" id="svc-feishu">—</span></div>
          <div class="kv-row"><span class="k">运行环境</span><span class="v" id="svc-python">—</span></div>
          <div class="kv-row"><span class="k">操作系统</span><span class="v" id="svc-os">—</span></div>
          <div class="kv-row"><span class="k">内核</span><span class="v" id="svc-kernel">—</span></div>
          <div class="kv-row"><span class="k">主机</span><span class="v" id="svc-host">—</span></div>
        </div>
        <div class="glass card">
          <h3>健康探针 / Health</h3>
          <div class="kv-row"><span class="k">待处理错误</span><span class="v" id="hp-errors">—</span></div>
          <div class="kv-row"><span class="k">上报重试</span><span class="v" id="hp-retry">—</span></div>
          <div class="kv-row"><span class="k">最近探针报告</span><span class="v" id="hp-report">—</span></div>
          <div class="kv-row"><span class="k">健康报告时间</span><span class="v" id="hp-health">—</span></div>
          <div class="kv-row"><span class="k">日志游标 slot</span><span class="v" id="hp-slot">—</span></div>
          <div class="kv-row"><span class="k">上次历史压缩</span><span class="v" id="hp-compact">—</span></div>
          <div class="kv-row"><span class="k">日志读取偏移</span><span class="v" id="hp-offset">—</span></div>
          <div class="kv-row"><span class="k">探针初始化</span><span class="v" id="hp-init">—</span></div>
          <div class="kv-row"><span class="k">上报轮次 slot</span><span class="v" id="hp-reportslot">—</span></div>
          <div class="kv-row"><span class="k">定位 / 日出日落</span><span class="v" id="geo-sun">—</span></div>
        </div>
      </div>

      <div class="two-col">
        <div class="glass card">
          <h3>发件箱 / Outbox</h3>
          <div class="table-wrap"><table><thead><tr><th>ID</th><th>用户</th><th>进度</th><th>重试</th><th>错误</th></tr></thead><tbody id="outbox-body"></tbody></table></div>
        </div>
        <div class="glass card">
          <h3>最近死信 / Dead letters</h3>
          <div class="table-wrap"><table><thead><tr><th>ID</th><th>用户</th><th>进度</th><th>重试</th><th>错误</th><th>操作</th></tr></thead><tbody id="dead-body"></tbody></table></div>
        </div>
      </div>
    </section>

    <!-- 活动流 -->
    <section class="panel" id="panel-activity">
      <div class="glass card">
        <div class="toolbar">
          <h3 style="margin:0">最近活动流</h3>
          <span class="spacer"></span>
          <span class="badge" id="activity-count">0 条</span>
          <button class="btn ghost" id="activity-refresh">刷新</button>
        </div>
        <div class="msg-list" id="activity-list"></div>
      </div>
    </section>

    <!-- 调试对话 -->
    <section class="panel" id="panel-debug">
      <div class="glass card">
        <h3>模型调试对话（不写入微信历史）</h3>
        <div class="msg-list" id="debug-list"><div class="empty">发送一条消息，直接调用当前模型。</div></div>
        <div class="usage-line" id="debug-usage"></div>
        <div class="row-2" style="margin-top:10px">
          <textarea id="debug-input" placeholder="输入要问模型的内容…"></textarea>
          <div style="display:flex; flex-direction:column; gap:10px; justify-content:flex-end">
            <button class="btn" id="debug-send">发送</button>
            <button class="btn ghost" id="debug-clear">清空对话</button>
          </div>
        </div>
      </div>
    </section>

    <!-- 配置 -->
    <section class="panel" id="panel-config">
      <div class="glass card">
        <h3>模型与回复参数</h3>
        <div class="row-2">
          <div class="field"><label>ARK_MODEL</label><select id="cfg-ARK_MODEL"></select></div>
          <div class="field"><label>ARK_VISION_MODEL</label><input id="cfg-ARK_VISION_MODEL" /></div>
          <div class="field"><label>ARK_BASE_URL</label><input id="cfg-ARK_BASE_URL" /></div>
          <div class="field"><label>温度 ARK_TEMPERATURE</label><input id="cfg-ARK_TEMPERATURE" type="number" step="0.1" min="0" max="2" /></div>
          <div class="field"><label>思考 ARK_THINKING</label>
            <select id="cfg-ARK_THINKING"><option value="auto">auto</option><option value="on">on</option><option value="off">off</option></select>
          </div>
          <div class="field"><label>思考字符阈值</label><input id="cfg-ARK_THINKING_CHARS" type="number" min="10" max="2000" /></div>
          <div class="field"><label>AFP 系数</label><input id="cfg-ARK_AFP_COEF" type="number" step="0.1" min="0" max="10" /></div>
          <div class="field"><label>历史轮次 HISTORY_TURNS</label><input id="cfg-HISTORY_TURNS" type="number" min="1" max="20" /></div>
          <div class="field"><label>单条字数上限</label><input id="cfg-REPLY_MAX_CHARS" type="number" min="100" max="2000" /></div>
          <div class="field"><label>最大气泡数</label><input id="cfg-REPLY_MAX_BUBBLES" type="number" min="1" max="10" /></div>
        </div>
      </div>
      <div class="glass card" style="margin-top:16px">
        <h3>身份与飞书</h3>
        <div class="row-2">
          <div class="field"><label>用户昵称 USER_NICKNAME</label><input id="cfg-USER_NICKNAME" /></div>
          <div class="field"><label>时区 TIME_ZONE</label><input id="cfg-TIME_ZONE" /></div>
          <div class="field"><label>飞书前缀 FEISHU_PREFIX</label><input id="cfg-FEISHU_PREFIX" /></div>
          <div class="field"><label>白名单 ALLOW_USER_IDS（逗号分隔）</label><input id="cfg-ALLOW_USER_IDS" /></div>
        </div>
      </div>
      <div class="glass card" style="margin-top:16px">
        <h3>凭据（留空表示不修改）</h3>
        <div class="field"><label>ARK_API_KEY</label><input id="cfg-ARK_API_KEY" type="password" placeholder="已配置时显示掩码，留空不改" /></div>
        <div class="field"><label>FEISHU_WEBHOOK</label><input id="cfg-FEISHU_WEBHOOK" type="password" placeholder="已配置时显示掩码，留空不改" /></div>
        <div class="field"><label>FEISHU_SECRET</label><input id="cfg-FEISHU_SECRET" type="password" placeholder="已配置时显示掩码，留空不改" /></div>
        <div class="hint">凭据写入独立覆盖文件，不修改原 .env；页面不回显明文。</div>
        <div class="hint" id="override-keys"></div>
      </div>
      <div style="margin-top:16px; display:flex; gap:10px; flex-wrap:wrap">
        <button class="btn" id="config-save">保存配置</button>
        <button class="btn ghost" id="config-reload">重新读取</button>
        <button class="btn ghost" id="models-reload">刷新模型列表</button>
        <button class="btn danger" id="config-reset-overrides">清除 Web 覆盖（回退 .env）</button>
      </div>
    </section>

    <!-- 会话 -->
    <section class="panel" id="panel-sessions">
      <div class="glass card">
        <div class="toolbar">
          <h3 style="margin:0">当前会话上下文</h3>
          <span class="spacer"></span>
          <span class="badge" id="session-summary">0 会话 · 0 消息</span>
          <button class="btn danger" id="clear-all-sessions">清空全部上下文</button>
        </div>
        <div class="table-wrap"><table><thead><tr><th>用户</th><th>轮次</th><th>消息数</th><th>操作</th></tr></thead><tbody id="session-body"></tbody></table></div>
        <div class="glass card" id="session-detail" style="margin-top:16px; display:none">
          <div class="toolbar">
            <h3 style="margin:0" id="session-detail-title">会话原文</h3>
            <span class="spacer"></span>
            <button class="btn ghost" id="session-detail-close">关闭</button>
          </div>
          <div class="msg-list" id="session-detail-list"></div>
        </div>
      </div>
    </section>

    <!-- 设备 -->
    <section class="panel" id="panel-devices">
      <div class="glass card">
        <div class="toolbar">
          <h3 style="margin:0">访问设备登记</h3>
          <span class="spacer"></span>
          <span class="badge" id="device-summary">0 台 · 0 台已放行</span>
          <button class="btn" id="device-bind">扫码绑定</button>
          <button class="btn ghost" id="device-refresh">刷新</button>
        </div>
        <div class="hint" style="margin:8px 0 12px">新设备上报后先进入待批准，在此批准后才会把其当前 IP 加入白名单；最多放行 5 台。设备标识为安卓 ANDROID_ID，重装或恢复出厂后会变化，需重新批准。</div>
        <div class="table-wrap"><table><thead><tr><th>设备标识</th><th>标签</th><th>状态</th><th>绑定 IP</th><th>最近上报</th><th>操作</th></tr></thead><tbody id="device-body"></tbody></table></div>
        <div class="glass card" id="bind-card" style="margin-top:16px; display:none">
          <div class="toolbar">
            <h3 style="margin:0">扫码绑定新设备</h3>
            <span class="spacer"></span>
            <button class="btn ghost" id="bind-close">关闭</button>
          </div>
          <div class="bind-body">
            <img id="bind-qr" alt="绑定二维码" />
            <div class="bind-side">
              <div>用手机 App 扫描左侧二维码，即可自动完成绑定。</div>
              <div class="hint">二维码每 <span id="bind-countdown">20</span> 秒自动刷新，过期或截图均无法使用。</div>
              <div class="hint" id="bind-status">等待扫码…</div>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- 审计 -->
    <section class="panel" id="panel-audit">
      <div class="glass card">
        <div class="toolbar">
          <h3 style="margin:0">Web 操作审计</h3>
          <span class="spacer"></span>
          <button class="btn ghost" id="audit-export">导出审计 JSON</button>
          <button class="btn ghost" id="export-bundle">导出状态包</button>
          <button class="btn ghost" id="audit-refresh">刷新</button>
        </div>
        <div class="table-wrap"><table><thead><tr><th>时间</th><th>动作</th><th>结果</th><th>摘要</th></tr></thead><tbody id="audit-body"></tbody></table></div>
      </div>
    </section>

    <!-- 系统 -->
    <section class="panel" id="panel-system">
      <div class="two-col">
        <div class="glass card">
          <h3>运维操作</h3>
          <div class="field"><label>主动发送到微信（复用最近 context_token）</label><textarea id="say-input" placeholder="要发送的内容"></textarea></div>
          <div style="display:flex; flex-wrap:wrap; gap:10px">
            <button class="btn" id="say-btn">发送</button>
            <button class="btn ghost" id="ilink-btn">测试 iLink 网关</button>
            <button class="btn ghost" id="usage-btn">重置用量</button>
            <button class="btn danger" id="dead-btn">清除死信</button>
            <button class="btn danger" id="reset-all-btn">清空全部上下文</button>
          </div>
        </div>
        <div class="glass card">
          <h3>飞书测试推送</h3>
          <div class="field"><label>测试消息内容</label><textarea id="feishu-input" placeholder="发到飞书群的测试消息"></textarea></div>
          <button class="btn" id="feishu-btn">推送到飞书</button>
        </div>
      </div>
      <div class="two-col">
        <div class="glass card">
          <h3>运行参数 / Runtime</h3>
          <div class="kv-row"><span class="k">轮询超时</span><span class="v" id="rt-poll">—</span></div>
          <div class="kv-row"><span class="k">API 超时</span><span class="v" id="rt-api">—</span></div>
          <div class="kv-row"><span class="k">方舟超时</span><span class="v" id="rt-ark">—</span></div>
          <div class="kv-row"><span class="k">历史轮次</span><span class="v" id="rt-turns">—</span></div>
          <div class="kv-row"><span class="k">单条字数上限</span><span class="v" id="rt-chars">—</span></div>
          <div class="kv-row"><span class="k">最大气泡数</span><span class="v" id="rt-bubbles">—</span></div>
          <div class="kv-row"><span class="k">CDN 地址</span><span class="v" id="rt-cdn">—</span></div>
        </div>
        <div class="glass card">
          <h3>用量明细 / Usage</h3>
          <div class="kv-row"><span class="k">调用次数</span><span class="v" id="u-calls">—</span></div>
          <div class="kv-row"><span class="k">总 Token</span><span class="v" id="u-total">—</span></div>
          <div class="kv-row"><span class="k">平均 Token/调用</span><span class="v" id="u-avg">—</span></div>
          <div class="kv-row"><span class="k">思考占比</span><span class="v" id="u-reason-pct">—</span></div>
          <div class="kv-row"><span class="k">估算 AFP</span><span class="v" id="u-afp">—</span></div>
          <div class="kv-row"><span class="k">用量更新时间</span><span class="v" id="u-updated">—</span></div>
        </div>
      </div>
      <div class="glass card" style="margin-top:16px">
        <h3>状态文件 / State Files</h3>
        <div class="stat-row" id="files-row"></div>
      </div>
      <div class="glass card" style="margin-top:16px">
        <div class="toolbar">
          <h3 style="margin:0">运行日志（尾部）</h3>
          <span class="spacer"></span>
          <input id="log-filter" placeholder="过滤关键词…" />
          <select id="log-lines">
            <option value="100">100 行</option>
            <option value="200" selected>200 行</option>
            <option value="500">500 行</option>
          </select>
          <label class="check"><input type="checkbox" id="log-autoscroll" checked /> 自动滚动</label>
          <button class="btn ghost" id="log-refresh">刷新日志</button>
        </div>
        <pre class="log" id="log-view">暂无日志</pre>
      </div>
    </section>

    <!-- 关于 / 功能清单 -->
    <section class="panel" id="panel-about">
      <div class="glass card">
        <div class="toolbar">
          <h3 style="margin:0">控制台功能清单 / About</h3>
          <span class="spacer"></span>
          <span class="badge" id="about-count">功能项 —</span>
        </div>
        <div class="brand-about">
          <div class="brand-about-row">
            <div class="brand-mark-main" aria-hidden="true"><img src="/assets/logo/cangming-brand.png" alt="沧溟" /></div>
            <div>
              <div class="brand-title">沧溟 · 母品牌</div>
              <div class="brand-sub">Cangming，后续多个个人项目的统一母品牌</div>
            </div>
          </div>
          <div class="brand-about-row">
            <div class="brand-mark-mini" aria-hidden="true"><img src="/assets/logo/yushu-project.png" alt="鱼书" /></div>
            <div>
              <div class="brand-title">鱼书 · 子项目</div>
              <div class="brand-sub">Yushu，本控制台与微信桥接所属分支；“鱼书”取古时书信代称，对应消息桥接定位</div>
            </div>
          </div>
        </div>
        <div class="hint" id="about-summary" style="margin-top:8px"></div>
        <div class="two-col" style="margin-top:14px">
          <div>
            <h4>概览监控</h4>
            <ul class="about-list">
              <li>绑定状态 / 账号元信息</li><li>模型调用次数</li><li>待发与死信数量</li>
              <li>会话数与消息数</li><li>运行时长与时区</li><li>Prompt / Completion / Reasoning Token</li>
              <li>总 Token、平均 Token/调用、估算 AFP</li><li>心跳状态、最近轮询、PID、忙时记录、循环时间、uptime</li>
              <li>线程数、进程内存、Python 版本、主机、操作系统、内核</li>
              <li>CPU、内存、内存余量、负载 1/5/15、磁盘可用、磁盘已用与占用率</li>
              <li>主模型、视觉模型、Mock、白名单人数、飞书配置状态</li>
              <li>待处理错误、上报重试、探针报告、健康报告、历史压缩、日志偏移、探针初始化、上报 slot</li>
              <li>IP 城市级定位、日出日落与昼夜判断</li>
            </ul>
            <h4>会话与消息</h4>
            <ul class="about-list">
              <li>会话列表（用户掩码、轮次、消息数）</li><li>会话原文查看</li>
              <li>去重消息条数</li><li>待发表进度与重试</li><li>死信列表与错误详情</li>
            </ul>
          </div>
          <div>
            <h4>调试与主动操作</h4>
            <ul class="about-list">
              <li>调试对话（直连模型）</li><li>主动发送到微信</li><li>测试 iLink 网关</li>
              <li>测试飞书推送</li><li>重置用量</li><li>清除死信</li><li>清空全部上下文</li>
            </ul>
            <h4>配置与审计</h4>
            <ul class="about-list">
              <li>模型 / 视觉模型 / 温度 / 思考 / 系统提示 / 昵称</li><li>历史轮次 / 单条字数 / 最大气泡 / 各项超时 / CDN</li>
              <li>白名单、飞书 Webhook / 密钥 / 前缀</li><li>保存配置、清除 Web 覆盖回退 .env</li>
              <li>Web 操作审计流、导出审计 JSON、导出脱敏状态包</li><li>消息活动流（日志级）</li>
            </ul>
            <h4>系统与界面</h4>
            <ul class="about-list">
              <li>日志尾部、关键词过滤、行数选择、自动滚动</li><li>状态文件大小与更新时间</li>
              <li>运行参数一览、用量明细</li><li>自动 / 浅色 / 深色主题</li><li>日出日落自动换肤、电脑/平板/手机响应式</li>
            </ul>
          </div>
        </div>
      </div>
    </section>
  </div>

  <div class="toast" id="toast"></div>

  <script>
    const $ = (id) => document.getElementById(id);
    const fmtTime = (ts) => ts ? new Date(ts * 1000).toLocaleString("zh-CN", { hour12: false }) : "—";
    const fmtNum = (v) => Number(v || 0).toLocaleString("zh-CN");
    function fmtUptime(sec) {
      if (!sec) return "—";
      const d = Math.floor(sec / 86400), h = Math.floor(sec % 86400 / 3600), m = Math.floor(sec % 3600 / 60);
      if (d > 0) return d + "天 " + h + "时";
      if (h > 0) return h + "时 " + m + "分";
      return m + "分";
    }
    const fmtMin = (m) => {
      if (m == null || isNaN(m)) return "—";
      const h = Math.floor(m / 60), mm = Math.floor(m % 60);
      return String(h).padStart(2, "0") + ":" + String(mm).padStart(2, "0");
    };
    let state = { status: null, config: null, system: null, geo: null };

    async function api(path, options = {}) {
      const opts = { credentials: "same-origin", headers: { "Content-Type": "application/json" }, ...options };
      if (opts.body && typeof opts.body !== "string") opts.body = JSON.stringify(opts.body);
      const res = await fetch(path, opts);
      if (res.status === 401) { showLogin(); throw new Error("unauthorized"); }
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || ("HTTP " + res.status));
      return data;
    }

    function toast(msg, isErr = false) {
      const el = $("toast");
      el.textContent = msg;
      el.className = "toast show" + (isErr ? " err" : "");
      clearTimeout(el._t);
      el._t = setTimeout(() => { el.className = "toast"; }, 2600);
    }

    function showLogin() { $("login-view").style.display = "flex"; $("app-view").style.display = "none"; }
    function showApp() { $("login-view").style.display = "none"; $("app-view").style.display = "block"; }

    // ---------- 主题：日出日落 ----------
    const THEME_MODES = ["auto", "light", "dark"];
    let themeMode = localStorage.getItem("themeMode") || "auto";

    function sunTimes(date, lat, lon) {
      const rad = (d) => d * Math.PI / 180;
      const deg = (r) => r * 180 / Math.PI;
      const now = new Date(date);
      const y = now.getFullYear();
      const n = Math.floor(Date.UTC(y, now.getMonth(), now.getDate()) / 86400000) - Math.floor(Date.UTC(y, 0, 0) / 86400000);
      const decl = 23.45 * Math.sin(rad(360 / 365.25 * (n - 81)));
      const h0 = -0.833;
      const cosH = (Math.sin(rad(h0)) - Math.sin(rad(lat)) * Math.sin(rad(decl))) / (Math.cos(rad(lat)) * Math.cos(rad(decl)));
      if (cosH > 1) return { polar: "night" };
      if (cosH < -1) return { polar: "day" };
      const H = deg(Math.acos(cosH));
      const tzMin = -now.getTimezoneOffset();
      const noonUtc = 12 * 60 - lon / 15 * 60;
      return { rise: noonUtc - H / 15 * 60 + tzMin, set: noonUtc + H / 15 * 60 + tzMin };
    }

    function resolveTheme(geo) {
      if (themeMode === "light") return "light";
      if (themeMode === "dark") return "dark";
      if (!geo || geo.lat == null || geo.lon == null) return "light";
      const t = sunTimes(new Date(), geo.lat, geo.lon);
      if (t.polar === "day") return "light";
      if (t.polar === "night") return "dark";
      const nowMin = new Date().getHours() * 60 + new Date().getMinutes();
      return (nowMin >= t.rise - 30 && nowMin <= t.set + 30) ? "light" : "dark";
    }

    function applyTheme() {
      document.documentElement.setAttribute("data-theme", resolveTheme(state.geo));
      const label = { auto: "自动", light: "浅色", dark: "深色" }[themeMode];
      $("theme-toggle").textContent = "主题：" + label;
    }

    $("theme-toggle").onclick = () => {
      const idx = THEME_MODES.indexOf(themeMode);
      themeMode = THEME_MODES[(idx + 1) % THEME_MODES.length];
      localStorage.setItem("themeMode", themeMode);
      applyTheme();
    };

    // ---------- 登录 ----------
    async function login() {
      const username = $("login-user").value.trim();
      const password = $("login-pass").value;
      try {
        await api("/api/login", { method: "POST", body: { username, password } });
        $("login-hint").textContent = "";
        await bootstrap();
      } catch (e) { $("login-hint").textContent = e.message; }
    }
    $("login-btn").onclick = login;
    $("login-pass").onkeydown = (e) => { if (e.key === "Enter") login(); };
    $("logout-btn").onclick = async () => { await api("/api/logout", { method: "POST" }); showLogin(); };

    // ---------- 标签切换 ----------
    let currentTab = localStorage.getItem("activeTab") || "dashboard";
    const loadedTabs = new Set();

    function switchTab(name) {
      currentTab = name;
      localStorage.setItem("activeTab", name);
      if (name !== "devices") closeBind();
      document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x.dataset.tab === name));
      document.querySelectorAll(".panel").forEach((x) => x.classList.remove("active"));
      $("panel-" + name).classList.add("active");
      if (!loadedTabs.has(name)) {
        loadedTabs.add(name);
        if (name === "system") loadLogs();
        if (name === "sessions") loadSessions();
        if (name === "devices") loadDevices();
        if (name === "audit") loadAudit();
        if (name === "activity") loadActivity();
      } else {
        if (name === "system") loadLogs();
        if (name === "sessions") loadSessions();
        if (name === "devices") loadDevices();
        if (name === "activity") loadActivity();
      }
    }
    document.querySelectorAll(".tab").forEach((t) => {
      t.onclick = () => switchTab(t.dataset.tab);
    });

    // ---------- 概览：状态 ----------
    async function loadStatus() {
      const data = await api("/api/status");
      state.status = data;
      const h = data.heartbeat, u = data.usage, s = data.service, a = data.account, o = data.outbox, d = data.deadletter;
      $("bound").textContent = a.bound ? "已绑定" : "未绑定";
      $("account-meta").textContent = `${a.bot_id} · ${a.user_id}${a.bound_at ? " · " + a.bound_at : ""}`;
      $("calls").textContent = fmtNum(u.calls);
      $("model").textContent = s.model || "—";
      $("pending").textContent = fmtNum(o.pending);
      $("deadletter").textContent = `死信 ${fmtNum(d.count)}`;
      $("time-zone").textContent = s.time_zone || "—";
      $("feishu").textContent = `飞书：${s.feishu_configured ? "已配置" : "未配置"}`;
      $("prompt").textContent = fmtNum(u.prompt_tokens);
      $("completion").textContent = fmtNum(u.completion_tokens);
      $("reasoning").textContent = fmtNum(u.reasoning_tokens);
      $("afp").textContent = Number(u.afp || 0).toFixed(2);
      const totalTok = Number(u.prompt_tokens || 0) + Number(u.completion_tokens || 0) + Number(u.reasoning_tokens || 0);
      $("total-tokens").textContent = fmtNum(totalTok);
      $("avg-tokens").textContent = u.calls ? fmtNum(Math.round(totalTok / u.calls)) : "0";
      $("usage-updated").textContent = "用量更新：" + fmtTime(u.updated_at);
      $("heartbeat-state").textContent = h.busy ? "处理中" : "空闲";
      $("last-poll").textContent = fmtTime(h.last_poll_at);
      $("pid").textContent = h.pid || "—";
      $("status-dot").className = "dot " + (h.busy ? "bad" : "ok");
      $("status-text").textContent = h.busy ? "正在处理消息" : "服务在线";
      renderTable($("outbox-body"), o.items || [], (it) => [it.key, it.user_id, `${it.bubbles_sent}/${it.bubbles_total}`, it.attempts, it.last_error || "—"], "暂无待发消息");
      renderDead(d.recent || []);
    }

    // ---------- 概览：系统 / 健康 / 位置 ----------
    async function loadSystem() {
      const d = await api("/api/system");
      state.system = d;
      const h = d.heartbeat, p = d.process, r = d.resource, st = d.stats, sv = d.service, hp = d.health;
      state.geo = d.geo;
      $("threads").textContent = p.threads;
      $("rss").textContent = p.rss_mb + " MB";
      $("uptime").textContent = fmtUptime(h.uptime_s);
      $("session-count").textContent = fmtNum(st.sessions);
      $("msg-count").textContent = "消息 " + fmtNum(st.messages);
      $("res-cpu").textContent = r.cpu_pct == null ? "—" : r.cpu_pct + "%";
      $("res-mem").textContent = r.mem_used_mb + " / " + r.mem_total_mb + " MB · " + r.mem_pct + "%";
      $("res-mem-free").textContent = r.mem_free_mb + " MB";
      $("res-load").textContent = `${r.load1} / ${r.load5} / ${r.load15}`;
      $("res-disk").textContent = r.disk_free_gb + " / " + r.disk_total_gb + " GB";
      $("res-disk-used").textContent = r.disk_used_gb + " GB · " + r.disk_pct + "%";
      renderTrend(d.history || []);

      $("svc-model").textContent = sv.model || "—";
      $("svc-vision").textContent = sv.vision_model || "—";
      $("svc-mock").textContent = sv.mock ? "开启" : "关闭";
      $("svc-users").textContent = sv.allowed_users;
      $("svc-tz").textContent = sv.time_zone || "—";
      $("svc-feishu").textContent = sv.feishu_configured ? "已配置" : "未配置";
      $("svc-python").textContent = p.python;
      $("svc-os").textContent = p.os || "—";
      const kernel = p.kernel || "";
      const kShort = kernel.length > 42 ? kernel.slice(0, 42) + "…" : kernel;
      const kEl = $("svc-kernel");
      kEl.textContent = kShort || "—";
      kEl.title = escapeHtml(kernel);
      $("svc-host").textContent = p.host;

      $("hp-errors").textContent = hp.pending_errors;
      $("hp-retry").textContent = hp.report_retry;
      $("hp-report").textContent = fmtTime(hp.last_report);
      $("hp-health").textContent = fmtTime(hp.health_last_report);
      $("hp-slot").textContent = hp.last_slot;
      $("hp-compact").textContent = fmtTime(hp.last_hist_compact);
      $("hp-offset").textContent = fmtNum(hp.log_offset);
      $("hp-init").textContent = hp.log_initialized ? "已初始化" : "未初始化";
      $("hp-reportslot").textContent = hp.report_slot;
      renderFiles(d.files || {});

      const rt = d.runtime || {}, uu = d.usage || {};
      $("rt-poll").textContent = rt.poll_timeout + " s";
      $("rt-api").textContent = rt.api_timeout + " s";
      $("rt-ark").textContent = rt.ark_timeout + " s";
      $("rt-turns").textContent = rt.history_turns;
      $("rt-chars").textContent = rt.reply_max_chars;
      $("rt-bubbles").textContent = rt.reply_max_bubbles;
      $("rt-cdn").textContent = rt.cdn_base || "—";
      $("u-calls").textContent = fmtNum(uu.calls);
      $("u-total").textContent = fmtNum(uu.total_tokens);
      $("u-avg").textContent = fmtNum(uu.avg_tokens);
      $("u-reason-pct").textContent = uu.reasoning_pct + "%";
      $("u-afp").textContent = uu.afp;
      $("u-updated").textContent = fmtTime(uu.updated_at);

      // 位置与日出日落
      const g = d.geo || {};
      const hasCoord = g.lat != null && g.lon != null;
      let dayText = "—", dotCls = "bad", t = null;
      if (hasCoord) {
        t = sunTimes(new Date(), g.lat, g.lon);
        if (t.polar === "day") { dayText = "极昼 · 白天"; dotCls = "ok"; }
        else if (t.polar === "night") { dayText = "极夜 · 夜晚"; dotCls = "bad"; }
        else {
          const nowMin = new Date().getHours() * 60 + new Date().getMinutes();
          const day = nowMin >= t.rise - 30 && nowMin <= t.set + 30;
          dayText = day ? "白天" : "夜晚";
          dotCls = day ? "ok" : "bad";
        }
      }
      $("geo-day").textContent = (g.city || "未知") + (hasCoord ? " · " + dayText : "");
      $("geo-day-dot").className = "dot " + dotCls;
      $("geo-sun").textContent = hasCoord ? `日出 ${fmtMin(t.rise)} / 日落 ${fmtMin(t.set)}` : "—";
      $("geo-sub").textContent = hasCoord
        ? `定位 ${g.lat}, ${g.lon}（${g.source === "ip" ? "IP 城市级" : "默认坐标"}）· 日出 ${fmtMin(t.rise)} 日落 ${fmtMin(t.set)}`
        : "位置信息暂缺（公网 IP 归属查询失败或私网访问）";

      applyTheme();
      renderAudit(d.audit || []);
    }

    function renderTrend(rows) {
      const box = $("trend-bars");
      if (!rows.length) { box.innerHTML = '<div class="empty">暂无资源历史</div>'; return; }
      box.innerHTML = rows.map((x) => {
        const h = Math.max(6, Math.round(x.mem_pct || 0));
        const hot = (x.cpu || 0) > 30 ? " hot" : "";
        return `<div class="bar${hot}" style="height:${h}%" title="CPU ${x.cpu == null ? "-" : x.cpu + "%"} 内存 ${x.mem_pct == null ? "-" : x.mem_pct + "%"}"></div>`;
      }).join("");
    }

    function renderFiles(files) {
      const box = $("files-row");
      const labels = { account: "账号", ctx: "上下文", cursor: "游标", history: "历史", usage: "用量", seen: "去重", outbox: "发件箱" };
      box.innerHTML = Object.keys(labels).map((k) => {
        const f = files[k] || {};
        const on = !!f.exists;
        const meta = on ? `${f.size_kb} KB · ${fmtTime(f.mtime)}` : "不存在";
        return `<span class="file-dot" title="${escapeHtml(meta)}"><span class="dot ${on ? "ok" : "warn"}"></span>${labels[k]}</span>`;
      }).join("");
    }

    function renderTable(tbody, items, row, empty) {
      if (!items.length) { tbody.innerHTML = `<tr><td colspan="5" class="empty">${empty}</td></tr>`; return; }
      tbody.innerHTML = items.map((it) => {
        const cells = row(it).map((c) => {
          const t = escapeHtml(String(c));
          return `<td title="${t}">${t}</td>`;
        }).join("");
        return `<tr>${cells}</tr>`;
      }).join("");
    }
    function escapeHtml(t) { return t.replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])); }

    function renderDead(items) {
      const body = $("dead-body");
      if (!items.length) { body.innerHTML = '<tr><td colspan="6" class="empty">暂无死信记录</td></tr>'; return; }
      body.innerHTML = items.map((it) =>
        `<tr><td>${escapeHtml(it.key)}</td><td>${escapeHtml(it.user_id)}</td>` +
        `<td>${it.bubbles_sent}/${it.bubbles_total}</td><td>${it.attempts}</td>` +
        `<td title="${escapeHtml(it.last_error || "")}">${escapeHtml(it.last_error || "—")}</td>` +
        `<td><button class="btn ghost" data-key="${escapeHtml(it.key)}">重投</button></td></tr>`
      ).join("");
      body.querySelectorAll("button").forEach((b) => {
        b.onclick = async () => {
          if (!confirm("确定把这条死信重新加入发件箱？会真实重发消息。")) return;
          try { const r = await api("/api/action/redeliver-deadletter", { method: "POST", body: { key: b.dataset.key } }); toast(r.message); loadStatus(); }
          catch (e) { toast(e.message, true); }
        };
      });
    }

    // ---------- 调试对话 ----------
    async function sendDebug() {
      const text = $("debug-input").value.trim();
      if (!text) return;
      appendMsg("user", text);
      $("debug-input").value = "";
      try {
        const res = await api("/api/action/debug-chat", { method: "POST", body: { text } });
        appendMsg("bot", res.answer);
        const u = res.usage;
        if (u) $("debug-usage").textContent = `本轮 in=${u.prompt_tokens} out=${u.completion_tokens} 思考=${u.reasoning_tokens}`;
      } catch (e) { appendMsg("bot", "出错：" + e.message); }
    }
    function appendMsg(role, text) {
      const list = $("debug-list");
      const empty = list.querySelector(".empty"); if (empty) empty.remove();
      const div = document.createElement("div");
      div.className = "msg " + role;
      div.innerHTML = `<div class="meta">${role === "user" ? "我" : "模型"}</div><div>${escapeHtml(text)}</div>`;
      list.appendChild(div);
      list.scrollTop = list.scrollHeight;
    }
    $("debug-send").onclick = sendDebug;
    $("debug-clear").onclick = () => { $("debug-list").innerHTML = '<div class="empty">清空了对话。</div>'; $("debug-usage").textContent = ""; };

    // ---------- 配置 ----------
    async function loadConfig() {
      const data = await api("/api/config");
      state.config = data;
      const n = data.non_secret;
      for (const [key, value] of Object.entries(n)) {
        const el = $("cfg-" + key);
        if (el) el.value = value === true ? "true" : value === false ? "false" : value;
      }
      for (const [key, sec] of Object.entries(data.secrets)) {
        const el = $("cfg-" + key);
        if (el) el.placeholder = sec.configured ? `已配置 ${sec.masked}` : "未配置";
      }
      const ov = data.override_keys || [];
      $("override-keys").textContent = ov.length ? "当前覆盖键：" + ov.join(", ") : "未使用覆盖文件（沿用 .env 默认值）";
    }
    async function loadModels() {
      try {
        const res = await api("/api/models");
        const sel = $("cfg-ARK_MODEL");
        const cur = sel.value;
        sel.innerHTML = res.models.map((m) => `<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`).join("");
        if (cur) sel.value = cur;
      } catch (e) { /* 拉取失败保留手填 */ }
    }
    function collectConfig() {
      const out = {};
      document.querySelectorAll("#panel-config input, #panel-config select").forEach((el) => {
        const key = el.id.replace("cfg-", "");
        out[key] = el.value;
      });
      return out;
    }
    $("config-save").onclick = async () => {
      try { await api("/api/config", { method: "POST", body: collectConfig() }); toast("配置已保存，即时生效"); await loadConfig(); }
      catch (e) { toast(e.message, true); }
    };
    $("config-reload").onclick = loadConfig;
    $("models-reload").onclick = loadModels;
    $("config-reset-overrides").onclick = async () => {
      if (!confirm("清除 Web 保存的全部覆盖项，配置回退到 .env 基线？此前在面板保存的模型/参数覆盖会丢失。")) return;
      try {
        await api("/api/action/reset-overrides", { method: "POST" });
        toast("已回退到 .env 默认");
        await Promise.all([loadConfig(), loadStatus(), loadSystem()]);
      } catch (e) { toast(e.message, true); }
    };

    // ---------- 会话 ----------
    async function loadSessions() {
      const res = await api("/api/history");
      const body = $("session-body");
      const items = res.items || [];
      const msgs = items.reduce((s, it) => s + Number(it.messages || 0), 0);
      $("session-summary").textContent = `${items.length} 会话 · ${msgs} 消息`;
      if (!items.length) { body.innerHTML = '<tr><td colspan="4" class="empty">暂无会话</td></tr>'; return; }
      body.innerHTML = items.map((it) =>
        `<tr><td>${escapeHtml(it.masked)}</td><td>${it.turns}</td><td>${it.messages}</td>` +
        `<td><button class="btn ghost" data-action="detail" data-user="${escapeHtml(it.user_id)}">原文</button> ` +
        `<button class="btn danger" data-action="reset" data-user="${escapeHtml(it.user_id)}">清空</button></td></tr>`
      ).join("");
      body.querySelectorAll("button").forEach((b) => {
        b.onclick = async () => {
          if (b.dataset.action === "detail") return showSessionDetail(b.dataset.user);
          try { await api("/api/action/reset-history", { method: "POST", body: { user_id: b.dataset.user } }); toast("已清空"); loadSessions(); loadStatus(); }
          catch (e) { toast(e.message, true); }
        };
      });
    }
    async function loadDevices() {
      const res = await api("/api/devices");
      const items = res.items || [];
      const approved = items.filter((x) => x.approved).length;
      $("device-summary").textContent = `${items.length} 台 · ${approved} 台已放行`;
      const body = $("device-body");
      if (!items.length) { body.innerHTML = '<tr><td colspan="6" class="empty">暂无设备上报</td></tr>'; return; }
      body.innerHTML = items.map((it) => {
        const status = it.approved ? '<span class="badge">已放行</span>' : '<span class="badge">待批准</span>';
        const actions = it.approved
          ? `<button class="btn danger" data-action="remove" data-id="${escapeHtml(it.device_id)}">移除</button>`
          : `<button class="btn" data-action="approve" data-id="${escapeHtml(it.device_id)}">批准</button> ` +
            `<button class="btn danger" data-action="remove" data-id="${escapeHtml(it.device_id)}">拒绝</button>`;
        return `<tr><td>${escapeHtml(it.device_id)}</td><td>${escapeHtml(it.label || "—")}</td><td>${status}</td>` +
          `<td>${escapeHtml(it.bound_ip || "—")}</td><td>${fmtTime(it.last_seen_at)}</td><td>${actions}</td></tr>`;
      }).join("");
      body.querySelectorAll("button").forEach((b) => {
        b.onclick = async () => {
          const id = b.dataset.id;
          try {
            if (b.dataset.action === "approve") {
              await api("/api/devices/approve", { method: "POST", body: { device_id: id } });
              toast("已批准并放行");
            } else {
              if (!confirm("确定移除该设备？其绑定 IP 将从白名单删除。")) return;
              await api("/api/devices/remove", { method: "POST", body: { device_id: id } });
              toast("已移除");
            }
            loadDevices(); loadStatus();
          } catch (e) { toast(e.message, true); }
        };
      });
    }
    $("device-refresh").onclick = loadDevices;

    // ---------- 扫码绑定 ----------
    let bindTimer = null;
    let bindDevTimer = null;
    let bindCountdown = 20;
    let bindSeen = 0;

    async function refreshBindTicket() {
      const d = await api("/api/bind-ticket", { method: "POST", body: {} });
      $("bind-qr").src = d.qr_svg;
      bindCountdown = d.expires_in;
      $("bind-countdown").textContent = bindCountdown;
    }

    async function refreshBindDevices() {
      const res = await api("/api/devices");
      const items = res.items || [];
      if (bindSeen > 0 && items.length > bindSeen) {
        toast("新设备已绑定");
        $("bind-status").textContent = "新设备已绑定 ✓";
      }
      bindSeen = items.length;
      loadDevices();
    }

    function tickBind() {
      bindCountdown--;
      if (bindCountdown <= 0) {
        refreshBindTicket().catch((e) => toast(e.message, true));
        return;
      }
      $("bind-countdown").textContent = bindCountdown;
    }

    async function openBind() {
      $("bind-card").style.display = "block";
      try {
        await refreshBindTicket();
        const res = await api("/api/devices");
        bindSeen = (res.items || []).length;
      } catch (e) { toast(e.message, true); return; }
      clearInterval(bindTimer);
      clearInterval(bindDevTimer);
      bindTimer = setInterval(tickBind, 1000);
      bindDevTimer = setInterval(() => refreshBindDevices().catch(() => {}), 5000);
    }

    function closeBind() {
      $("bind-card").style.display = "none";
      clearInterval(bindTimer);
      clearInterval(bindDevTimer);
    }

    $("device-bind").onclick = openBind;
    $("bind-close").onclick = closeBind;

    async function showSessionDetail(raw) {
      try {
        const d = await api("/api/history-detail?user_id=" + encodeURIComponent(raw));
        $("session-detail-title").textContent = "会话原文 · " + d.user_id + " · " + d.turns + " 轮";
        const list = $("session-detail-list");
        list.innerHTML = (d.messages || []).map((m) =>
          `<div class="msg ${m.role === "assistant" ? "bot" : "user"}"><div class="meta">${m.role === "assistant" ? "模型" : "我"}</div><div>${escapeHtml(m.content)}</div></div>`
        ).join("") || '<div class="empty">暂无消息</div>';
        $("session-detail").style.display = "block";
      } catch (e) { toast(e.message, true); }
    }
    $("session-detail-close").onclick = () => { $("session-detail").style.display = "none"; };
    $("clear-all-sessions").onclick = async () => {
      if (!confirm("确定清空全部会话上下文？此操作不可恢复。")) return;
      try { const r = await api("/api/action/reset-all-history", { method: "POST" }); toast("已清空 " + r.sessions + " 个会话"); loadSessions(); loadStatus(); }
      catch (e) { toast(e.message, true); }
    };

    // ---------- 活动流 ----------
    const ACT_TAG = { incoming: "收到", outgoing: "回复", usage: "用量", done: "完成", error: "异常" };
    async function loadActivity() {
      try {
        const res = await api("/api/activity");
        const items = res.items || [];
        $("activity-count").textContent = items.length + " 条";
        const box = $("activity-list");
        if (!items.length) { box.innerHTML = '<div class="empty">暂无活动记录</div>'; return; }
        box.innerHTML = items.map((it) =>
          `<div class="act-item"><span class="act-time">${escapeHtml(it.ts)}</span>` +
          `<span class="act-tag ${it.type}">${ACT_TAG[it.type] || it.type}</span>` +
          `<span class="act-detail">${escapeHtml(it.detail)}</span></div>`
        ).join("");
      } catch (e) {
        $("activity-list").innerHTML = '<div class="empty">加载失败：' + escapeHtml(e.message) + "</div>";
      }
    }
    $("activity-refresh").onclick = loadActivity;

    // ---------- 审计 ----------
    function renderAudit(rows) {
      const body = $("audit-body");
      if (!rows.length) { body.innerHTML = '<tr><td colspan="4" class="empty">暂无操作记录</td></tr>'; return; }
      body.innerHTML = rows.map((it) =>
        `<tr><td>${fmtTime(it.ts)}</td><td>${escapeHtml(it.action)}</td><td>${it.ok ? "成功" : "失败"}</td><td>${escapeHtml(it.detail || "—")}</td></tr>`
      ).join("");
    }
    async function loadAudit() {
      if (state.system) { renderAudit(state.system.audit || []); return; }
      const res = await api("/api/system");
      state.system = res;
      renderAudit(res.audit || []);
    }
    $("export-bundle").onclick = async () => {
      try {
        const data = await api("/api/export");
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = "bridge-bundle-" + new Date().toISOString().slice(0, 10) + ".json";
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(a.href);
      } catch (e) { toast(e.message, true); }
    };
    $("audit-refresh").onclick = loadAudit;
    $("audit-export").onclick = async () => {
      try {
        const res = await api("/api/audit");
        const items = res.items || [];
        const blob = new Blob([JSON.stringify(items, null, 2)], { type: "application/json" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = "web-audit-" + new Date().toISOString().slice(0, 10) + ".json";
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(a.href);
      } catch (e) { toast(e.message, true); }
    };

    // ---------- 系统：日志 ----------
    let logCache = [];
    async function loadLogs() {
      const lines = $("log-lines").value || 200;
      const res = await api("/api/logs?lines=" + lines);
      logCache = res.lines || [];
      renderLogs();
    }
    function renderLogs() {
      const kw = $("log-filter").value.trim().toLowerCase();
      const rows = kw ? logCache.filter((l) => l.toLowerCase().includes(kw)) : logCache;
      $("log-view").textContent = rows.join("\\n") || "暂无日志";
      if ($("log-autoscroll").checked) $("log-view").scrollTop = $("log-view").scrollHeight;
    }
    $("log-filter").oninput = renderLogs;
    $("log-lines").onchange = loadLogs;
    $("log-refresh").onclick = loadLogs;

    // ---------- 系统：动作 ----------
    $("ilink-btn").onclick = async () => { try { const r = await api("/api/action/test-ilink", { method: "POST" }); toast(r.message); } catch (e) { toast(e.message, true); } };
    $("usage-btn").onclick = async () => { try { await api("/api/action/reset-usage", { method: "POST" }); toast("用量已重置"); loadStatus(); } catch (e) { toast(e.message, true); } };
    $("dead-btn").onclick = async () => { try { await api("/api/action/clear-deadletter", { method: "POST" }); toast("死信已清除"); loadStatus(); } catch (e) { toast(e.message, true); } };
    $("reset-all-btn").onclick = async () => {
      if (!confirm("确定清空全部会话上下文？此操作不可恢复。")) return;
      try { const r = await api("/api/action/reset-all-history", { method: "POST" }); toast("已清空 " + r.sessions + " 个会话"); loadSessions(); loadStatus(); }
      catch (e) { toast(e.message, true); }
    };
    $("feishu-btn").onclick = async () => {
      const text = $("feishu-input").value.trim();
      try { const r = await api("/api/action/test-feishu", { method: "POST", body: { text } }); toast(r.message); $("feishu-input").value = ""; }
      catch (e) { toast(e.message, true); }
    };
    $("say-btn").onclick = async () => {
      const text = $("say-input").value.trim();
      try { const r = await api("/api/action/say", { method: "POST", body: { text } }); toast(r.message); $("say-input").value = ""; }
      catch (e) { toast(e.message, true); }
    };

    // ---------- 自动刷新 ----------
    let refreshTimer = null;
    function updateStamp() {
      $("last-updated").textContent = "更新于 " + new Date().toLocaleTimeString("zh-CN", { hour12: false });
    }
    async function refresh() {
      if (currentTab !== "dashboard") return;  // 非概览页暂停后台轮询
      try { await Promise.all([loadStatus(), loadSystem()]); updateStamp(); } catch (e) { /* 刷新失败不打扰 */ }
    }
    function scheduleRefresh() {
      if (refreshTimer) { clearInterval(refreshTimer); refreshTimer = null; }
      const ms = Number($("refresh-interval").value);
      if (ms > 0) refreshTimer = setInterval(refresh, ms);
    }
    $("refresh-interval").onchange = scheduleRefresh;

    function renderAbout() {
      const widgets = document.querySelectorAll("[id]").length;
      const actions = document.querySelectorAll(".btn, .tab").length;
      const inputs = document.querySelectorAll("input, select, textarea").length;
      const total = widgets + actions + inputs;
      $("about-count").textContent = "功能项 " + total;
      $("about-summary").textContent = "统计口径：可查看指标 / 控件元素 " + widgets + " 项，操作按钮与导航 " + actions + " 项，输入控件 " + inputs + " 项，合计 " + total + " 项。L3 高危项（命令执行、端口/SSH 管理、解绑删号、凭据明文回显）不进入 Web。";
    }

    // ---------- 启动 ----------
    async function bootstrap() {
      const session = await api("/api/session");
      if (!session.authenticated) { showLogin(); return; }
      showApp();
      await Promise.all([loadStatus(), loadSystem(), loadConfig()]);
      loadModels();
      renderAbout();
      switchTab(currentTab);
      updateStamp();
      scheduleRefresh();
    }
    applyTheme();
    bootstrap().catch(() => showLogin());
  </script>
</body>
</html>"""
