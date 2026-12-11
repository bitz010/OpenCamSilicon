(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const MOD = '/data/adb/modules/x17_camera9_os4';
  const CTL = MOD + '/payload/x17ctl';
  const hasKsu = () => typeof window.ksu?.exec === 'function';
  const hasApk = () => Boolean(window.AndroidControl && typeof window.AndroidControl.call === 'function');
  const isFloating = location.search.includes('floating');
  if (isFloating) document.body.classList.add('floating');
  if (!hasKsu() && hasApk()) document.body.classList.add('apk-only');

  const EXP_ORDER = ['app', 'manual', 'shutter', 'iso'];
  let curExp = 'app', suspended = false, lastConfirmedCurve = 'hdr', activeProfile = '';

  const PROFILE_LABELS = {
    'exp-12-60': '14+12 · 60fps (默认全能)',
    'all-lens-v84': '14+10 · 60fps (全镜头经典)',
    'exp-12-30': '14+12 · 30fps',
    'exp-10-60': '14+10 · 60fps Exp',
    'exp-10-30': '14+10 · 30fps Exp',
    'exp-14-30': '14+14 · 30fps (实验)',
    'exp-14-60': '14+14 · 60fps (实验)',
    'stock': '原厂管线 (Stock)'
  };
  const EXP_LABELS = { app: '跟随应用', manual: '完整手动', shutter: '快门优先', iso: 'ISO 优先' };

  let seq = 0, switching = false, curveBusy = false, logBusy = false, pollTimer = null, switchTick = null, gainTimer = null;
  let toastTimer = null;

  function showToast(msg, kind = '') {
    const el = $('toast');
    el.textContent = msg;
    el.className = 'toast' + (kind ? ' ' + kind : '');
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 3500);
  }

  function exec(cmd, timeoutMs = 12000) {
    return new Promise((resolve, reject) => {
      if (!hasKsu()) return reject(new Error('未检测到 KernelSU / APatch WebUI 桥接'));
      const cb = 'x17_cb_' + Date.now() + '_' + (seq++);
      const t = setTimeout(() => { delete window[cb]; reject(new Error('命令超时，请刷新状态')); }, timeoutMs);
      window[cb] = (code, out, err) => {
        clearTimeout(t);
        delete window[cb];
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

  async function ctlCall(subcmd, args = '') {
    if (hasApk()) {
      const map = {
        'get': 'GET',
        'set': 'SET ' + args,
        'curve status': 'CURVE GET',
        'curve hdr': 'CURVE HDR',
        'curve linear': 'CURVE LINEAR',
        'engine status': 'ENGINE GET',
        'engine vulkan': 'ENGINE VULKAN',
        'engine opencl': 'ENGINE OPENCL',
        'exposure status': 'EXPOSURE GET',
        'exposure app': 'EXPOSURE APP',
        'exposure manual': 'EXPOSURE MANUAL',
        'exposure shutter': 'EXPOSURE SHUTTER',
        'exposure iso': 'EXPOSURE ISO',
        'floatdng snap': 'FLOATDNG SNAP',
        'floatdng status': 'FLOATDNG STATUS'
      };
      const key = subcmd === 'set' ? 'set' : (subcmd + (args ? ' ' + args : ''));
      return parseLastJson(window.AndroidControl.call(map[key] || key.toUpperCase()));
    }
    const out = await exec(CTL + ' ' + subcmd + (args ? ' ' + args : ''), 5000);
    return parseLastJson(out);
  }

  function fmtMB(kb) {
    const n = Number(kb) || 0;
    if (n >= 1048576) return (n / 1048576).toFixed(2) + ' GB';
    if (n >= 1024) return (n / 1024).toFixed(1) + ' MB';
    return n + ' KB';
  }

  function renderRuntime(st) {
    const prof = st.profile || (st.mode === 'stock' ? 'stock' : 'unknown');
    activeProfile = prof;
    $('activeProfileTitle').textContent = PROFILE_LABELS[prof] || prof;
    const oclOpt = $('openclOpt');
    if (oclOpt) {
      const expOnlyVk = prof.startsWith('exp-');
      oclOpt.disabled = expOnlyVk;
      oclOpt.textContent = expOnlyVk ? 'OpenCL (仅 v84 档位)' : 'OpenCL';
      if (expOnlyVk) $('engineSelector').value = 'vulkan';
    }
    const dot = $('statusDot'), pill = $('modePill');
    if (st.recoveryPending) {
      dot.className = 'dot err'; pill.className = 'pill err'; pill.textContent = '待恢复';
    } else if (st.mode === 'fusion' && st.ready) {
      dot.className = 'dot ok'; pill.className = 'pill ok'; pill.textContent = '融合运行中';
    } else if (st.mode === 'fusion') {
      dot.className = 'dot'; pill.className = 'pill warn'; pill.textContent = '启动中';
    } else if (st.mode === 'stock') {
      dot.className = 'dot ok'; pill.className = 'pill'; pill.textContent = '原厂模式';
    } else {
      dot.className = 'dot err'; pill.className = 'pill err'; pill.textContent = '未知状态';
    }

    for (const btn of document.querySelectorAll('[data-profile]')) {
      btn.setAttribute('aria-pressed', String(btn.dataset.profile === prof));
    }

    const auto = $('autoStart');
    auto.checked = st.autoStart === true;
    auto.disabled = switching || st.autoStartValid === false;

    const bits = [];
    bits.push(st.rawSize55 ? 'RAW55 已启用' : 'RAW55 关闭');
    bits.push(st.autoStart ? '开机自启开' : '开机自启关');
    if (st.appStopWarning) bits.push('部分相机应用需手动重开');
    $('modeDetail').textContent = bits.join(' · ');
  }

  function applyCurveButtons(mode) {
    $('curveHdr').setAttribute('aria-pressed', String(mode === 'hdr'));
    $('curveLinear').setAttribute('aria-pressed', String(mode === 'linear'));
    $('flCurveHdr').classList.toggle('active', mode === 'hdr');
    $('flCurveLin').classList.toggle('active', mode === 'linear');
  }

  function renderCurve(d) {
    const label = v => v === 'linear' ? '纯线性 16bit' : (v === 'hdr' || v === 'los') ? 'HDR 非线性' : '待实测';
    const req = d.curveRequested === 'linear' ? 'linear' : 'hdr';
    lastConfirmedCurve = req;
    const obs = d.curveObserved;
    applyCurveButtons(req);
    $('heroCurve').textContent = label(req);

    const obsPill = $('curveObsPill');
    if (obs && obs !== 'unknown' && obs === req) {
      obsPill.className = 'pill ok subtle'; obsPill.textContent = '已实测生效';
    } else if (obs && obs !== 'unknown') {
      obsPill.className = 'pill warn subtle'; obsPill.textContent = '重开相机生效';
    } else {
      obsPill.className = 'pill subtle'; obsPill.textContent = '等待新帧';
    }

    $('heroWhite').textContent = d.signalWhite > 0 ? Math.round(d.signalWhite).toLocaleString() : '—';
    $('heroIso').textContent = (d.frame >= 0 ? '#' + d.frame : '—') + ' / ' + (d.resultIso > 0 ? 'ISO ' + d.resultIso : '—');
    $('curveState').textContent = '请求：' + label(req) + ' · 最近帧观测：' + label(obs) + '（白点 65535 / 黑电平 1024）';

    if (d.engineRequested === 'vulkan' || d.engineRequested === 'opencl') {
      $('engineSelector').value = d.engineRequested;
    }
    const expReq = d.exposureRequested || 'app';
    curExp = expReq;
    $('exposureBadge').textContent = EXP_LABELS[expReq] || expReq;
    for (const c of document.querySelectorAll('[data-exp]')) {
      c.setAttribute('aria-pressed', String(c.dataset.exp.toLowerCase() === expReq));
    }
    $('exposureState').textContent = '当前：' + (EXP_LABELS[expReq] || expReq) +
      (d.resultIso > 0 ? ' · 最近帧 ISO ' + d.resultIso + ' / ' + (d.resultExposureNs / 1e6).toFixed(2) + 'ms' : ' · 实时生效，无需重开相机');

    // Sync compact floating overlay panel
    $('flCurveHdr').classList.toggle('active', req === 'hdr');
    $('flCurveLin').classList.toggle('active', req === 'linear');
    $('flExpCycle').textContent = '曝光:' + (EXP_LABELS[expReq] || '跟随').slice(0, 2);
    $('flIso').textContent = d.resultIso > 0 ? ('ISO ' + d.resultIso) : 'ISO —';
  }

  function renderLogs(d) {
    $('offlineLogSize').textContent = fmtMB((d.offlinelogKB || 0) + (d.dumpKB || 0));
    $('moduleLogSize').textContent = fmtMB(d.moduleLogKB || 0) + (d.preflightCount > 0 ? ' (' + d.preflightCount + ' 缓存)' : '');
  }

  async function refreshStatus() {
    if (switching) return;
    try {
      const out = await exec('sh ' + MOD + '/runtime-control.sh status', 10000);
      renderRuntime(parseLastJson(out));
    } catch (e) {
      $('modePill').className = 'pill err'; $('modePill').textContent = '读取失败';
      $('modeDetail').textContent = e.message;
    }
  }

  async function refreshCurve() {
    if (curveBusy || suspended) return;
    try {
      const d = await ctlCall('curve', 'status');
      if (d.ok) renderCurve(d);
    } catch (_) {}
  }

  async function refreshLogs() {
    if (logBusy || !hasKsu()) return;
    try {
      const out = await exec('sh ' + MOD + '/cleanup-logs.sh status', 8000);
      const d = parseLastJson(out);
      if (d.ok) renderLogs(d);
    } catch (_) {}
  }

  async function refreshTelemetry() {
    if (switching || suspended) return;
    try {
      const d = await ctlCall('get');
      if (!d.ok) return;
      $('flDot').className = 'dot ok'; $('flConn').textContent = '已连接';
      if (d.requested) {
        const dv = Number(d.requested.dcg), lv = Number(d.requested.lofic);
        $('dcg').value = dv; $('dcgValue').textContent = dv.toFixed(2) + '×';
        $('lofic').value = lv; $('loficValue').textContent = lv.toFixed(2) + '×';
        $('flDcg').value = dv; $('flDcgVal').textContent = dv.toFixed(1) + '×';
        $('flLofic').value = lv; $('flLoficVal').textContent = lv.toFixed(2) + '×';
      }
      if (d.observed) {
        const o = d.observed;
        $('telemetryText').textContent = 'Frame #' + o.frame + ' | DCG ' + [o.mainAnalog, o.mainDigital, o.mainISP].map(v => Number(v).toFixed(2)).join('/') +
          ' | LOFIC ' + [o.loficAnalog, o.loficDigital, o.loficISP].map(v => Number(v).toFixed(2)).join('/');
      }
    } catch (e) {
      $('flDot').className = 'dot err'; $('flConn').textContent = '未就绪';
    }
  }

  async function refreshFloatDng() {
    if (!hasKsu() || !$('floatDngCount')) return;
    try {
      const out = await exec('sh ' + MOD + '/float-dng.sh status', 8000);
      const d = parseLastJson(out);
      if (d.ok) {
        $('floatDngCount').textContent = (d.count || 0) + ' 张 (' + fmtMB(d.totalKB || 0) + ')';
        if (d.latest) {
          $('floatDngState').textContent = '最新：' + d.latest.split('/').pop() + ' · 路径 /sdcard/DCIM/X17-FloatDNG/';
        }
      }
    } catch (_) {}
  }

  async function refreshAll() {
    const tasks = [refreshCurve(), refreshTelemetry()];
    if (hasKsu()) tasks.push(refreshStatus(), refreshLogs(), refreshFloatDng());
    await Promise.allSettled(tasks);
  }

  // Independent instant curve switch (<60ms, zero page lock!)
  async function setCurve(mode) {
    if (curveBusy) return;
    curveBusy = true;
    applyCurveButtons(mode);
    let failed = false;
    try {
      const d = await ctlCall('curve', mode);
      if (!d.ok) throw new Error(d.error || '曲线切换失败');
      renderCurve(d);
      if (!isFloating) showToast('已切换至 ' + (mode === 'linear' ? '纯线性 16bit（底噪匹配）' : 'HDR 非线性（暗部0损失）') + '，重开相机生效', 'ok');
    } catch (e) {
      failed = true;
      applyCurveButtons(lastConfirmedCurve);
      if (!isFloating) showToast('曲线切换失败：' + e.message, 'err');
    } finally {
      curveBusy = false;
    }
    if (failed) await refreshCurve();
  }

  function setProfileButtonsDisabled(v) {
    for (const el of document.querySelectorAll('[data-profile], #forceStart, #autoStart')) el.disabled = v;
  }

  async function switchProfile(cmd, label, targetProfile) {
    if (switching) return;
    switching = true;
    clearTimeout(pollTimer);
    setProfileButtonsDisabled(true);
    const t0 = Date.now();
    const reqId = t0 + '_' + (seq++);
    $('switchBanner').hidden = false;
    $('switchText').textContent = '正在切换至 ' + label + '…';
    $('switchTimer').textContent = '0.0s';
    switchTick = setInterval(() => {
      $('switchTimer').textContent = ((Date.now() - t0) / 1000).toFixed(1) + 's';
    }, 100);
    const doneMarker = '/data/vendor/camera/x17-camera9/.webui-switch-' + reqId + '.done';
    const logFile = '/data/vendor/camera/x17-camera9/.webui-switch-' + reqId + '.log';
    let switchErr = null;
    try {
      // Launch detached with unique per-request markers so concurrent tabs never collide and ksu.exec never hangs!
      await exec(
        "rm -f " + doneMarker + " " + logFile + "; " +
        "nohup sh -c 'sh " + MOD + "/runtime-control.sh " + cmd + " >" + logFile + " 2>&1; echo $? >" + doneMarker + "' </dev/null >/dev/null 2>&1 &",
        8000
      );
      const deadline = Date.now() + 150000;
      let finished = false;
      let lastState = null;
      while (Date.now() < deadline) {
        await new Promise(r => setTimeout(r, 1000));
        let rcStr = '';
        try { rcStr = (await exec('cat ' + doneMarker + ' 2>/dev/null || true', 4000)).trim(); } catch (_) {}
        try {
          const stOut = await exec('sh ' + MOD + '/runtime-control.sh status', 6000);
          lastState = parseLastJson(stOut);
          renderRuntime(lastState);
        } catch (_) {}
        if (rcStr !== '') {
          if (rcStr !== '0') {
            let errTail = '';
            try { errTail = (await exec('tail -n 6 ' + logFile + ' 2>/dev/null || true', 4000)).trim(); } catch (_) {}
            throw new Error(errTail || ('切换退出码 ' + rcStr));
          }
          finished = true;
          break;
        }
        if (lastState && !lastState.busy && Date.now() - t0 > 3500) {
          const matched = targetProfile === 'stock'
            ? (lastState.mode === 'stock')
            : (lastState.mode === 'fusion' && lastState.ready && lastState.profile === targetProfile);
          if (matched) { finished = true; break; }
        }
      }
      if (!finished) throw new Error('等待切换超时（后台可能仍在收尾），请点击右上角刷新核对状态');
      const sec = ((Date.now() - t0) / 1000).toFixed(1);
      showToast('切换完成（耗时 ' + sec + 's），请重新打开相机', 'ok');
    } catch (e) {
      switchErr = e;
      showToast('切换失败：' + e.message, 'err');
    } finally {
      exec('rm -f ' + doneMarker + ' ' + logFile + ' 2>/dev/null || true', 3000).catch(() => {});
      clearInterval(switchTick);
      $('switchBanner').hidden = true;
      switching = false;
      await Promise.allSettled([refreshStatus(), refreshCurve(), refreshLogs()]);
      setProfileButtonsDisabled(false);
      schedulePoll();
    }
    void switchErr;
  }

  async function cleanLogs() {
    if (logBusy) return;
    logBusy = true;
    $('cleanLogs').disabled = true;
    $('cleanLogs').textContent = '清理中…';
    try {
      const out = await exec('sh ' + MOD + '/cleanup-logs.sh clean', 30000);
      const d = JSON.parse(out.trim());
      if (!d.ok) throw new Error(d.error || '清理失败');
      renderLogs(d);
      const freed = fmtMB(d.freedKB);
      $('logState').textContent = '清理完成，本次释放 ' + freed + '；后续已禁用离线日志膨胀。';
      showToast('已释放 ' + freed + ' 相机日志空间', 'ok');
    } catch (e) {
      showToast('清理失败：' + e.message, 'err');
    } finally {
      logBusy = false;
      $('cleanLogs').disabled = false;
      $('cleanLogs').textContent = '一键清理日志';
    }
  }

  // Event bindings
  $('refreshAll').onclick = () => { refreshAll(); showToast('状态已刷新'); };
  $('curveHdr').onclick = () => setCurve('hdr');
  $('curveLinear').onclick = () => setCurve('linear');
  $('cleanLogs').onclick = cleanLogs;
  $('forceStart').onclick = () => switchProfile('force-apply exp-12-60', '14+12 · 60fps', 'exp-12-60');

  for (const btn of document.querySelectorAll('[data-profile]')) {
    btn.onclick = () => {
      const p = btn.dataset.profile;
      const cmd = p === 'stock' ? 'stock' : ('force-apply ' + p);
      switchProfile(cmd, PROFILE_LABELS[p] || p, p);
    };
  }

  $('autoStart').onchange = async () => {
    const on = $('autoStart').checked;
    $('autoStart').disabled = true;
    try {
      const out = await exec('sh ' + MOD + '/runtime-control.sh ' + (on ? 'autostart-on' : 'autostart-off'), 10000);
      renderRuntime(JSON.parse(out.trim()));
      showToast(on ? '已开启开机自动启动' : '已关闭开机自动启动', 'ok');
    } catch (e) {
      showToast('保存失败：' + e.message, 'err');
      refreshStatus();
    }
  };

  for (const chip of document.querySelectorAll('[data-exp]')) {
    chip.onclick = async () => {
      const mode = chip.dataset.exp.toLowerCase();
      try {
        const d = await ctlCall('exposure', mode);
        if (d.ok) { renderCurve(d); showToast('曝光预设已切换：' + EXP_LABELS[mode], 'ok'); }
      } catch (e) { showToast('曝光切换失败：' + e.message, 'err'); }
    };
  }

  $('engineSelector').onchange = async () => {
    const v = $('engineSelector').value;
    if (activeProfile.startsWith('exp-') && v === 'opencl') {
      $('engineSelector').value = 'vulkan';
      showToast('当前实验档位仅支持 Vulkan 管线', 'err');
      return;
    }
    try {
      const d = await ctlCall('engine', v);
      if (d.ok) { renderCurve(d); showToast('后端已设为 ' + v.toUpperCase() + '，重开相机生效', 'ok'); }
    } catch (e) { showToast('后端切换失败：' + e.message, 'err'); }
  };

  function sendGains(dv, lv) {
    clearTimeout(gainTimer);
    gainTimer = setTimeout(async () => {
      try {
        await ctlCall('set', Number(dv) + ' ' + Number(lv));
        refreshTelemetry();
      } catch (e) { if (!isFloating) showToast('增益写入失败：' + e.message, 'err'); }
    }, 180);
  }
  $('dcg').oninput = () => { $('dcgValue').textContent = Number($('dcg').value).toFixed(2) + '×'; sendGains($('dcg').value, $('lofic').value); };
  $('lofic').oninput = () => { $('loficValue').textContent = Number($('lofic').value).toFixed(2) + '×'; sendGains($('dcg').value, $('lofic').value); };
  $('resetGains').onclick = () => {
    $('dcg').value = 16; $('lofic').value = 1;
    $('dcgValue').textContent = '16.00×'; $('loficValue').textContent = '1.00×';
    sendGains(16, 1);
  };

  // Compact floating overlay bindings
  $('flCurveHdr').onclick = () => setCurve('hdr');
  $('flCurveLin').onclick = () => setCurve('linear');
  $('flExpCycle').onclick = async () => {
    const next = EXP_ORDER[(EXP_ORDER.indexOf(curExp) + 1) % EXP_ORDER.length];
    try { const d = await ctlCall('exposure', next); if (d.ok) renderCurve(d); } catch (_) {}
  };
  $('flReset').onclick = () => {
    $('flDcg').value = 16; $('flLofic').value = 1;
    $('flDcgVal').textContent = '16.0×'; $('flLoficVal').textContent = '1.00×';
    sendGains(16, 1);
  };
  if ($('flSnapF32')) {
    let f32Busy = false;
    let f32ResetTimer = null;
    $('flSnapF32').onclick = () => {
      if (f32Busy) return;
      f32Busy = true;
      clearTimeout(f32ResetTimer);
      const btn = $('flSnapF32');
      btn.className = 'fl-btn fl-f32 busy';
      btn.textContent = '◉ 抓拍写入中…';
      // Yield 25ms so WebView repaints the busy state before the sync LocalSocket bridge call
      setTimeout(async () => {
        try {
          const d = await ctlCall('floatdng', 'snap');
          if (!d.ok) throw new Error(d.error || '抓拍失败');
          btn.className = 'fl-btn fl-f32 ok';
          btn.textContent = '✓ 已存 ' + (d.sizeMB || '48') + 'MB';
        } catch (e) {
          btn.className = 'fl-btn fl-f32 err';
          btn.textContent = String(e.message || '').includes('Camera 9') ? '✕ 请先开 Camera 9' : '✕ 抓拍失败';
        } finally {
          f32Busy = false;
          f32ResetTimer = setTimeout(() => {
            btn.className = 'fl-btn fl-f32';
            btn.textContent = '◉ 32-bit 无损抓拍';
          }, 2600);
        }
      }, 25);
    };
  }
  $('flDcg').oninput = () => { $('flDcgVal').textContent = Number($('flDcg').value).toFixed(1) + '×'; sendGains($('flDcg').value, $('flLofic').value); };
  $('flLofic').oninput = () => { $('flLoficVal').textContent = Number($('flLofic').value).toFixed(2) + '×'; sendGains($('flDcg').value, $('flLofic').value); };

  // AndroidControl overlay status & lifecycle hooks
  window.x17OverlayStatus = st => {
    if (!st || typeof st.message !== 'string') return;
    if ($('overlayStatusText')) $('overlayStatusText').textContent = st.message;
  };
  window.x17SetSuspended = v => { suspended = Boolean(v); clearTimeout(pollTimer); if (!suspended) { refreshAll(); schedulePoll(); } };
  if ($('apkOpenOverlay')) {
    $('apkOpenOverlay').onclick = () => {
      if (hasApk() && typeof window.AndroidControl.overlay === 'function') {
        try { window.AndroidControl.overlay(); showToast('已请求开启悬浮窗', 'ok'); }
        catch (e) { showToast('开启悬浮窗失败：' + e.message, 'err'); }
      }
    };
  }
  if (hasApk() && typeof window.AndroidControl.overlayStatus === 'function') {
    try { window.x17OverlayStatus(parseLastJson(window.AndroidControl.overlayStatus())); } catch (_) {}
  }

  if ($('floatDngSnap')) {
    $('floatDngSnap').onclick = async () => {
      $('floatDngSnap').disabled = true;
      $('floatDngState').textContent = '正在等待 Camera 9 下一帧并写入 32-bit 浮点 DNG…';
      try {
        const out = await exec('sh ' + MOD + '/float-dng.sh snap', 15000);
        const d = parseLastJson(out);
        if (!d.ok) throw new Error(d.error || '抓拍失败');
        const ev = d.meta && d.meta.baselineEv ? (' · +' + Number(d.meta.baselineEv).toFixed(2) + ' EV 余量') : '';
        $('floatDngState').textContent = '已保存：' + d.path + '（' + d.sizeMB + ' MB' + ev + '）';
        showToast('32-bit 纯无损 DNG 已保存到相册目录！', 'ok');
        refreshFloatDng();
      } catch (e) {
        $('floatDngState').textContent = '抓拍失败：' + e.message;
        showToast(e.message, 'err');
      } finally {
        $('floatDngSnap').disabled = false;
      }
    };
  }
  if ($('floatDngArm')) {
    $('floatDngArm').onclick = async () => {
      $('floatDngArm').disabled = true;
      try {
        const out = await exec('sh ' + MOD + '/float-dng.sh arm 5', 8000);
        const d = parseLastJson(out);
        if (!d.ok) throw new Error(d.error || '定时启动失败');
        $('floatDngState').textContent = '已启动 5 秒延时抓拍！请立刻切回 MotionCam Camera 9 对准画面…';
        showToast('已启动 5 秒延时抓拍，请立刻切回相机！', 'ok');
        setTimeout(() => { refreshFloatDng(); }, 8500);
      } catch (e) {
        showToast('启动失败：' + e.message, 'err');
      } finally {
        setTimeout(() => { $('floatDngArm').disabled = false; }, 6000);
      }
    };
  }

  $('runDiag').onclick = async () => {
    $('diagnosticText').hidden = false; $('diagnosticText').textContent = '正在采集诊断信息…';
    try { $('diagnosticText').textContent = await exec('sh ' + MOD + '/diagnostics.sh', 25000); }
    catch (e) { $('diagnosticText').textContent = '诊断失败：' + e.message; }
  };
  $('exportMeta').onclick = async () => {
    $('diagnosticText').hidden = false; $('diagnosticText').textContent = '正在导出到 Download…';
    try { $('diagnosticText').textContent = await exec('sh ' + MOD + '/metadata-test.sh export', 25000); }
    catch (e) { $('diagnosticText').textContent = '导出失败：' + e.message; }
  };
  $('openOverlay').onclick = async () => {
    $('openOverlay').disabled = true;
    showToast('正在准备并打开悬浮窗…');
    try {
      await exec('sh ' + MOD + '/controller-app.sh install', 45000);
      await exec('sh ' + MOD + '/controller-app.sh open', 15000);
      showToast('悬浮窗已打开（首次使用请允许悬浮窗权限）', 'ok');
    } catch (e) {
      showToast('悬浮窗打开失败：' + e.message, 'err');
    } finally {
      $('openOverlay').disabled = false;
    }
  };

  function schedulePoll() {
    clearTimeout(pollTimer);
    if (!document.hidden && !switching) {
      pollTimer = setTimeout(async () => {
        await Promise.allSettled([refreshCurve(), refreshTelemetry()]);
        schedulePoll();
      }, 8000);
    }
  }
  document.addEventListener('visibilitychange', () => {
    clearTimeout(pollTimer);
    if (!document.hidden) { refreshAll(); schedulePoll(); }
  });

  if (!hasKsu() && !hasApk()) {
    $('modePill').className = 'pill warn'; $('modePill').textContent = '离线预览';
    $('modeDetail').textContent = '未检测到 KernelSU / APatch WebUI 桥接，请从模块管理器中打开。';
  } else {
    refreshAll().then(schedulePoll);
  }
})();
