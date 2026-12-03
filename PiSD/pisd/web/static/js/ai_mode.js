(() => {
  const initial = JSON.parse(document.getElementById('aiModeInitialStatus')?.textContent || '{}');
  const els = {};
  const ids = [
    'aiGlobalCode', 'aiRunMode', 'aiModelReady', 'aiWorkflowSettingsOpen', 'aiWorkflowSettingsPopup', 'aiWorkflowSettingsClose', 'aiWorkflowSettingsApply', 'aiWorkflowSettingsStatus', 'aiCameraCaptureFps', 'aiCameraCaptureFpsCurrent', 'aiLivePreviewFps', 'aiLivePreviewFpsCurrent', 'aiAiPredictionFps', 'aiAiPredictionFpsCurrent', 'aiPreviewFrame', 'aiPreviewImage', 'aiPreviewCaption', 'aiSaveSnapshot', 'aiLive', 'aiRecordToggle', 'aiRecordingState', 'aiStopCamera',
    'aiOverlayToggle', 'aiOverlayMode', 'aiOverlayCurveLabel', 'aiOverlayCar', 'aiOverlaySurface', 'aiOverlayPathWide', 'aiOverlayPathGuide', 'aiOverlayPath',
    'aiOverlayEndpoint', 'aiOverlayStartPoint', 'aiOverlayThrottleFill', 'aiOverlaySteeringFill', 'aiOverlayThrottleValue', 'aiOverlaySteeringValue',
    'aiOverlayRawSteering', 'aiOverlayRawThrottle', 'aiOverlayLeftValue', 'aiOverlayRightValue',
    'aiRefreshModels', 'aiModelSelect', 'aiLoadModel', 'aiPredictOnce', 'aiDeleteModel', 'aiModelUploadFile', 'aiModelManifestFile', 'aiModelProvenance', 'aiUploadModel', 'aiUploadHint', 'aiSelectedModel', 'aiBackend', 'aiInputShape', 'aiOutputNames', 'aiPiTrainerCompatible', 'aiRuntimeSupport', 'aiRuntimeHelp', 'aiRuntimeHelpCommands', 'aiLoadError', 'aiModelsDir',
    'aiEnableMotor', 'aiOutputMode', 'aiMaxThrottle', 'aiMaxThrottleOut', 'aiMaxSteering', 'aiMaxSteeringOut',
    'aiFixedThrottle', 'aiFixedThrottleOut', 'aiUpdateHz', 'aiUpdateHzOut', 'aiSteerSmooth', 'aiSteerSmoothOut', 'aiThrottleSmooth',
    'aiThrottleSmoothOut', 'aiSaveConfig', 'aiLimiterTab', 'aiCorrectionTab', 'aiManualDriveTab', 'aiAssistTab', 'aiLimiterPane', 'aiCorrectionPane', 'aiManualDrivePane', 'aiAssistPane', 'aiManualMix', 'aiManualMixOut',
    'aiCorrectionPad', 'aiCorrectionKnob', 'aiCorrectionStatus', 'aiManualSteeringOut', 'aiManualThrottleOut', 'aiManualMixReadout',
    'aiManualDriveSpeed', 'aiManualDriveSpeedOut', 'aiManualDrivePad', 'aiManualDriveKnob', 'aiManualDriveStatus', 'aiManualDriveSteeringOut', 'aiManualDriveThrottleOut', 'aiManualDriveStop', 'aiAssistMix', 'aiAssistMixOut', 'aiAssistMixReadout', 'aiAssistPad', 'aiAssistKnob', 'aiAssistStatus', 'aiAssistManualSteeringOut', 'aiAssistModelSteeringOut', 'aiAssistOutputSteeringOut', 'aiAssistThrottleOut', 'aiAssistStop',
    'aiStartPreview', 'aiStartDrive', 'aiStop', 'aiSafetyRearm', 'aiStopAll', 'v17AIPrimaryAction', 'aiRawSteering', 'aiRawThrottle', 'aiMixedSteering', 'aiMixedThrottle',
    'aiSafeSteering', 'aiSafeThrottle', 'aiManualCorrectionState', 'aiLeftMotor', 'aiRightMotor', 'aiInferenceMs', 'aiLoopHz', 'aiDriveOutputState', 'aiFrameSeq', 'aiRefreshStatus', 'aiRefreshErrors', 'aiLog', 'aiLastErrorLog'
  ];
  ids.forEach((id) => { els[id] = document.getElementById(id); });

  const IDLE_PREVIEW_SRC = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1280 720'%3E%3Crect width='1280' height='720' fill='%23020617'/%3E%3Ctext x='640' y='340' fill='%2394a3b8' font-family='Arial,sans-serif' font-size='42' text-anchor='middle'%3EAI preview idle%3C/text%3E%3Ctext x='640' y='398' fill='%2364748b' font-family='Arial,sans-serif' font-size='26' text-anchor='middle'%3EStart live, then run AI preview%3C/text%3E%3C/svg%3E".replace('Start live, then run AI preview', document.body.dataset.pisdV17 === 'ai' ? 'Connecting camera' : 'Start live, then run AI preview');
  const AI_OVERLAY_SETTINGS = {
    path_length_scale: 1.0,
    // PiSD_0_5_9: mirror Manual Drive's road-edge overlay guide.
    curve_strength: 3.35,
    opacity: 0.94,
    path_width_scale: 0.34,
    turn_rate_visual_scale: 2.2,
  };
  const DEFAULT_MOTOR_SETTINGS = {
    steering_mode: 'turn_rate',
    steer_mix: 1.0,
    min_inside_speed: 0.0,
    allow_pivot_turn: false,
  };
  const DEFAULT_MANUAL_DRIVE_SETTINGS = {
    speed: 0.80,
    max_speed_limit: 1.0,
  };

  let statusTimer = null;
  let statusPollInFlight = false;
  let aiRunning = false;
  let v17AIActionPending = null;
  let unifiedModeEpoch=0;
  let unifiedStopEpoch=0;
  let unifiedModeBusy=false;
  const unifiedModeNames=new Set(["steering_and_throttle","steering_manual_throttle","steering_only"]);
  const unified=document.body.dataset.v17Unified==="true";
  let recordingRunning = Boolean(initial.recording?.running);
  let confirmedRecording = null;
  const recordingGate = window.PiSDRecordingReader.createRecordingGate();
  const v17Capture = document.body.dataset.pisdV17 === 'ai' ?
    window.PiSDRecordingReader.createV17CaptureHUD({record: els.aiRecordToggle, snapshot: els.aiSaveSnapshot, indicator: els.aiRecordingState}) : null;
  let overlayEnabled = true;
  let lastAIStatus = initial.ai_mode || {};
  // R32: backend status, not page selection, governs the indicated motor owner.
  let lastReadinessStatus = initial;
  let readinessPollBusy = false;
  let readinessOffline = false;
  let lastReadinessPollAt = -Infinity;
  // Match the established idle observation cadence only when a positively
  // observed neutral, inactive runtime is not engaged in another workflow.
  // Unknown, armed, active, recording, prediction and recovery retain fast
  // observations. This does not control motor leases, inference or STOP.
  function v17ReadinessPeriod(status, offline, interactive) {
    const ai=status?.ai_mode||status?.ai, motor=status?.motor;
    const idle=!offline&&!interactive&&status?.safety?.latched===false&&
      ai?.running===false&&ai?.drive_output_enabled===false&&ai?.camera_frame_fault_latched!==true&&
      motor?.manual_lease_active===false&&status?.recording?.running===false&&
      status?.camera?.running===true&&Number(status.camera.frame_seq)>0&&
      ["last_left","last_right","last_intended_left","last_intended_right"].every(k=>typeof motor[k]==="number"&&motor[k]===0);
    return idle?1400:500;
  }
  function tickUnifiedReadiness() {
    const transition=document.body.dataset.pisdV17Transition;
    const interactive=Boolean(els.aiEnableMotor?.checked||manualDriveDragging||
      manualDriveKeyboardThrottle||manualDriveKeyboardSteering||recordingRunning||
      window.PiSDV17ManualPrediction?.isActive()||window.PiSDV17ManualPrediction?.hasPending()||
      document.body.dataset.v17AIOutputOpen==="true"||
      ["locked","pending","failed"].includes(transition));
    if(performance.now()-lastReadinessPollAt>=v17ReadinessPeriod(lastReadinessStatus,readinessOffline,interactive))
      void pollOperatingReadiness();
  }
  function renderOperatingReadiness(status = lastReadinessStatus, offline = readinessOffline) {
    readinessOffline = offline;
    lastReadinessStatus = status || lastReadinessStatus;
    window.PiSDV17ManualPrediction?.observe(status, offline);
    window.PiSDV17DrivingModes?.observe(status, offline);
    window.PiSDV17ManualThrottle?.observe(status, offline);
    window.PiSDV17CapturePlacement?.observeMotor(status, offline);
    window.PiSDV17AIDualGuide?.observe(status, offline);
    const readiness = window.PiSDOperatingReadiness.projectReadiness(status, {
      screen: 'ai',
      confirmed: Boolean(els.aiEnableMotor?.checked),
      actionAuthorization: Boolean(window.PiSDV17DriveAuthority),
      selectedPanel: outputPanelMode,
      selectedModel: els.aiModelSelect?.value || '',
      offline
    });
    for (const [key, id] of Object.entries({
      runtime: 'aiRuntimeMode',
      camera: 'aiReadyCamera', model: 'aiReadyModel', source: 'aiReadySource',
      motor: 'aiReadyMotor', reason: 'aiReadyReason'
    })) {
      const element = document.getElementById(id);
      if (!element) continue;
      if (element.textContent !== readiness[key].text) element.textContent = readiness[key].text;
      if (element.dataset.tone !== readiness[key].tone) element.dataset.tone = readiness[key].tone;
      if(unified&&key==='reason'){
        // The header is for exceptions, not readiness instructions or
        // normal virtual/idle/driving state. Keep the original live text
        // for assistive technology and leave Classic projection unchanged.
        const current=status?.ai_mode||status?.ai||{};
        const reason=readiness.reason;
        const critical=reason.tone==='danger'||
          reason.text==='Hardware requested; physical motor adapter unavailable.'||
          reason.text==='Motor adapter cannot be confirmed.'||
          (current.drive_output_enabled===true&&
            (status?.camera?.running!==true||!(Number(status?.camera?.frame_seq)>0)||current.model_ready!==true));
        const flag=String(critical);
        if(element.dataset.v17HeaderWarning!==flag)element.dataset.v17HeaderWarning=flag;
      }
    }
    const ai = status?.ai_mode || status?.ai || {};
    for (const [element, value] of [
      [els.aiRunMode, ai.mode || 'idle'],
      [els.aiModelReady, ai.model_ready ? 'ready' : (ai.model_loaded ? 'loaded' : 'not loaded')]
    ]) {
      const text = readiness.isVerified ? value : 'Unverified';
      if (element && element.textContent !== text) element.textContent = text;
    }
    updateV17AIControls(offline ? lastAIStatus : ai);
    const recoveryButton=document.getElementById("v17RecoverActuator");
    if(recoveryButton){
      const recovery=status?.isolated_actuator_recovery;
      recoveryButton.hidden=recovery?.fault_latched!==true;
      recoveryButton.disabled=offline||recovery?.available!==true||unifiedModeBusy||recoveryButton.getAttribute("aria-busy")==="true";
      recoveryButton.title=recovery?.reason||"Recover at confirmed neutral; fresh driving selection required.";
    }
    window.PiSDV17DriveAuthority?.observe(status, offline);
  }
  async function pollOperatingReadiness() {
    // Active AI has a single full-status polling owner; idle uses this loop.
    if (readinessPollBusy || statusTimer || document.hidden || unifiedModeBusy) return;
    const modeEpoch=unifiedModeEpoch;
    lastReadinessPollAt=performance.now();
    readinessPollBusy = true;
    const recordingRead = recordingGate.read();
    try {
      const data = await api('/api/ai/status');
      if(modeEpoch!==unifiedModeEpoch||unifiedModeBusy)return;
      if (data?.ok !== true || !data.ai || !data.safety) throw new Error('AI readiness status unavailable');
      lastReadinessStatus = { ...data, ai_mode: data.ai };
      renderOperatingReadiness(lastReadinessStatus, false);
      if (recordingGate.accept(recordingRead)) renderRecording(data.recording);
    } catch (error) {
      if(modeEpoch!==unifiedModeEpoch||unifiedModeBusy)return;
      renderOperatingReadiness(lastReadinessStatus, true);
      if (recordingGate.accept(recordingRead)) v17Capture?.unverified();
    } finally {
      readinessPollBusy = false;
    }
  }
  let aiMotorEnableInitialised = false;
  let latestMotorSettings = { ...DEFAULT_MOTOR_SETTINGS };
  const correctionDestination = document.body.dataset.pisdV17 !== 'ai' && window.location.hash === '#aiCorrectionTab';
  let correctionDestinationActive = correctionDestination;
  let outputPanelMode = correctionDestination ? 'correction' : 'manual';
  let correctionPanelActive = outputPanelMode === 'correction';
  let correctionDragging = false;
  let correctionSteering = 0;
  let correctionThrottle = 0;
  let correctionLastSentAt = 0;
  let correctionKeyboardSteering = 0;
  let correctionKeyboardThrottle = 0;
  let correctionKeyboardLeftHeld = false;
  let correctionKeyboardRightHeld = false;
  let correctionKeyboardLoopHandle = 0;
  let correctionKeyboardLastFrameAt = 0;
  let manualDriveDragging = false;
  let manualDrivePointerId = null;
  let manualDriveSteering = 0;
  let manualDriveThrottle = 0;
  let manualDriveLastSentAt = 0;
  let manualDriveKeyboardSteering = 0;
  let manualDriveKeyboardThrottle = 0;
  let manualDriveKeyboardLeftHeld = false;
  let manualDriveKeyboardRightHeld = false;
  let manualDriveKeyboardLoopHandle = 0;
  let manualDriveKeyboardLastFrameAt = 0;
  let assistDragging = false;
  let assistManualSteering = 0;
  let assistManualThrottle = 0;
  let assistLastSentAt = 0;
  let assistKeyboardSteering = 0;
  let assistKeyboardThrottle = 0;
  let assistKeyboardLeftHeld = false;
  let assistKeyboardRightHeld = false;
  let assistKeyboardLoopHandle = 0;
  let assistKeyboardLastFrameAt = 0;
  let configAutoSaveTimer = 0;
  let manualDriveSettingsSaveTimer = 0;
  let configAutoSaveInFlight = false;
  let configAutoSaveQueued = false;
  let configEditVersion = 0;
  const configDirtyFields = new Set();
  const CORRECTION_SEND_INTERVAL_MS = 90;
  const KEYBOARD_THROTTLE_STEP = 0.05;
  const KEYBOARD_STEERING_FULL_SCALE_MS = 800;
  const AI_CONFIG_FIELD_IDS = [
    'aiOutputMode', 'aiMaxThrottle', 'aiMaxSteering', 'aiFixedThrottle',
    'aiUpdateHz', 'aiSteerSmooth', 'aiThrottleSmooth', 'aiManualMix', 'aiAssistMix',
  ];

  function clamp(value, min = -1, max = 1, fallback = 0) {
    const n = Number(value);
    if (!Number.isFinite(n)) return fallback;
    return Math.min(max, Math.max(min, n));
  }

  function normaliseMotorOverlaySettings(raw = {}) {
    const source = raw && typeof raw === 'object' ? raw : {};
    const mode = String(source.steering_mode || DEFAULT_MOTOR_SETTINGS.steering_mode).trim().toLowerCase();
    const allowPivot = typeof source.allow_pivot_turn === 'string'
      ? ['true', '1', 'yes', 'on'].includes(source.allow_pivot_turn.trim().toLowerCase())
      : Boolean(source.allow_pivot_turn ?? DEFAULT_MOTOR_SETTINGS.allow_pivot_turn);
    return {
      steering_mode: mode === 'arcade_mix' ? 'arcade_mix' : 'turn_rate',
      steer_mix: clamp(source.steer_mix, 0, 2, DEFAULT_MOTOR_SETTINGS.steer_mix),
      min_inside_speed: clamp(source.min_inside_speed, 0, 0.99, DEFAULT_MOTOR_SETTINGS.min_inside_speed),
      allow_pivot_turn: allowPivot,
    };
  }

  function updateOverlayMotorSettings(motor = {}) {
    latestMotorSettings = normaliseMotorOverlaySettings({ ...latestMotorSettings, ...(motor || {}) });
  }

  function fmt(value, digits = 2) {
    const n = Number(value);
    return Number.isFinite(n) ? n.toFixed(digits) : '-';
  }

  function formatSigned(value, digits = 2) {
    const n = clamp(value, -999, 999, 0);
    return `${n >= 0 ? '+' : ''}${n.toFixed(digits)}`;
  }

  function log(message, payload) {
    const time = new Date().toLocaleTimeString();
    const body = payload ? `${message}\n${JSON.stringify(payload, null, 2)}` : message;
    if (els.aiLog) els.aiLog.textContent = '[' + time + '] ' + body;
    // Only a validated server ID/operation/status enters the expandable UI.
    document.getElementById('aiTraceDetails')?.remove();
    const id = String(payload?.correlation_id || '');
    if (els.aiLog?.parentNode && /^[0-9a-f]{16}$/.test(id)) {
      const details = document.createElement('details');
      details.id = 'aiTraceDetails';
      const summary = document.createElement('summary');
      summary.textContent = 'Error details';
      const trace = document.createElement('span');
      const operation = String(payload?.operation || '');
      const safeOperation = /^[a-zA-Z0-9_.-]{1,64}$/.test(operation) ? operation : 'unknown';
      const code = String(payload?.code || '');
      trace.textContent = ' Ref ' + id + ' · ' + safeOperation +
        ' · HTTP ' + Number(payload?.status || 0) +
        (/^[A-Z0-9_-]{1,48}$/.test(code) ? ' · ' + code : '');
      details.appendChild(summary);
      details.appendChild(trace);
      els.aiLog.parentNode.insertBefore(details, els.aiLog.nextSibling);
    }
  }


  function flattenErrorGroups(errors = {}) {
    const rows = [];
    Object.entries(errors || {}).forEach(([component, history]) => {
      (Array.isArray(history) ? history : []).forEach((item) => {
        rows.push({ component, ...(item || {}) });
      });
    });
    rows.sort((a, b) => String(b.timestamp_utc || '').localeCompare(String(a.timestamp_utc || '')));
    return rows;
  }

  function renderLastErrorLog(errors = {}) {
    if (!els.aiLastErrorLog) return;
    const rows = flattenErrorGroups(errors).slice(0, 12);
    if (!rows.length) {
      els.aiLastErrorLog.dataset.state = 'ok';
      els.aiLastErrorLog.textContent = 'No recent errors.';
      return;
    }
    els.aiLastErrorLog.dataset.state = 'error';
    els.aiLastErrorLog.textContent = rows.map((item) => {
      const at = item.timestamp_utc || 'time n/a';
      const sev = item.severity || 'error';
      const code = item.code || 'PISD-ERR';
      const message = item.message || '';
      return `[${at}] ${item.component || 'app'} ${sev} ${code}\n${message}`;
    }).join('\n\n');
  }

  async function refreshLastErrors() {
    try {
      const data = await api('/api/errors');
      renderLastErrorLog(data.errors || {});
      return data.errors || {};
    } catch (err) {
      renderLastErrorLog({ app: [{ timestamp_utc: new Date().toISOString(), severity: 'error', code: 'PISD-API', message: err.message }] });
      log(err.message, err.payload || {});
      return {};
    }
  }

  async function api(path, options = {}) {
    const fetchOptions = {
      method: options.method || 'GET',
      headers: { 'Content-Type': 'application/json',
        ...(unified && path === '/api/ai/start' && options.body?.mode === 'drive' ? {'X-PiSD-Unified-AI':'1'} : {}) },
      body: options.body ? JSON.stringify(options.body) : undefined,
      cache: 'no-store',
      keepalive: Boolean(options.keepalive),
    };
    const response = await (window.PiSDV17Transition?.request(path, fetchOptions) ?? fetch(path, fetchOptions));
    const data = await response.json().catch(() => ({ ok: false, message: `HTTP ${response.status}` }));
    if (!response.ok || data.ok === false) {
      const traceId = String(data?.correlation_id || '');
      const traced = /^[0-9a-f]{16}$/.test(traceId);
      const message = traced
        ? 'AI request failed. Check Pi readiness and the model, then retry.'
        : (data.message || 'AI request failed. Check the Pi, then retry.');
      const safePayload = traced
        ? { ok: false, code: data.code || '', correlation_id: traceId,
            operation: data.operation || '', status: response.status }
        : data;
      throw Object.assign(new Error(message), { payload: safePayload, status: response.status });
    }
    return data;
  }

  function currentManualMixPercent() {
    const activeAssistValue = els.aiAssistMix && document.activeElement === els.aiAssistMix ? els.aiAssistMix.value : null;
    const activeCorrectionValue = els.aiManualMix && document.activeElement === els.aiManualMix ? els.aiManualMix.value : null;
    return clamp(activeAssistValue ?? activeCorrectionValue ?? els.aiAssistMix?.value ?? els.aiManualMix?.value ?? 50, 0, 100, 50);
  }

  function collectConfig() {
    return {
      output_mode: els.aiOutputMode?.value || 'steering_and_throttle',
      max_throttle: Number(els.aiMaxThrottle?.value || 0.22),
      max_steering: Number(els.aiMaxSteering?.value || 0.70),
      fixed_throttle: Number(els.aiFixedThrottle?.value || 0.16),
      update_hz: Number(els.aiUpdateHz?.value || 20),
      steering_smoothing: Number(els.aiSteerSmooth?.value || 0.35),
      throttle_smoothing: Number(els.aiThrottleSmooth?.value || 0.25),
      manual_correction_enabled: outputPanelMode === 'correction',
      manual_mix_percent: currentManualMixPercent(),
      manual_correction_timeout_s: 0.75,
    };
  }

  function shouldKeepLocalConfigValue(id, force = false) {
    if (force) return false;
    const element = els[id];
    return Boolean(configDirtyFields.has(id) || (element && document.activeElement === element));
  }

  function markConfigDirty(id) {
    if (id) {
      configDirtyFields.add(id);
      configEditVersion += 1;
    }
  }

  function clearConfigDirty() {
    configDirtyFields.clear();
  }

  function setRange(id, outputId, value, digits = 2, options = {}) {
    if (shouldKeepLocalConfigValue(id, Boolean(options.force))) return;
    if (els[id]) els[id].value = String(value);
    if (els[outputId]) els[outputId].textContent = fmt(value, digits);
  }

  function setPercentRange(id, outputId, value, options = {}) {
    const percent = clamp(value, 0, 100, 50);
    if (!shouldKeepLocalConfigValue(id, Boolean(options.force))) {
      if (els[id]) els[id].value = String(percent);
      if (els[outputId]) els[outputId].textContent = `${Math.round(percent)}%`;
    }
    if (els.aiManualMixReadout) els.aiManualMixReadout.textContent = `${Math.round(percent)}%`;
    if (els.aiAssistMixOut) els.aiAssistMixOut.textContent = `${Math.round(percent)}%`;
    if (els.aiAssistMixReadout) els.aiAssistMixReadout.textContent = `${Math.round(percent)}%`;
    if (els.aiAssistMix && !shouldKeepLocalConfigValue('aiAssistMix', Boolean(options.force)) && document.activeElement !== els.aiAssistMix) {
      els.aiAssistMix.value = String(percent);
    }
  }

  function renderConfig(config = {}, options = {}) {
    const force = Boolean(options.force);
    if (els.aiOutputMode && !shouldKeepLocalConfigValue('aiOutputMode', force)) els.aiOutputMode.value = config.output_mode || 'steering_and_throttle';
    // PiSD_0_5_12: never restore motor output enable from saved config; it is session-only.
    // Only clear it during initial render so Save/Refresh does not unexpectedly uncheck
    // the live checkbox immediately before Start AI Drive reads it.
    if (els.aiEnableMotor && !aiMotorEnableInitialised) {
      els.aiEnableMotor.checked = false;
      aiMotorEnableInitialised = true;
    }
    setRange('aiMaxThrottle', 'aiMaxThrottleOut', config.max_throttle ?? 0.22, 2, { force });
    setRange('aiMaxSteering', 'aiMaxSteeringOut', config.max_steering ?? 0.70, 2, { force });
    setRange('aiFixedThrottle', 'aiFixedThrottleOut', config.fixed_throttle ?? 0.16, 2, { force });
    setRange('aiUpdateHz', 'aiUpdateHzOut', config.update_hz ?? 20, 0, { force });
    setRange('aiSteerSmooth', 'aiSteerSmoothOut', config.steering_smoothing ?? 0.35, 2, { force });
    setRange('aiThrottleSmooth', 'aiThrottleSmoothOut', config.throttle_smoothing ?? 0.25, 2, { force });
    setPercentRange('aiManualMix', 'aiManualMixOut', config.manual_mix_percent ?? 50, { force });
    if (!['manual', 'assist'].includes(outputPanelMode)) {
      if (correctionDestinationActive) {
        // Honor the explicit Settings deep link during refreshes, even when
        // the saved correction preference is disabled. A user-selected tab
        // clears this route override.
        setOutputPanel('correction', false);
      } else {
        setOutputPanel(Boolean(config.manual_correction_enabled) ? 'correction' : 'limiter', false);
      }
    }
  }

  function setSignedFill(element, value) {
    if (!element) return;
    const number = clamp(value, -1, 1, 0);
    element.style.left = number < 0 ? `${50 + (number * 50)}%` : '50%';
    element.style.width = `${Math.abs(number) * 50}%`;
  }

  function driveModeText(throttle, steering) {
    const throttleAbs = Math.abs(throttle);
    const steeringAbs = Math.abs(steering);
    if (throttleAbs < 0.02 && steeringAbs < 0.02) return 'STOPPED';
    const direction = throttle < -0.02 ? 'AI REV' : throttle > 0.02 ? 'AI FWD' : 'AI TURN';
    if (steeringAbs < 0.08) return direction;
    return `${direction} ${steering < 0 ? 'LEFT' : 'RIGHT'}`;
  }

  function curveLabelText(throttle, steering, ai = lastAIStatus) {
    const throttleAbs = Math.abs(throttle);
    const steeringAbs = Math.abs(steering);
    const source = ai.running ? (ai.mode === 'drive' ? 'drive' : 'preview') : ai.model_ready ? 'ready' : 'model not loaded';
    if (throttleAbs < 0.02 && steeringAbs < 0.02) return `${source} · hold`;
    if (steeringAbs < 0.06) return `${source} · straight`;
    const tightness = steeringAbs > 0.72 ? 'tight' : steeringAbs > 0.38 ? 'medium' : 'gentle';
    const turn = steering < 0 ? 'left' : 'right';
    return `${source} · ${tightness} ${turn}`;
  }

  const overlayGeometry = window.PiSDOverlayGeometry || null;

  function pointsToPath(points) {
    return overlayGeometry?.pointsToPath(points) || '';
  }

  function pointsToPolygonPath(leftPoints, rightPoints) {
    return overlayGeometry?.pointsToPolygonPath(leftPoints, rightPoints) || '';
  }

  function roadBoundaryPath(points) {
    return overlayGeometry?.roadBoundaryPath(points) || pointsToPath(points);
  }

  function roadGuideGeometry(throttle, steering) {
    if (!overlayGeometry?.roadGuideGeometry) {
      const movingReverse = Number(throttle) < -0.02;
      const fallbackLeft = [{ x: 32, y: 96 }, { x: 44, y: 31 }];
      const fallbackRight = [{ x: 68, y: 96 }, { x: 56, y: 31 }];
      const fallbackCenter = [{ x: 50, y: 96 }, { x: 50, y: 31 }];
      return {
        leftPath: roadBoundaryPath(fallbackLeft),
        rightPath: roadBoundaryPath(fallbackRight),
        centerPath: pointsToPath(fallbackCenter),
        surfacePath: pointsToPolygonPath(fallbackLeft, fallbackRight),
        start: fallbackCenter[0],
        end: fallbackCenter[fallbackCenter.length - 1],
        curve: 0,
        movingReverse,
        speed: Math.max(0, clamp(throttle, -1, 1, 0)),
      };
    }
    return overlayGeometry.roadGuideGeometry({
      throttle,
      steering,
      settings: AI_OVERLAY_SETTINGS,
      defaults: AI_OVERLAY_SETTINGS,
      motorSettings: latestMotorSettings,
    });
  }

  function drawAIPath(throttle, steering) {
    if (!els.aiOverlayPath) return;
    const safeThrottle = clamp(throttle, -1, 1, 0);
    const safeSteering = clamp(steering, -1, 1, 0);
    const steeringAbs = Math.abs(safeSteering);
    const movingForward = safeThrottle >= 0.02;
    const movingReverse = safeThrottle < -0.02;
    const { leftPath, rightPath, centerPath, surfacePath, start, end, curve, speed, turnIntent, steeringMode } = roadGuideGeometry(safeThrottle, safeSteering);
    const opacity = movingReverse ? '0' : (movingForward || steeringAbs >= 0.02 ? String(AI_OVERLAY_SETTINGS.opacity) : String(Math.max(0.12, AI_OVERLAY_SETTINGS.opacity * 0.26)));
    const widthScale = AI_OVERLAY_SETTINGS.path_width_scale;
    if (els.aiOverlaySurface) {
      els.aiOverlaySurface.setAttribute('d', surfacePath);
      els.aiOverlaySurface.style.opacity = movingReverse ? '0' : (movingForward ? String(Math.max(0.16, AI_OVERLAY_SETTINGS.opacity * 0.36)) : String(Math.max(0.04, AI_OVERLAY_SETTINGS.opacity * 0.10)));
    }
    if (els.aiOverlayPathWide) {
      els.aiOverlayPathWide.setAttribute('d', leftPath);
      els.aiOverlayPathWide.style.opacity = opacity;
      els.aiOverlayPathWide.style.strokeDasharray = 'none';
      els.aiOverlayPathWide.style.strokeWidth = String(2.25 * widthScale);
    }
    if (els.aiOverlayPathGuide) {
      els.aiOverlayPathGuide.setAttribute('d', rightPath);
      els.aiOverlayPathGuide.style.opacity = opacity;
      els.aiOverlayPathGuide.style.strokeDasharray = 'none';
      els.aiOverlayPathGuide.style.strokeWidth = String(2.25 * widthScale);
    }
    if (els.aiOverlayPath) {
      els.aiOverlayPath.setAttribute('d', centerPath);
      els.aiOverlayPath.style.opacity = movingReverse ? '0' : (movingForward ? String(Math.max(0.18, AI_OVERLAY_SETTINGS.opacity * 0.34)) : String(Math.max(0.08, AI_OVERLAY_SETTINGS.opacity * 0.16)));
      els.aiOverlayPath.style.strokeDasharray = movingForward ? 'none' : '6 8';
      els.aiOverlayPath.style.strokeWidth = String((1.15 + speed * 0.38) * widthScale);
    }
    if (els.aiOverlayStartPoint) {
      els.aiOverlayStartPoint.setAttribute('cx', start.x.toFixed(2));
      els.aiOverlayStartPoint.setAttribute('cy', start.y.toFixed(2));
      els.aiOverlayStartPoint.style.opacity = movingReverse ? '0' : (els.aiOverlayPath?.style.opacity || opacity);
    }
    if (els.aiOverlayEndpoint) {
      els.aiOverlayEndpoint.setAttribute('cx', end.x.toFixed(2));
      els.aiOverlayEndpoint.setAttribute('cy', end.y.toFixed(2));
      els.aiOverlayEndpoint.style.opacity = movingReverse ? '0' : (els.aiOverlayPath?.style.opacity || opacity);
    }
    if (els.aiOverlayCurveLabel) {
      if (movingReverse) {
        els.aiOverlayCurveLabel.textContent = `${curveLabelText(safeThrottle, safeSteering)} · reverse guide hidden`;
      } else {
        const curveText = Math.abs(curve) < 0.08 ? 'trapezium' : `road curve ${Math.abs(curve).toFixed(2)}`;
        const modeText = steeringMode === 'arcade_mix' ? 'arcade overlay' : `turn ${Math.abs(Number(turnIntent || 0)).toFixed(2)}`;
        els.aiOverlayCurveLabel.textContent = `${curveLabelText(safeThrottle, safeSteering)} · ${modeText} · ${curveText}`;
      }
    }
    if (els.aiPreviewFrame) {
      els.aiPreviewFrame.dataset.overlayMotion = movingForward ? 'forward' : (movingReverse ? 'reverse' : 'stopped');
    }
  }

  function setOverlayEnabled(enabled) {
    overlayEnabled = Boolean(enabled);
    if (els.aiPreviewFrame) els.aiPreviewFrame.classList.toggle('mdrv-overlay-enabled', overlayEnabled);
    if (els.aiOverlayToggle) {
      const label = els.aiOverlayToggle.querySelector?.('[data-v17-guide-label]') || els.aiOverlayToggle;
      label.textContent = (document.body.dataset.pisdV17 === 'ai' ? 'Actual guide: ' : 'Overlay: ') + (overlayEnabled ? 'On' : 'Off');
      els.aiOverlayToggle.setAttribute('aria-pressed', overlayEnabled ? 'true' : 'false');
      els.aiOverlayToggle.dataset.state = overlayEnabled ? 'on' : 'off';
    }
  }

  function updateAIOverlay(ai = lastAIStatus) {
    const raw = ai.last_raw_prediction || {};
    const mixed = ai.last_corrected_command || ai.last_mixed_command || {};
    const safe = ai.last_safe_command || {};
    const manual = ai.manual_correction || {};
    const motor = ai.last_motor_output || {};
    const steering = clamp(safe.steering ?? 0, -1, 1, 0);
    const throttle = clamp(safe.throttle ?? 0, -1, 1, 0);
    const rawSteering = clamp(raw.steering ?? 0, -1, 1, 0);
    const rawThrottle = clamp(raw.throttle ?? 0, -1, 1, 0);
    const left = clamp(motor.left_intended ?? motor.intended_left ?? motor.last_intended_left ?? motor.left ?? 0, -1, 1, 0);
    const right = clamp(motor.right_intended ?? motor.intended_right ?? motor.last_intended_right ?? motor.right ?? 0, -1, 1, 0);
    const source = ai.running ? (ai.mode === 'drive' ? 'ai-drive' : 'ai-preview') : (ai.model_ready ? 'ai-ready' : 'ai-stopped');
    if (els.aiPreviewFrame) els.aiPreviewFrame.dataset.overlaySource = source;
    if (els.aiOverlayMode) els.aiOverlayMode.textContent = driveModeText(throttle, steering);
    if (els.aiOverlayThrottleValue) els.aiOverlayThrottleValue.textContent = formatSigned(throttle);
    if (els.aiOverlaySteeringValue) els.aiOverlaySteeringValue.textContent = formatSigned(steering);
    if (els.aiOverlayRawSteering) els.aiOverlayRawSteering.textContent = formatSigned(rawSteering);
    if (els.aiOverlayRawThrottle) els.aiOverlayRawThrottle.textContent = formatSigned(rawThrottle);
    if (els.aiOverlayLeftValue) els.aiOverlayLeftValue.textContent = formatSigned(left);
    if (els.aiOverlayRightValue) els.aiOverlayRightValue.textContent = formatSigned(right);
    setSignedFill(els.aiOverlayThrottleFill, throttle);
    setSignedFill(els.aiOverlaySteeringFill, steering);
    // Classic retains its safe-command preview. In V17, the shared shell
    // draws independent confirmed motor and raw prediction guides instead.
    if (document.body.dataset.pisdV17 !== 'ai') drawAIPath(throttle, steering);
  }

  function renderAI(ai = {}, options = {}) {
    lastAIStatus = ai || {};
    aiRunning = Boolean(ai.running);
    updateV17AIControls(ai);
    const raw = ai.last_raw_prediction || {};
    const mixed = ai.last_corrected_command || ai.last_mixed_command || {};
    const safe = ai.last_safe_command || {};
    const manual = ai.manual_correction || {};
    const motor = ai.last_motor_output || {};
    if (els.aiRunMode) els.aiRunMode.textContent = ai.mode || 'idle';
    if (els.aiModelReady) els.aiModelReady.textContent = ai.model_ready ? 'ready' : (ai.model_loaded ? 'loaded' : 'not loaded');
    if (els.aiSelectedModel) els.aiSelectedModel.textContent = ai.model_id || 'none';
    if (els.aiModelProvenance) {
      const manifest = ai.model_loaded ? ai.model_manifest : null;
      const experiment = manifest?.experiment;
      els.aiModelProvenance.textContent = experiment
        ? `Run ${experiment.run_id} · model SHA-256 ${manifest.model_sha256} · supplied provenance (not signed)`
        : ai.model_loaded ? "Unknown — no portable experiment metadata" : "No model loaded";
    }
    if (els.aiBackend) {
      const backend = ai.backend || 'none';
      const detail = ai.backend_detail || '';
      els.aiBackend.textContent = detail && detail !== backend ? `${backend} (${detail})` : backend;
    }
    const runtime = ai.runtime_support || {};
    if (els.aiRuntimeSupport) {
      const bits = [];
      bits.push(runtime.tflite ? 'TFLite OK' : 'TFLite missing');
      bits.push(runtime.keras ? 'Keras OK' : 'Keras missing');
      els.aiRuntimeSupport.textContent = bits.join(' / ');
      els.aiRuntimeSupport.dataset.state = runtime.tflite || runtime.keras ? 'ok' : 'missing';
    }
    if (els.aiRuntimeHelp) {
      const showHelp = !runtime.tflite;
      els.aiRuntimeHelp.hidden = !showHelp;
      if (els.aiRuntimeHelpCommands) {
        const commands = Array.isArray(runtime.install_commands) && runtime.install_commands.length
          ? runtime.install_commands
          : ['cd ~/PiDrive/PiSD', 'python3 scripts/install_ai_runtime.py --runtime tflite-runtime', 'python3 scripts/check_ai_runtime.py'];
        els.aiRuntimeHelpCommands.textContent = commands.join('\n');
      }
    }
    if (els.aiLoadError) {
      const message = ai.last_error || '';
      els.aiLoadError.textContent = message || 'none';
      els.aiLoadError.dataset.state = message ? 'error' : 'ok';
    }
    if (els.aiModelsDir) els.aiModelsDir.textContent = ai.models_dir || 'models';
    const input = ai.input_size || {};
    if (els.aiInputShape) els.aiInputShape.textContent = input.width ? `${input.width} × ${input.height}` : '-';
    if (els.aiOutputNames) els.aiOutputNames.textContent = (ai.output_names || []).length ? (ai.output_names || []).join(', ') : '-';
    if (els.aiPiTrainerCompatible) els.aiPiTrainerCompatible.textContent = ai.piTrainer_export_compatible ? 'yes' : (ai.model_ready ? 'unknown' : 'not loaded');
    if (els.aiRawSteering) els.aiRawSteering.textContent = fmt(raw.steering);
    if (els.aiRawThrottle) els.aiRawThrottle.textContent = fmt(raw.throttle);
    if (els.aiMixedSteering) els.aiMixedSteering.textContent = fmt(mixed.steering ?? raw.steering);
    if (els.aiMixedThrottle) els.aiMixedThrottle.textContent = fmt(mixed.throttle ?? raw.throttle);
    if (els.aiManualCorrectionState) {
      const manualCorrectionPercent = Math.round(clamp(manual.mix_percent ?? (mixed.manual_weight ?? 0) * 100, 0, 100, 0));
      els.aiManualCorrectionState.textContent = manual.enabled
        ? `${manual.active ? 'active' : 'ready'} · ${manualCorrectionPercent}%`
        : 'off';
    }
    if (els.aiSafeSteering) els.aiSafeSteering.textContent = fmt(safe.steering);
    if (els.aiSafeThrottle) els.aiSafeThrottle.textContent = fmt(safe.throttle);
    updateAssistReadout();
    if (els.aiReverseSteeringPolicy) {
      const safety = ai.safety_layer || {};
      els.aiReverseSteeringPolicy.textContent = safety.reverse_steering_policy === 'same_sign' ? 'same sign' : (safety.reverse_steering_policy || 'same sign');
    }
    const motorLeftIntent = motor.left_intended ?? motor.intended_left ?? motor.last_intended_left ?? motor.left;
    const motorRightIntent = motor.right_intended ?? motor.intended_right ?? motor.last_intended_right ?? motor.right;
    if (els.aiLeftMotor) els.aiLeftMotor.textContent = fmt(motorLeftIntent);
    if (els.aiRightMotor) els.aiRightMotor.textContent = fmt(motorRightIntent);
    if (els.aiInferenceMs) els.aiInferenceMs.textContent = `${fmt(ai.last_inference_ms, 1)} ms`;
    if (els.aiLoopHz) els.aiLoopHz.textContent = `${fmt(ai.loop_hz, 1)} Hz`;
    if (els.aiDriveOutputState) els.aiDriveOutputState.textContent = ai.drive_output_enabled ? 'armed' : 'off';
    if (els.aiFrameSeq) els.aiFrameSeq.textContent = String(ai.last_frame_seq ?? 0);
    if (ai.settings) {
      renderConfig(ai.settings, { force: Boolean(options.forceConfig) });
      renderAIPredictionWorkflowSettings(ai.settings, { force: Boolean(options.forceConfig) });
    }
    updateAIOverlay(ai);
  }

  function renderRecording(recording = {}) {
    const incoming = recording;
    const previouslyActive=confirmedRecording?.running===true;
    const previousWriteErrors=JSON.stringify(confirmedRecording?.storage?.recent_write_errors||[]);
    recording = window.PiSDRecordingReader.retainConfirmedRecording(confirmedRecording, recording);
    if (typeof recording.running === 'boolean') confirmedRecording = recording;
    recordingRunning = recording?.running === true;
    const details = window.PiSDRecordingReader.describeRecording(recording);
    const session = document.getElementById('aiRecordingSession');
    if (session) session.textContent = details.sessionText;
    if (els.aiRecordingState) {
      els.aiRecordingState.dataset.recording = recordingRunning ? 'on' : recording?.running === false ? 'off' : 'unknown';
      els.aiRecordingState.textContent = recordingRunning ? `REC on · Frames: ${details.countText}` : recording?.running === false ? 'REC off' : 'REC unknown';
    }
    if (els.aiRecordToggle) {
      els.aiRecordToggle.textContent = recordingRunning ? 'Stop rec' : 'Record';
      els.aiRecordToggle.classList.toggle('mdrv-recording-on', recordingRunning);
    }
    v17Capture?.observe(incoming);
    if(unified && previouslyActive && incoming?.running===false &&
       incoming.last_error_code && incoming.last_error_code!=='PISD-OK-000' &&
       (incoming.finalising===true || JSON.stringify(incoming.storage?.recent_write_errors||[])!==previousWriteErrors)) {
      showRecordingNotice('Recording failed — check Files.');
    }
  }

  async function refreshStatus(modeTransaction=false) {
    const modeEpoch=unifiedModeEpoch;
    if(unifiedModeBusy&&!modeTransaction)return null;
    const recordingRead = recordingGate.read();
    try {
      const data = await api('/api/ai/status');
      if(modeEpoch!==unifiedModeEpoch||unifiedModeBusy&&!modeTransaction)return null;
      updateOverlayMotorSettings(data.motor || {});
      renderGlobalSettings(data.settings || {}, { force: false });
      renderCameraWorkflowSettings(data.camera || (data.settings || {}).camera || {});
      renderAI(data.ai || {});
      lastReadinessStatus = { ...data, ai_mode: data.ai || {} };
      renderOperatingReadiness(lastReadinessStatus, false);
      if (recordingGate.accept(recordingRead)) renderRecording(data.recording);
      if (data.errors) renderLastErrorLog(data.errors || {});
      if (els.aiGlobalCode) els.aiGlobalCode.textContent = data.code || 'PISD-OK-000';
      return data;
    } catch (err) {
      if(modeEpoch!==unifiedModeEpoch||unifiedModeBusy&&!modeTransaction)return null;
      renderOperatingReadiness(lastReadinessStatus, true);
      if (recordingGate.accept(recordingRead)) v17Capture?.unverified();
      log(err.message, err.payload || {});
      return null;
    }
  }

  async function refreshModels() {
    try {
      const data = await api('/api/ai/models');
      const models = data.models || [];
      if (els.aiModelSelect) {
        els.aiModelSelect.innerHTML = '';
        if (!models.length) {
          const opt = document.createElement('option');
          opt.value = '';
          opt.textContent = 'No models on Pi — upload .keras or .tflite';
          els.aiModelSelect.appendChild(opt);
        } else {
          models.forEach((model) => {
            const opt = document.createElement('option');
            opt.value = model.id;
            opt.textContent = `${model.id} (${Math.round((model.bytes || 0) / 1024)} KB)`;
            els.aiModelSelect.appendChild(opt);
          });
        }
      }
      log(models.length ? 'Model list refreshed.' : 'No AI models on Pi. Upload a .keras or .tflite file.', { count: models.length, supported_extensions: data.supported_extensions });
      return models;
    } catch (err) {
      log(err.message, err.payload || {});
      return [];
    }
  }

  function setWorkflowSettingsStatus(message, state = 'ready') {
    if (!els.aiWorkflowSettingsStatus) return;
    els.aiWorkflowSettingsStatus.textContent = message;
    els.aiWorkflowSettingsStatus.dataset.state = state;
  }

  function renderCameraWorkflowSettings(camera = {}, options = {}) {
    const captureFps = Math.round(clamp(camera.fps ?? camera.target_capture_fps ?? camera.target_fps ?? 30, 1, 120, 30));
    const livePreviewFps = Math.round(clamp(camera.live_preview_fps ?? camera.target_live_preview_fps ?? 20, 1, 60, 20));
    if (els.aiCameraCaptureFpsCurrent) els.aiCameraCaptureFpsCurrent.textContent = `${captureFps} FPS`;
    if (els.aiLivePreviewFpsCurrent) els.aiLivePreviewFpsCurrent.textContent = `${livePreviewFps} FPS`;
    if (els.aiCameraCaptureFps && (options.force || document.activeElement !== els.aiCameraCaptureFps)) {
      els.aiCameraCaptureFps.value = String(captureFps);
    }
    if (els.aiLivePreviewFps && (options.force || document.activeElement !== els.aiLivePreviewFps)) {
      els.aiLivePreviewFps.value = String(livePreviewFps);
    }
  }

  function renderAIPredictionWorkflowSettings(aiSettings = {}, options = {}) {
    const config = aiSettings.settings || aiSettings;
    const predictionFps = Math.round(clamp(config.update_hz ?? 20, 1, 60, 20));
    if (els.aiAiPredictionFpsCurrent) els.aiAiPredictionFpsCurrent.textContent = `${predictionFps} FPS`;
    if (els.aiAiPredictionFps && (options.force || document.activeElement !== els.aiAiPredictionFps)) {
      els.aiAiPredictionFps.value = String(predictionFps);
    }
    if (els.aiUpdateHz && (options.force || document.activeElement !== els.aiUpdateHz)) {
      els.aiUpdateHz.value = String(predictionFps);
      if (els.aiUpdateHzOut) els.aiUpdateHzOut.textContent = fmt(predictionFps, 0);
    }
  }

  function renderManualDriveGlobalSettings(manual = {}, options = {}) {
    const limit = clamp(manual.max_speed_limit ?? DEFAULT_MANUAL_DRIVE_SETTINGS.max_speed_limit, 0.1, 1.0, DEFAULT_MANUAL_DRIVE_SETTINGS.max_speed_limit);
    const speed = clamp(manual.speed ?? DEFAULT_MANUAL_DRIVE_SETTINGS.speed, 0, limit, DEFAULT_MANUAL_DRIVE_SETTINGS.speed);
    if (els.aiManualDriveSpeed) {
      els.aiManualDriveSpeed.max = String(limit);
      if (options.force || document.activeElement !== els.aiManualDriveSpeed) {
        els.aiManualDriveSpeed.value = String(speed);
      }
    }
    updateManualDriveReadout();
  }

  function renderGlobalSettings(settings = {}, options = {}) {
    if (settings.camera) renderCameraWorkflowSettings(settings.camera, options);
    if (settings.ai_mode) renderAIPredictionWorkflowSettings(settings.ai_mode, options);
    if (settings.manual_drive) renderManualDriveGlobalSettings(settings.manual_drive, options);
  }

  async function loadWorkflowCameraSettings() {
    try {
      const data = await api('/api/settings');
      renderGlobalSettings(data.settings || {}, { force: true });
      setWorkflowSettingsStatus('Global rate settings loaded.', 'ready');
      return data.settings || {};
    } catch (err) {
      setWorkflowSettingsStatus(`Load failed: ${err.message}`, 'error');
      log(err.message, err.payload || {});
      return {};
    }
  }

  async function openWorkflowSettingsPopup() {
    if (!els.aiWorkflowSettingsPopup) return;
    if (window.PiSDV17Transition) {
      if (!await window.PiSDV17Transition.pause()) return;
      // Remain disarmed for the entire settings dialog lifetime.
      if (els.aiEnableMotor) els.aiEnableMotor.disabled = true;
    }
    els.aiWorkflowSettingsPopup.hidden = false;
    document.body.classList.add('mdrv-overlay-settings-open-body');
    setWorkflowSettingsStatus('Loading global rate settings...', 'ready');
    // Focus immediately; the asynchronous readback must not steal focus later.
    els.aiCameraCaptureFps?.focus?.();
    void loadWorkflowCameraSettings();
  }

  function closeWorkflowSettingsPopup() {
    if (!els.aiWorkflowSettingsPopup) return;
    els.aiWorkflowSettingsPopup.hidden = true;
    document.body.classList.remove('mdrv-overlay-settings-open-body');
    if (window.PiSDV17Transition && els.aiEnableMotor) els.aiEnableMotor.disabled = false;
    els.aiWorkflowSettingsOpen?.focus?.();
  }

  async function applyWorkflowCameraSettings() {
    const captureFps = Math.round(clamp(els.aiCameraCaptureFps?.value, 1, 120, 30));
    const livePreviewFps = Math.round(clamp(els.aiLivePreviewFps?.value, 1, 60, 20));
    const predictionFps = Math.round(clamp(els.aiAiPredictionFps?.value, 1, 60, 20));
    if (els.aiCameraCaptureFps) els.aiCameraCaptureFps.value = String(captureFps);
    if (els.aiLivePreviewFps) els.aiLivePreviewFps.value = String(livePreviewFps);
    if (els.aiAiPredictionFps) els.aiAiPredictionFps.value = String(predictionFps);
    setWorkflowSettingsStatus('Applying global FPS settings...', 'busy');
    try {
      const data = await api('/api/settings/apply', { method: 'POST', body: { camera: { fps: captureFps, live_preview_fps: livePreviewFps }, ai_mode: { update_hz: predictionFps } } });
      renderGlobalSettings(data.settings || {}, { force: true });
      renderCameraWorkflowSettings(data.camera || (data.settings || {}).camera || {}, { force: true });
      renderAIPredictionWorkflowSettings((data.settings || {}).ai_mode || data.ai || {}, { force: true });
      setWorkflowSettingsStatus(`Saved global FPS: capture ${captureFps}, preview ${livePreviewFps}, AI ${predictionFps}`, 'ready');
      log('AI workflow global FPS settings saved.', { camera_capture_fps: captureFps, live_preview_fps: livePreviewFps, ai_prediction_fps: predictionFps, camera: data.camera || {}, settings: data.settings || {} });
      await refreshStatus();
    } catch (err) {
      setWorkflowSettingsStatus(`Save failed: ${err.message}`, 'error');
      log(err.message, err.payload || {});
    }
  }

  function enforceFullScaleThrottleRanges() {
    ['aiMaxThrottle', 'aiFixedThrottle'].forEach((id) => {
      if (!els[id]) return;
      els[id].min = '0';
      els[id].max = '1.0';
      els[id].step = '0.01';
    });
    if (els.aiUpdateHz) {
      els.aiUpdateHz.min = '1';
      els.aiUpdateHz.max = '60';
      els.aiUpdateHz.step = '1';
    }
  }

  function updateCorrectionStatus(message, state = 'ready') {
    if (!els.aiCorrectionStatus) return;
    els.aiCorrectionStatus.textContent = message;
    els.aiCorrectionStatus.dataset.state = state;
  }

  function updateCorrectionReadout() {
    if (els.aiManualSteeringOut) els.aiManualSteeringOut.textContent = formatSigned(correctionSteering);
    if (els.aiManualThrottleOut) els.aiManualThrottleOut.textContent = formatSigned(correctionThrottle);
    setPercentRange('aiManualMix', 'aiManualMixOut', els.aiManualMix?.value || 50);
  }

  function setCorrectionKnob(steering, throttle) {
    correctionSteering = clamp(steering, -1, 1, 0);
    correctionThrottle = clamp(throttle, -1, 1, 0);
    if (els.aiCorrectionKnob) {
      els.aiCorrectionKnob.style.setProperty('--knob-left', `${50 + correctionSteering * 50}%`);
      els.aiCorrectionKnob.style.setProperty('--knob-top', `${50 - correctionThrottle * 50}%`);
    }
    updateCorrectionReadout();
    return { steering: correctionSteering, throttle: correctionThrottle };
  }

  function manualDrivePanelActive() {
    if(document.body.dataset.v17Unified==="true" &&
       (lastAIStatus?.drive_output_enabled!==false||lastReadinessStatus?.ai_mode?.drive_output_enabled!==false||
        document.body.dataset.v17AIOutputOpen==="true"||document.body.dataset.v17AIActivationPending==="true"||readinessOffline))return false;
    return outputPanelMode === 'manual';
  }

  function aiAssistPanelActive() {
    return outputPanelMode === 'assist';
  }

  function latestAssistModelSteering() {
    const ai = lastAIStatus || {};
    const raw = ai.last_raw_prediction || {};
    const corrected = ai.last_corrected_command || ai.last_mixed_command || {};
    const safe = ai.last_safe_command || {};
    return clamp(raw.steering ?? corrected.steering ?? safe.steering ?? 0, -1, 1, 0);
  }

  function assistGain() {
    return currentManualMixPercent() / 100.0;
  }

  function assistOutputSteering() {
    return clamp(assistManualSteering + latestAssistModelSteering() * assistGain(), -1, 1, 0);
  }

  function updateAssistStatus(message, state = 'ready') {
    if (!els.aiAssistStatus) return;
    els.aiAssistStatus.textContent = message;
    els.aiAssistStatus.dataset.state = state;
  }

  function updateAssistReadout() {
    if (els.aiAssistManualSteeringOut) els.aiAssistManualSteeringOut.textContent = formatSigned(assistManualSteering);
    if (els.aiAssistModelSteeringOut) els.aiAssistModelSteeringOut.textContent = formatSigned(latestAssistModelSteering());
    if (els.aiAssistOutputSteeringOut) els.aiAssistOutputSteeringOut.textContent = formatSigned(assistOutputSteering());
    if (els.aiAssistThrottleOut) els.aiAssistThrottleOut.textContent = formatSigned(assistManualThrottle);
    if (els.aiAssistMixOut) els.aiAssistMixOut.textContent = `${Math.round(currentManualMixPercent())}%`;
    if (els.aiAssistMixReadout) els.aiAssistMixReadout.textContent = `${Math.round(currentManualMixPercent())}%`;
  }

  function setAssistKnob(steering, throttle) {
    const speedLimit = manualDriveSpeedLimit();
    const knobScale = Math.max(0.001, speedLimit);
    assistManualSteering = clamp(steering, -1, 1, 0);
    assistManualThrottle = clamp(throttle, -speedLimit, speedLimit, 0);
    if (els.aiAssistKnob) {
      els.aiAssistKnob.style.setProperty('--knob-left', `${50 + assistManualSteering * 50}%`);
      els.aiAssistKnob.style.setProperty('--knob-top', `${50 - (assistManualThrottle / knobScale) * 50}%`);
    }
    updateAssistReadout();
    return { steering: assistManualSteering, throttle: assistManualThrottle };
  }

  function setPanelTab(tab, active) {
    if (!tab) return;
    tab.classList.toggle('is-active', Boolean(active));
    tab.setAttribute('aria-selected', String(Boolean(active)));
    tab.tabIndex = active ? 0 : -1;
  }

  function resetCorrectionKeyboardState() {
    stopCorrectionKeyboardLoop();
    correctionKeyboardSteering = 0;
    correctionKeyboardThrottle = 0;
    correctionKeyboardLeftHeld = false;
    correctionKeyboardRightHeld = false;
    setCorrectionKnob(0, 0);
  }

  function setOutputPanel(mode = 'manual', persist = false) {
    const nextMode = ['manual', 'assist', 'correction', 'limiter'].includes(mode) ? mode : 'manual';
    const wasCorrection = correctionPanelActive;
    const wasManual = manualDrivePanelActive();
    const wasAssist = aiAssistPanelActive();
    outputPanelMode = nextMode;
    correctionPanelActive = outputPanelMode === 'correction';
    const manualActive = manualDrivePanelActive();
    const assistActive = aiAssistPanelActive();

    if (els.aiLimiterPane) els.aiLimiterPane.hidden = outputPanelMode !== 'limiter';
    if (els.aiCorrectionPane) els.aiCorrectionPane.hidden = outputPanelMode !== 'correction';
    if (els.aiManualDrivePane) els.aiManualDrivePane.hidden = !manualActive;
    if (els.aiAssistPane) els.aiAssistPane.hidden = !assistActive;
    setPanelTab(els.aiLimiterTab, outputPanelMode === 'limiter');
    setPanelTab(els.aiCorrectionTab, outputPanelMode === 'correction');
    setPanelTab(els.aiManualDriveTab, manualActive);
    setPanelTab(els.aiAssistTab, assistActive);

    if (!correctionPanelActive) {
      resetCorrectionKeyboardState();
      if (wasCorrection || persist) sendManualCorrection(true, 'ai-correction-disabled', true);
      updateCorrectionStatus(manualActive || assistActive ? 'Correction disabled while manual/assist pad is active.' : 'Correction disabled. AI output uses the limiter only.', 'ready');
    } else {
      updateCorrectionStatus('Correction active. Drag pad / arrow keys are added to AI output by the Correction %.', 'active');
    }

    if (wasManual && !manualActive) stopFullManualDrive('ai-manual-pane-exit');
    if (wasAssist && !assistActive) stopAssistDrive('ai-assist-pane-exit');
    if (manualActive) updateManualDriveStatus('Manual pad active. AI preview overlay can keep running; manual input owns the motors.', 'active');
    if (assistActive) updateAssistStatus('AI assist active. Manual throttle drives; AI model steering is added by the Assist %.', 'active');

    renderOperatingReadiness();
    if (persist) saveConfig();
  }

  function setCorrectionPanel(active, persist = false) {
    setOutputPanel(active ? 'correction' : 'limiter', persist);
  }

  function pointerToCorrection(event) {
    const rect = els.aiCorrectionPad.getBoundingClientRect();
    const x = ((event.clientX - rect.left) / Math.max(1, rect.width) - 0.5) * 2;
    const y = ((event.clientY - rect.top) / Math.max(1, rect.height) - 0.5) * 2;
    return setCorrectionKnob(x, -y);
  }

  function manualDriveSpeedLimit() {
    const limit = clamp(els.aiManualDriveSpeed?.max || DEFAULT_MANUAL_DRIVE_SETTINGS.max_speed_limit, 0.1, 1.0, DEFAULT_MANUAL_DRIVE_SETTINGS.max_speed_limit);
    return clamp(els.aiManualDriveSpeed?.value ?? DEFAULT_MANUAL_DRIVE_SETTINGS.speed, 0, limit, DEFAULT_MANUAL_DRIVE_SETTINGS.speed);
  }

  function updateManualDriveStatus(message, state = 'ready') {
    if (!els.aiManualDriveStatus) return;
    els.aiManualDriveStatus.textContent = message;
    els.aiManualDriveStatus.dataset.state = state;
  }

  function updateManualDriveReadout() {
    if (els.aiManualDriveSpeedOut) els.aiManualDriveSpeedOut.textContent = fmt(manualDriveSpeedLimit(), 2);
    if (els.aiManualDriveSteeringOut) els.aiManualDriveSteeringOut.textContent = formatSigned(manualDriveSteering);
    if (els.aiManualDriveThrottleOut) els.aiManualDriveThrottleOut.textContent = formatSigned(manualDriveThrottle);
  }

  function setManualDriveKnob(steering, throttle) {
    const speedLimit = manualDriveSpeedLimit();
    const knobScale = Math.max(0.001, speedLimit);
    manualDriveSteering = clamp(steering, -1, 1, 0);
    manualDriveThrottle = clamp(throttle, -speedLimit, speedLimit, 0);
    if (els.aiManualDriveKnob) {
      els.aiManualDriveKnob.style.setProperty('--knob-left', `${50 + manualDriveSteering * 50}%`);
      els.aiManualDriveKnob.style.setProperty('--knob-top', `${50 - (manualDriveThrottle / knobScale) * 50}%`);
    }
    updateManualDriveReadout();
    return { steering: manualDriveSteering, throttle: manualDriveThrottle };
  }

  function pointerToManualDrive(event) {
    const rect = els.aiManualDrivePad.getBoundingClientRect();
    const x = ((event.clientX - rect.left) / Math.max(1, rect.width) - 0.5) * 2;
    const y = ((event.clientY - rect.top) / Math.max(1, rect.height) - 0.5) * 2;
    return setManualDriveKnob(x, -y * manualDriveSpeedLimit());
  }

  function pointerToAssist(event) {
    const rect = els.aiAssistPad.getBoundingClientRect();
    const x = ((event.clientX - rect.left) / Math.max(1, rect.width) - 0.5) * 2;
    const y = ((event.clientY - rect.top) / Math.max(1, rect.height) - 0.5) * 2;
    return setAssistKnob(x, -y * manualDriveSpeedLimit());
  }

  function driveConfirmationEnabled() {
    return Boolean(els.aiEnableMotor?.checked);
  }

  function fullManualOutputEnabled() {
    return driveConfirmationEnabled();
  }

  const manualLease = window.PiSDManualLease.create({
    fetchImpl: (path, options) => window.PiSDV17Transition?.request(path, options) ?? fetch(path, options),
    active: () => !document.hidden && fullManualOutputEnabled() && (manualDrivePanelActive() || aiAssistPanelActive()),
    onLost: () => { if (manualDrivePanelActive()) void stopFullManualDrive('manual-lease-lost'); else if (aiAssistPanelActive()) void stopAssistDrive('assist-lease-lost'); },
  });

  // Reuse actual command acknowledgements: no additional requests and no
  // speculative joystick position passed off as confirmed motor output.
  function publishManualGuideFeedback(data){
    if(!unified||data?.ok!==true||!data.motor||!data.ai||document.hidden||readinessOffline||unifiedModeBusy)return;
    const observation={...lastReadinessStatus,motor:data.motor,ai_mode:data.ai,ai:data.ai};
    window.PiSDV17AIDualGuide?.observe(observation,false);
    window.PiSDV17CapturePlacement?.observeMotor(observation,false);
  }
  async function sendFullManualDrive(force = false, source = 'ai-manual-pad') {
    if (!manualDrivePanelActive()) return;
    if (!fullManualOutputEnabled()) {
      updateManualDriveStatus('Manual pad locked: tick the confirmation above first.', 'locked');
      return;
    }
    const now = performance.now();
    if (!force && now - manualDriveLastSentAt < CORRECTION_SEND_INTERVAL_MS) return;
    manualDriveLastSentAt = now;
    const leaseTicket = manualLease.begin();
    try {
      const data = await api('/api/control/manual', {
        method: 'POST',
        body: {
          steering: manualDriveSteering,
          throttle: manualDriveThrottle,
          safety_ack: true,
          enable_motor_output: true,
          source,
        },
      });
      manualLease.finish(leaseTicket, data);
      publishManualGuideFeedback(data);
      if (data.ai) {
        renderAI(data.ai);
      } else {
        lastAIStatus = { ...(lastAIStatus || {}), mode: manualDrivePanelActive() && aiRunning ? 'preview' : 'manual' };
        renderAI(lastAIStatus || {});
      }
      updateManualDriveStatus(`Manual S ${formatSigned(manualDriveSteering)} / T ${formatSigned(manualDriveThrottle)} sent.`, 'active');
      log('Full manual command sent from AI Mode.', { steering: manualDriveSteering, throttle: manualDriveThrottle, motor: data.motor || {} });
    } catch (err) {
      manualLease.finish(leaseTicket, null);
      updateManualDriveStatus(`Manual send failed: ${err.message}`, 'locked');
      log(err.message, err.payload || {});
    }
  }

  let virtualNeutralReleasePending = false;
  function clearManualDrivePointer() {
    const id=manualDrivePointerId;
    manualDrivePointerId=null;
    manualDriveDragging=false;
    if(unified && id!==null) {
      try {
        if(els.aiManualDrivePad.hasPointerCapture(id))els.aiManualDrivePad.releasePointerCapture(id);
      } catch (_) {}
    }
  }
  async function stopFullManualDrive(reason = 'ai-manual-stop', routineRelease = false) {
    manualLease.cancel();
    clearManualDrivePointer();
    manualDriveKeyboardSteering = 0;
    manualDriveKeyboardThrottle = 0;
    manualDriveKeyboardLeftHeld = false;
    manualDriveKeyboardRightHeld = false;
    stopManualDriveKeyboardLoop();
    setManualDriveKnob(0, 0);
    const releaseKind=routineRelease?window.PiSDV17DriveAuthority?.releaseKind(lastReadinessStatus,readinessOffline):null;
    if (releaseKind) {
      virtualNeutralReleasePending = true;
      try {
        const data = await api('/api/control/manual', { method: 'POST', body: {
          steering: 0, throttle: 0, safety_ack: true, enable_motor_output: true,
          source: releaseKind==='physical'?'v17-physical-pad-release':'v17-virtual-pad-release'
        } });
        if (window.PiSDV17Transition?.hasAuthority() &&
            window.PiSDV17TransitionFactory.manualNeutralAck(data,releaseKind==='physical')) {
          publishManualGuideFeedback(data);
          renderAI(data.ai);
          updateManualDriveStatus('Manual input released.', 'ready');
          return;
        }
      } catch (err) { log('Neutral release unconfirmed; requesting STOP.', err.payload || {}); }
      finally { virtualNeutralReleasePending = false; }
    }
    try {
      const data = await api('/api/control/stop', { method: 'POST', body: { reason, keep_ai_preview: true } });
      publishManualGuideFeedback(data);
      renderAI(data.ai || lastAIStatus || {});
      updateManualDriveStatus(aiRunning ? 'Manual STOP sent. AI preview kept.' : 'Manual STOP sent.', 'ready');
      log('Full manual STOP sent from AI Mode.', data.motor || data || {});
    } catch (err) {
      updateManualDriveStatus(`Manual STOP failed: ${err.message}`, 'locked');
      log(err.message, err.payload || {});
    }
  }


  function assistPayload() {
    const modelSteering = latestAssistModelSteering();
    const gain = assistGain();
    const outputSteering = assistOutputSteering();
    return {
      manual_steering: assistManualSteering,
      manual_throttle: assistManualThrottle,
      model_steering: modelSteering,
      assist_percent: Math.round(gain * 100),
      steering: outputSteering,
      throttle: assistManualThrottle,
    };
  }

  async function sendAssistDrive(force = false, source = 'ai-assist-pad') {
    if (!aiAssistPanelActive()) return;
    if (!fullManualOutputEnabled()) {
      updateAssistStatus('AI assist locked: tick the confirmation above first.', 'locked');
      return;
    }
    const now = performance.now();
    if (!force && now - assistLastSentAt < CORRECTION_SEND_INTERVAL_MS) return;
    assistLastSentAt = now;
    const payload = assistPayload();
    const leaseTicket = manualLease.begin();
    try {
      const data = await api('/api/control/manual', {
        method: 'POST',
        body: {
          steering: payload.steering,
          throttle: payload.throttle,
          safety_ack: true,
          enable_motor_output: true,
          source,
          ai_assist: payload,
        },
      });
      manualLease.finish(leaseTicket, data);
      renderAI(data.ai || lastAIStatus || {});
      updateAssistReadout();
      updateAssistStatus(`Assist S ${formatSigned(payload.steering)} / T ${formatSigned(payload.throttle)} sent.`, 'active');
      log('AI assist manual command sent.', { assist: payload, motor: data.motor || {} });
    } catch (err) {
      manualLease.finish(leaseTicket, null);
      updateAssistStatus(`AI assist send failed: ${err.message}`, 'locked');
      log(err.message, err.payload || {});
    }
  }

  async function stopAssistDrive(reason = 'ai-assist-stop') {
    manualLease.cancel();
    assistDragging = false;
    assistKeyboardSteering = 0;
    assistKeyboardThrottle = 0;
    assistKeyboardLeftHeld = false;
    assistKeyboardRightHeld = false;
    stopAssistKeyboardLoop();
    setAssistKnob(0, 0);
    try {
      const data = await api('/api/control/stop', { method: 'POST', body: { reason, keep_ai_preview: true } });
      renderAI(data.ai || lastAIStatus || {});
      updateAssistStatus(aiRunning ? 'AI assist STOP sent. AI preview kept.' : 'AI assist STOP sent.', 'ready');
      log('AI assist STOP sent from AI Mode.', data.motor || data || {});
    } catch (err) {
      updateAssistStatus(`AI assist STOP failed: ${err.message}`, 'locked');
      log(err.message, err.payload || {});
    }
  }

  function manualDriveKeyboardPayload() {
    setManualDriveKnob(manualDriveKeyboardSteering, manualDriveKeyboardThrottle);
    return { steering: manualDriveSteering, throttle: manualDriveThrottle };
  }

  function stopManualDriveKeyboardLoop() {
    if (manualDriveKeyboardLoopHandle) cancelAnimationFrame(manualDriveKeyboardLoopHandle);
    manualDriveKeyboardLoopHandle = 0;
    manualDriveKeyboardLastFrameAt = 0;
  }

  function runManualDriveKeyboardLoop(now) {
    const direction = (manualDriveKeyboardRightHeld ? 1 : 0) - (manualDriveKeyboardLeftHeld ? 1 : 0);
    if (!manualDriveKeyboardLastFrameAt) manualDriveKeyboardLastFrameAt = now;
    const deltaMs = Math.max(0, now - manualDriveKeyboardLastFrameAt);
    manualDriveKeyboardLastFrameAt = now;
    const unitsPerMs = 1 / KEYBOARD_STEERING_FULL_SCALE_MS;
    if (direction) {
      manualDriveKeyboardSteering = clamp(manualDriveKeyboardSteering + direction * deltaMs * unitsPerMs, -1, 1, 0);
    } else {
      const returnStep = deltaMs * unitsPerMs;
      if (Math.abs(manualDriveKeyboardSteering) <= returnStep) manualDriveKeyboardSteering = 0;
      else manualDriveKeyboardSteering -= Math.sign(manualDriveKeyboardSteering) * returnStep;
    }
    manualDriveKeyboardPayload();
    const centred = !direction && Math.abs(manualDriveKeyboardSteering) <= 1e-4;
    sendFullManualDrive(centred, 'ai-manual-keyboard');
    if (direction || !centred) {
      manualDriveKeyboardLoopHandle = requestAnimationFrame(runManualDriveKeyboardLoop);
    } else {
      stopManualDriveKeyboardLoop();
      updateManualDriveStatus(`Keyboard S ${formatSigned(0)} / T ${formatSigned(manualDriveKeyboardThrottle)}`, 'ready');
    }
  }

  function startManualDriveKeyboardLoop() {
    if (manualDriveKeyboardLoopHandle) return;
    manualDriveKeyboardLastFrameAt = 0;
    manualDriveKeyboardLoopHandle = requestAnimationFrame(runManualDriveKeyboardLoop);
  }


  function assistKeyboardPayload() {
    setAssistKnob(assistKeyboardSteering, assistKeyboardThrottle);
    return assistPayload();
  }

  function stopAssistKeyboardLoop() {
    if (assistKeyboardLoopHandle) cancelAnimationFrame(assistKeyboardLoopHandle);
    assistKeyboardLoopHandle = 0;
    assistKeyboardLastFrameAt = 0;
  }

  function runAssistKeyboardLoop(now) {
    const direction = (assistKeyboardRightHeld ? 1 : 0) - (assistKeyboardLeftHeld ? 1 : 0);
    if (!assistKeyboardLastFrameAt) assistKeyboardLastFrameAt = now;
    const deltaMs = Math.max(0, now - assistKeyboardLastFrameAt);
    assistKeyboardLastFrameAt = now;
    const unitsPerMs = 1 / KEYBOARD_STEERING_FULL_SCALE_MS;
    if (direction) {
      assistKeyboardSteering = clamp(assistKeyboardSteering + direction * deltaMs * unitsPerMs, -1, 1, 0);
    } else {
      const returnStep = deltaMs * unitsPerMs;
      if (Math.abs(assistKeyboardSteering) <= returnStep) assistKeyboardSteering = 0;
      else assistKeyboardSteering -= Math.sign(assistKeyboardSteering) * returnStep;
    }
    assistKeyboardPayload();
    const centred = !direction && Math.abs(assistKeyboardSteering) <= 1e-4;
    sendAssistDrive(centred, 'ai-assist-keyboard');
    if (direction || !centred) {
      assistKeyboardLoopHandle = requestAnimationFrame(runAssistKeyboardLoop);
    } else {
      stopAssistKeyboardLoop();
      updateAssistStatus(`Keyboard S ${formatSigned(assistOutputSteering())} / T ${formatSigned(assistManualThrottle)}`, 'ready');
    }
  }

  function startAssistKeyboardLoop() {
    if (assistKeyboardLoopHandle) return;
    assistKeyboardLastFrameAt = 0;
    assistKeyboardLoopHandle = requestAnimationFrame(runAssistKeyboardLoop);
  }

  async function sendManualCorrection(force = false, source = 'ai-correction', allowInactive = false) {
    if (!correctionPanelActive && !allowInactive) return;
    const now = performance.now();
    if (!force && now - correctionLastSentAt < CORRECTION_SEND_INTERVAL_MS) return;
    correctionLastSentAt = now;
    try {
      const data = await api('/api/ai/manual-correction', {
        method: 'POST',
        body: { steering: correctionSteering, throttle: correctionThrottle, source },
      });
      renderAI(data.ai || lastAIStatus || {});
      updateCorrectionStatus(`Correction S ${formatSigned(correctionSteering)} / T ${formatSigned(correctionThrottle)} · correction ${Math.round(clamp(els.aiManualMix?.value || 50, 0, 100, 50))}%`, 'active');
    } catch (err) {
      updateCorrectionStatus(`Correction send failed: ${err.message}`, 'locked');
      log(err.message, err.payload || {});
    }
  }

  function shortcutBlocked() {
    if (document.body.dataset.v17AIOutputOpen === 'true') return true;
    if (els.aiWorkflowSettingsPopup && !els.aiWorkflowSettingsPopup.hidden) return true;
    const active = document.activeElement;
    if (!active || active === document.body || active === document.documentElement || active === els.aiCorrectionPad || active === els.aiManualDrivePad || active === els.aiAssistPad) return false;
    // R35: native button/checkbox/field activation must not become a motor
    // shortcut while keyboard focus is inside a control.
    if (active.closest?.('button, a[href], input, select, textarea, [role="button"], [role="tab"], [role="checkbox"], [role="switch"]')) return true;
    return Boolean(active.isContentEditable);
  }

  function correctionKeyboardPayload() {
    setCorrectionKnob(correctionKeyboardSteering, correctionKeyboardThrottle);
    return { steering: correctionSteering, throttle: correctionThrottle };
  }

  function stopCorrectionKeyboardLoop() {
    if (correctionKeyboardLoopHandle) cancelAnimationFrame(correctionKeyboardLoopHandle);
    correctionKeyboardLoopHandle = 0;
    correctionKeyboardLastFrameAt = 0;
  }

  function runCorrectionKeyboardLoop(now) {
    const direction = (correctionKeyboardRightHeld ? 1 : 0) - (correctionKeyboardLeftHeld ? 1 : 0);
    if (!correctionKeyboardLastFrameAt) correctionKeyboardLastFrameAt = now;
    const deltaMs = Math.max(0, now - correctionKeyboardLastFrameAt);
    correctionKeyboardLastFrameAt = now;
    const unitsPerMs = 1 / KEYBOARD_STEERING_FULL_SCALE_MS;
    if (direction) {
      correctionKeyboardSteering = clamp(correctionKeyboardSteering + direction * deltaMs * unitsPerMs, -1, 1, 0);
    } else {
      const returnStep = deltaMs * unitsPerMs;
      if (Math.abs(correctionKeyboardSteering) <= returnStep) correctionKeyboardSteering = 0;
      else correctionKeyboardSteering -= Math.sign(correctionKeyboardSteering) * returnStep;
    }
    correctionKeyboardPayload();
    const centred = !direction && Math.abs(correctionKeyboardSteering) <= 1e-4;
    sendManualCorrection(centred, 'ai-correction-keyboard');
    if (direction || !centred) {
      correctionKeyboardLoopHandle = requestAnimationFrame(runCorrectionKeyboardLoop);
    } else {
      stopCorrectionKeyboardLoop();
      updateCorrectionStatus(`Keyboard S ${formatSigned(0)} / T ${formatSigned(correctionKeyboardThrottle)}`, 'ready');
    }
  }

  function startCorrectionKeyboardLoop() {
    if (correctionKeyboardLoopHandle) return;
    correctionKeyboardLastFrameAt = 0;
    correctionKeyboardLoopHandle = requestAnimationFrame(runCorrectionKeyboardLoop);
  }

  async function resetManualCorrection(reason = 'ai-correction-reset', allowInactive = false) {
    correctionKeyboardSteering = 0;
    correctionKeyboardThrottle = 0;
    correctionKeyboardLeftHeld = false;
    correctionKeyboardRightHeld = false;
    stopCorrectionKeyboardLoop();
    setCorrectionKnob(0, 0);
    await sendManualCorrection(true, reason, allowInactive);
    updateCorrectionStatus('Correction centred.', 'ready');
  }

  function setPreview(mode, src = '') {
    if (!els.aiPreviewFrame || !els.aiPreviewImage || !els.aiPreviewCaption) return;
    els.aiPreviewFrame.dataset.previewState = mode;
    els.aiPreviewFrame.dataset.previewMode = mode;
    els.aiPreviewImage.dataset.previewMode = mode;
    els.aiPreviewImage.src = mode === 'live' && document.hidden ? IDLE_PREVIEW_SRC : (src || IDLE_PREVIEW_SRC);
    els.aiPreviewCaption.textContent = mode === 'live'
      ? (document.body.dataset.pisdV17 === 'ai' ? 'Live stream. Teal: confirmed motor command. Dashed amber: raw AI prediction. Neither guide measures motion.' : 'Live stream running. The overlay is drawn from the latest corrected AI safe command.')
      : mode === 'snapshot'
        ? 'Snapshot preview loaded. Run AI preview/predict once to update the AI model overlay.'
        : mode === 'error'
          ? (window.PiSDV17CameraPreview ? 'Camera preview unavailable. Check Camera settings and reload.' : 'Camera preview unavailable. Check camera, then Start live again.')
          : (window.PiSDV17CameraPreview ? 'Connecting camera. AI preview and drive require separate actions.' : 'Preview is idle. Start live first, then use AI preview to see the model-predicted safe path overlay before enabling AI drive.');
    updateV17AIControls(lastAIStatus);
  }

  function updateV17AIControls(ai = lastAIStatus || {}) {
    if (document.body.dataset.pisdV17 !== 'ai') return;
    const unknown = readinessOffline || typeof ai.running !== 'boolean' || typeof ai.drive_output_enabled !== 'boolean';
    const idle = !unknown && ai.running === false && ai.drive_output_enabled === false;
    const camera = lastReadinessStatus?.camera || {};
    const safety = lastReadinessStatus?.safety || {};
    const cameraReady = camera.running === true && Number(camera.frame_seq || 0) > 0 &&
      els.aiPreviewFrame?.dataset.previewMode === 'live' && !document.hidden;
    const readinessAllowsDrive = ai.model_ready === true && cameraReady &&
      safety.latched !== true && ai.camera_frame_fault_latched !== true && !readinessOffline;
    const manualThrottleMode=ai.settings?.output_mode==="steering_manual_throttle";
    const emulatorOnlyBlocked=manualThrottleMode && (lastReadinessStatus?.runtime_mode!=="emulator" || lastReadinessStatus?.hardware_requested!==false);
    const manualBusy=lastReadinessStatus?.motor?.manual_lease_active===true||manualDriveDragging||manualDriveKeyboardThrottle!==0||manualDriveKeyboardSteering!==0;
    const modeKnown=document.body.dataset.v17Unified!=="true"||window.PiSDV17DrivingModes?.isConfirmed()===true;
    const safeToStart = idle && readinessAllowsDrive && !emulatorOnlyBlocked && !manualBusy && modeKnown;
    const authorized = driveConfirmationEnabled();
    const canRequest = Boolean(window.PiSDV17DriveAuthority?.canRequest(lastReadinessStatus, readinessOffline));
    const action = idle ? 'drive' : 'stop';
    const transitionState = document.body.dataset.pisdV17Transition;
    const transitionBlocksStart = action !== 'stop' && ['pending', 'failed', 'locked'].includes(transitionState);
    const label = action === 'drive' ? 'Activate AI' : 'Deactivate AI';
    if (els.v17AIPrimaryAction) {
      const panelOpen=document.body.dataset.v17AIOutputOpen==='true';
      const blocked=idle&&(!safeToStart||(!authorized&&!canRequest)||virtualNeutralReleasePending||transitionBlocksStart);
      els.v17AIPrimaryAction.hidden = false;
      els.v17AIPrimaryAction.disabled = panelOpen||blocked||Boolean(v17AIActionPending);
      els.v17AIPrimaryAction.dataset.action = action;
      els.v17AIPrimaryAction.dataset.aiState = unknown?'unknown':idle?'inactive':ai.drive_output_enabled?'active':'preview';
      const visibleLabel = v17AIActionPending ? (v17AIActionPending === 'stop' ? 'Deactivating…' : 'Activating…') : label;
      document.getElementById('v17AIActivationLabel').textContent = visibleLabel;
      els.v17AIPrimaryAction.setAttribute('aria-label', visibleLabel);
      els.v17AIPrimaryAction.setAttribute('aria-busy', String(Boolean(v17AIActionPending)));
      const reason=unknown?'AI state unverified · Deactivate to confirm STOP':
        !idle?(ai.drive_output_enabled?'AI driving active':'AI preview active'):
        emulatorOnlyBlocked?'Manual throttle: emulator only':
        manualBusy?'Release manual controls before activating':
        !modeKnown?'Confirm driving mode before activating':
        transitionBlocksStart?'Confirm STOP before activating':
        ai.model_ready!==true?'Load a ready AI model':
        !cameraReady?'Waiting for live camera':
        safety.latched===true||ai.camera_frame_fault_latched===true?'Safety fault · rearm required':
        !authorized&&!canRequest?'Driving authority unavailable':
        virtualNeutralReleasePending?'Waiting for neutral acknowledgement':'AI inactive';
      const indicator=document.getElementById('v17AIActivationStatus');
      const statusText=v17AIActionPending?'Waiting for acknowledgement…':reason;
      if(indicator.textContent!==statusText)indicator.textContent=statusText;
      indicator.dataset.state=unknown?'unknown':idle?'inactive':ai.drive_output_enabled?'active':'preview';
      els.v17AIPrimaryAction.title=reason;
    }
    // The shared action above dispatches through these original handlers.
    // Keep their nodes for controller compatibility, but do not present a
    // second set of Start/Stop controls in the V17 cockpit.
    if (els.aiStartPreview) {
      els.aiStartPreview.hidden = document.body.dataset.v17Unified==="true"||!(idle && readinessAllowsDrive);
      els.aiStartPreview.disabled = !(idle && readinessAllowsDrive) || transitionBlocksStart || Boolean(v17AIActionPending);
    }
    if (els.aiStartDrive) { els.aiStartDrive.hidden = true; els.aiStartDrive.disabled = !safeToStart || !authorized; }
    if (els.aiStop) els.aiStop.hidden = true;
    if (els.aiSafetyRearm) els.aiSafetyRearm.hidden = ai.camera_frame_fault_latched !== true;
    const consent = els.aiEnableMotor?.closest('.ai-shared-drive-controls');
    if (consent) consent.hidden = true;
    if (els.aiManualDrivePad) {
      const available = (authorized || canRequest)&&manualDrivePanelActive();
      els.aiManualDrivePad.classList.toggle('is-locked', !available);
      els.aiManualDrivePad.setAttribute('aria-disabled', String(!available));
    }
  }

  async function saveConfig(options = {}) {
    if (configAutoSaveTimer) {
      clearTimeout(configAutoSaveTimer);
      configAutoSaveTimer = 0;
    }
    if (configAutoSaveInFlight) {
      configAutoSaveQueued = true;
      return;
    }
    configAutoSaveInFlight = true;
    const saveVersion = configEditVersion;
    try {
      const data = await api('/api/ai/config', { method: 'POST', body: collectConfig() });
      if (configEditVersion === saveVersion) clearConfigDirty();
      renderAI(data.ai || {}, { forceConfig: configEditVersion === saveVersion });
      if (!options.quiet) log('AI settings saved.', data.ai || {});
    } catch (err) {
      log(err.message, err.payload || {});
    } finally {
      configAutoSaveInFlight = false;
      if (configAutoSaveQueued || configDirtyFields.size) {
        configAutoSaveQueued = false;
        scheduleConfigAutoSave(250);
      }
    }
  }

  function scheduleConfigAutoSave(delayMs = 450) {
    if (configAutoSaveTimer) clearTimeout(configAutoSaveTimer);
    configAutoSaveTimer = setTimeout(() => saveConfig({ quiet: true }), delayMs);
  }

  async function loadModel() {
    await saveConfig();
    const modelId = els.aiModelSelect?.value || '';
    try {
      const data = await api('/api/ai/load-model', { method: 'POST', body: { model_id: modelId } });
      renderAI(data.ai || {});
      log('Model loaded.', data.ai || {});
    } catch (err) {
      renderAI((err.payload || {}).ai || {});
      log(err.message, err.payload || {});
    }
  }

  async function uploadModel() {
    const file = els.aiModelUploadFile?.files?.[0];
    if (!file) {
      log('Choose a piTrainer .keras or .tflite model file first.');
      return;
    }
    const form = new FormData();
    form.append('model', file, file.name);
    const sidecar = els.aiModelManifestFile?.files?.[0];
    if (sidecar) {
      if (sidecar.name !== file.name + '.manifest.json') {
        log('Manifest must be named exactly ' + file.name + '.manifest.json');
        return;
      }
      form.append('manifest', sidecar, sidecar.name);
    }
    try {
      const response = await fetch('/api/ai/upload-model', { method: 'POST', body: form });
      const data = await response.json().catch(() => ({ ok: false, message: `HTTP ${response.status}` }));
      if (!response.ok || !data.ok) {
        const err = new Error(data.message || 'Model upload failed.');
        err.payload = data;
        throw err;
      }
      log('Model uploaded.', data.model || {});
      await refreshModels();
      if (els.aiModelSelect && data.model?.id) els.aiModelSelect.value = data.model.id;
      if (els.aiModelUploadFile) els.aiModelUploadFile.value = '';
      if (els.aiModelManifestFile) els.aiModelManifestFile.value = '';
      renderAI(data.ai || lastAIStatus || {});
    } catch (err) {
      log(err.message, err.payload || {});
    }
  }

  async function deleteSelectedModel() {
    if (window.PiDriveDestructive.busy(els.aiDeleteModel)) return;
    const modelId = els.aiModelSelect?.value || '';
    if (!modelId) {
      log('No model selected. Choose a model from the list first.');
      return;
    }
    const ok = await window.PiDriveDestructive.confirm(els.aiDeleteModel, `Permanently delete this model from PiSD/models?\n\n${modelId}\n\nThe model and its associated manifest will be removed. This cannot be undone.`);
    if (!ok) return;
    try {
      const data = await api('/api/ai/delete-model', { method: 'POST', body: { model_id: modelId, confirm: true } });
      log('Model deleted.', { deleted_model_id: data.deleted_model_id, unloaded_selected_model: data.unloaded_selected_model });
      await refreshModels();
      renderAI(data.ai || {});
    } catch (err) {
      renderAI((err.payload || {}).ai || lastAIStatus || {});
      log(err.message, err.payload || {});
    } finally {
      window.PiDriveDestructive.finish(els.aiDeleteModel);
    }
  }

  async function startAI(mode) {
    const enableMotorOutput = window.PiSDV17DriveAuthority && mode === 'preview' ? false : driveConfirmationEnabled();
    const safetyAck = enableMotorOutput;
    const authorityGeneration = window.PiSDV17Transition?.generation();
    // V17 AI output is explicitly saved through the scoped settings transaction.
    // Never replay stale hidden Classic limiter controls on Start.
    if (document.body.dataset.pisdV17 !== 'ai') await saveConfig();
    if (document.body.dataset.v17AIOutputOpen === 'true') return;
    if (window.PiSDV17Transition && authorityGeneration !== window.PiSDV17Transition.generation()) return;
    try {
      const data = await api('/api/ai/start', {
        method: 'POST',
        body: {
          mode,
          safety_ack: safetyAck,
          enable_motor_output: enableMotorOutput,
        },
      });
      renderAI(data.ai || {});
      log(mode === 'drive' ? 'AI drive started.' : 'AI preview started.', data.ai || {});
      startStatusLoop();
      return data;
    } catch (err) {
      // Failed or revoked Start is not an idle/stopped acknowledgement.
      if (err.payload?.ai) renderAI(err.payload.ai);
      else if (window.PiSDV17Transition) {
        if (els.aiRunMode) els.aiRunMode.textContent = 'Unknown — checking backend';
        void refreshStatus();
      } else renderAI({});
      log(err.message, err.payload || {});
    }
  }

  async function stopAI() {
    manualLease.cancel();
    try {
      const data = await api('/api/ai/stop', { method: 'POST', body: {} });
      renderAI(data.ai || {});
      log('AI mode stopped.', data.ai || {});
    } catch (err) {
      log(err.message, err.payload || {});
    }
  }

  async function rearmCameraFault() {
    if (!window.confirm('Confirm camera frames are advancing and motors are stopped. Clear the camera safety latch? This will not start driving.')) return;
    try {
      const result = await api('/api/safety/rearm', { method: 'POST', body: { confirm: true } });
      log(result.message || 'Camera fault rearmed.', result.safety || {});
      await refreshStatus();
    } catch (err) {
      log(err.message, err.payload || {});
      await refreshStatus();
    }
  }

  async function predictOnce() {
    const indicator = document.body.dataset.pisdV17 === 'ai' ? els.aiPredictOnce : null;
    // Reflect the existing request, not an optimistic successful prediction.
    if (indicator?.getAttribute('aria-busy') === 'true') return;
    indicator?.setAttribute('aria-busy', 'true');
    try {
      const data = await api('/api/ai/predict-once', { method: 'POST', body: {} });
      renderAI(data.ai || {});
      log('One AI prediction completed.', { raw: data.raw_prediction, corrected: data.corrected_command || data.mixed_command, safe: data.safe_command });
    } catch (err) {
      renderAI((err.payload || {}).ai || {});
      log(err.message, err.payload || {});
    } finally {
      indicator?.setAttribute('aria-busy', 'false');
    }
  }

  function showRecordingNotice(message) {
    const notice = document.getElementById('aiRecordingNotice');
    if (notice) {
      notice.textContent = message;
      notice.removeAttribute('title');
      notice.dataset.state = /not confirmed|failed|error|unavailable|0 frames — no images/i.test(message) ? 'error' : 'ok';
    }
  }

  async function saveAISnapshot() {
    if (v17Capture && !v17Capture.can('snapshot')) return;
    if (!recordingGate.begin()) return;
    v17Capture?.begin('snapshot');
    try {
      await api('/api/camera/start', { method: 'POST', body: {} }).catch(() => null);
      const manualCapture=document.body.dataset.v17Unified==="true"&&lastAIStatus?.drive_output_enabled===false;
      const data = await api('/api/recording/capture', { method: 'POST', body: { label: manualCapture?'manual_capture':'ai_mode_capture', command_source: 'ai_safe_command', ...(v17Capture ? {command_source:'v17_actual_command'} : {}) } });
      if (data.ok !== true) throw new Error('Recording acknowledgement missing.');
      if (v17Capture && !(data.record?.frame_id && data.record?.relative_file)) throw new Error('Capture file identity missing.');
      renderRecording(data.recording || {});
      if (els.aiPreviewCaption) {
        const livePreviewActive = els.aiPreviewFrame?.dataset.previewMode === 'live' || String(els.aiPreviewImage?.src || '').includes('/video_feed');
        els.aiPreviewCaption.textContent = livePreviewActive
          ? 'Snapshot saved. Live stream kept running.'
          : 'Snapshot saved. Start live to view the stream.';
      }
      const frame = data.record?.frame_id;
      showRecordingNotice(typeof frame === 'string' && frame ? 'Snapshot saved: ' + frame : 'Snapshot saved.');
      if(unified&&data.record?.relative_file)document.getElementById('aiRecordingNotice').title=data.record.relative_file;
      v17Capture?.snapshotSaved();
      log('AI snapshot saved. Live stream kept running when already active.', data.record || data.recording || {});
      await refreshAIRecordingFiles();
    } catch (err) {
      if (typeof err.payload?.recording?.running === 'boolean') renderRecording(err.payload.recording);
      else v17Capture?.unverified();
      v17Capture?.snapshotFailed();
      showRecordingNotice('Snapshot not confirmed. Check connection or recent errors.');
      log(err.message, err.payload || {});
    } finally { recordingGate.finish(); v17Capture?.finish(); }
    if (v17Capture) await refreshStatus();
  }

  async function toggleAIRecording() {
    const stopping = v17Capture?.needsStop() ?? recordingRunning;
    const action = stopping ? 'stop' : 'start';
    if (v17Capture && !v17Capture.can(action)) return;
    if (!recordingGate.begin()) return;
    v17Capture?.begin(action);
    try {
      if (stopping) {
        const data = await api('/api/recording/stop', { method: 'POST', body: {} });
        if (data.ok !== true) throw new Error('Recording acknowledgement missing.');
        renderRecording(data.recording || {});
        if (v17Capture && v17Capture.phase() !== 'off') throw new Error('Recording finalisation not confirmed.');
        const count=data.recording?.frame_count;
        showRecordingNotice(unified&&Number.isInteger(count)&&count>=0
          ? (count===0?'Recording saved: 0 frames — no images captured.':'Recording saved: '+count+' frames. See Files.')
          : 'Recording stop acknowledged.');
        log('AI recording stopped.', data.stopped_session || data.recording || {});
      } else {
        await api('/api/camera/start', { method: 'POST', body: {} }).catch(() => null);
        const manualCapture=document.body.dataset.v17Unified==="true"&&lastAIStatus?.drive_output_enabled===false;
        const fps = manualCapture?clamp(Number(lastReadinessStatus?.settings?.manual_drive?.recording_fps),.2,30,6):clamp(Number(els.aiUpdateHz?.value || 20), 0.2, 30, 20);
        const data = await api('/api/recording/start', { method: 'POST', body: { label: manualCapture?'manual_drive':'ai_mode', fps, command_source: 'ai_safe_command', ...(v17Capture ? {command_source:'v17_actual_command'} : {}) } });
        if (data.ok !== true) throw new Error('Recording acknowledgement missing.');
        renderRecording(data.recording || {});
        if (v17Capture && v17Capture.phase() !== 'active') throw new Error('Active recording session not confirmed.');
        showRecordingNotice('Recording start acknowledged.');
        if(unified&&data.recording?.active_session?.session_id)document.getElementById('aiRecordingNotice').title=data.recording.active_session.session_id;
        log('AI recording started.', data.recording?.active_session || data.recording || {});
      }
    } catch (err) {
      if (typeof err.payload?.recording?.running === 'boolean') renderRecording(err.payload.recording);
      else v17Capture?.unverified();
      showRecordingNotice('Recording request not confirmed. Refresh status.');
      log(err.message, err.payload || {});
    } finally { recordingGate.finish(); v17Capture?.finish(); }
    await refreshStatus();
    await refreshAIRecordingFiles();
  }

  function startStatusLoop() {
    if (statusTimer) return;
    statusTimer = setInterval(async () => {
      // R43: this is read-only UI observation, NOT the AI prediction/control loop.
      // The existing tab-hide safety stop still runs independently.
      if (document.hidden || statusPollInFlight) return;
      // The unified transaction and readiness observation also own status.
      // Do not start competing reads while either is pending.
      if (readinessPollBusy || unifiedModeBusy) return;
      statusPollInFlight = true;
      try {
        const data = await refreshStatus();
        if (data && !((data || {}).ai || {}).running) {
          clearInterval(statusTimer);
          statusTimer = null;
        }
      } finally {
        statusPollInFlight = false;
      }
    }, unified ? 100 : 250);
  }

  function refreshAIRecordingFiles() {
    // Unified cockpit has no visible Classic library. Do not scan the
    // entire SD-card store on entry or after every capture/stop.
    if(unified)return Promise.resolve(null);
    return window.PiSDRecordingDownloadPanels?.ai?.refresh?.() || Promise.resolve(null);
  }

  async function saveManualDriveSpeedSetting(options = {}) {
    if (manualDriveSettingsSaveTimer) {
      clearTimeout(manualDriveSettingsSaveTimer);
      manualDriveSettingsSaveTimer = 0;
    }
    const speed = manualDriveSpeedLimit();
    try {
      const data = await api('/api/settings', { method: 'POST', body: { manual_drive: { speed } } });
      renderGlobalSettings(data.settings || {}, { force: Boolean(options.force) });
      if (!options.quiet) log('Global manual speed saved.', { speed, settings: data.settings || {} });
    } catch (err) {
      log(err.message, err.payload || {});
    }
  }

  function scheduleManualDriveSpeedSave(delayMs = 450) {
    if (manualDriveSettingsSaveTimer) clearTimeout(manualDriveSettingsSaveTimer);
    manualDriveSettingsSaveTimer = setTimeout(() => saveManualDriveSpeedSetting({ quiet: true }), delayMs);
  }

  function wireRanges() {
    [
      ['aiMaxThrottle', 'aiMaxThrottleOut', 2], ['aiMaxSteering', 'aiMaxSteeringOut', 2], ['aiFixedThrottle', 'aiFixedThrottleOut', 2],
      ['aiUpdateHz', 'aiUpdateHzOut', 0], ['aiSteerSmooth', 'aiSteerSmoothOut', 2], ['aiThrottleSmooth', 'aiThrottleSmoothOut', 2],
    ].forEach(([inputId, outId, digits]) => {
      const input = els[inputId];
      if (!input) return;
      input.addEventListener('input', () => {
        if (els[outId]) els[outId].textContent = fmt(input.value, digits);
        markConfigDirty(inputId);
        scheduleConfigAutoSave(inputId === 'aiMaxThrottle' ? 250 : 650);
      });
      input.addEventListener('change', () => {
        markConfigDirty(inputId);
        saveConfig({ quiet: true });
      });
    });
    els.aiOutputMode?.addEventListener('change', () => { markConfigDirty('aiOutputMode'); saveConfig({ quiet: true }); });
    els.aiManualMix?.addEventListener('input', () => {
      const percent = clamp(els.aiManualMix.value, 0, 100, 50);
      if (els.aiManualMixOut) els.aiManualMixOut.textContent = `${Math.round(percent)}%`;
      if (els.aiManualMixReadout) els.aiManualMixReadout.textContent = `${Math.round(percent)}%`;
      if (els.aiAssistMix) els.aiAssistMix.value = String(percent);
      updateAssistReadout();
      markConfigDirty('aiManualMix');
      scheduleConfigAutoSave(650);
    });
    els.aiManualMix?.addEventListener('change', () => { markConfigDirty('aiManualMix'); saveConfig({ quiet: true }); });
    els.aiAssistMix?.addEventListener('input', () => {
      const percent = clamp(els.aiAssistMix.value, 0, 100, 50);
      if (els.aiManualMix) els.aiManualMix.value = String(percent);
      if (els.aiManualMixOut) els.aiManualMixOut.textContent = `${Math.round(percent)}%`;
      if (els.aiManualMixReadout) els.aiManualMixReadout.textContent = `${Math.round(percent)}%`;
      updateAssistReadout();
      markConfigDirty('aiAssistMix');
      scheduleConfigAutoSave(650);
    });
    els.aiAssistMix?.addEventListener('change', () => { markConfigDirty('aiAssistMix'); saveConfig({ quiet: true }); });
    els.aiManualDriveSpeed?.addEventListener('input', () => { setManualDriveKnob(manualDriveSteering, manualDriveThrottle); setAssistKnob(assistManualSteering, assistManualThrottle); scheduleManualDriveSpeedSave(450); });
    els.aiManualDriveSpeed?.addEventListener('change', () => saveManualDriveSpeedSetting({ quiet: true, force: false }));
  }

  function bindCorrectionPad() {
    if (els.aiLimiterTab) els.aiLimiterTab.addEventListener('click', () => { correctionDestinationActive = false; setOutputPanel('limiter', true); });
    if (els.aiCorrectionTab) els.aiCorrectionTab.addEventListener('click', () => { correctionDestinationActive = false; setOutputPanel('correction', true); });
    if (els.aiManualDriveTab) els.aiManualDriveTab.addEventListener('click', () => { correctionDestinationActive = false; setOutputPanel('manual', true); });
    if (els.aiAssistTab) els.aiAssistTab.addEventListener('click', () => { correctionDestinationActive = false; setOutputPanel('assist', true); });
    // R35: ARIA tablist uses arrow/Home/End navigation. Activation goes through
    // the same existing click handler; no new motor or authorization path.
    const outputTabs = [els.aiManualDriveTab, els.aiAssistTab, els.aiCorrectionTab, els.aiLimiterTab].filter(Boolean);
    outputTabs.forEach((tab, index) => tab.addEventListener('keydown', event => {
      const key = event.key;
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(key)) return;
      event.preventDefault();
      const target = key === 'Home' ? 0 : key === 'End' ? outputTabs.length - 1
        : (index + (key === 'ArrowRight' ? 1 : -1) + outputTabs.length) % outputTabs.length;
      outputTabs[target].focus();
      outputTabs[target].click();
    }));
    if (els.aiCorrectionPad) {
      els.aiCorrectionPad.addEventListener('pointerdown', (event) => {
        if (!correctionPanelActive) return;
        event.preventDefault();
        correctionDragging = true;
        els.aiCorrectionPad.setPointerCapture(event.pointerId);
        pointerToCorrection(event);
        sendManualCorrection(true, 'ai-correction-drag');
      });
      els.aiCorrectionPad.addEventListener('pointermove', (event) => {
        if (!correctionDragging || !correctionPanelActive) return;
        event.preventDefault();
        pointerToCorrection(event);
        sendManualCorrection(false, 'ai-correction-drag');
      });
      const release = (event) => {
        if (!correctionDragging) return;
        correctionDragging = false;
        try { els.aiCorrectionPad.releasePointerCapture(event.pointerId); } catch (_err) {}
        resetManualCorrection('ai-correction-drag-release');
      };
      els.aiCorrectionPad.addEventListener('pointerup', release);
      els.aiCorrectionPad.addEventListener('pointercancel', release);
      els.aiCorrectionPad.addEventListener('mouseleave', () => {
        if (!correctionDragging) return;
        correctionDragging = false;
        resetManualCorrection('ai-correction-drag-leave');
      });
    }
    if (els.aiManualDrivePad) {
      els.aiManualDrivePad.addEventListener('pointerdown', (event) => {
        if (!manualDrivePanelActive() || virtualNeutralReleasePending) return;
        // Only a trusted primary fresh pointer can take ownership of a drag.
        if(unified && (event.isTrusted!==true || event.isPrimary!==true ||
            event.button!==0 || manualDriveDragging))return;
        if (document.body.dataset.pisdV17 === 'ai' && !fullManualOutputEnabled()) {
          event.preventDefault();
          setManualDriveKnob(0, 0);
          updateManualDriveStatus('Requesting authority; use fresh input after acknowledgement.', 'locked');
          void window.PiSDV17DriveAuthority?.request(event,lastReadinessStatus,readinessOffline);
          return;
        }
        event.preventDefault();
        if(unified) {
          try {els.aiManualDrivePad.setPointerCapture(event.pointerId);}
          catch (_) {return;}
          manualDrivePointerId=event.pointerId;
          manualDriveDragging=true;
        } else {
          manualDriveDragging=true;
          els.aiManualDrivePad.setPointerCapture(event.pointerId);
        }
        pointerToManualDrive(event);
        sendFullManualDrive(true, 'ai-manual-drag');
      });
      els.aiManualDrivePad.addEventListener('pointermove', (event) => {
        if (!manualDriveDragging || !manualDrivePanelActive()) return;
        if(unified && (event.isTrusted!==true || event.pointerId!==manualDrivePointerId))return;
        event.preventDefault();
        pointerToManualDrive(event);
        sendFullManualDrive(false, 'ai-manual-drag');
      });
      const manualRelease = (event) => {
        if (!manualDriveDragging) return;
        if(unified && event.pointerId!==manualDrivePointerId)return;
        // Resize-generated pointercancel is accepted as STOP, never as
        // authorization or a routine keep-authority release.
        if(unified)clearManualDrivePointer();
        else try { els.aiManualDrivePad.releasePointerCapture(event.pointerId); } catch (_err) {}
        stopFullManualDrive('ai-manual-drag-release', event.type === 'pointerup' && (!unified || event.isTrusted===true));
      };
      els.aiManualDrivePad.addEventListener('pointerup', manualRelease);
      els.aiManualDrivePad.addEventListener('pointercancel', manualRelease);
      if(unified)els.aiManualDrivePad.addEventListener('lostpointercapture',event=>{
        if(manualDriveDragging && event.pointerId===manualDrivePointerId)
          stopFullManualDrive('ai-manual-pointer-capture-lost');
      });
      els.aiManualDrivePad.addEventListener('mouseleave', () => {
        if (!manualDriveDragging) return;
        stopFullManualDrive('ai-manual-drag-leave');
      });
    }
    if (els.aiAssistPad) {
      els.aiAssistPad.addEventListener('pointerdown', (event) => {
        if (!aiAssistPanelActive()) return;
        event.preventDefault();
        assistDragging = true;
        els.aiAssistPad.setPointerCapture(event.pointerId);
        pointerToAssist(event);
        sendAssistDrive(true, 'ai-assist-drag');
      });
      els.aiAssistPad.addEventListener('pointermove', (event) => {
        if (!assistDragging || !aiAssistPanelActive()) return;
        event.preventDefault();
        pointerToAssist(event);
        sendAssistDrive(false, 'ai-assist-drag');
      });
      const assistRelease = (event) => {
        if (!assistDragging) return;
        try { els.aiAssistPad.releasePointerCapture(event.pointerId); } catch (_err) {}
        stopAssistDrive('ai-assist-drag-release');
      };
      els.aiAssistPad.addEventListener('pointerup', assistRelease);
      els.aiAssistPad.addEventListener('pointercancel', assistRelease);
      els.aiAssistPad.addEventListener('mouseleave', () => {
        if (!assistDragging) return;
        stopAssistDrive('ai-assist-drag-leave');
      });
    }
  }

  function bindKeyboardShortcuts() {
    document.addEventListener('keydown', (event) => {
      const key = event.key;
      if (key === 'Escape' && els.aiWorkflowSettingsPopup && !els.aiWorkflowSettingsPopup.hidden) {
        event.preventDefault();
        closeWorkflowSettingsPopup();
        return;
      }
      if (document.body.dataset.v17ManualThrottleSelected==="true" && ["ArrowUp","ArrowDown","ArrowLeft","ArrowRight"].includes(key)) return;
      if (shortcutBlocked()) return;
      const shortcut = String(key || '').toLowerCase();
      const isRecordOrSnapshot = shortcut === 'r' || shortcut === 's';
      const isPanelDriveKey = ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', ' '].includes(key);
      const isCorrectionKey = correctionPanelActive && isPanelDriveKey;
      const isManualDriveKey = manualDrivePanelActive() && isPanelDriveKey;
      const isAssistKey = aiAssistPanelActive() && isPanelDriveKey;
      if (!isRecordOrSnapshot && !isCorrectionKey && !isManualDriveKey && !isAssistKey) return;
      event.preventDefault();
      if (shortcut === 'r') {
        if (!event.repeat) toggleAIRecording();
        return;
      }
      if (shortcut === 's') {
        if (!event.repeat) saveAISnapshot();
        return;
      }
      if (virtualNeutralReleasePending && isPanelDriveKey && key !== ' ') return;
      if (window.PiSDV17Transition && isPanelDriveKey && key !== ' ' && (!driveConfirmationEnabled() || event.repeat)) {
        if (!driveConfirmationEnabled() && !event.repeat && isManualDriveKey)
          void window.PiSDV17DriveAuthority?.request(event,lastReadinessStatus,readinessOffline);
        return;
      }
      if (aiAssistPanelActive()) {
        if (key === ' ') {
          if (!event.repeat) window.PiSDGlobalSpaceStop?.sendSpaceStop?.();
          return;
        }
        if (key === 'ArrowUp' || key === 'ArrowDown') {
          if (event.repeat) return;
          const limit = manualDriveSpeedLimit();
          assistKeyboardThrottle = clamp(assistKeyboardThrottle + (key === 'ArrowUp' ? KEYBOARD_THROTTLE_STEP : -KEYBOARD_THROTTLE_STEP), -limit, limit, 0);
          assistKeyboardPayload();
          sendAssistDrive(true, 'ai-assist-keyboard');
          return;
        }
        if (key === 'ArrowLeft') {
          assistKeyboardLeftHeld = true;
          startAssistKeyboardLoop();
          return;
        }
        if (key === 'ArrowRight') {
          assistKeyboardRightHeld = true;
          startAssistKeyboardLoop();
        }
        return;
      }
      if (manualDrivePanelActive()) {
        if (key === ' ') {
          if (!event.repeat) window.PiSDGlobalSpaceStop?.sendSpaceStop?.();
          return;
        }
        if (key === 'ArrowUp' || key === 'ArrowDown') {
          if (event.repeat) return;
          const limit = manualDriveSpeedLimit();
          manualDriveKeyboardThrottle = clamp(manualDriveKeyboardThrottle + (key === 'ArrowUp' ? KEYBOARD_THROTTLE_STEP : -KEYBOARD_THROTTLE_STEP), -limit, limit, 0);
          manualDriveKeyboardPayload();
          sendFullManualDrive(true, 'ai-manual-keyboard');
          return;
        }
        if (key === 'ArrowLeft') {
          manualDriveKeyboardLeftHeld = true;
          startManualDriveKeyboardLoop();
          return;
        }
        if (key === 'ArrowRight') {
          manualDriveKeyboardRightHeld = true;
          startManualDriveKeyboardLoop();
        }
        return;
      }
      if (!correctionPanelActive) return;
      if (key === ' ') {
        if (!event.repeat) window.PiSDGlobalSpaceStop?.sendSpaceStop?.();
        return;
      }
      if (key === 'ArrowUp' || key === 'ArrowDown') {
        if (event.repeat) return;
        correctionKeyboardThrottle = clamp(correctionKeyboardThrottle + (key === 'ArrowUp' ? KEYBOARD_THROTTLE_STEP : -KEYBOARD_THROTTLE_STEP), -1, 1, 0);
        correctionKeyboardPayload();
        sendManualCorrection(true, 'ai-correction-keyboard');
        return;
      }
      if (key === 'ArrowLeft') {
        correctionKeyboardLeftHeld = true;
        startCorrectionKeyboardLoop();
        return;
      }
      if (key === 'ArrowRight') {
        correctionKeyboardRightHeld = true;
        startCorrectionKeyboardLoop();
      }
    }, { passive: false });

    document.addEventListener('keyup', (event) => {
      if (aiAssistPanelActive() && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) {
        if (shortcutBlocked() && !(event.key === 'ArrowLeft' ? assistKeyboardLeftHeld : assistKeyboardRightHeld)) return;
        event.preventDefault();
        if (event.key === 'ArrowLeft') assistKeyboardLeftHeld = false;
        if (event.key === 'ArrowRight') assistKeyboardRightHeld = false;
        if (!assistKeyboardLeftHeld && !assistKeyboardRightHeld) startAssistKeyboardLoop();
        return;
      }
      if (manualDrivePanelActive() && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) {
        if (shortcutBlocked() && !(event.key === 'ArrowLeft' ? manualDriveKeyboardLeftHeld : manualDriveKeyboardRightHeld)) return;
        event.preventDefault();
        if (event.key === 'ArrowLeft') manualDriveKeyboardLeftHeld = false;
        if (event.key === 'ArrowRight') manualDriveKeyboardRightHeld = false;
        if (!manualDriveKeyboardLeftHeld && !manualDriveKeyboardRightHeld) startManualDriveKeyboardLoop();
        return;
      }
      if (!correctionPanelActive || (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight')) return;
      if (shortcutBlocked() && !(event.key === 'ArrowLeft' ? correctionKeyboardLeftHeld : correctionKeyboardRightHeld)) return;
      event.preventDefault();
      if (event.key === 'ArrowLeft') correctionKeyboardLeftHeld = false;
      if (event.key === 'ArrowRight') correctionKeyboardRightHeld = false;
      if (!correctionKeyboardLeftHeld && !correctionKeyboardRightHeld) startCorrectionKeyboardLoop();
    }, { passive: false });

    window.addEventListener('blur', () => {
      if (manualDrivePanelActive()) stopFullManualDrive('ai-manual-blur');
      if (aiAssistPanelActive()) stopAssistDrive('ai-assist-blur');
      if (correctionPanelActive) resetManualCorrection('ai-correction-blur');
    });
  }

  function bind() {
    els.aiOverlayToggle?.addEventListener('click', () => setOverlayEnabled(!overlayEnabled));
    els.aiWorkflowSettingsOpen?.addEventListener('click', openWorkflowSettingsPopup);
    els.aiWorkflowSettingsClose?.addEventListener('click', closeWorkflowSettingsPopup);
    els.aiWorkflowSettingsApply?.addEventListener('click', applyWorkflowCameraSettings);
    ['aiCameraCaptureFps', 'aiLivePreviewFps', 'aiAiPredictionFps'].forEach((id) => { els[id]?.addEventListener('keydown', (event) => { if (event.key === 'Enter') applyWorkflowCameraSettings(); }); });
    window.PiSDDialogFocus.bind(els.aiWorkflowSettingsPopup);
    els.aiWorkflowSettingsPopup?.addEventListener('click', (event) => { if (event.target === els.aiWorkflowSettingsPopup) closeWorkflowSettingsPopup(); });
    els.aiRefreshModels?.addEventListener('click', refreshModels);
    els.aiLoadModel?.addEventListener('click', loadModel);
    els.aiPredictOnce?.addEventListener('click', predictOnce);
    els.aiUploadModel?.addEventListener('click', uploadModel);
    els.aiDeleteModel?.addEventListener('click', deleteSelectedModel);
    els.aiSaveConfig?.addEventListener('click', saveConfig);
    els.aiStartPreview?.addEventListener('click', async () => {
      if (!window.PiSDV17DriveAuthority) { await startAI('preview'); return; }
      updateV17AIControls(lastAIStatus);
      if (els.aiStartPreview.hidden || els.aiStartPreview.disabled || v17AIActionPending) return;
      v17AIActionPending = 'start';
      updateV17AIControls(lastAIStatus);
      try { await startAI('preview'); }
      finally { v17AIActionPending = null; updateV17AIControls(lastAIStatus); }
    });
    els.aiStartDrive?.addEventListener('click', () => {if(!unified)void startAI('drive');});
    els.aiStop?.addEventListener('click', stopAI);
    els.v17AIPrimaryAction?.addEventListener('click', async (event) => {
      const observed=()=>lastReadinessStatus?.ai_mode||lastReadinessStatus?.ai||lastAIStatus;
      updateV17AIControls(observed());
      if (els.v17AIPrimaryAction.hidden || els.v17AIPrimaryAction.disabled || v17AIActionPending) return;
      const action = els.v17AIPrimaryAction.dataset.action;
      if (action === 'stop') {
        v17AIActionPending = 'stop';
        updateV17AIControls(observed());
        try {
          // Existing fence drains outstanding motion and checks neutral and
          // idle AI together. Never infer deactivation from a click alone.
          const ok=await window.PiSDV17Transition.pause();
          if(!ok){renderOperatingReadiness(lastReadinessStatus,true);return;}
          await refreshStatus();
        }
        finally { v17AIActionPending = null; updateV17AIControls(observed()); }
      } else if (action === 'drive' && event.isTrusted) {
        v17AIActionPending = 'start';
        document.body.dataset.v17AIActivationPending="true";
        window.PiSDV17ManualPrediction?.stop();
        updateV17AIControls(lastAIStatus);
        try {
          if (!driveConfirmationEnabled() &&
              !await window.PiSDV17DriveAuthority?.request(event,lastReadinessStatus,readinessOffline)) return;
          if (!driveConfirmationEnabled() || document.hidden) return;
          await startAI('drive');
        } finally { v17AIActionPending = null; delete document.body.dataset.v17AIActivationPending; await refreshStatus(); updateV17AIControls(observed()); }
      }
    });
    els.aiSafetyRearm?.addEventListener('click', rearmCameraFault);
    document.getElementById("v17RecoverActuator")?.addEventListener("click",async event=>{
      const button=event.currentTarget;
      if(!event.isTrusted||button.disabled||unifiedModeBusy||document.hidden)return;
      if(!window.confirm("Recover the isolated safety latch at confirmed neutral? This will not start driving."))return;
      const stamp=unifiedModeEpoch;
      button.setAttribute("aria-busy","true");button.disabled=true;
      const notice=document.getElementById("v17DrivingModeStatus");
      const feedback=(message,tone)=>{
        if(notice){notice.textContent=message;notice.dataset.tone=tone;notice.classList.remove("v17-visually-hidden");}
      };
      let message="",tone="error";
      try{
        const current=await refreshStatus();
        const recovery=current?.isolated_actuator_recovery;
        if(stamp!==unifiedModeEpoch||document.hidden||recovery?.available!==true)throw Error(recovery?.reason||"Recovery not confirmed; inspect STOP state.");
        // This endpoint must be unclaimed; no token, sequence or implicit STOP.
        const result=await api("/api/safety/actuator-recover",{method:"POST",body:{
          confirm:true,fault_generation:recovery.fault_generation,output_generation:recovery.output_generation,recovery_session:recovery.recovery_session,journal_session:recovery.journal_session
        }});
        if(result.motor?.actuator_fault_latched!==false||result.motor?.adapter_output_confirmed!==true||
           result.journal_blocked===true||result.fresh_authority_required!==true)throw Error("Recovery outcome unconfirmed; inspect STOP state.");
        message="Actuator recovered at neutral. Select a mode again to drive.";tone="good";
      }catch(error){message=error.message||"Actuator recovery failed.";}
      finally{
        button.setAttribute("aria-busy","false");
        await refreshStatus();
        feedback(message,tone);
      }
    });
    els.aiStopAll?.addEventListener('click', async () => {
      if(unified){
        const stamp=++unifiedModeEpoch;++unifiedStopEpoch;
        const confirmed=await window.PiSDV17Transition.spaceStop();
        const fresh=await refreshStatus();
        if(stamp===unifiedModeEpoch)
          window.PiSDV17ManualPrediction?.completeStop(fresh,confirmed&&!document.hidden);
        else window.PiSDV17ManualPrediction?.cancelStop();
        return;
      }
      await stopAI();await api('/api/control/stop', { method: 'POST', body: {} }).catch(() => null);
    });
    els.aiRefreshStatus?.addEventListener('click', refreshStatus);
    els.aiRefreshErrors?.addEventListener('click', refreshLastErrors);
    els.aiSaveSnapshot?.addEventListener('click', saveAISnapshot);
    els.aiRecordToggle?.addEventListener('click', toggleAIRecording);
    els.aiManualDriveStop?.addEventListener('click', () => stopFullManualDrive('ai-manual-stop-button'));
    els.aiAssistStop?.addEventListener('click', () => stopAssistDrive('ai-assist-stop-button'));
    els.aiEnableMotor?.addEventListener('change', () => {
      updateV17AIControls(lastAIStatus);
      renderOperatingReadiness();
      if (!els.aiEnableMotor.checked && manualDrivePanelActive()) stopFullManualDrive('ai-manual-disabled');
      if (!els.aiEnableMotor.checked && aiAssistPanelActive()) stopAssistDrive('ai-assist-disabled');
    });
    els.aiModelSelect?.addEventListener('change', () => renderOperatingReadiness());
    window.addEventListener('pisd:space-stop', () => {
      // Invalidate a start that is still waiting for its config save. The
      // shared V17 transition also fences and drains a start already sent.
      v17AIActionPending = null;
      manualLease.cancel();
      correctionKeyboardSteering = 0;
      correctionKeyboardThrottle = 0;
      correctionKeyboardLeftHeld = false;
      correctionKeyboardRightHeld = false;
      stopCorrectionKeyboardLoop();
      setCorrectionKnob(0, 0);
      updateCorrectionStatus('Space STOP sent. Correction centred.', 'ready');
      clearManualDrivePointer();
      manualDriveKeyboardSteering = 0;
      manualDriveKeyboardThrottle = 0;
      manualDriveKeyboardLeftHeld = false;
      manualDriveKeyboardRightHeld = false;
      stopManualDriveKeyboardLoop();
      setManualDriveKnob(0, 0);
      updateManualDriveStatus('Space STOP sent globally.', 'ready');
      assistDragging = false;
      assistKeyboardSteering = 0;
      assistKeyboardThrottle = 0;
      assistKeyboardLeftHeld = false;
      assistKeyboardRightHeld = false;
      stopAssistKeyboardLoop();
      setAssistKnob(0, 0);
      updateAssistStatus('Space STOP sent globally.', 'ready');
      aiRunning = false;
      if (els.aiRunMode) els.aiRunMode.textContent = 'stopped';
      log('Space STOP shortcut sent.', { source: 'global_space_stop' });
      if(!unified)setTimeout(() => refreshStatus(), 180);
    });
    window.addEventListener('pisd:v17-stop-confirmed', async event => {
      if(!unified)return;
      const stamp=unifiedModeEpoch;
      const fresh=await refreshStatus();
      if(stamp===unifiedModeEpoch)window.PiSDV17ManualPrediction?.completeStop(fresh,event.detail?.confirmed===true&&!document.hidden);
      else window.PiSDV17ManualPrediction?.cancelStop();
    });
    window.addEventListener('pisd:v17-reset-input', () => {
      manualLease.cancel();
      clearManualDrivePointer();
      correctionDragging = assistDragging = false;
      correctionKeyboardSteering = correctionKeyboardThrottle = 0;
      manualDriveKeyboardSteering = manualDriveKeyboardThrottle = 0;
      assistKeyboardSteering = assistKeyboardThrottle = 0;
      correctionKeyboardLeftHeld = correctionKeyboardRightHeld = false;
      manualDriveKeyboardLeftHeld = manualDriveKeyboardRightHeld = false;
      assistKeyboardLeftHeld = assistKeyboardRightHeld = false;
      stopCorrectionKeyboardLoop();
      stopManualDriveKeyboardLoop();
      stopAssistKeyboardLoop();
      setCorrectionKnob(0, 0);
      setManualDriveKnob(0, 0);
      setAssistKnob(0, 0);
      renderOperatingReadiness();
      updateCorrectionStatus('Fresh acknowledgement and input required.', 'locked');
      updateManualDriveStatus('Fresh acknowledgement and input required.', 'locked');
      updateAssistStatus('Fresh acknowledgement and input required.', 'locked');
    });
    bindCorrectionPad();
    bindKeyboardShortcuts();
    els.aiLive?.addEventListener('click', async () => { await api('/api/camera/start', { method: 'POST', body: {} }).catch((err) => log(err.message, err.payload)); setPreview('live', `/video_feed?t=${Date.now()}`); });
    els.aiStopCamera?.addEventListener('click', async () => { await api('/api/camera/stop', { method: 'POST', body: {} }).catch((err) => log(err.message, err.payload)); setPreview('idle', ''); });
    window.addEventListener('pagehide', () => {
      manualLease.cancel();
      const zero = new Blob([JSON.stringify({ steering: 0, throttle: 0, source: 'ai-correction-pagehide' })], { type: 'application/json' });
      navigator.sendBeacon?.('/api/ai/manual-correction', zero);
      if (manualDrivePanelActive()) navigator.sendBeacon?.('/api/control/stop', new Blob([JSON.stringify({ reason: 'ai-manual-pagehide' })], { type: 'application/json' }));
      if (aiAssistPanelActive()) navigator.sendBeacon?.('/api/control/stop', new Blob([JSON.stringify({ reason: 'ai-assist-pagehide' })], { type: 'application/json' }));
      if (aiRunning) navigator.sendBeacon?.('/api/ai/stop', new Blob([JSON.stringify({})], { type: 'application/json' }));
    });
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) {
        // Existing safety STOP paths take precedence over stream throttling.
        resetManualCorrection('ai-correction-hidden');
        if (manualDrivePanelActive()) stopFullManualDrive('ai-manual-hidden');
        if (aiAssistPanelActive()) stopAssistDrive('ai-assist-hidden');
        if (aiRunning) navigator.sendBeacon?.('/api/ai/stop', new Blob([JSON.stringify({})], { type: 'application/json' }));
        if (els.aiPreviewFrame?.dataset.previewMode === 'live' && els.aiPreviewImage) {
          els.aiPreviewImage.src = IDLE_PREVIEW_SRC; // close hidden MJPEG HTTP stream
        }
      } else if (els.aiPreviewFrame?.dataset.previewMode === 'live' && els.aiPreviewImage) {
        els.aiPreviewImage.src = `/video_feed?t=${Date.now()}`;
        // Full status already renders readiness and recording. Do not issue
        // a second competing GET on the same visibility event.
        void refreshStatus(); // immediate full UI state after hidden stop
      } else {
        void pollOperatingReadiness(); // immediate fresh server state
      }
    });
  }

  // One controller owns the unified mode transaction. The same trusted
  // click authorizes the selected mode, but never bypasses neutral, CAS,
  // readiness, authority or STOP cancellation.
  if(unified){
    const cancel=()=>{++unifiedModeEpoch;};
    window.addEventListener("pisd:space-stop",()=>{cancel();++unifiedStopEpoch;});
    for(const name of ["pagehide","blur"])window.addEventListener(name,cancel);
    document.addEventListener("visibilitychange",()=>{if(document.hidden)cancel();});
    window.PiSDV17UnifiedDrive={
      async toggle(event,requested,notify){
        if(!event?.isTrusted||unifiedModeBusy||document.hidden||!unifiedModeNames.has(requested)||document.body.dataset.v17AIOutputOpen==="true")return;
        // A mode selection is not an acknowledgement of a failed STOP.
        // Require a separate successful emergency STOP before activation.
        if(["locked","pending","failed"].includes(document.body.dataset.pisdV17Transition)){
          notify("STOP not confirmed; retry STOP before driving.","error");return;
        }
        const transition=window.PiSDV17Transition,stage=document.getElementById("v17CameraStage"),open=document.getElementById("v17AIOutputOpen");
        if(!transition)return;
        const stamp=++unifiedModeEpoch,stopStamp=unifiedStopEpoch;
        const check=()=>{if(stamp!==unifiedModeEpoch||document.hidden)throw Error("Cancelled by STOP or focus loss");};
        const neutral=data=>window.PiSDV17TransitionFactory.neutralAck(data);
        const configRequest=async(path,body)=>{
          const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),10000);
          try{
            const response=await fetch(path,{method:body===undefined?"GET":"POST",cache:"no-store",signal:controller.signal,headers:body===undefined?{}:{"Content-Type":"application/json","X-PiSD-Settings-Transaction":"1"},body:body===undefined?undefined:JSON.stringify(body)});
            const data=await response.json();
            if(!response.ok||data.ok!==true)throw Error(data.message||"Settings request failed");
            return data;
          }finally{clearTimeout(timer);}
        };
        unifiedModeBusy=true;
        v17AIActionPending="start";
        document.body.dataset.v17AIActivationPending="true";
        document.body.dataset.v17AIOutputOpen="true";
        stage.inert=true;open.disabled=true;
        window.PiSDV17ManualPrediction?.stop();
        let attemptedStart=false,stopped=false;
        try{
          // Get a fresh observed state rather than trusting a stale icon.
          const current=await refreshStatus(true);check();
          if(!current||typeof current.ai?.running!=="boolean"||typeof current.ai?.drive_output_enabled!=="boolean")throw Error("AI state unverified; use STOP");
          const turnOff=current.ai.drive_output_enabled===true&&current.ai.settings?.output_mode===requested;
          if(!turnOff&&requested==="steering_manual_throttle"&&
             (current.manual_throttle_admission?.allowed===false||current.runtime_mode!=="emulator"||current.hardware_requested!==false||current.motor?.adapter!=="emulator"||current.motor?.hardware_enabled!==false||current.motor?.hardware_requested!==false))throw Error(current.manual_throttle_admission?.reason||"Manual throttle is emulator-only");
          notify("Confirming STOP…");
          if(!await transition.pause())throw Error("STOP not confirmed");
          check();stopped=true;
          const generation=transition.generation();
          const stillNeutral=()=>{check();if(transition.generation()!==generation)throw Error("Authority changed; fresh selection required");};
          let fresh=await refreshStatus(true);stillNeutral();
          if(!neutral(fresh))throw Error("Neutral readback unavailable");
          // A deactivation enqueues finalisation only after STOP. Observe the
          // same server result once; never wait for storage on the STOP path.
          let finalisation=fresh.ai_recording_transition;
          if(finalisation?.state==="pending"){
            notify("Finalising recording…");
            const result=await configRequest("/api/recording/status?await_ai_finalization=1");stillNeutral();
            finalisation=result.ai_recording_transition;
          }
          if(finalisation?.state!=="idle")
            throw Error(finalisation?.message||"Recording finalisation not confirmed; retry recording STOP before driving.");
          if(turnOff){notify("AI inactive","good");return;}
          if(fresh.ai?.model_ready!==true)throw Error("Load a ready AI model in AI settings before selecting a driving mode.");
          if(fresh.settings?.ai_mode?.output_mode!==requested||fresh.ai?.settings?.output_mode!==requested){
            const before=await configRequest("/api/settings?layout=v17");stillNeutral();
            if(!before.settings?.ai_mode)throw Error("Settings readback missing");
            notify("Saving driving mode…");
            const result=await configRequest("/api/settings/apply",{expected:before.settings,changes:{"ai_mode.output_mode":requested}});stillNeutral();
            const verified=await configRequest("/api/settings?layout=v17");stillNeutral();
            if(JSON.stringify(result.settings)!==JSON.stringify(verified.settings)||verified.settings.ai_mode?.output_mode!==requested)throw Error("Mode save not confirmed");
          }
          fresh=await refreshStatus(true);stillNeutral();
          // A cancelled visual-only request can still be computing on the Pi.
          // Bounded UI drain, not a production safety deadline or motor retry.
          for(let attempt=0;fresh?.ai?.visual_prediction_active===true&&attempt<10;attempt++){
            await new Promise(resolve=>setTimeout(resolve,100));stillNeutral();
            fresh=await configRequest("/api/ai/status");stillNeutral();
          }
          if(fresh?.ai?.visual_prediction_active===true)throw Error("Visual prediction is still completing; select the mode again when ready.");
          if(!neutral(fresh)||fresh.ai?.settings?.output_mode!==requested||fresh.settings?.ai_mode?.output_mode!==requested||
             fresh.ai.model_ready!==true||fresh.camera?.running!==true||!(Number(fresh.camera.frame_seq)>0)||
             fresh.safety?.latched!==false||fresh.ai.camera_frame_fault_latched===true||
             els.aiPreviewFrame?.dataset.previewMode!=="live")throw Error("Mode or driving readiness not confirmed");
          // Only this transaction may proceed to a fresh authority claim.
          // Keep the manual input and settings interactions blocked.
          delete document.body.dataset.v17AIOutputOpen;
          notify("Requesting driving authority…");
          if(!await window.PiSDV17DriveAuthority?.request(event,lastReadinessStatus,readinessOffline))throw Error("Driving authority not granted");
          check();
          if(!driveConfirmationEnabled())throw Error("Driving authority lost");
          notify("Starting AI…");attemptedStart=true;
          const started=await startAI("drive");check();
          if(started?.ai?.running!==true||started.ai.drive_output_enabled!==true||started.ai.settings?.output_mode!==requested)throw Error("AI start not confirmed");
          const verified=await refreshStatus(true);check();
          if(verified?.ai?.running!==true||verified.ai.drive_output_enabled!==true||verified.ai.settings?.output_mode!==requested)throw Error("AI driving readback not confirmed");
          notify("AI driving active","good");
        }catch(error){
          window.PiSDV17ManualPrediction?.cancelTransition();
          // A failed start or interrupted authority claim must not leave
          // a running drive behind. Never automatically retry activation.
          // Emergency STOP already owns neutralization and the pending
          // motion drain. Never issue a second automatic STOP that could
          // replace its unconfirmed result with a misleading confirmation.
          // Other failures still get the existing independent cleanup.
          if((attemptedStart||stopped)&&stopStamp===unifiedStopEpoch){
            try{await transition.spaceStop();}catch(_){}
          }
          notify(String(error?.message||error),"error");
        }finally{
          ++unifiedModeEpoch;
          // Publish a new observation while manual input is still blocked.
          await refreshStatus(true);
          unifiedModeBusy=false;v17AIActionPending=null;
          delete document.body.dataset.v17AIActivationPending;
          delete document.body.dataset.v17AIOutputOpen;
          stage.inert=false;open.disabled=false;
          renderOperatingReadiness(lastReadinessStatus,readinessOffline);
        }
      }
    };
  }

  enforceFullScaleThrottleRanges();
  setPreview('idle', '');
  setOverlayEnabled(unified?initial.settings?.manual_drive?.overlay?.enabled!==false:true);
  updateOverlayMotorSettings(initial.motor || {});
  renderGlobalSettings(initial.settings || {}, { force: true });
  renderCameraWorkflowSettings(initial.camera || (initial.settings || {}).camera || {}, { force: true });
  setCorrectionKnob(0, 0);
  setManualDriveKnob(0, 0);
  setAssistKnob(0, 0);
  renderAI((initial.ai_mode || {}));
  setOutputPanel(outputPanelMode, false);
  renderRecording(initial.recording || {});
  wireRanges();
  bind();
  if (window.PiSDV17CameraPreview) {
    void window.PiSDV17CameraPreview.start(initial.camera,
      () => api('/api/camera/start', { method: 'POST', body: {} }),
      () => setPreview('live', `/video_feed?t=${Date.now()}`));
  }
  renderOperatingReadiness(initial, false);
  if (correctionDestination) els.aiCorrectionTab?.focus();
  // One timer per document. Local scheduling does not send extra HTTP
  // requests; a change of activity can shorten the next due interval.
  if(unified)window.setInterval(tickUnifiedReadiness,100);
  else window.setInterval(pollOperatingReadiness,1400);
  refreshModels().then(() => refreshStatus()).then(() => refreshAIRecordingFiles()).then(() => refreshLastErrors());
  pollOperatingReadiness();
})();
