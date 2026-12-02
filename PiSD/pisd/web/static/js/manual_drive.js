(() => {
  'use strict';

  const $ = id => document.getElementById(id);
  const initialStatus = JSON.parse($('manualDriveInitialStatus')?.textContent || '{}');
  const SETTINGS_STORAGE_KEY = 'pisd.runtimeSettings.v2';
  const DEFAULTS = {
    speed: 0.80,
    max_speed_limit: 1.0,
    drag_send_interval_ms: 90,
    recording_fps: 6,
    overlay: {
      enabled: true,
      // PiSD_0_8_10: reduced Manual Drive overlay calibration controls without user-facing min/max caps.
      // These values are visual-only and do not change real motor output or AI labels.
      turn_rate_visual_scale: 2.2,
      path_length_scale: 1.0,
      path_width_scale: 0.34,
      base_y: 96,
      horizon_y: 31,
      perspective_scale: 64,
      opacity: 0.94,
    },
  };
  const DEFAULT_MOTOR_SETTINGS = {
    steering_mode: 'turn_rate',
    steer_mix: 1.0,
    min_inside_speed: 0.0,
    allow_pivot_turn: false,
  };
  const globalCode = $('mdrvGlobalCode');
  const preview = $('mdrvPreview');
  const log = $('mdrvLog');
  const logPanel = $('manualDriveLogPanel');
  const toggleLog = $('mdrvToggleLog');
  const arm = $('mdrvArm');
  const speed = $('mdrvSpeed');
  const speedOut = $('mdrvSpeedOut');
  const throttleOut = $('mdrvThrottleOut');
  const steeringOut = $('mdrvSteeringOut');
  const safetyText = $('mdrvSafetyText');
  const keyboardStatus = $('mdrvKeyboardStatus');
  const pad = $('mdrvDragPad');
  const knob = $('mdrvDragKnob');
  const recordButton = $('mdrvRecordToggle');
  const recordingIndicator = $('mdrvRecordingIndicator');
  const captureNotice = $('mdrvCaptureNotice');
  const fileKind = $('mdrvFileKind');
  const fileSelect = $('mdrvFileSelect');
  const filesNotice = $('mdrvFilesNotice');
  const fileSummary = $('mdrvFileSummary');
  const fileSummaryName = $('mdrvFileSummaryName');
  const fileSummaryFrames = $('mdrvFileSummaryFrames');
  const fileSummarySize = $('mdrvFileSummarySize');
  const fileSummaryModified = $('mdrvFileSummaryModified');
  const fileSummaryId = $('mdrvFileSummaryId');
  const fileSummaryZip = $('mdrvFileSummaryZip');
  const downloadZipButton = $('mdrvDownloadZip');
  const deleteFolderButton = $('mdrvDeleteFolder');
  const intentOut = $('mdrvIntentOut');
  const motorOut = $('mdrvMotorOut');
  const previewFrame = $('mdrvPreviewFrame');
  const overlayToggle = $('mdrvOverlayToggle');
  const overlayMode = $('mdrvOverlayMode');
  const overlayCar = $('mdrvOverlayCar');
  const overlayPath = $('mdrvOverlayPath');
  const overlaySurface = $('mdrvOverlaySurface');
  const overlayPathWide = $('mdrvOverlayPathWide');
  const overlayPathGuide = $('mdrvOverlayPathGuide');
  const overlayEndpoint = $('mdrvOverlayEndpoint');
  const overlayStartPoint = $('mdrvOverlayStartPoint');
  const overlayCurveLabel = $('mdrvOverlayCurveLabel');
  const overlayThrottleFill = $('mdrvOverlayThrottleFill');
  const overlaySteeringFill = $('mdrvOverlaySteeringFill');
  const overlayThrottleValue = $('mdrvOverlayThrottleValue');
  const overlaySteeringValue = $('mdrvOverlaySteeringValue');
  const overlayLeftValue = $('mdrvOverlayLeftValue');
  const overlayRightValue = $('mdrvOverlayRightValue');
  const driveDebugPanel = $('mdrvDriveDebugPanel');
  const overlayDebugSource = $('mdrvOverlayDebugSource');
  const overlayDebugSteering = $('mdrvOverlayDebugSteering');
  const overlayDebugThrottle = $('mdrvOverlayDebugThrottle');
  const overlayDebugLeft = $('mdrvOverlayDebugLeft');
  const overlayDebugRight = $('mdrvOverlayDebugRight');
  const previewModeDebug = $('mdrvPreviewModeDebug');
  const previewCameraDebug = $('mdrvPreviewCameraDebug');
  const previewAgeDebug = $('mdrvPreviewAgeDebug');
  const previewFpsDebug = $('mdrvPreviewFpsDebug');
  const previewLoopDebug = $('mdrvPreviewLoopDebug');
  const overlaySettingsOpen = $('mdrvOverlaySettingsOpen');
  const overlaySettingsPopup = $('mdrvOverlaySettingsPopup');
  const overlaySettingsClose = $('mdrvOverlaySettingsClose');
  const overlaySettingsApply = $('mdrvOverlaySettingsApply');
  const overlaySettingsReset = $('mdrvOverlaySettingsReset');
  const overlaySettingsStatus = $('mdrvOverlaySettingsStatus');
  const overlayLengthScale = $('mdrvOverlayLengthScale');
  const overlayTurnRateVisualScale = $('mdrvOverlayTurnRateVisualScale');
  const overlayPathWidth = $('mdrvOverlayPathWidth');
  const overlayBaseY = $('mdrvOverlayBaseY');
  const overlayHorizonY = $('mdrvOverlayHorizonY');
  const overlayPerspectiveScale = $('mdrvOverlayPerspectiveScale');
  const overlayOpacity = $('mdrvOverlayOpacity');
  let dragging = false;
  let lastSentAt = 0;
  const STOP_COMMAND = { steering: 0, throttle: 0 };
  const STOP_OUTPUT = { left: 0, right: 0 };
  let lastPayload = { ...STOP_COMMAND };
  let lastMotorOutput = { ...STOP_OUTPUT };
  let recordingRunning = Boolean(initialStatus.recording?.running);
  let confirmedRecording = null;
  const recordingGate = window.PiSDRecordingReader.createRecordingGate();
  const v17Capture = document.body.dataset.pisdV17 === 'manual' ?
    window.PiSDRecordingReader.createV17CaptureHUD({record: recordButton, snapshot: $('mdrvCaptureFrame'), indicator: recordingIndicator}) : null;
  let recordingCollections = { recordings: [], snapshots: [] };
  const folderReader = window.PiSDRecordingReader.createReader();
  const PREVIEW_STALE_MS = 2500;
  const PREVIEW_METRICS_MS = 850;
  const PREVIEW_IDLE_SRC = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1280 720'%3E%3Crect width='1280' height='720' fill='%23020617'/%3E%3Ctext x='640' y='340' fill='%2394a3b8' font-family='Arial,sans-serif' font-size='42' text-anchor='middle'%3EPreview idle%3C/text%3E%3Ctext x='640' y='398' fill='%2364748b' font-family='Arial,sans-serif' font-size='26' text-anchor='middle'%3EPress Start live%3C/text%3E%3C/svg%3E".replace('Press Start live', document.body.dataset.pisdV17 === 'manual' ? 'Connecting camera' : 'Press Start live');
  let currentPreviewMode = "idle";
  let overlaySettings = { ...DEFAULTS.overlay };
  let latestMotorSettings = { ...DEFAULT_MOTOR_SETTINGS };
  let overlayPersistTimer = 0;
  let lastOverlaySource = 'stopped';
  let manualDriveActive = false;
  let failSafeStopSent = false;
  let previewMetricsTimer = 0;
  let previewMetricsInFlight = false;
  let lastPreviewSeq = null;
  let lastPreviewSeqAt = 0;
  let lastPreviewFps = null;
  let lastPreviewStats = null;
  let lastPreviewImageLoadAt = 0;
  // R32: diagnostic-only polling. It does not arm, stop or command motors.
  let lastReadinessStatus = initialStatus;
  let readinessPollBusy = false;
  let readinessOffline = false;
  function renderOperatingReadiness(status = lastReadinessStatus, offline = readinessOffline) {
    readinessOffline = offline;
    window.PiSDV17CapturePlacement?.observeMotor(status, offline);
    window.PiSDV17ManualPrediction?.observe(status, offline);
    window.PiSDV17PhysicalManual?.observe(status, offline);
    const readiness = window.PiSDOperatingReadiness.projectReadiness(status, {
      screen: 'manual', confirmed: Boolean(arm?.checked), offline,
      actionAuthorization: Boolean(window.PiSDV17DriveAuthority)
    });
    for (const [key, id] of Object.entries({
      runtime: 'mdrvHardware',
      camera: 'mdrvReadyCamera', model: 'mdrvReadyModel',
      source: 'mdrvReadySource', motor: 'mdrvReadyMotor', reason: 'mdrvReadyReason'
    })) {
      const element = $(id);
      if (!element) continue;
      if (element.textContent !== readiness[key].text) element.textContent = readiness[key].text;
      if (element.dataset.tone !== readiness[key].tone) element.dataset.tone = readiness[key].tone;
    }
    // Keep the compact telemetry strip aligned with the verified readiness read.
    for (const [id, value] of Object.entries({
      mdrvCameraState: status?.camera?.running ? 'run' : (status?.camera?.backend || 'off'),
      mdrvMotorState: status?.motor?.adapter || 'unknown',
      mdrvCameraFps: status?.camera?.measured_capture_fps ?? status?.camera?.fps ?? 'n/a'
    })) {
      const element = $(id);
      const text = readiness.isVerified ? String(value) : 'Unverified';
      if (element && element.textContent !== text) element.textContent = text;
    }
    if (window.PiSDV17DriveAuthority) updateLock();
  }
  async function pollOperatingReadiness() {
    if (readinessPollBusy || document.hidden) return;
    readinessPollBusy = true;
    const recordingRead = recordingGate.read();
    try {
      const response = await fetch('/api/status', { cache: 'no-store' });
      if (!response.ok) throw new Error('status request failed');
      const status = await response.json();
      if (!status || status.app !== 'PiSD') throw new Error('invalid PiSD status');
      lastReadinessStatus = status;
      renderOperatingReadiness(status, false);
      window.PiSDV17DriveAuthority?.observe(status, false);
      if (recordingGate.accept(recordingRead)) renderRecording(status.recording);
    } catch (error) {
      renderOperatingReadiness(lastReadinessStatus, true);
      window.PiSDV17DriveAuthority?.observe(lastReadinessStatus, true);
      if (recordingGate.accept(recordingRead)) v17Capture?.unverified();
    } finally {
      readinessPollBusy = false;
    }
  }

  // PiSD_0_9_1: keyboard driving state. Up/Down adjust live throttle
  // by fixed steps; Left/Right ramp steering linearly while held, then
  // release returns steering to centre in the same 0.8 s scale.
  const KEYBOARD_THROTTLE_STEP = 0.05;
  const KEYBOARD_STEERING_FULL_SCALE_MS = 800;
  let keyboardThrottle = 0;
  let keyboardSteering = 0;
  let keyboardLeftHeld = false;
  let keyboardRightHeld = false;
  let keyboardLoopHandle = 0;
  let keyboardLastFrameAt = 0;
  const manualLease = window.PiSDManualLease.create({
    fetchImpl: (path, options) => window.PiSDV17Transition?.request(path, options) ?? fetch(path, options),
    active: () => !document.hidden && Boolean(arm?.checked) && (dragging || manualDriveActive),
    onLost: () => { void resetKeyboardControl('manual-lease-lost'); },
  });

  const OVERLAY_CONTROL_BINDINGS = [
    ['turn_rate_visual_scale', overlayTurnRateVisualScale],
    ['path_length_scale', overlayLengthScale],
    ['path_width_scale', overlayPathWidth],
    ['base_y', overlayBaseY],
    ['horizon_y', overlayHorizonY],
    ['perspective_scale', overlayPerspectiveScale],
    ['opacity', overlayOpacity],
  ];
  function isOk(code) { return String(code || '').startsWith('PISD-OK'); }
  function clamp(value, min, max, fallback = 0) {
    const n = Number(value);
    return Number.isFinite(n) ? Math.max(min, Math.min(max, n)) : fallback;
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
  function maxSpeedLimit() {
    return clamp(readRuntimeLocal().manual_drive?.max_speed_limit || DEFAULTS.max_speed_limit, 0.1, 1.0, DEFAULTS.max_speed_limit);
  }
  function setCode(target, code) {
    const value = code || 'PISD-OK-000';
    const element = typeof target === 'string' ? document.querySelector(`[data-code-for="${target}"]`) : target;
    if (!element) return;
    element.textContent = value;
    element.dataset.state = isOk(value) ? 'ok' : 'error';
  }
  function setGlobalCode(code) { setCode(globalCode, code); }

  function shortPath(value) {
    const text = String(value || '');
    if (text.length <= 72) return text;
    return `...${text.slice(-69)}`;
  }

  // R47: display only bounded server-supplied tracing metadata.
  function appendRequestTrace(payload, status) {
    const id = String(payload?.correlation_id || '');
    const short = $('mdrvShortStatus');
    if (!/^[0-9a-f]{16}$/.test(id) || !short?.parentNode) return;
    const details = document.createElement('details');
    details.id = 'mdrvTraceDetails';
    const summary = document.createElement('summary');
    summary.textContent = 'Error details';
    const text = document.createElement('span');
    const operation = String(payload?.operation || '');
    const safeOperation = /^[a-zA-Z0-9_.-]{1,64}$/.test(operation) ? operation : 'unknown';
    const code = String(payload?.code || '');
    text.textContent = ' Ref ' + id + ' · ' + safeOperation +
      ' · HTTP ' + Number(status || 0) +
      (/^[A-Z0-9_-]{1,48}$/.test(code) ? ' · ' + code : '');
    details.appendChild(summary);
    details.appendChild(text);
    short.parentNode.insertBefore(details, short.nextSibling);
  }

  function setShortStatus(message, code = 'PISD-OK-000') {
    $('mdrvTraceDetails')?.remove();
    const short = $('mdrvShortStatus');
    if (short) {
      short.textContent = message;
      short.dataset.state = isOk(code) ? 'ok' : 'error';
    }
    setGlobalCode(code);
  }

  function showCaptureNotice(message, code = 'PISD-OK-000') {
    if (!captureNotice) return;
    captureNotice.textContent = message;
    captureNotice.dataset.state = isOk(code) ? 'ok' : 'error';
    captureNotice.classList.add('is-visible');
    setShortStatus(message, code);
  }

  function showFilesNotice(message, code = 'PISD-OK-000') {
    if (filesNotice) {
      filesNotice.textContent = message;
      filesNotice.dataset.state = isOk(code) ? 'ok' : 'error';
    }
    setCode('files', code);
  }

  function formatBytes(bytes) {
    const value = Number(bytes || 0);
    if (!Number.isFinite(value) || value <= 0) return '0 B';
    const units = ['B', 'KB', 'MB', 'GB'];
    let scaled = value;
    let unit = 0;
    while (scaled >= 1024 && unit < units.length - 1) {
      scaled /= 1024;
      unit += 1;
    }
    return `${scaled >= 10 || unit === 0 ? scaled.toFixed(0) : scaled.toFixed(1)} ${units[unit]}`;
  }

  function formatDateTime(value) {
    const parsed = Date.parse(String(value || ''));
    if (!Number.isFinite(parsed)) return 'n/a';
    return new Date(parsed).toLocaleString(undefined, { hour12: false });
  }

  function folderDisplayName(item, kind) {
    if (!item) return 'No folder selected';
    const prefix = kind === 'snapshot' ? 'Snapshot' : 'Recording';
    return `${prefix}: ${item.label || item.date || item.id || 'folder'}`;
  }

  function setFileActionButtons(item) {
    const hasItem = folderReader.verified() && Boolean(item && item.id);
    const running = Boolean(item?.running);
    if (downloadZipButton) downloadZipButton.disabled = !hasItem;
    if (deleteFolderButton) {
      deleteFolderButton.disabled = !hasItem || running || window.PiDriveDestructive.busy(deleteFolderButton);
      deleteFolderButton.title = running
        ? 'Stop the active recording before deleting this folder.'
        : 'Delete the selected folder inside the PiSD recordings root.';
    }
  }

  function updateSelectedFileDetails() {
    const { kind, id, item } = selectedFileItem();
    const state = !item ? 'empty' : (!folderReader.verified() ? 'unverified' : (item.running ? 'running' : 'ready'));
    if (fileSummary) fileSummary.dataset.state = state;
    if (fileSummaryName) fileSummaryName.textContent = folderDisplayName(item, kind);
    if (fileSummaryFrames) fileSummaryFrames.textContent = item ? String(Number(item.frame_count || 0)) : '0';
    if (fileSummarySize) fileSummarySize.textContent = item ? formatBytes(item.bytes) : '0 B';
    if (fileSummaryModified) fileSummaryModified.textContent = item ? formatDateTime(item.modified_at_utc || item.started_at_utc) : 'n/a';
    if (fileSummaryId) fileSummaryId.textContent = item ? shortPath(id || item.id) : 'n/a';
    if (fileSummaryZip) fileSummaryZip.textContent = item ? shortPath(item.download_name || `PiSD_${kind}_${String(id || item.id).replaceAll('/', '_')}.zip`) : 'n/a';
    setFileActionButtons(item);
    return { kind, id, item };
  }

  function parseFrameAgeMs(lastFrameAt) {
    const parsed = Date.parse(String(lastFrameAt || ''));
    if (!Number.isFinite(parsed)) return null;
    return Math.max(0, Date.now() - parsed);
  }

  function formatFrameAge(ageMs) {
    if (!Number.isFinite(ageMs)) return 'n/a';
    if (ageMs < 1000) return `${Math.round(ageMs)} ms`;
    return `${(ageMs / 1000).toFixed(1)} s`;
  }

  function formatPreviewFps(value) {
    const n = Number(value);
    return Number.isFinite(n) && n > 0 ? n.toFixed(1) : 'n/a';
  }

  // 0.4.9: data-preview-state / data-preview-mode are the browser-side truth markers for preview health.
  function updatePreviewDebug({ mode = currentPreviewMode, cameraRunning = null, frameAgeMs = null, fps = null, loopActive = false, state = 'idle', frameSeq = null } = {}) {
    currentPreviewMode = mode;
    if (previewFrame) {
      previewFrame.dataset.previewMode = mode;
      previewFrame.dataset.previewState = state;
      if (frameSeq !== null && frameSeq !== undefined) previewFrame.dataset.previewSeq = String(frameSeq);
    }
    if (preview) preview.dataset.previewMode = mode;
    if (previewModeDebug) previewModeDebug.textContent = mode;
    if (previewCameraDebug) previewCameraDebug.textContent = cameraRunning === null ? 'unknown' : (cameraRunning ? 'yes' : 'no');
    if (previewAgeDebug) previewAgeDebug.textContent = formatFrameAge(frameAgeMs);
    if (previewFpsDebug) previewFpsDebug.textContent = formatPreviewFps(fps);
    if (previewLoopDebug) previewLoopDebug.textContent = loopActive ? 'on' : 'off';
  }

  function estimatePreviewFps(stats, nowMs = performance.now()) {
    const seq = Number(stats?.frame_seq);
    const serverMeasured = Number(stats?.measured_capture_fps);
    if (!Number.isFinite(seq)) return Number.isFinite(serverMeasured) ? serverMeasured : null;
    if (lastPreviewSeq === null) {
      lastPreviewSeq = seq;
      lastPreviewSeqAt = nowMs;
      return Number.isFinite(serverMeasured) ? serverMeasured : null;
    }
    const elapsed = Math.max(0.001, (nowMs - lastPreviewSeqAt) / 1000);
    const delta = seq - lastPreviewSeq;
    if (delta > 0) {
      lastPreviewFps = delta / elapsed;
      lastPreviewSeq = seq;
      lastPreviewSeqAt = nowMs;
    } else if (Number.isFinite(serverMeasured) && serverMeasured > 0 && lastPreviewFps === null) {
      lastPreviewFps = serverMeasured;
    }
    return lastPreviewFps;
  }

  function previewStateFromCamera(camera = {}, stats = camera) {
    const running = Boolean(camera.running ?? stats.running);
    const frameAgeMs = parseFrameAgeMs(stats.last_frame_at ?? camera.last_frame_at);
    if (currentPreviewMode === 'idle') return 'idle';
    if (!running) return 'camera-off';
    if (Number.isFinite(frameAgeMs) && frameAgeMs > PREVIEW_STALE_MS) return 'stale';
    return 'active';
  }

  function renderPreviewFromStatus(status) {
    const camera = status?.camera || {};
    const frameAgeMs = parseFrameAgeMs(camera.last_frame_at);
    const fps = Number(camera.measured_capture_fps ?? camera.fps);
    const state = previewStateFromCamera(camera);
    updatePreviewDebug({
      mode: currentPreviewMode,
      cameraRunning: Boolean(camera.running),
      frameAgeMs,
      fps: Number.isFinite(fps) ? fps : null,
      loopActive: Boolean(previewMetricsTimer),
      state,
      frameSeq: camera.frame_seq,
    });
  }

  function setPreviewIdle(message = 'Preview idle. Press Start live.') {
    currentPreviewMode = 'idle';
    if (preview) preview.src = PREVIEW_IDLE_SRC;
    stopPreviewMetricsLoop();
    updatePreviewDebug({ mode: 'idle', cameraRunning: null, frameAgeMs: null, fps: null, loopActive: false, state: 'idle' });
    setShortStatus(message, 'PISD-OK-000');
  }

  async function refreshPreviewMetrics() {
    if (previewMetricsInFlight) return;
    previewMetricsInFlight = true;
    try {
      const response = await fetch(`/api/camera/fps-stats?t=${Date.now()}`, { cache: 'no-store' });
      const payload = await response.json();
      const stats = payload.stats || {};
      lastPreviewStats = stats;
      const now = performance.now();
      const fps = estimatePreviewFps(stats, now);
      const frameAgeMs = parseFrameAgeMs(stats.last_frame_at);
      const cameraRunning = Boolean(payload.camera?.running ?? true);
      const state = previewStateFromCamera({ running: cameraRunning, last_frame_at: stats.last_frame_at }, stats);
      updatePreviewDebug({ mode: currentPreviewMode, cameraRunning, frameAgeMs, fps, loopActive: Boolean(previewMetricsTimer), state, frameSeq: stats.frame_seq });
      if (state === 'stale' && currentPreviewMode === 'live') {
        setShortStatus('Preview stale: camera is running but no fresh frame has arrived recently.', 'PISD-CAM-006');
      }
    } catch (_err) {
      updatePreviewDebug({ mode: currentPreviewMode, cameraRunning: null, frameAgeMs: null, fps: null, loopActive: Boolean(previewMetricsTimer), state: 'error' });
    } finally {
      previewMetricsInFlight = false;
    }
  }

  function startPreviewMetricsLoop() {
    if (previewMetricsTimer) return;
    refreshPreviewMetrics();
    previewMetricsTimer = window.setInterval(refreshPreviewMetrics, PREVIEW_METRICS_MS);
    updatePreviewDebug({ mode: currentPreviewMode, loopActive: true, state: previewFrame?.dataset.previewState || 'active' });
  }

  function stopPreviewMetricsLoop() {
    if (!previewMetricsTimer) return;
    window.clearInterval(previewMetricsTimer);
    previewMetricsTimer = 0;
  }

  function formatSigned(value) {
    const n = Number(value);
    const safe = Number.isFinite(n) ? Math.max(-1, Math.min(1, n)) : 0;
    return `${safe >= 0 ? '+' : ''}${safe.toFixed(2)}`;
  }


  function normaliseManualCommand(command = STOP_COMMAND) {
    const source = command && typeof command === 'object' ? command : STOP_COMMAND;
    return {
      steering: clamp(source.steering ?? 0, -1, 1, 0),
      throttle: clamp(source.throttle ?? 0, -1, 1, 0),
      steer_mix: clamp(source.steer_mix ?? 1.0, 0, 1, 1.0),
    };
  }

  function intendedMotorOutputFrom(source = STOP_OUTPUT) {
    const data = source && typeof source === 'object' ? source : STOP_OUTPUT;
    return {
      left: clamp(data.left_intended ?? data.intended_left ?? data.last_intended_left ?? data.left ?? data.last_left ?? 0, -1, 1, 0),
      right: clamp(data.right_intended ?? data.intended_right ?? data.last_intended_right ?? data.right ?? data.last_right ?? 0, -1, 1, 0),
    };
  }

  function normaliseMotorOutput(output = STOP_OUTPUT) {
    return intendedMotorOutputFrom(output);
  }

  function driveStateIsMoving(command = lastPayload, output = lastMotorOutput) {
    const cmd = normaliseManualCommand(command);
    const out = normaliseMotorOutput(output);
    return Math.abs(cmd.steering) >= 0.02
      || Math.abs(cmd.throttle) >= 0.02
      || Math.abs(out.left) >= 0.02
      || Math.abs(out.right) >= 0.02;
  }

  function setDriveState(command = STOP_COMMAND, output = STOP_OUTPUT, sourceHint = 'manual intent') {
    lastPayload = normaliseManualCommand(command);
    lastMotorOutput = normaliseMotorOutput(output);
    manualDriveActive = driveStateIsMoving(lastPayload, lastMotorOutput);
    if (manualDriveActive) failSafeStopSent = false;
    renderMotorSignals(lastPayload, lastMotorOutput, sourceHint);
  }

  function setStoppedDriveState(sourceHint = 'stopped') {
    setKnob(0, 0);
    setDriveState(STOP_COMMAND, STOP_OUTPUT, sourceHint);
  }

  function overlaySourceText(command, output, sourceHint = 'manual intent') {
    const steering = Math.abs(Number(command?.steering || 0));
    const throttle = Math.abs(Number(command?.throttle || 0));
    const left = Math.abs(Number(output?.left || 0));
    const right = Math.abs(Number(output?.right || 0));
    if (steering < 0.02 && throttle < 0.02 && left < 0.02 && right < 0.02) return 'stopped';
    return sourceHint || 'manual intent';
  }

  function renderOverlayDebug(command, output, sourceHint = 'manual intent') {
    const source = overlaySourceText(command, output, sourceHint);
    lastOverlaySource = source;
    if (driveDebugPanel) driveDebugPanel.dataset.overlaySource = source.replace(/\s+/g, '-');
    if (overlayDebugSource) overlayDebugSource.textContent = source;
    if (overlayDebugSteering) overlayDebugSteering.textContent = formatSigned(command?.steering || 0);
    if (overlayDebugThrottle) overlayDebugThrottle.textContent = formatSigned(command?.throttle || 0);
    if (overlayDebugLeft) overlayDebugLeft.textContent = formatSigned(output?.left || 0);
    if (overlayDebugRight) overlayDebugRight.textContent = formatSigned(output?.right || 0);
    if (previewFrame) previewFrame.dataset.overlaySource = source.replace(/\s+/g, '-');
    return source;
  }

  function renderMotorSignals(command = lastPayload, output = lastMotorOutput, sourceHint = 'manual intent') {
    const steering = Number(command?.steering || 0);
    const throttle = Number(command?.throttle || 0);
    const left = Number(output?.left || 0);
    const right = Number(output?.right || 0);
    const source = renderOverlayDebug({ steering, throttle }, { left, right }, sourceHint);
    if (intentOut) intentOut.textContent = `S ${formatSigned(steering)} / T ${formatSigned(throttle)}`;
    if (motorOut) motorOut.textContent = `Intent L ${formatSigned(left)} / R ${formatSigned(right)}`;
    updateDriveOverlay({ steering, throttle, steer_mix: command?.steer_mix ?? 1.0 }, { left, right }, source);
  }


  function overlayNumber(value, fallback) {
    const n = Number(value);
    return Number.isFinite(n) ? n : fallback;
  }

  function finiteOverlayValue(value, fallback) {
    const number = overlayNumber(value, fallback);
    return Number.isFinite(number) ? number : fallback;
  }

  function normaliseOverlaySettings(raw = {}) {
    const source = raw && typeof raw === 'object' ? raw : {};
    const next = {
      enabled: String(source.enabled ?? DEFAULTS.overlay.enabled).toLowerCase() !== 'false' && !['0', 'no', 'off'].includes(String(source.enabled ?? DEFAULTS.overlay.enabled).toLowerCase()),
    };
    const legacyTightness = source.turn_rate_visual_scale ?? (
      source.curve_strength !== undefined
        ? (overlayNumber(source.curve_strength, 3.35) / 3.35) * DEFAULTS.overlay.turn_rate_visual_scale
        : undefined
    );
    for (const [key] of OVERLAY_CONTROL_BINDINGS) {
      const value = key === 'turn_rate_visual_scale' && legacyTightness !== undefined ? legacyTightness : source[key];
      next[key] = finiteOverlayValue(value ?? DEFAULTS.overlay[key], DEFAULTS.overlay[key]);
    }
    return next;
  }

  function boundedOpacity(value, fallback = DEFAULTS.overlay.opacity) {
    return clamp(value, 0, 1, fallback);
  }

  function setOverlaySettingsStatus(message) {
    if (overlaySettingsStatus) overlaySettingsStatus.textContent = message;
  }

  function writeOverlayControls() {
    for (const [key, control] of OVERLAY_CONTROL_BINDINGS) {
      if (control) control.value = Number.isFinite(Number(overlaySettings[key])) ? String(overlaySettings[key]) : '';
    }
  }

  function applyOverlayCalibration(settings = overlaySettings, persist = false) {
    overlaySettings = normaliseOverlaySettings(settings);
    writeOverlayControls();
    if (previewFrame) previewFrame.style.setProperty('--mdrv-overlay-calibrated-opacity', String(boundedOpacity(overlaySettings.opacity)));
    setOverlayEnabled(overlaySettings.enabled, false);
    updateDriveOverlay(lastPayload, lastMotorOutput, lastOverlaySource);
    if (persist) {
      persistOverlaySettingsSoon();
      setOverlaySettingsStatus('Applied 7 visual-only controls and queued to save');
    }
  }

  function resetOverlayDraft(keys) {
    for (const [key, control] of OVERLAY_CONTROL_BINDINGS) {
      if (keys.includes(key) && control && Number.isFinite(Number(DEFAULTS.overlay[key]))) {
        control.value = String(DEFAULTS.overlay[key]);
      }
    }
    setOverlaySettingsStatus('Draft reset — Apply visual calibration to save.');
  }

  function readOverlayCalibrationFromControls() {
    const next = { ...overlaySettings };
    for (const [key, control] of OVERLAY_CONTROL_BINDINGS) {
      if (!control) continue;
      const n = Number(control.value);
      next[key] = finiteOverlayValue(Number.isFinite(n) ? n : DEFAULTS.overlay[key], DEFAULTS.overlay[key]);
    }
    return normaliseOverlaySettings(next);
  }

  function overlaySettingsForRecording() {
    return normaliseOverlaySettings(overlaySettings);
  }

  async function openOverlaySettingsPopup() {
    if (!overlaySettingsPopup) return;
    if (window.PiSDV17Transition) {
      if (!await window.PiSDV17Transition.pause()) return;
      // Remain disarmed for the entire settings dialog lifetime.
      if (arm) arm.disabled = true;
    }
    writeOverlayControls();
    overlaySettingsPopup.hidden = false;
    document.body.classList.add('mdrv-overlay-settings-open-body');
    setOverlaySettingsStatus('Ready - tune shape, then camera alignment, then opacity');
    overlayTurnRateVisualScale?.focus?.();
  }

  function closeOverlaySettingsPopup() {
    if (!overlaySettingsPopup) return;
    overlaySettingsPopup.hidden = true;
    document.body.classList.remove('mdrv-overlay-settings-open-body');
    if (window.PiSDV17Transition && arm) arm.disabled = false;
    overlaySettingsOpen?.focus?.();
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
    const direction = throttle < -0.02 ? 'REV' : throttle > 0.02 ? 'FWD' : 'TURN';
    if (steeringAbs < 0.08) return direction;
    return `${direction} ${steering < 0 ? 'LEFT' : 'RIGHT'}`;
  }

  function curveLabelText(throttle, steering) {
    const throttleAbs = Math.abs(throttle);
    const steeringAbs = Math.abs(steering);
    if (throttleAbs < 0.02 && steeringAbs < 0.02) return 'hold';
    if (steeringAbs < 0.06) return 'straight';
    const tightness = steeringAbs > 0.72 ? 'tight' : steeringAbs > 0.38 ? 'medium' : 'gentle';
    const turn = steering < 0 ? 'left' : 'right';
    return `${tightness} ${turn}`;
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
      settings: overlaySettings,
      defaults: DEFAULTS.overlay,
      motorSettings: latestMotorSettings,
    });
  }

  function drawIntendedPath(throttle, steering) {
    // Isolated physical candidate rendering belongs to the cockpit.
    if (document.body.dataset.v17PhysicalCandidate === 'true') return;
    if (!overlayPath) return;
    const safeThrottle = clamp(throttle, -1, 1, 0);
    const safeSteering = clamp(steering, -1, 1, 0);
    const steeringAbs = Math.abs(safeSteering);
    const movingForward = safeThrottle >= 0.02;
    const movingReverse = safeThrottle < -0.02;
    const { leftPath, rightPath, centerPath, surfacePath, start, end, curve, speed, turnIntent, steeringMode } = roadGuideGeometry(safeThrottle, safeSteering);
    const calibratedOpacity = boundedOpacity(overlaySettings.opacity || DEFAULTS.overlay.opacity);
    const widthScale = Math.max(0.05, Math.abs(overlaySettings.path_width_scale || 1.0));
    const opacity = movingReverse ? '0' : (movingForward || steeringAbs >= 0.02 ? String(calibratedOpacity) : String(Math.max(0.12, calibratedOpacity * 0.26)));

    if (overlaySurface) {
      overlaySurface.setAttribute('d', surfacePath);
      overlaySurface.style.opacity = movingReverse ? '0' : (movingForward ? String(Math.max(0.16, calibratedOpacity * 0.36)) : String(Math.max(0.04, calibratedOpacity * 0.10)));
    }
    if (overlayPathWide) {
      overlayPathWide.setAttribute('d', leftPath);
      overlayPathWide.style.opacity = opacity;
      overlayPathWide.style.strokeDasharray = 'none';
      overlayPathWide.style.strokeWidth = String(2.25 * widthScale);
    }
    if (overlayPathGuide) {
      overlayPathGuide.setAttribute('d', rightPath);
      overlayPathGuide.style.opacity = opacity;
      overlayPathGuide.style.strokeDasharray = 'none';
      overlayPathGuide.style.strokeWidth = String(2.25 * widthScale);
    }
    overlayPath.setAttribute('d', centerPath);
    overlayPath.style.opacity = movingReverse ? '0' : (movingForward ? String(Math.max(0.18, calibratedOpacity * 0.34)) : String(Math.max(0.08, calibratedOpacity * 0.16)));
    overlayPath.style.strokeDasharray = movingForward ? 'none' : '6 8';
    overlayPath.style.strokeWidth = String((1.15 + speed * 0.38) * widthScale);
    if (overlayStartPoint) {
      overlayStartPoint.setAttribute('cx', start.x.toFixed(2));
      overlayStartPoint.setAttribute('cy', start.y.toFixed(2));
      overlayStartPoint.style.opacity = movingReverse ? '0' : overlayPath.style.opacity;
    }
    if (overlayEndpoint) {
      overlayEndpoint.setAttribute('cx', end.x.toFixed(2));
      overlayEndpoint.setAttribute('cy', end.y.toFixed(2));
      overlayEndpoint.style.opacity = movingReverse ? '0' : overlayPath.style.opacity;
    }
    if (overlayCurveLabel) {
      if (movingReverse) {
        overlayCurveLabel.textContent = 'reverse · guide hidden';
      } else {
        const curveText = Math.abs(curve) < 0.08 ? 'trapezium' : `road curve ${Math.abs(curve).toFixed(2)}`;
        const modeText = steeringMode === 'arcade_mix' ? 'arcade overlay' : `turn ${Math.abs(Number(turnIntent || 0)).toFixed(2)}`;
        overlayCurveLabel.textContent = `${curveLabelText(safeThrottle, safeSteering)} · ${modeText} · ${curveText}`;
      }
    }
    if (previewFrame) {
      previewFrame.dataset.overlayMotion = movingForward ? 'forward' : (movingReverse ? 'reverse' : 'stopped');
    }
  }

  function updateDriveOverlay(command = lastPayload, output = lastMotorOutput, sourceHint = 'manual intent') {
    const steering = clamp(command?.steering ?? 0, -1, 1, 0);
    const throttle = clamp(command?.throttle ?? 0, -1, 1, 0);
    const left = clamp(output?.left ?? 0, -1, 1, 0);
    const right = clamp(output?.right ?? 0, -1, 1, 0);
    const moving = Math.abs(throttle) >= 0.02;
    const source = renderOverlayDebug({ steering, throttle }, { left, right }, sourceHint);
    if (overlayMode) overlayMode.textContent = source === 'stopped' ? 'STOPPED' : driveModeText(throttle, steering);
    if (overlayThrottleValue) overlayThrottleValue.textContent = formatSigned(throttle);
    if (overlaySteeringValue) overlaySteeringValue.textContent = formatSigned(steering);
    if (overlayLeftValue) overlayLeftValue.textContent = formatSigned(left);
    if (overlayRightValue) overlayRightValue.textContent = formatSigned(right);
    setSignedFill(overlayThrottleFill, throttle);
    setSignedFill(overlaySteeringFill, steering);
    drawIntendedPath(throttle, steering);
  }

  function setOverlayEnabled(enabled, persist = true) {
    overlaySettings.enabled = Boolean(enabled);
    if (!previewFrame || !overlayToggle) return;
    previewFrame.classList.toggle('mdrv-overlay-enabled', overlaySettings.enabled);
    const guideLabel = document.body.dataset.pisdV17 === 'manual' ? 'Command guide: ' : 'Overlay: ';
    const label = overlayToggle.querySelector?.('[data-v17-guide-label]') || overlayToggle;
    label.textContent = guideLabel + (overlaySettings.enabled ? 'On' : 'Off');
    overlayToggle.setAttribute('aria-pressed', overlaySettings.enabled ? 'true' : 'false');
    overlayToggle.dataset.state = overlaySettings.enabled ? 'on' : 'off';
    if (persist) persistOverlaySettingsSoon();
  }

  function renderMotorSignalsFromStatus(status) {
    const motor = status?.motor || {};
    const hasServerCommand = motor.last_command && typeof motor.last_command === 'object';
    let command = hasServerCommand ? motor.last_command : lastPayload;
    const output = intendedMotorOutputFrom(motor);
    if (!hasServerCommand && Math.abs(Number(output.left || 0)) < 0.02 && Math.abs(Number(output.right || 0)) < 0.02) {
      command = STOP_COMMAND;
    }
    setDriveState(command, output, 'live status');
  }

  function renderMotorSignalsFromApiResponse(payload, fallbackCommand = lastPayload, sourceHint = 'live status') {
    const motor = payload?.motor || {};
    updateOverlayMotorSettings(motor);
    const command = motor.last_command || fallbackCommand || lastPayload;
    const output = intendedMotorOutputFrom({
      left_intended: payload?.left_intended,
      right_intended: payload?.right_intended,
      last_intended_left: motor.last_intended_left,
      last_intended_right: motor.last_intended_right,
      left: payload?.left,
      right: payload?.right,
      last_left: motor.last_left,
      last_right: motor.last_right,
    });
    setDriveState(command, output, sourceHint);
  }

  function selectedFileItem() {
    const kind = fileKind?.value || 'recording';
    const id = fileSelect?.value || '';
    const list = kind === 'snapshot' ? recordingCollections.snapshots : recordingCollections.recordings;
    const item = list.find(entry => entry.id === id) || null;
    return { kind, id, item };
  }

  function renderFileOptions() {
    if (!fileSelect) return;
    const kind = fileKind?.value || 'recording';
    const list = kind === 'snapshot' ? recordingCollections.snapshots : recordingCollections.recordings;
    const previous = fileSelect.value;
    fileSelect.innerHTML = '';
    if (!list.length) {
      const option = document.createElement('option');
      option.value = '';
      option.textContent = kind === 'snapshot' ? 'No snapshots — capture a frame' : 'No recordings — start a recording';
      fileSelect.appendChild(option);
      updateSelectedFileDetails();
      if (folderReader.verified()) showFilesNotice(kind === 'snapshot' ? 'No snapshots yet. Start live and capture a frame.' : 'No recordings yet. Start live, then Record.');
      return;
    }
    for (const item of list) {
      const option = document.createElement('option');
      option.value = item.id;
      const count = Number(item.frame_count || 0);
      const running = item.running ? ' ACTIVE' : '';
      option.textContent = `${item.date || ''}  ${item.label || item.id}  (${count} frames, ${formatBytes(item.bytes)})${running}`;
      fileSelect.appendChild(option);
    }
    if (previous && list.some(item => item.id === previous)) fileSelect.value = previous;
    const selected = updateSelectedFileDetails();
    if (folderReader.verified()) showFilesNotice(`Selected ${kind}: ${selected.item?.id || selected.item?.label || 'folder'}`);
  }

  async function refreshRecordingItems() {
    const pending = folderReader.read();
    updateSelectedFileDetails();
    showFilesNotice('Refreshing saved folders; actions unavailable until confirmed.');
    const result = await pending;
    if (!result || !folderReader.isCurrent(result.token)) return;
    if (result.error) {
      updateSelectedFileDetails();
      showFilesNotice('Could not load saved folders. Check the Pi connection, then Refresh. ' + result.error, 'PISD-REC-007');
      writeLog('recording items failed', {ok:false, code:'PISD-REC-007', message:result.error});
      return;
    }
    const {payload, status} = result;
    recordingCollections = payload.collections;
    renderFileOptions();
    const selectedKind = fileKind?.value === 'snapshot' ? 'snapshot' : 'recording';
    const visibleItems = selectedKind === 'snapshot' ? recordingCollections.snapshots : recordingCollections.recordings;
    if (visibleItems.length) showFilesNotice(`Loaded ${recordingCollections.recordings.length} recordings and ${recordingCollections.snapshots.length} snapshot folders.`, payload.code);
    writeLog('GET /api/recording/items', payload, status);
  }

  function downloadSelectedZip() {
    const { kind, id, item } = updateSelectedFileDetails();
    if (!folderReader.verified()) return;
    if (!id || !item) {
      showFilesNotice('Select a folder before downloading.', 'PISD-REC-008');
      return;
    }
    const url = `/api/recording/download.zip?kind=${encodeURIComponent(kind)}&id=${encodeURIComponent(id)}`;
    const size = formatBytes(item.bytes);
    showFilesNotice(`Preparing ${kind} zip: ${id} (${size}). Browser download should start shortly.`, 'PISD-OK-000');
    window.location.assign(url);
  }

  async function deleteSelectedFolder() {
    if (!folderReader.verified() || window.PiDriveDestructive.busy(deleteFolderButton)) return;
    const { kind, id, item } = updateSelectedFileDetails();
    if (!id || !item) {
      showFilesNotice('Select a folder before deleting.', 'PISD-REC-008');
      return;
    }
    if (item.running) {
      showFilesNotice('Stop the active recording before deleting its folder.', 'PISD-REC-009');
      return;
    }
    const label = item?.label || id;
    const details = `${Number(item.frame_count || 0)} frames, ${formatBytes(item.bytes)}, modified ${formatDateTime(item.modified_at_utc)}`;
    const ok = await window.PiDriveDestructive.confirm(deleteFolderButton, `Delete ${kind} folder?\n\n${label}\n${id}\n${details}\n\nOnly this selected PiSD recordings folder will be removed. This cannot be undone.`);
    if (!ok) { updateSelectedFileDetails(); return; }
    try {
      const current = selectedFileItem();
      if (!folderReader.verified() || current.kind !== kind || current.id !== id || !current.item || current.item.running) {
        showFilesNotice('Folder selection or availability changed. Refresh and confirm again.', 'PISD-REC-009');
        return;
      }
      if (deleteFolderButton) deleteFolderButton.disabled = true;
      showFilesNotice(`Deleting ${kind}: ${id}`, 'PISD-OK-000');
      const { payload } = await api('POST', '/api/recording/delete', { kind, id, confirm: true }, 'files');
      if (payload.ok === true) {
        folderReader.invalidate();
        const key = kind === 'snapshot' ? 'snapshots' : 'recordings';
        recordingCollections[key] = recordingCollections[key].filter(entry => entry.id !== id);
        renderFileOptions();
        await refreshRecordingItems();
        if (!folderReader.verified() && !folderReader.loading()) showFilesNotice(`Deleted ${kind}: ${id}; folder refresh unconfirmed. Refresh to continue.`, 'PISD-REC-007');
      } else {
        showFilesNotice(`Delete failed: ${payload.code || ''} ${payload.message || ''}`.trim(), payload.code || 'PISD-REC-009');
      }
    } catch (err) {
      showFilesNotice(`Delete failed: ${String(err)}`, 'PISD-REC-009');
      writeLog('recording delete failed', { ok: false, code: 'PISD-REC-009', message: String(err) });
    } finally {
      window.PiDriveDestructive.finish(deleteFolderButton);
      updateSelectedFileDetails();
    }
  }

  function updateRecordingIndicator(running) {
    if (!recordingIndicator) return;
    const state = running === true ? 'on' : running === false ? 'off' : 'unknown';
    recordingIndicator.dataset.recording = state;
    recordingIndicator.textContent = 'REC ' + state;
  }

  function readRuntimeLocal() {
    try { return JSON.parse(localStorage.getItem(SETTINGS_STORAGE_KEY) || '{}') || {}; }
    catch (_err) { return {}; }
  }

  function mergeSettingsObjects(base, partial) {
    const result = { ...(base || {}) };
    for (const [key, value] of Object.entries(partial || {})) {
      if (value && typeof value === 'object' && !Array.isArray(value) && result[key] && typeof result[key] === 'object' && !Array.isArray(result[key])) {
        result[key] = mergeSettingsObjects(result[key], value);
      } else {
        result[key] = value;
      }
    }
    return result;
  }

  function writeRuntimeLocal(partial) {
    const current = readRuntimeLocal();
    const next = mergeSettingsObjects(current, { ...partial, saved_at: new Date().toISOString() });
    localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(next));
    return next;
  }

  async function loadSettings() {
    let settings = null;
    try {
      const response = await fetch('/api/settings', { cache: 'no-store' });
      if (response.ok) {
        const payload = await response.json();
        if (payload.settings) {
          settings = payload.settings;
          localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(settings));
        }
      }
    } catch (_err) {}
    if (!settings) settings = readRuntimeLocal();
    const serverManual = settings.manual_drive || {};
    latestMotorSettings = normaliseMotorOverlaySettings({ ...DEFAULT_MOTOR_SETTINGS, ...(settings.motor || {}) });
    // Motor calibration controls live in Motor Tuning; Manual Drive only reads
    // the saved motor geometry for its visual overlay.
    const limit = clamp(serverManual.max_speed_limit || DEFAULTS.max_speed_limit, 0.1, 1.0, DEFAULTS.max_speed_limit);
    const manual = {
      ...DEFAULTS,
      ...serverManual,
      max_speed_limit: limit,
      speed: clamp(serverManual.speed ?? DEFAULTS.speed, 0.0, limit, DEFAULTS.speed),
      overlay: normaliseOverlaySettings(serverManual.overlay || DEFAULTS.overlay),
    };
    if (speed) { speed.max = String(manual.max_speed_limit); speed.value = manual.speed; }
    applyOverlayCalibration(manual.overlay, false);
    updateSliderLabels();
    if (window.PiSDPanelPresentation && settings.panel_presentation) window.PiSDPanelPresentation.apply(settings.panel_presentation);
  }

  async function persistManualSettings() {
    const limit = maxSpeedLimit();
    const manual_drive = {
      speed: clamp(speed?.value || DEFAULTS.speed, 0, limit, DEFAULTS.speed),
      max_speed_limit: limit,
      drag_send_interval_ms: DEFAULTS.drag_send_interval_ms,
      recording_fps: clamp(readRuntimeLocal().manual_drive?.recording_fps || DEFAULTS.recording_fps, 0.2, 30, DEFAULTS.recording_fps),
      overlay: normaliseOverlaySettings(overlaySettings),
    };
    writeRuntimeLocal({ manual_drive });
    try {
      const response = await fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ manual_drive }) });
      if (response.ok) {
        const payload = await response.json().catch(() => ({}));
        if (payload.settings) localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(payload.settings));
      }
    } catch (_err) {}
  }

  function persistOverlaySettingsSoon() {
    overlaySettings = normaliseOverlaySettings(overlaySettings);
    writeRuntimeLocal({ manual_drive: { overlay: overlaySettings } });
    window.clearTimeout(overlayPersistTimer);
    overlayPersistTimer = window.setTimeout(() => {
      fetch('/api/settings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ manual_drive: { overlay: overlaySettings } }),
      }).catch(() => {});
    }, 250);
  }

  function writeLog(action, payload, httpStatus = '') {
    const code = payload?.code || (httpStatus >= 400 ? 'PISD-API-002' : 'PISD-OK-000');
    setGlobalCode(code);
    setCode('log', code);
    const failed = Number(httpStatus) >= 400 || payload?.ok === false;
    // Avoid exporting raw server errors, runtime config and file paths in the log.
    const safeResponse = failed ? { ok: false, code, correlation_id: payload?.correlation_id || '', operation: payload?.operation || '' } : payload;
    if (log) log.textContent = JSON.stringify({ action, http_status: httpStatus, response: safeResponse }, null, 2);
    setShortStatus(failed ? `${action} failed. Check Pi status, then retry.` : `${action}: ${code} ${payload?.message || ''}`.trim(), code);
    if (failed) appendRequestTrace(payload, httpStatus);
  }

  async function api(method, path, body, codeTarget = 'log') {
    const options = { method, headers: {} };
    if (body !== undefined && method !== 'GET') {
      options.headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(body);
    }
    const response = await (window.PiSDV17Transition?.request(path, options) ?? fetch(path, options));
    const contentType = response.headers.get('content-type') || '';
    const payload = contentType.includes('application/json') ? await response.json() : { ok: response.ok, code: response.ok ? 'PISD-OK-000' : 'PISD-API-002', message: await response.text() };
    setCode(codeTarget, payload.code);
    const { manual_lease_id: _privateLease, ...loggedPayload } = payload;
    writeLog(`${method} ${path}`, loggedPayload, response.status);
    return { response, payload };
  }

  function renderRecording(incoming) {
    const recording = window.PiSDRecordingReader.retainConfirmedRecording(confirmedRecording, incoming);
    if (typeof recording.running === 'boolean') confirmedRecording = recording;
    const rec = recording.running === true;
    recordingRunning = rec;
    const recState = $('mdrvRecordingState');
    if (recState) recState.textContent = rec ? 'on' : recording.running === false ? 'off' : 'unknown';
    if (recordButton) {
      recordButton.textContent = rec ? 'Stop record' : 'Record';
      recordButton.classList.toggle('mdrv-recording-on', rec);
    }
    updateRecordingIndicator(recording.running);
    const count = recording.frame_count;
    const counter = $('mdrvRecordingCount');
    if (counter) counter.textContent = Number.isInteger(count) && count >= 0 ? `Frames: ${count} (last confirmed)` : 'Frames: unknown';
    const session = $('mdrvRecordingSession');
    if (session) session.textContent = window.PiSDRecordingReader.describeRecording(recording).sessionText;
    v17Capture?.observe(incoming);
  }

  function renderStatus(status, includeRecording = true) {
    lastReadinessStatus = status;
    renderOperatingReadiness(status, false);
    updateOverlayMotorSettings(status?.motor || {});
    if (includeRecording) renderRecording(status.recording);
    renderPreviewFromStatus(status);
    renderMotorSignalsFromStatus(status);
    setCode('status', status.code || 'PISD-OK-000');
    setGlobalCode(status.code || 'PISD-OK-000');
  }

  async function refreshStatus(userVisible = false) {
    const recordingRead = recordingGate.read();
    try {
      const { response, payload } = await api('GET', '/api/status', undefined, 'status');
      if (!response.ok || payload?.ok === false) throw new Error('Status read not confirmed');
      renderStatus(payload, recordingGate.accept(recordingRead));
      if (userVisible) {
        setShortStatus(`Status refreshed without touching camera preview or motor command: ${payload?.code || 'PISD-OK-000'}`, payload?.code || 'PISD-OK-000');
        await refreshRecordingItems();
      }
    } catch (err) {
      renderOperatingReadiness(lastReadinessStatus, true);
      if (recordingGate.accept(recordingRead)) v17Capture?.unverified();
      writeLog('refresh status failed', { ok: false, code: 'PISD-API-002', message: String(err) });
    }
  }

  function updateSliderLabels() {
    const limit = maxSpeedLimit();
    if (speed) { speed.max = String(limit); if (Number(speed.value) > limit) speed.value = String(limit); }
    if (speedOut) speedOut.textContent = currentSpeed().toFixed(2);
  }

  function currentSpeed() { return clamp(speed?.value || DEFAULTS.speed, 0, maxSpeedLimit(), DEFAULTS.speed); }
  function currentSteer() { return 1.0; }

  function updateLock() {
    const enabled = Boolean(arm?.checked);
    const available = enabled || Boolean(window.PiSDV17DriveAuthority?.canRequest(lastReadinessStatus, readinessOffline));
    pad?.classList.toggle('is-locked', !available);
    pad?.setAttribute('aria-disabled', String(!available));
    if (safetyText) safetyText.textContent = enabled
      ? 'Drag within the pad to drive. Release to stop. Keep the wheels lifted until calibration is complete.'
      : window.PiSDV17DriveAuthority
        ? 'Use intentional input to request driving authority. STOP is always active.'
        : 'Drag pad is locked until motor output is enabled. STOP is always active.';
  }

  function setPadReadouts(steering, throttle) {
    if (steeringOut) steeringOut.textContent = clamp(steering, -1, 1, 0).toFixed(2);
    if (throttleOut) throttleOut.textContent = clamp(throttle, -1, 1, 0).toFixed(2);
  }

  function setKnob(normX, normY, displayThrottle = null) {
    const clampedX = clamp(normX, -1, 1, 0);
    const clampedY = clamp(normY, -1, 1, 0);
    knob?.style.setProperty('--knob-left', `${(clampedX + 1) * 50}%`);
    knob?.style.setProperty('--knob-top', `${(clampedY + 1) * 50}%`);
    setPadReadouts(clampedX, displayThrottle === null ? -clampedY * currentSpeed() : displayThrottle);
    return { x: clampedX, y: clampedY };
  }

  function setKnobForCommand(steering, throttle) {
    const limit = Math.max(0.001, maxSpeedLimit());
    const safeSteering = clamp(steering, -1, 1, 0);
    const safeThrottle = clamp(throttle, -limit, limit, 0);
    setKnob(safeSteering, clamp(-safeThrottle / limit, -1, 1, 0), safeThrottle);
    return { steering: safeSteering, throttle: safeThrottle };
  }

  function payloadFromPointer(event) {
    const rect = pad.getBoundingClientRect();
    const safeWidth = Math.max(1, rect.width);
    const safeHeight = Math.max(1, rect.height);
    const x = ((event.clientX - rect.left) / safeWidth - 0.5) * 2;
    const y = ((event.clientY - rect.top) / safeHeight - 0.5) * 2;
    const norm = setKnob(x, y);
    return {
      steering: clamp(norm.x, -1, 1, 0),
      throttle: clamp(-norm.y * currentSpeed(), -1, 1, 0),
      safety_ack: Boolean(arm?.checked),
      enable_motor_output: Boolean(arm?.checked),
    };
  }

  async function sendManual(payload, force = false) {
    if (!arm?.checked) {
      const blocked = { ok: false, code: 'PISD-MOT-008', message: 'Manual drag pad is locked on the page. Enable motor output first.' };
      setCode('drive', blocked.code);
      writeLog('manual drag blocked', blocked, 0);
      return;
    }
    const now = performance.now();
    const interval = Number(readRuntimeLocal().manual_drive?.drag_send_interval_ms || DEFAULTS.drag_send_interval_ms);
    if (!force && now - lastSentAt < interval) return;
    lastSentAt = now;
    setDriveState(payload, lastMotorOutput, 'manual intent');
    const leaseTicket = manualLease.begin();
    try {
      const result = await api('POST', '/api/control/manual', payload, 'drive');
      manualLease.finish(leaseTicket, result.payload);
      if (result.payload?.ok === false) return; // never label rejected motor action as live output
      renderMotorSignalsFromApiResponse(result.payload, payload, 'live status');
    }
    catch (err) { manualLease.finish(leaseTicket, null); writeLog('manual drag failed', { ok: false, code: 'PISD-API-002', message: String(err) }); }
  }

  function keyboardControlBlocked() {
    // PiSD_0_9_8: the removed motor-start popup must not be referenced here.
    // A stale undeclared popup variable would throw on every keydown and could
    // leave browser-side keyboard steering state inconsistent on the Pi.
    if (overlaySettingsPopup && !overlaySettingsPopup.hidden) return true;
    const active = document.activeElement;
    if (!active || active === document.body || active === document.documentElement || active === pad) return false;
    // R35: buttons, links, safety checkboxes and form fields keep native
    // keyboard controls. Driving shortcuts only belong to the page/pad.
    if (active.closest?.('button, a[href], input, select, textarea, [role="button"], [role="tab"], [role="checkbox"], [role="switch"]')) return true;
    if (active.closest?.('[data-space-stop-ignore="true"]')) return true;
    return Boolean(active.isContentEditable);
  }

  function setKeyboardStatus(message, state = 'ready') {
    if (!keyboardStatus) return;
    keyboardStatus.textContent = message;
    keyboardStatus.dataset.state = state;
  }

  function keyboardPayload() {
    const command = setKnobForCommand(keyboardSteering, keyboardThrottle);
    return {
      steering: command.steering,
      throttle: command.throttle,
      safety_ack: Boolean(arm?.checked),
      enable_motor_output: Boolean(arm?.checked),
      source: 'keyboard',
    };
  }

  function sendKeyboardManual(force = false) {
    const payload = keyboardPayload();
    if (!arm?.checked) {
      updateLock();
      setKeyboardStatus('Keyboard locked: enable motor output first.', 'locked');
      setCode('drive', 'PISD-MOT-008');
      return;
    }
    setKeyboardStatus(`Keyboard S ${formatSigned(payload.steering)} / T ${formatSigned(payload.throttle)}`, 'active');
    sendManual(payload, force);
  }

  function stopKeyboardSteeringLoop() {
    if (keyboardLoopHandle) cancelAnimationFrame(keyboardLoopHandle);
    keyboardLoopHandle = 0;
    keyboardLastFrameAt = 0;
  }

  function runKeyboardSteeringLoop(now) {
    const direction = (keyboardRightHeld ? 1 : 0) - (keyboardLeftHeld ? 1 : 0);
    if (!keyboardLastFrameAt) keyboardLastFrameAt = now;
    const deltaMs = Math.max(0, now - keyboardLastFrameAt);
    keyboardLastFrameAt = now;
    const unitsPerMs = 1 / KEYBOARD_STEERING_FULL_SCALE_MS;
    if (direction) {
      keyboardSteering = clamp(keyboardSteering + direction * deltaMs * unitsPerMs, -1, 1, 0);
    } else {
      const returnStep = deltaMs * unitsPerMs;
      if (Math.abs(keyboardSteering) <= returnStep) keyboardSteering = 0;
      else keyboardSteering -= Math.sign(keyboardSteering) * returnStep;
    }
    const centred = !direction && Math.abs(keyboardSteering) <= 1e-4;
    sendKeyboardManual(centred);
    if (direction || !centred) {
      keyboardLoopHandle = requestAnimationFrame(runKeyboardSteeringLoop);
    } else {
      stopKeyboardSteeringLoop();
      setKeyboardStatus(`Keyboard S ${formatSigned(0)} / T ${formatSigned(keyboardThrottle)}`, 'ready');
    }
  }

  function startKeyboardSteeringLoop() {
    if (keyboardLoopHandle) return;
    keyboardLastFrameAt = 0;
    keyboardLoopHandle = requestAnimationFrame(runKeyboardSteeringLoop);
  }

  function releaseKeyboardSteeringToCentre(reason = 'keyboard release') {
    const hadHeldKey = keyboardLeftHeld || keyboardRightHeld;
    keyboardLeftHeld = false;
    keyboardRightHeld = false;
    if (hadHeldKey || Math.abs(keyboardSteering) > 1e-4) {
      setKeyboardStatus(`${reason}: steering returning to centre over 0.8 s...`, 'active');
      startKeyboardSteeringLoop();
    }
  }

  async function resetKeyboardControl(reason = 'keyboard stop') {
    keyboardThrottle = 0;
    keyboardSteering = 0;
    keyboardLeftHeld = false;
    keyboardRightHeld = false;
    stopKeyboardSteeringLoop();
    setKnobForCommand(0, 0);
    setKeyboardStatus('Keyboard stopped. Use ↑/↓ for throttle, hold ←/→ for steering; release returns to centre.', 'ready');
    await stopAll('drive');
  }

  function bindKeyboardDrive() {
    document.addEventListener('keydown', event => {
      if (keyboardControlBlocked()) return;
      const key = event.key;
      const shortcut = String(key || '').toLowerCase();
      const isDriveKey = ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', ' '].includes(key);
      const isRecordOrSnapshotKey = ['r', 's'].includes(shortcut);
      if (!isDriveKey && !isRecordOrSnapshotKey) return;
      event.preventDefault();
      if (key === ' ') {
        if (!event.repeat) resetKeyboardControl('keyboard-space');
        return;
      }
      if (shortcut === 'r') {
        if (!event.repeat) toggleRecording();
        return;
      }
      if (shortcut === 's') {
        if (!event.repeat) captureFrame();
        return;
      }
      if (neutralReleasePending) return;
      if (window.PiSDV17Transition && (!arm?.checked || event.repeat)) {
        if (!arm?.checked && !event.repeat) void window.PiSDV17DriveAuthority?.request(event,lastReadinessStatus,readinessOffline);
        return;
      }
      if (key === 'ArrowUp' || key === 'ArrowDown') {
        if (event.repeat) return;
        const delta = key === 'ArrowUp' ? KEYBOARD_THROTTLE_STEP : -KEYBOARD_THROTTLE_STEP;
        keyboardThrottle = clamp(keyboardThrottle + delta, -maxSpeedLimit(), maxSpeedLimit(), 0);
        sendKeyboardManual(true);
        return;
      }
      if (key === 'ArrowLeft') {
        keyboardLeftHeld = true;
        startKeyboardSteeringLoop();
        return;
      }
      if (key === 'ArrowRight') {
        keyboardRightHeld = true;
        startKeyboardSteeringLoop();
      }
    }, { passive: false });

    document.addEventListener('keyup', event => {
      if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
      // Preserve release for a held drive key even if focus moved to a log or input.
      if (keyboardControlBlocked() && !(event.key === 'ArrowLeft' ? keyboardLeftHeld : keyboardRightHeld)) return;
      event.preventDefault();
      if (event.key === 'ArrowLeft') keyboardLeftHeld = false;
      if (event.key === 'ArrowRight') keyboardRightHeld = false;
      if (!keyboardLeftHeld && !keyboardRightHeld) releaseKeyboardSteeringToCentre('Keyboard release');
    }, { passive: false });

    window.addEventListener('blur', () => {
      void resetKeyboardControl('Window lost focus');
    });

    document.addEventListener('visibilitychange', () => {
      if (document.hidden) void resetKeyboardControl('Page hidden');
    });
  }

  let neutralReleasePending = false;
  async function stopAll(target = 'stop', routineRelease = false) {
    manualLease.cancel();
    dragging = false;
    keyboardThrottle = keyboardSteering = 0;
    keyboardLeftHeld = keyboardRightHeld = false;
    stopKeyboardSteeringLoop();
    setStoppedDriveState('stopped');
    // Ordinary emulator pointer release is a sequenced zero manual command,
    // not an emergency STOP. No new claim is made and no motion is replayed.
    if (routineRelease && window.PiSDV17DriveAuthority?.hasVirtualAuthority()) {
      neutralReleasePending = true;
      try {
        const { response, payload } = await api('POST', '/api/control/manual', {
          steering: 0, throttle: 0, safety_ack: true, enable_motor_output: true, source: 'v17-virtual-pad-release'
        }, target);
        const motor = payload?.motor;
        if (response.ok && payload.ok === true && motor?.manual_lease_active === false &&
            ['last_left','last_right','last_intended_left','last_intended_right'].every(k =>
              typeof motor[k] === 'number' && Math.abs(motor[k]) <= 1e-6) &&
            payload?.ai?.drive_output_enabled === false) {
          renderMotorSignalsFromApiResponse(payload, STOP_COMMAND, 'stopped');
          return;
        }
      } catch (err) {
        writeLog('Virtual neutral release unconfirmed; requesting STOP', {ok:false, message:String(err)});
      } finally { neutralReleasePending = false; }
      // Unknown/refused neutral always falls back to full STOP and revocation.
    }
    try {
      const { payload } = await api('POST', '/api/control/stop', {}, target);
      if (payload?.ok === false) return; // STOP outcome is unconfirmed; retain error reference
      renderMotorSignalsFromApiResponse(payload, STOP_COMMAND, 'stopped');
      setShortStatus(`STOP motors sent: ${payload?.code || 'PISD-OK-000'} ${payload?.message || ''}`.trim(), payload?.code || 'PISD-OK-000');
      await refreshStatus();
    } catch (err) {
      writeLog('STOP failed', { ok: false, code: 'PISD-API-002', message: String(err) });
    }
  }

  function livePreview() {
    currentPreviewMode = 'live';
    lastPreviewSeq = null;
    lastPreviewSeqAt = 0;
    lastPreviewFps = null;
    if (preview && !document.hidden) preview.src = `/video_feed?t=${Date.now()}`;
    updatePreviewDebug({ mode: 'live', cameraRunning: true, frameAgeMs: null, fps: null, loopActive: Boolean(previewMetricsTimer), state: 'active' });
    startPreviewMetricsLoop();
    setShortStatus('Live MJPEG preview selected. Metrics loop is guarded so only one status/FPS poller runs.', 'PISD-OK-000');
  }

  function snapshotView() {
    currentPreviewMode = 'snapshot';
    if (preview) preview.src = `/api/camera/frame.jpg?t=${Date.now()}`;
    updatePreviewDebug({ mode: 'snapshot', cameraRunning: true, frameAgeMs: null, fps: lastPreviewFps, loopActive: Boolean(previewMetricsTimer), state: 'loading' });
    startPreviewMetricsLoop();
    setShortStatus('Snapshot preview refreshed from the running camera service.', 'PISD-OK-000');
  }

  async function startLiveCamera() {
    try {
      const { payload } = await api('POST', '/api/camera/start', {}, 'camera');
      if (payload?.ok === false) return; // keep failed Start/trace visible; never claim camera started
      livePreview();
      setShortStatus(`Start live: ${payload?.code || 'PISD-OK-000'} ${payload?.message || ''}`.trim(), payload?.code || 'PISD-OK-000');
      await refreshStatus();
    } catch (err) {
      writeLog('start live failed', { ok: false, code: 'PISD-API-002', message: String(err) });
    }
  }

  async function captureFrame() {
    if (v17Capture && !v17Capture.can('snapshot')) return;
    if (!recordingGate.begin()) return;
    v17Capture?.begin('snapshot');
    try {
      const { response, payload } = await api('POST', '/api/recording/capture', { label: 'manual_capture', overlay_settings: overlaySettingsForRecording(), ...(v17Capture ? {command_source:'v17_actual_command'} : {}) }, 'camera');
      const record = payload?.record || {};
      if (v17Capture) {
        if (typeof payload?.recording?.running === 'boolean') renderRecording(payload.recording);
        else v17Capture.unverified();
      }
      if (response.ok && payload?.ok === true && (!v17Capture || (record.frame_id && record.relative_file))) {
        renderRecording(payload.recording);
        const file = record.relative_file || record.file || '';
        showCaptureNotice(`Frame captured: ${record.frame_id || 'saved'} ${file ? '(' + shortPath(file) + ')' : ''}`, payload.code);
        v17Capture?.snapshotSaved();
      } else {
        const code = !payload?.code || isOk(payload.code) ? 'PISD-REC-002' : payload.code;
        v17Capture?.snapshotFailed();
        showCaptureNotice(`Capture failed: ${code}`, code);
      }
    } catch (err) {
      v17Capture?.unverified();
      v17Capture?.snapshotFailed();
      showCaptureNotice(`Capture not confirmed: ${String(err)}`, 'PISD-REC-002');
      writeLog('capture frame failed', { ok: false, code: 'PISD-REC-002', message: String(err) });
    } finally { recordingGate.finish(); v17Capture?.finish(); }
    await refreshStatus();
    await refreshRecordingItems();
  }

  async function toggleRecording() {
    const stopping = v17Capture?.needsStop() ?? recordingRunning;
    const action = stopping ? 'stop' : 'start';
    if (v17Capture && !v17Capture.can(action)) return;
    if (!recordingGate.begin()) return;
    v17Capture?.begin(action);
    const manual = readRuntimeLocal().manual_drive || {};
    try {
      const {response, payload} = await api('POST', stopping ? '/api/recording/stop' : '/api/recording/start',
        stopping ? {} : {label:'manual_drive', fps:manual.recording_fps || DEFAULTS.recording_fps,
          overlay_settings:overlaySettingsForRecording(), ...(v17Capture ? {command_source:'v17_actual_command'} : {})}, 'camera');
      if (typeof payload?.recording?.running === 'boolean') renderRecording(payload.recording);
      else v17Capture?.unverified();
      if (!response.ok || payload?.ok !== true || (v17Capture && v17Capture.phase() !== (stopping ? 'off' : 'active'))) {
        const code = !payload?.code || isOk(payload.code) ? 'PISD-REC-002' : payload.code;
        showCaptureNotice('Recording request not confirmed. Refresh status.', code);
      } else {
        const session = payload.recording?.active_session?.session_id;
        showCaptureNotice(stopping ? 'Recording stop acknowledged.' :
          'Recording start acknowledged.' + (session ? ' Session: ' + session : ''), payload.code || 'PISD-OK-000');
      }
    } catch (err) {
      v17Capture?.unverified();
      showCaptureNotice('Recording request not confirmed. Refresh status.', 'PISD-REC-002');
      writeLog('toggle recording failed', {ok:false, code:'PISD-REC-002', message:String(err)});
    } finally { recordingGate.finish(); v17Capture?.finish(); }
    await refreshStatus();
    await refreshRecordingItems();
  }

  function sendFailSafeStop(reason = 'pagehide') {
    if (!manualDriveActive && !dragging && !driveStateIsMoving(lastPayload, lastMotorOutput)) return;
    if (failSafeStopSent) return;
    failSafeStopSent = true;
    manualLease.cancel();
    dragging = false;
    setStoppedDriveState('stopped');
    const body = JSON.stringify({ reason, source: 'manual-drive-failsafe' });
    try {
      if (navigator.sendBeacon) {
        const blob = new Blob([body], { type: 'application/json' });
        navigator.sendBeacon('/api/control/stop', blob);
        return;
      }
    } catch (_err) {}
    try {
      fetch('/api/control/stop', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body,
        keepalive: true,
      }).catch(() => {});
    } catch (_err) {}
  }

  function bindPad() {
    if (!pad) return;
    pad.addEventListener('pointerdown', event => {
      if (neutralReleasePending) return;
      if (!arm?.checked) {
        if (window.PiSDV17DriveAuthority) {
          event.preventDefault();
          void window.PiSDV17DriveAuthority.request(event,lastReadinessStatus,readinessOffline);
          return; // fresh pointerdown only after acknowledged authorization
        }
        updateLock(); writeLog('manual drag blocked', { ok: false, code: 'PISD-MOT-008', message: 'Enable motor output first.' }, 0); return;
      }
      event.preventDefault();
      dragging = true;
      pad.setPointerCapture(event.pointerId);
      sendManual(payloadFromPointer(event), true);
    });
    pad.addEventListener('pointermove', event => { if (dragging) { event.preventDefault(); sendManual(payloadFromPointer(event)); } });
    function release(event) {
      if (!dragging) return;
      dragging = false;
      try { pad.releasePointerCapture(event.pointerId); } catch (_err) {}
      stopAll('drive', event.type === 'pointerup');
    }
    pad.addEventListener('pointerup', release);
    pad.addEventListener('pointercancel', release);
    pad.addEventListener('mouseleave', () => { if (dragging) stopAll('drive'); dragging = false; });
  }


  function handleGlobalSpaceStop() {
    manualLease.cancel();
    dragging = false;
    manualDriveActive = false;
    keyboardThrottle = 0;
    keyboardSteering = 0;
    keyboardLeftHeld = false;
    keyboardRightHeld = false;
    stopKeyboardSteeringLoop();
    setKnobForCommand(0, 0);
    setStoppedDriveState('stopped');
    setKeyboardStatus('Space STOP sent globally. Use ↑/↓ for throttle, hold ←/→ for steering.', 'ready');
    setShortStatus('Space STOP sent to motors.', 'PISD-OK-000');
  }

  function bind() {
    $('mdrvRefresh')?.addEventListener('click', () => refreshStatus(true));
    $('mdrvLiveCamera')?.addEventListener('click', startLiveCamera);
    $('mdrvCaptureFrame')?.addEventListener('click', captureFrame);
    recordButton?.addEventListener('click', toggleRecording);
    $('mdrvStopTop')?.addEventListener('click', () => stopAll('stop'));
    $('mdrvStopPad')?.addEventListener('click', () => stopAll('drive'));
    $('mdrvStopBig')?.addEventListener('click', () => stopAll('stop'));
    overlayToggle?.addEventListener('click', () => setOverlayEnabled(!previewFrame?.classList.contains('mdrv-overlay-enabled'), true));
    const applyOverlayNumberInput = () => {
      applyOverlayCalibration(readOverlayCalibrationFromControls(), true);
    };
    window.PiSDDialogFocus.bind(overlaySettingsPopup);
    overlaySettingsOpen?.addEventListener('click', openOverlaySettingsPopup);
    overlaySettingsClose?.addEventListener('click', closeOverlaySettingsPopup);
    overlaySettingsPopup?.addEventListener('click', event => {
      if (event.target === overlaySettingsPopup) closeOverlaySettingsPopup();
    });
    window.addEventListener('pisd:space-stop', handleGlobalSpaceStop);
    window.addEventListener('pisd:v17-reset-input', () => {
      manualLease.cancel();
      dragging = false;
      manualDriveActive = false;
      keyboardThrottle = keyboardSteering = 0;
      keyboardLeftHeld = keyboardRightHeld = false;
      stopKeyboardSteeringLoop();
      setKnobForCommand(0, 0);
      updateLock();
      renderOperatingReadiness();
      setKeyboardStatus('Fresh motor acknowledgement and input required.', 'locked');
    });
    document.addEventListener('keydown', event => {
      if (event.key !== 'Escape') return;
      if (overlaySettingsPopup && !overlaySettingsPopup.hidden) closeOverlaySettingsPopup();
    });
    overlaySettingsApply?.addEventListener('click', applyOverlayNumberInput);
    // Group reset only changes those draft inputs. The existing Apply action
    // persists the entire visual calibration; no motor command is sent.
    for (const [id, keys] of [
      ['mdrvResetShape', ['turn_rate_visual_scale','path_length_scale','path_width_scale']],
      ['mdrvResetAlignment', ['base_y','horizon_y','perspective_scale']],
      ['mdrvResetVisibility', ['opacity']],
    ]) {
      $(id)?.addEventListener('click', () => resetOverlayDraft(keys));
    }
    overlaySettingsReset?.addEventListener('click', () => {
      resetOverlayDraft(OVERLAY_CONTROL_BINDINGS.map(([key]) => key));
    });
    for (const [, control] of OVERLAY_CONTROL_BINDINGS) {
      control?.addEventListener('change', () => setOverlaySettingsStatus('Edited; press Apply numbers'));
      control?.addEventListener('keydown', event => {
        if (event.key === 'Enter') {
          event.preventDefault();
          applyOverlayNumberInput();
          event.target?.blur?.();
        }
      });
    }
    $('mdrvRefreshFiles')?.addEventListener('click', refreshRecordingItems);
    $('mdrvDownloadZip')?.addEventListener('click', downloadSelectedZip);
    $('mdrvDeleteFolder')?.addEventListener('click', deleteSelectedFolder);
    fileKind?.addEventListener('change', renderFileOptions);
    fileSelect?.addEventListener('change', () => {
      const selected = updateSelectedFileDetails();
      if (folderReader.verified() && selected.item) showFilesNotice(`Selected ${selected.kind}: ${selected.id}`);
    });
    toggleLog?.addEventListener('click', () => {
      const hidden = logPanel?.hasAttribute('hidden');
      if (hidden) logPanel.removeAttribute('hidden'); else logPanel?.setAttribute('hidden', '');
      toggleLog.textContent = hidden ? 'Hide action log' : 'Show action log';
      toggleLog.setAttribute('aria-expanded', String(Boolean(hidden)));
    });
    arm?.addEventListener('change', () => {
      renderOperatingReadiness();
      updateLock();
      if (!arm?.checked) {
        keyboardThrottle = 0;
        keyboardSteering = 0;
        keyboardLeftHeld = false;
        keyboardRightHeld = false;
        stopKeyboardSteeringLoop();
        stopAll('drive');
        setKeyboardStatus('Keyboard locked: enable motor output first.', 'locked');
      } else {
        setKeyboardStatus('Keyboard ready. ↑/↓ throttle ±0.05; hold ←/→ steering ±1 per 0.8 s; release returns to 0; Space stop.', 'ready');
      }
    });
    preview?.addEventListener('load', () => {
      lastPreviewImageLoadAt = Date.now();
      if (currentPreviewMode !== 'idle') updatePreviewDebug({ mode: currentPreviewMode, cameraRunning: true, frameAgeMs: 0, fps: lastPreviewFps, loopActive: Boolean(previewMetricsTimer), state: 'active' });
    });
    preview?.addEventListener('error', () => {
      if (currentPreviewMode !== 'idle') updatePreviewDebug({ mode: currentPreviewMode, cameraRunning: null, frameAgeMs: null, fps: null, loopActive: Boolean(previewMetricsTimer), state: 'error' });
    });
    window.addEventListener('pagehide', () => { stopPreviewMetricsLoop(); sendFailSafeStop('pagehide'); });
    window.addEventListener('beforeunload', () => sendFailSafeStop('beforeunload'));
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) {
        // R43: release the MJPEG HTTP response while hidden. Stop/authorization
        // handling remains independent and always has priority.
        stopPreviewMetricsLoop();
        sendFailSafeStop('visibility-hidden');
        if (currentPreviewMode === 'live' && preview) {
          preview.src = PREVIEW_IDLE_SRC;
          updatePreviewDebug({ mode: 'live', state: 'paused', loopActive: false });
        }
      } else if (currentPreviewMode === 'live' || currentPreviewMode === 'snapshot') {
        if (currentPreviewMode === 'live' && preview) {
          preview.src = `/video_feed?t=${Date.now()}`;
        }
        startPreviewMetricsLoop();
        void pollOperatingReadiness();
      }
    });
    speed?.addEventListener('input', () => { updateSliderLabels(); persistManualSettings(); setKnobForCommand(lastPayload.steering, lastPayload.throttle); });
    bindPad();
    bindKeyboardDrive();
  }

  setPreviewIdle(window.PiSDV17CameraPreview ? 'Connecting camera…' : 'Preview idle. Press Start live.');
  setKnob(0, 0);
  setDriveState(STOP_COMMAND, STOP_OUTPUT, 'stopped');
  renderStatus(initialStatus);
  bind();
  if (window.PiSDV17CameraPreview) {
    void window.PiSDV17CameraPreview.start(initialStatus.camera, async () => {
      const { response, payload } = await api('POST', '/api/camera/start', {}, 'camera');
      return response.ok ? payload : null;
    }, livePreview);
  }
  window.setInterval(pollOperatingReadiness, 1400);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) pollOperatingReadiness();
  });
  pollOperatingReadiness();
  applyOverlayCalibration(overlaySettings, false);
  updateDriveOverlay(lastPayload, lastMotorOutput, 'stopped');
  updateLock();
  setKeyboardStatus('Keyboard ready. ↑/↓ throttle ±0.05; hold ←/→ steering ±1 per 0.8 s; release returns to 0; Space stop.', 'ready');
  loadSettings();
  refreshRecordingItems();
})();
