/* V17 shared shell. Reuse the original DOM and controller.
 * Navigation waits for the existing backend STOP acknowledgement.
 * No automatic arm, settings write or additional idle polling.
 */
(() => {
  "use strict";
  const mode = document.body.dataset.pisdV17;
  if (mode !== "manual" && mode !== "ai") return;
  const manual = mode === "manual";
  const byId = id => document.getElementById(id);
  const shell = byId(manual ? "manualDriveShell" : "aiModeShell");
  const panel = byId(manual ? "manualDriveCameraPanel" : "aiPreviewPanel");
  const frame = byId(manual ? "mdrvPreviewFrame" : "aiPreviewFrame");
  const image = frame?.querySelector("img");
  const header = document.querySelector(".mdrv-topbar");
  const reason = byId(manual ? "mdrvReadyReason" : "aiReadyReason")?.closest(".pisd-readiness-reason");
  if (!shell || !panel || !frame || !image || !header || !reason) return;

  // Move existing nodes before page-specific controllers bind. IDs, labels,
  // overlays, focusable controls and state readers remain the original nodes.
  shell.prepend(panel);
  panel.prepend(frame);
  const readiness = document.createElement("div");
  readiness.className = "v17-readiness";
  readiness.setAttribute("role", "status");
  readiness.setAttribute("aria-live", "polite");
  readiness.append(reason);
  panel.prepend(readiness);

  // M03: move the original controls, never clone or rebind an action.
  // Keep the camera image and its overlay as the original siblings.
  const record = byId(manual ? "mdrvRecordToggle" : "aiRecordToggle");
  const snapshot = byId(manual ? "mdrvCaptureFrame" : "aiSaveSnapshot");
  const indicator = byId(manual ? "mdrvRecordingIndicator" : "aiRecordingState");
  const predict = manual ? null : byId("aiPredictOnce");
  let placeCapture = () => {};
  let captureObserver = null;
  if (record && snapshot && indicator) {
    const dock = document.createElement("div");
    dock.className = "v17-capture-dock";
    dock.setAttribute("role","group");
    dock.setAttribute("aria-label","Capture controls");
    const buttons = document.createElement("div");
    buttons.className = "v17-capture-actions";
    buttons.append(record,snapshot);
    if (predict) {
      predict.classList.add("v17-capture-button","v17-predict-button");
      predict.setAttribute("aria-label","Predict once");
      predict.title = "Predict once (does not authorize motors)";
      buttons.append(predict);
    }
    const readout = document.createElement("div");
    readout.className = "v17-capture-readout";
    readout.setAttribute("aria-label","Last confirmed motor command, not measured motion");
    const makeValue = (name) => {
      const line = document.createElement("span");
      line.append(name + " ");
      const value = document.createElement("strong");
      value.textContent = "—";
      line.append(value); readout.append(line);
      return value;
    };
    const steer = makeValue("S"), throttle = makeValue("T");
    dock.append(buttons,readout);
    indicator.classList.add("v17-capture-indicator");
    indicator.setAttribute("role","status");
    const format = value => typeof value === "number" && Number.isFinite(value) && Math.abs(value)<=1 ?
      (value>=0?"+":"") + value.toFixed(2) : "—";
    window.PiSDV17CapturePlacement = {
      observeMotor(status, offline) {
        const command = offline ? null : status?.motor?.last_command;
        const a=format(command?.steering), b=format(command?.throttle);
        if (steer.textContent!==a) steer.textContent=a;
        if (throttle.textContent!==b) throttle.textContent=b;
      }
    };
    // Small images cannot safely fit three 44px buttons and the existing
    // guide/readouts. Use an immediately adjacent rail at those sizes.
    // Moving the same elements retains their IDs/listeners and state.
    placeCapture = () => {
      const r = frame.getBoundingClientRect();
      const placement = r.width>=700 && r.height>=340 ? "overlay" : "rail";
      if (frame.dataset.v17CapturePlacement===placement) return;
      const focused = document.activeElement;
      const keepFocus = dock.contains(focused) || indicator.contains(focused);
      frame.dataset.v17CapturePlacement = placement;
      if (placement==="overlay") frame.append(dock,indicator);
      else { frame.after(dock); dock.append(indicator); }
      if (keepFocus && focused?.isConnected) focused.focus({preventScroll:true});
    };
    placeCapture();
    captureObserver = new ResizeObserver(placeCapture);
    captureObserver.observe(frame);
  }
  const classicToggle = byId("drivingCockpitToggle");
  if (classicToggle) classicToggle.hidden = true; // reversible via Classic layout
  const nav = byId("v17ModeNav");
  // Separate link keeps M01 mode navigation and its three-link contract intact.
  const settingsLink = document.createElement("a");
  settingsLink.className = "pisd-front-link v17-settings-link";
  settingsLink.href = "/settings?layout=v17&return=" + mode;
  settingsLink.textContent = "Settings";
  header.querySelector(".mdrv-actions").prepend(settingsLink);
  const arm = byId(manual ? "mdrvArm" : "aiEnableMotor");
  const feedback = document.createElement("span");
  feedback.setAttribute("role", "status");
  feedback.setAttribute("aria-live", "polite");
  feedback.hidden = true;
  feedback.style.flexBasis = "100%";
  nav.append(feedback);
  const transition = window.PiSDV17TransitionFactory.create({
    fetchImpl: (...args) => window.fetch(...args),
    fenced: true,
    onAuthorityLost: message => {
      if (arm) { arm.checked = false; arm.disabled = false; }
      window.dispatchEvent(new Event("pisd:v17-reset-input"));
      feedback.hidden = false; feedback.textContent = message;
    },
    disarm: () => {
      if (arm) { arm.checked = false; arm.disabled = true; }
      window.dispatchEvent(new Event("pisd:v17-reset-input"));
      document.body.dataset.pisdV17Transition = "locked";
    },
    status: (state, message) => {
      document.body.dataset.pisdV17Transition = state;
      nav.setAttribute("aria-busy", String(state === "pending"));
      feedback.hidden = false;
      feedback.textContent = message;
    },
    navigate: url => window.location.assign(url),
  });
  window.PiSDV17Transition = transition;
  let armReplay = false;
  arm?.addEventListener("change", async event => {
    if (armReplay) return;
    if (!arm.checked) { transition.abandon(); return; }
    event.stopImmediatePropagation();
    arm.checked = false; arm.disabled = true;
    window.dispatchEvent(new Event("pisd:v17-reset-input"));
    const granted = await transition.claim();
    if (document.body.dataset.pisdV17Transition === "locked" || document.body.dataset.pisdV17Transition === "pending") return;
    arm.disabled = false; arm.checked = granted;
    feedback.hidden = false;
    feedback.textContent = granted ? "Backend authority confirmed; fresh operator input required." : "Authority refused; STOP or check readiness before retrying.";
    if (granted) {
      armReplay = true;
      try { arm.dispatchEvent(new Event("change",{bubbles:true})); } finally { armReplay = false; }
    }
  }, true);
  window.addEventListener("pisd:space-stop", () => {
    transition.clearAuthority();
    if (arm) arm.checked = false;
    window.dispatchEvent(new Event("pisd:v17-reset-input"));
    feedback.hidden = false; feedback.textContent = "STOP requested; confirm backend status.";
  });
  window.addEventListener("pagehide", () => transition.abandon());
  document.addEventListener("visibilitychange", () => { if (document.hidden) transition.abandon(); });
  window.addEventListener("blur", () => transition.abandon());
  for (const link of [...nav.querySelectorAll("a"), ...header.querySelectorAll("a.pisd-front-link")]) {
    link.addEventListener("click", event => {
      event.preventDefault();
      if (link.getAttribute("aria-current") === "page") return;
      void transition.switchTo(link.href);
    });
  }

  // The existing cockpit aspect observer continues to own decoded ratio.
  // Only the header measurement is new, so large text and narrow widths
  // do not push a nominally full-height camera underneath the sticky STOP.
  const measure = () => {
    document.body.style.setProperty("--v17-header-height", `${Math.ceil(header.getBoundingClientRect().height)}px`);
  };
  measure();
  const observer = new ResizeObserver(measure);
  observer.observe(header);
  window.addEventListener("pagehide", () => { observer.disconnect(); captureObserver?.disconnect(); });
  // BFCache restoration must reattach the presentation observer, not a
  // controller or a stream. Existing controllers own lifecycle/STOP.
  window.addEventListener("pageshow", event => {
    if (event.persisted) {
      observer.observe(header);
      captureObserver?.observe(frame);
      measure(); placeCapture();
    }
  });
  document.body.dataset.pisdV17Ready = "true";
})();
