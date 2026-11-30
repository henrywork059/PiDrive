/* PiSD R32 — diagnostic-only readiness projection from the existing backend status.
 * Does not authorize, arm, command or stop motors. The server remains authoritative.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  root.PiSDOperatingReadiness = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  const clean = value => String(value || '').replace(/\s+/g, ' ').trim();
  const limit = value => clean(value).slice(0, 170);
  const indicator = (text, tone = 'neutral') => ({ text, tone });

  // Display-only projection of the actual motor adapter, not requested mode alone.
  function projectRuntime(status) {
    const motor = status.motor || {};
    if (status.runtime_mode === 'emulator' || motor.adapter === 'emulator') {
      return motor.hardware_enabled === false && motor.adapter === 'emulator'
        ? indicator('Emulator', 'warning') : indicator('Unconfirmed', 'danger');
    }
    if (motor.hardware_enabled === true) return indicator('Hardware adapter', 'neutral');
    if (motor.hardware_enabled !== false) return indicator('Unconfirmed', 'warning');
    if (status.runtime_mode === 'hardware' || status.hardware_requested === true || motor.requested_hardware === true) {
      return indicator('Hardware fallback', 'warning');
    }
    return indicator('Simulation', 'warning');
  }

  function projectReadiness(status, options = {}) {
    const screen = options.screen === 'manual' ? 'manual' : 'ai';
    const confirmed = options.confirmed === true;
    const selectedPanel = ['manual','assist','correction','limiter'].includes(options.selectedPanel)
      ? options.selectedPanel : 'limiter';
    if (!status || typeof status !== 'object' || options.offline === true || status.ok === false) {
      return {
        runtime: indicator('Unconfirmed', 'warning'),
        camera: indicator('Unknown', 'warning'),
        model: indicator('Unknown', 'warning'),
        source: indicator('Unconfirmed', 'warning'),
        motor: indicator('Unconfirmed', 'warning'),
        reason: indicator('Backend status unavailable; control state cannot be confirmed.', 'danger'),
        isVerified: false
      };
    }

    const runtime = projectRuntime(status);
    const camera = status.camera || {};
    const ai = status.ai_mode || status.ai || {};
    const motor = status.motor || {};
    const safety = status.safety || {};
    const fault = safety.latched === true || ai.camera_frame_fault_latched === true;
    const running = ai.running === true;
    const aiDrive = running && ai.mode === 'drive' && ai.drive_output_enabled === true;
    const aiPreview = running && ai.mode === 'preview';
    const correction = ai.manual_correction || {};
    const command = motor.last_command || {};
    const commandSource = clean(command.control_source);
    // Intent is a diagnostic measurement, not a hardware motion guarantee.
    const requestedMotion = Math.max(Math.abs(Number(motor.last_intended_left || 0)),
      Math.abs(Number(motor.last_intended_right || 0))) > 0.0001;

    const cameraView = camera.running !== true ? indicator('Stopped', 'warning')
      : Number(camera.frame_seq || 0) > 0 ? indicator('Running', 'good')
      : indicator('Starting · no frame yet', 'warning');

    const loadedName = clean(ai.model_id) || 'none';
    const selectedName = clean(options.selectedModel);
    let modelView;
    if (ai.model_ready === true) {
      modelView = indicator('Ready · ' + limit(loadedName), 'good');
    } else if (selectedName && selectedName !== 'none') {
      modelView = indicator('Selected only · ' + limit(selectedName), 'warning');
    } else if (loadedName !== 'none') {
      modelView = indicator('Not ready · ' + limit(loadedName), 'warning');
    } else {
      modelView = indicator('Not loaded', 'warning');
    }
    if (selectedName && selectedName !== 'none' && ai.model_ready === true && selectedName !== loadedName) {
      modelView = indicator('Ready · ' + limit(loadedName) + ' (other selected)', 'warning');
    }

    let sourceView;
    if (fault) {
      sourceView = indicator('Safety stopped', 'danger');
    } else if (aiDrive) {
      sourceView = correction.enabled === true && correction.active === true
        ? indicator('AI + correction', 'good') : indicator('AI drive', 'good');
    } else if (requestedMotion) {
      sourceView = commandSource === 'manual' ? indicator('Manual input', 'good')
        : commandSource === 'manual_assist' ? indicator('Manual + AI assist', 'good')
        : indicator('Other / unverified input', 'warning');
    } else if (aiPreview) {
      sourceView = indicator('AI preview · no drive', 'neutral');
    } else {
      const selection = screen === 'manual' ? 'Manual' : ({
        manual: 'Manual', assist: 'AI assist', correction: 'Correction', limiter: 'AI limiter'
      }[selectedPanel]);
      sourceView = indicator('Idle · ' + selection + ' selected');
    }

    let motorView;
    if (fault) {
      motorView = indicator('Blocked · safety latch', 'danger');
    } else if (runtime.text === 'Unconfirmed') {
      motorView = indicator('Unconfirmed adapter', 'warning');
    } else if (motor.hardware_enabled !== true) {
      motorView = runtime.text === 'Emulator' ? indicator('Emulator · virtual output', 'warning')
        : runtime.text === 'Hardware fallback' ? indicator('Fallback · no physical output', 'warning')
        : runtime.text === 'Simulation' ? indicator('Simulation · no physical output', 'warning')
        : indicator('Unconfirmed adapter', 'warning');
    } else if (aiDrive) {
      motorView = indicator('AI drive authorized', 'good');
    } else if (!confirmed) {
      motorView = indicator(options.actionAuthorization ? 'Awaiting deliberate driving input' : 'Locked · confirmation unchecked', 'warning');
    } else if (screen === 'ai') {
      motorView = indicator('Confirmed · drive not started', 'neutral');
    } else {
      motorView = indicator('Confirmed per manual command', 'good');
    }

    let reason;
    if (fault) {
      reason = indicator(limit(safety.reason || 'Camera-frame fault latched; stop AI and rearm with fresh frames.'), 'danger');
    } else if (screen === 'ai' && camera.running !== true) {
      reason = indicator('Start the camera for AI mode.', 'warning');
    } else if (screen === 'ai' && Number(camera.frame_seq || 0) <= 0) {
      reason = indicator('Wait for the first camera frame.', 'warning');
    } else if (screen === 'ai' && ai.model_ready !== true) {
      reason = indicator('Load a compatible AI model to drive.', 'warning');
    } else if (motor.hardware_enabled !== true) {
      reason = runtime.text === 'Emulator' ? indicator('Virtual motor output only; no physical GPIO.', 'warning')
        : runtime.text === 'Hardware fallback' ? indicator('Hardware requested; physical motor adapter unavailable.', 'warning')
        : runtime.text === 'Simulation' ? indicator('Simulation mode; no physical motor output.', 'warning')
        : indicator('Motor adapter cannot be confirmed.', 'warning');
    } else if (!confirmed && !aiDrive) {
      reason = indicator(options.actionAuthorization ? 'Use the joystick or Start AI drive to request authority.' : 'Check the single motor safety confirmation before driving.', 'warning');
    } else if (aiPreview && screen === 'ai' && selectedPanel !== 'manual' && selectedPanel !== 'assist') {
      reason = indicator('AI preview only; drive output is disabled.', 'neutral');
    } else if (ai.camera_frame_stale === true && aiDrive) {
      reason = indicator('Camera frame stale; AI safety may stop output.', 'danger');
    } else if (motor.last_error && requestedMotion) {
      reason = indicator('Motor error: ' + limit(motor.last_error), 'danger');
    } else if (!aiDrive && !requestedMotion) {
      reason = indicator('No active motor command.', 'neutral');
    } else {
      reason = indicator('No active stop reported.', 'good');
    }

    return { runtime, camera: cameraView, model: modelView, source: sourceView,
      motor: motorView, reason, isVerified: true };
  }

  return { projectReadiness };
});
