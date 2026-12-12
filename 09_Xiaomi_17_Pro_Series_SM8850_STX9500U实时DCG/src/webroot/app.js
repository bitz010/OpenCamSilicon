(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const MOD = '/data/adb/modules/pandora_stx9500u_dcg16_lock';
  const CTL = MOD + '/bin/pandora_dcgctl';
  const hasKsu = () => typeof window.ksu?.exec === 'function';
  const hasApk = () => Boolean(window.AndroidControl && typeof window.AndroidControl.call === 'function');
  const isFloating = location.search.includes('floating');
  if (isFloating) document.body.classList.add('floating');
  if (!hasKsu() && hasApk()) document.body.classList.add('apk-only');

  const state = {
    connected: false,
    errorMsg: '',
    mounted: false,
    mountedPid1: false,
    mountedProvider: false,
    providerMapped: false,
    providerPid: -1,
    ctrlExists: false,
    mode: 'fixed',      // 'fixed' | 'auto'
    dcgRatio: 16.0,     // 1.0..16.0
    loficMode: 'stock', // 'stock' | 'custom'
    loficMin: 1.4,      // 1.0..4.0
    suspended: false,
    busy: false,
  };

  let seq = 0, writeTimer = null, toastTimer = null, pollTimer = null;

  function showToast(msg, kind = '') {
    const el = $('toast');
    if (!el) return;
    el.textContent = msg;
    el.className = 'toast' + (kind ? ' ' + kind : '');
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 4500);
  }

  function execKsu(cmd, timeoutMs = 15000) {
    return new Promise((resolve, reject) => {
      if (!hasKsu()) return reject(new Error('未检测到 KernelSU / APatch WebUI 桥接'));
      const cb = 'p17_cb_' + Date.now() + '_' + (seq++);
      const t = setTimeout(() => { delete window[cb]; reject(new Error('命令超时')); }, timeoutMs);
      window[cb] = (code, out, err) => {
        clearTimeout(t); delete window[cb];
        Number(code) === 0 ? resolve(String(out || '')) : reject(new Error(String(err || out || '执行失败').trim()));
      };
      try { window.ksu.exec(cmd, '{}', cb); }
      catch (e) { clearTimeout(t); delete window[cb]; reject(e); }
    });
  }

  function parseLastJson(text) {
    const lines = String(text || '').trim().split(/\r?\n/);
    for (let i = lines.length - 1; i >= 0; i--) {
      const s = lines[i].trim();
      if (s.startsWith('{') && s.endsWith('}')) return JSON.parse(s);
    }
    return JSON.parse(String(text || '').trim());
  }

  async function ctlGet() {
    if (hasApk()) return parseLastJson(window.AndroidControl.call('GET'));
    if (hasKsu()) return parseLastJson(await execKsu(CTL + ' get', 6000));
    // Desktop preview fallback only (never active inside KSU or APK)
    return {
      ok: true, version: '2.2.0-preview', mounted: true, mountedPid1: true, mountedProvider: true,
      providerMapped: true, providerPid: 999, ctrlExists: true,
      mode: state.mode, dcgRatio: state.dcgRatio, loficMode: state.loficMode, loficMin: state.loficMin,
    };
  }

  async function ctlSet(mode, dcgRatio, loficMode, loficMin) {
    const m = mode === 'auto' ? 'auto' : 'fixed';
    const r = Math.min(16, Math.max(1, Number(dcgRatio) || 16)).toFixed(2);
    const lm = loficMode === 'custom' ? 'custom' : 'stock';
    const lv = Math.min(15.9375, Math.max(1, Number(loficMin) || 1.4)).toFixed(2);
    if (hasApk()) return parseLastJson(window.AndroidControl.call(`SET ${m} ${r} ${lm} ${lv}`));
    if (hasKsu()) return parseLastJson(await execKsu(`${CTL} set ${m} ${r} ${lm} ${lv}`, 6000));
    return {
      ok: true, mounted: state.mounted, mountedPid1: state.mountedPid1, mountedProvider: state.mountedProvider,
      ctrlExists: true, mode: m, dcgRatio: Number(r), loficMode: lm, loficMin: Number(lv),
    };
  }

  async function runMountCmd(action) {
    if (hasApk()) {
      const tag = action === 'on' ? 'MOUNT_ON' : action === 'off' ? 'MOUNT_OFF' : 'DIAG';
      const res = parseLastJson(window.AndroidControl.call(tag));
      if (!res.ok) throw new Error(res.error || res.output || '执行失败');
      return res.output || '';
    }
    if (hasKsu()) {
      return await execKsu(`sh ${MOD}/dcg16.sh ${action}`, 20000);
    }
    return 'preview mode';
  }

  function fmtMaxIso(hcgCap, ratio) {
    const r = Math.max(1, Number(ratio) || 1);
    const iso = (hcgCap / r) * 50;
    return '满血至 ISO ' + Math.round(iso);
  }

  function render() {
    const isFixed = state.mode === 'fixed';
    const isLCustom = state.loficMode === 'custom';
    const dStr = state.dcgRatio.toFixed(2) + '×';
    const lStr = (isLCustom ? state.loficMin : 1.4).toFixed(2) + '×';

    const dot = $('statusDot'), pill = $('mountPill');
    if (!state.connected) {
      if (dot) dot.className = 'dot err';
      if (pill) { pill.className = 'pill err'; pill.textContent = '未获 Root / 连接失败'; }
      if ($('heroMount')) $('heroMount').textContent = '连接失败';
      if ($('heroNote')) $('heroNote').textContent = state.errorMsg || '请在 KernelSU 中授予本应用 Root 权限后点右上角刷新。';
    } else if (state.mounted) {
      if (dot) dot.className = 'dot ok';
      if (pill) {
        pill.className = 'pill ok';
        pill.textContent = state.providerMapped ? '已挂载并映射' : '已挂载生效';
      }
      if ($('heroMount')) $('heroMount').textContent = state.providerPid > 0 ? `生效 (PID ${state.providerPid})` : '已挂载';
      if ($('heroNote')) $('heroNote').textContent = '零重启逐帧生效：拖动滑块后约 16–33 ms 写入驱动，无需重开相机。';
    } else if (state.mountedPid1 && !state.mountedProvider) {
      if (dot) dot.className = 'dot';
      if (pill) { pill.className = 'pill warn'; pill.textContent = '待重载相机服务'; }
      if ($('heroMount')) $('heroMount').textContent = 'PID1 已挂';
      if ($('heroNote')) $('heroNote').textContent = 'PID 1 已挂载，但相机服务尚未重载，点击下方「启用实时挂载」刷新相机服务。';
    } else {
      if (dot) dot.className = 'dot err';
      if (pill) { pill.className = 'pill warn'; pill.textContent = '未挂载 (原厂)'; }
      if ($('heroMount')) $('heroMount').textContent = '未启用';
      if ($('heroNote')) $('heroNote').textContent = '当前为原厂驱动；点下方「启用实时挂载」即可零重启激活，并查看实时诊断日志。';
    }

    if ($('heroModeTitle')) {
      $('heroModeTitle').textContent = isFixed ? `目标配置 DCG ${dStr}` : '原厂动态 DCG (Auto)';
    }
    if ($('heroDcg')) $('heroDcg').textContent = isFixed ? dStr : '动态 8–16×';
    if ($('heroLofic')) $('heroLofic').textContent = isLCustom ? `${lStr} (自定义)` : '1.40× (原厂)';

    if ($('dcgStatePill')) {
      $('dcgStatePill').textContent = isFixed ? `配置 ${dStr}` : '原厂透传';
      $('dcgStatePill').className = 'pill subtle ' + (isFixed ? 'err' : 'ok');
    }
    if ($('modeFixed')) $('modeFixed').setAttribute('aria-pressed', String(isFixed));
    if ($('modeAuto')) $('modeAuto').setAttribute('aria-pressed', String(!isFixed));
    if ($('dcgSliderBox')) $('dcgSliderBox').classList.toggle('dimmed', !isFixed);
    if ($('dcgSlider')) $('dcgSlider').value = state.dcgRatio;
    if ($('dcgVal')) $('dcgVal').textContent = dStr;
    for (const c of document.querySelectorAll('[data-dcg]')) {
      c.setAttribute('aria-pressed', String(isFixed && Math.abs(Number(c.dataset.dcg) - state.dcgRatio) < 0.05));
    }

    const effR = isFixed ? state.dcgRatio : 16.0;
    if ($('ceil255')) $('ceil255').textContent = isFixed ? fmtMaxIso(255, effR) : '动态 (ISO 797@16×)';
    if ($('ceil96')) $('ceil96').textContent = isFixed ? fmtMaxIso(96, effR) : '动态 (ISO 300@16×)';
    if ($('ceil64')) $('ceil64').textContent = isFixed ? fmtMaxIso(63.75, effR) : '动态 (ISO 199@16×)';

    if ($('loficPill')) {
      $('loficPill').textContent = isLCustom ? `底限 ${lStr}` : '原厂 1.40×';
      $('loficPill').className = 'pill subtle ' + (isLCustom ? 'warn' : 'ok');
    }
    if ($('loficStock')) $('loficStock').setAttribute('aria-pressed', String(!isLCustom));
    if ($('loficCustom')) $('loficCustom').setAttribute('aria-pressed', String(isLCustom));
    if ($('loficSliderBox')) $('loficSliderBox').classList.toggle('dimmed', !isLCustom);
    if ($('loficSlider')) $('loficSlider').value = isLCustom ? state.loficMin : 1.4;
    if ($('loficVal')) $('loficVal').textContent = lStr;
    for (const c of document.querySelectorAll('[data-lofic]')) {
      const target = Number(c.dataset.lofic);
      const active = (!isLCustom && Math.abs(target - 1.4) < 0.02) || (isLCustom && Math.abs(target - state.loficMin) < 0.02);
      c.setAttribute('aria-pressed', String(active));
    }

    // Compact floating overlay
    if ($('flDot')) $('flDot').className = 'dot ' + (state.connected && state.mounted ? 'ok' : 'err');
    if ($('flConn')) $('flConn').textContent = !state.connected ? '无Root' : (state.mounted ? '实时已连' : '未挂载');
    if ($('flBadge')) {
      $('flBadge').textContent = isFixed ? dStr : 'Auto';
      $('flBadge').className = 'mono fl-badge' + (isFixed ? '' : ' auto');
    }
    if ($('flAuto')) $('flAuto').classList.toggle('active', !isFixed);
    if ($('flFixed')) $('flFixed').classList.toggle('active', isFixed);
    if ($('flDcg')) $('flDcg').value = state.dcgRatio;
    if ($('flDcgVal')) $('flDcgVal').textContent = dStr;
    for (const c of document.querySelectorAll('[data-fl-dcg]')) {
      c.classList.toggle('active', isFixed && Math.abs(Number(c.dataset.flDcg) - state.dcgRatio) < 0.05);
    }
    if ($('flLofic')) $('flLofic').value = isLCustom ? state.loficMin : 1.4;
    if ($('flLoficVal')) $('flLoficVal').textContent = lStr;
    if ($('flLoficToggle')) {
      $('flLoficToggle').textContent = isLCustom ? '自定义' : '原厂';
      $('flLoficToggle').classList.toggle('active', !isLCustom);
    }
  }

  function applyFromResponse(d) {
    if (!d || !d.ok) {
      state.connected = false;
      state.mounted = false;
      state.errorMsg = (d && d.error) ? String(d.error) : '无法读取控制器状态（请检查 Root 权限）';
      render();
      return false;
    }
    state.connected = true;
    state.errorMsg = '';
    state.mounted = Boolean(d.mounted);
    state.mountedPid1 = Boolean(d.mountedPid1 ?? d.mounted);
    state.mountedProvider = Boolean(d.mountedProvider ?? d.mounted);
    state.providerMapped = Boolean(d.providerMapped);
    state.providerPid = Number.isFinite(Number(d.providerPid)) ? Number(d.providerPid) : -1;
    state.ctrlExists = Boolean(d.ctrlExists);
    state.mode = d.mode === 'auto' ? 'auto' : 'fixed';
    if (Number.isFinite(Number(d.dcgRatio))) state.dcgRatio = Number(d.dcgRatio);
    state.loficMode = d.loficMode === 'custom' ? 'custom' : 'stock';
    if (Number.isFinite(Number(d.loficMin))) state.loficMin = Number(d.loficMin);
    render();
    return true;
  }

  async function pushNow(immediate = false) {
    clearTimeout(writeTimer);
    const run = async () => {
      try {
        const d = await ctlSet(state.mode, state.dcgRatio, state.loficMode, state.loficMin);
        if (!applyFromResponse(d)) {
          showToast(state.errorMsg, 'err');
        }
      } catch (e) {
        state.connected = false;
        state.errorMsg = e.message || '写入异常';
        render();
        showToast(state.errorMsg, 'err');
      }
    };
    if (immediate) return run();
    writeTimer = setTimeout(run, 30);
  }

  async function refreshDiag() {
    if (isFloating || !$('diagOut')) return;
    if (!hasKsu() && !hasApk()) return;
    try {
      const txt = await runMountCmd('status');
      $('diagOut').textContent = txt.trim() || '(无诊断输出)';
    } catch (e) {
      $('diagOut').textContent = '诊断读取失败：\n' + (e.message || e);
    }
  }

  async function refreshAll(withDiag = false) {
    if (state.suspended) return;
    try {
      const d = await ctlGet();
      const ok = applyFromResponse(d);
      if (!ok && !isFloating) {
        showToast(state.errorMsg, 'err');
        if ($('diagOut')) $('diagOut').textContent = state.errorMsg;
      }
    } catch (e) {
      state.connected = false;
      state.mounted = false;
      state.errorMsg = e.message || '读取状态失败';
      render();
      if (!isFloating) showToast(state.errorMsg, 'err');
    }
    if (withDiag) await refreshDiag();
  }

  // Event bindings: Full UI
  $('modeFixed')?.addEventListener('click', () => { state.mode = 'fixed'; render(); pushNow(true); });
  $('modeAuto')?.addEventListener('click', () => { state.mode = 'auto'; render(); pushNow(true); });
  $('dcgSlider')?.addEventListener('input', e => {
    state.mode = 'fixed'; state.dcgRatio = Number(e.target.value); render(); pushNow(false);
  });
  for (const c of document.querySelectorAll('[data-dcg]')) {
    c.addEventListener('click', () => {
      state.mode = 'fixed'; state.dcgRatio = Number(c.dataset.dcg); render(); pushNow(true);
    });
  }

  $('loficStock')?.addEventListener('click', () => { state.loficMode = 'stock'; state.loficMin = 1.4; render(); pushNow(true); });
  $('loficCustom')?.addEventListener('click', () => { state.loficMode = 'custom'; render(); pushNow(true); });
  $('loficSlider')?.addEventListener('input', e => {
    state.loficMode = 'custom'; state.loficMin = Number(e.target.value); render(); pushNow(false);
  });
  for (const c of document.querySelectorAll('[data-lofic]')) {
    c.addEventListener('click', () => {
      const v = Number(c.dataset.lofic);
      state.loficMode = Math.abs(v - 1.4) < 0.02 ? 'stock' : 'custom';
      state.loficMin = v;
      render(); pushNow(true);
    });
  }

  // Event bindings: Floating overlay
  $('flAuto')?.addEventListener('click', () => { state.mode = 'auto'; render(); pushNow(true); });
  $('flFixed')?.addEventListener('click', () => { state.mode = 'fixed'; render(); pushNow(true); });
  $('flDcg')?.addEventListener('input', e => {
    state.mode = 'fixed'; state.dcgRatio = Number(e.target.value); render(); pushNow(false);
  });
  for (const c of document.querySelectorAll('[data-fl-dcg]')) {
    c.addEventListener('click', () => {
      state.mode = 'fixed'; state.dcgRatio = Number(c.dataset.flDcg); render(); pushNow(true);
    });
  }
  $('flLofic')?.addEventListener('input', e => {
    state.loficMode = 'custom'; state.loficMin = Number(e.target.value); render(); pushNow(false);
  });
  $('flLoficToggle')?.addEventListener('click', () => {
    if (state.loficMode === 'custom') { state.loficMode = 'stock'; state.loficMin = 1.4; }
    else { state.loficMode = 'custom'; state.loficMin = 1.0; }
    render(); pushNow(true);
  });

  // Open floating overlay (from APK or KSU WebUI)
  $('openOverlayBtn')?.addEventListener('click', async () => {
    if (hasApk() && typeof window.AndroidControl.overlay === 'function') {
      window.AndroidControl.overlay();
      return;
    }
    if (hasKsu()) {
      try {
        showToast('正在安装/升级并启动悬浮窗…');
        await execKsu(`sh ${MOD}/dcg16.sh launch-overlay`, 20000);
        showToast('已拉起悬浮窗 v2.2', 'ok');
      } catch (e) {
        showToast('拉起失败：' + e.message, 'err');
      }
      return;
    }
    showToast('预览模式：请在手机 KSU WebUI 或悬浮窗 APK 中点击');
  });

  // Mount On / Off (now works in BOTH KSU WebUI and Standalone APK!)
  $('btnMountOn')?.addEventListener('click', async () => {
    if ((!hasKsu() && !hasApk()) || state.busy) return;
    state.busy = true;
    showToast('正在挂载并重载相机服务…');
    try {
      const out = await runMountCmd('on');
      if ($('diagOut')) $('diagOut').textContent = out.trim();
      await refreshAll(false);
      if (state.mounted) showToast('实时挂载已生效（PID 1 & Provider 已验证）', 'ok');
      else showToast('挂载命令已返回，但状态未就绪，请展开诊断查看详情', 'err');
    } catch (e) {
      if ($('diagOut')) $('diagOut').textContent = '启用失败：\n' + (e.message || e);
      if ($('diagBox')) $('diagBox').open = true;
      showToast('启用失败：' + (e.message || e), 'err');
    } finally { state.busy = false; }
  });

  $('btnMountOff')?.addEventListener('click', async () => {
    if ((!hasKsu() && !hasApk()) || state.busy) return;
    state.busy = true;
    showToast('正在卸载并恢复原厂驱动…');
    try {
      const out = await runMountCmd('off');
      if ($('diagOut')) $('diagOut').textContent = out.trim();
      await refreshAll(false);
      showToast('已恢复原厂驱动', 'ok');
    } catch (e) {
      if ($('diagOut')) $('diagOut').textContent = '还原失败：\n' + (e.message || e);
      if ($('diagBox')) $('diagBox').open = true;
      showToast('还原失败：' + (e.message || e), 'err');
    } finally { state.busy = false; }
  });

  $('refreshAll')?.addEventListener('click', () => refreshAll(true));

  window.p17OverlayStatus = st => {
    if (st && st.message && $('overlayStatusText')) {
      $('overlayStatusText').textContent = st.message;
    }
  };
  window.p17SetSuspended = paused => {
    state.suspended = Boolean(paused);
    if (!state.suspended) refreshAll(false);
  };

  render();
  refreshAll(true);
  pollTimer = setInterval(() => { if (!state.suspended) refreshAll(false); }, 3000);
})();
