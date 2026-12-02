/* V17 authority client: ephemeral server claim, sequenced commands,
 * token-scoped release, acknowledged neutral navigation/settings pause.
 * Physical authorization is explicit; emulator-only neutral startup claims
 * never replay input, rearm after STOP or infer physical motor feedback.
 */
(function(root) {
  "use strict";
  const motion = new Set(["/api/control/manual", "/api/ai/start", "/api/ai/manual-correction", "/api/ai/manual-throttle"]);
  const STOP_ACK_TIMEOUT_MS = 5000;
  const MOTION_DRAIN_TIMEOUT_MS = 1000;
  function withStopTimeout(promise, label) {
    let timer = null;
    const timeout = new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error(label + " acknowledgement timed out.")), STOP_ACK_TIMEOUT_MS);
    });
    return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
  }
  function neutralAck(data) {
    const motor = data?.motor, ai = data?.ai;
    return data?.ok === true && motor?.manual_lease_active === false &&
      ["last_intended_left", "last_intended_right", "last_left", "last_right"].every(k =>
        typeof motor[k] === "number" && Number.isFinite(motor[k]) && Math.abs(motor[k]) <= 1e-6) &&
      ai?.running === false && ai?.drive_output_enabled === false;
  }
  function physicalMotorVerified(motor) {
    return motor?.adapter==="rpigpio" && motor.hardware_requested===true &&
      motor.hardware_enabled===true && motor.adapter_output_confirmed===true &&
      motor.neutral_unconfirmed===false && motor.actuator_fault_latched===false &&
      motor.actuator_lifecycle_fault===false && motor.manual_command_timed_out===false;
  }
  function manualNeutralAck(data, physical=false) {
    const motor=data?.motor, ai=data?.ai;
    return data?.ok===true && motor?.manual_lease_active===false &&
      ["last_left","last_right","last_intended_left","last_intended_right"].every(k=>
        typeof motor[k]==="number" && Number.isFinite(motor[k]) && Math.abs(motor[k])<=1e-6) &&
      ai?.drive_output_enabled===false &&
      (!physical || (physicalMotorVerified(motor) && ai.camera_frame_fault_latched===false));
  }
  function create({fetchImpl, disarm, status, navigate, fenced = false, onAuthorityLost = () => {}, motionDrainTimeoutMs = MOTION_DRAIN_TIMEOUT_MS}) {
    let locked = false, switching = false, uncertain = false, spaceStopInFlight = null;
    let token = null, seq = 0, generation = 0, transitionGeneration = 0, heartbeat = null, renewing = false;
    let virtualAuthority = false;
    function clearAuthority() {
      generation += 1; token = null; seq = 0; virtualAuthority = false;
      if (heartbeat !== null) { clearInterval(heartbeat); heartbeat = null; }
    }
    function releaseClaim(previous) {
      if (!previous) return;
      try { fetchImpl("/api/v17/authority/release", {
        method:"POST", headers:{"X-PiSD-Authority":previous}, cache:"no-store", keepalive:true,
      }).catch(()=>{}); } catch (_) {}
    }
    function loseAuthority(message) {
      const previous = token;
      clearAuthority();
      onAuthorityLost(message);
      releaseClaim(previous);
    }
    async function claim({virtualReady = false} = {}) {
      if (locked || switching || token || spaceStopInFlight) return false;
      const stamp = ++generation;
      try {
        const response = await fetchImpl("/api/v17/authority/claim", {
          method: "POST", headers: {"Content-Type":"application/json"}, cache:"no-store",
          body: JSON.stringify(virtualReady ? {virtual_ready:true} : {safety_ack:true,enable_motor_output:true}),
        });
        const data = await response.json();
        if (!response.ok || data.ok !== true || !/^[a-f0-9]{64}$/.test(data.authority_token)) return false;
        if (stamp !== generation || locked) { releaseClaim(data.authority_token); return false; }
        if (virtualReady && data.virtual_ready !== true) { releaseClaim(data.authority_token); return false; }
        token = data.authority_token; seq = 0; virtualAuthority = virtualReady;
        heartbeat = setInterval(async () => {
          if (!token || renewing) return;
          renewing = true;
          const current = token, stamp = generation;
          try {
            const response = await fetchImpl("/api/v17/authority/renew", {
              method:"POST", headers:{"X-PiSD-Authority":current}, cache:"no-store"
            });
            const data = await response.json();
            if (stamp === generation && (!response.ok || data.ok !== true)) loseAuthority("Authority expired; reconfirm before driving.");
          } catch (_) {
            if (stamp === generation) loseAuthority("Authority feedback lost; output state unknown.");
          } finally { renewing = false; }
        },250);
        return true;
      } catch (_) { return false; }
    }
    const pending = new Set();
    function request(path, options = {}) {
      if (fenced && path === "/api/control/heartbeat" && String(options.method || "GET").toUpperCase() === "POST") {
        if (locked || !token) return Promise.reject(new Error("Manual renewal requires current driving authority."));
        const stamp = generation;
        const current = token;
        return Promise.resolve().then(() => fetchImpl(path, {
          ...options, headers: {...options.headers, "X-PiSD-V17":"1","X-PiSD-Authority":current}
        })).then(response => {
          if (stamp !== generation) throw new Error("Stale manual renewal ignored.");
          if (!response.ok) loseAuthority("Manual lease renewal refused; fresh input required.");
          return response;
        }, error => {
          if (stamp === generation) loseAuthority("Manual renewal feedback lost; output state unknown.");
          throw error;
        });
      }
      const tracked = String(options.method || "GET").toUpperCase() === "POST" && motion.has(path);
      if (fenced && String(options.method || "GET").toUpperCase() === "POST" &&
          ["/api/control/stop","/api/ai/stop","/api/camera/stop"].includes(path)) {
        clearAuthority();
        onAuthorityLost("Authority released; fresh acknowledgement required.");
      }
      if (!tracked) return fetchImpl(path, options);
      if (locked || spaceStopInFlight) return Promise.reject(new Error("Driving locked for neutral transition; fresh authorization required."));
      let stamp = generation;
      if (fenced) {
        const body = JSON.parse(options.body || "{}");
        const unarmed = (path === "/api/ai/start" && body.mode === "preview") ||
          (path === "/api/ai/manual-correction" && Number(body.steering || 0) === 0 && Number(body.throttle || 0) === 0);
        if (!token && !unarmed) return Promise.reject(new Error("Fresh motor acknowledgement required."));
        options = {...options, headers:{...options.headers,"X-PiSD-V17":"1"}};
        if (token) options.headers = {...options.headers,"X-PiSD-Authority":token,"X-PiSD-Sequence":String(++seq)};
      }
      const task = Promise.resolve().then(() => fetchImpl(path, options));
      if (fenced) task.then(response => {
        if (stamp === generation && token && [403,409,423,503].includes(response.status)) loseAuthority("Driving authority refused; reconfirm before driving.");
      }, () => { if (stamp === generation && token) loseAuthority("Command feedback lost; output state unknown."); });
      pending.add(task);
      task.then(() => pending.delete(task), () => { pending.delete(task); uncertain = true; });
      // A late success cannot resurrect an old lease or motor readout.
      return fenced ? task.then(response => {
        if (stamp !== generation && response.ok) throw new Error("Stale command acknowledgement ignored.");
        return response;
      }) : task;
    }
    async function stop(reason = "v17-navigation") {
      const response = await fetchImpl("/api/control/stop", {
        method: "POST", headers: {"Content-Type": "application/json"}, cache: "no-store",
        body: JSON.stringify({reason, keep_ai_preview: false}),
      });
      const data = await response.json();
      if (!response.ok || !neutralAck(data)) throw new Error("Backend did not confirm neutral output and idle AI.");
    }
    async function stopForSpace() {
      // Invoke in order, but do not wait for AI STOP feedback before submitting
      // the independent motor STOP. A lost AI response must never delay output
      // neutralization.
      const aiStopTask = (async () => {
        const response = await fetchImpl("/api/ai/stop", {
          method: "POST", headers: {"Content-Type": "application/json"}, cache: "no-store",
          body: JSON.stringify({reason: "space-global-stop"}), keepalive: true,
        });
        const data = await response.json();
        if (!response.ok || data?.ok !== true || data?.ai?.running !== false || data?.ai?.drive_output_enabled !== false) {
          throw new Error("AI STOP was not confirmed idle.");
        }
      })();
      const controlStopTask = stop("space-global-stop");
      const [aiResult, controlResult] = await Promise.allSettled([
        withStopTimeout(aiStopTask, "AI STOP"),
        withStopTimeout(controlStopTask, "Control STOP"),
      ]);
      if (controlResult.status === "rejected") throw controlResult.reason;
      if (aiResult.status === "rejected") throw aiResult.reason;
    }
    function drainMotion(outstanding) {
      if (!outstanding.length) return Promise.resolve();
      let timer = null;
      const timeout = new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error("Pending motion request did not settle; output state remains uncertain.")), motionDrainTimeoutMs);
      });
      return Promise.race([Promise.allSettled(outstanding), timeout]).finally(() => clearTimeout(timer));
    }
    async function switchTo(url) {
      if (switching || spaceStopInFlight) return false;
      switching = locked = true;
      clearAuthority();
      disarm();
      status("pending", "Stopping — waiting for backend confirmation.");
      try {
        const outstanding = [...pending];
        // Request STOP immediately, even if an earlier motion fetch is pending.
        // If any were outstanding, require another STOP after they settle.
        await stop();
        if (outstanding.length) {
          await Promise.allSettled(outstanding);
          await stop();
        }
        if (uncertain) throw new Error("Earlier motion request outcome is unknown. Verify STOP and recover explicitly.");
        status("confirmed", "Neutral output confirmed by backend.");
        navigate(url);
        return true;
      } catch (error) {
        status("failed", "Transition blocked: " + String(error?.message || error));
        return false;
      } finally {
        switching = false;
      }
    }
    async function pause() {
      if (switching || spaceStopInFlight) return false;
      const transition = ++transitionGeneration;
      switching = locked = true;
      clearAuthority();
      disarm();
      status("pending","Pausing driving — awaiting STOP.");
      try {
        const outstanding = [...pending];
        await stop();
        if (outstanding.length) { await drainMotion(outstanding); await stop(); }
        if (uncertain) throw new Error("Previous command outcome unknown.");
        if (transition !== transitionGeneration) return false;
        status("confirmed","Neutral confirmed; fresh acknowledgement required.");
        locked = false;
        return true;
      } catch (error) {
        if (transition === transitionGeneration) status("failed","Settings blocked: " + String(error?.message || error));
        return false;
      } finally { switching = false; }
    }
    function spaceStop() {
      if (spaceStopInFlight) return spaceStopInFlight;
      // Unlike navigation/settings transitions, emergency STOP remains
      // independent when one of those transitions is already waiting. The
      // generation bump cancels a start still saving config; pending motion
      // requests require a second neutral acknowledgement after they settle.
      const transition = ++transitionGeneration;
      locked = true;
      clearAuthority();
      disarm();
      status("pending", "Space STOP sent — waiting for neutral confirmation.");
      const outstanding = [...pending];
      const task = (async () => {
        try {
          let stopError = null;
          try { await stopForSpace(); } catch (error) { stopError = error; }
          if (outstanding.length) {
            try { await drainMotion(outstanding); }
            catch (error) { uncertain = true; throw error; }
            try { await stopForSpace(); } catch (error) { stopError ||= error; }
          }
          if (uncertain) throw new Error("Earlier motion request outcome is unknown. Verify STOP and recover explicitly.");
          if (stopError) throw stopError;
          status("confirmed", "Space STOP confirmed; fresh acknowledgement required.");
          if (!switching && transition === transitionGeneration) {
            locked = false;
            onAuthorityLost("Space STOP confirmed; fresh acknowledgement required.");
          }
          return true;
        } catch (error) {
          locked = true;
          status("failed", "Space STOP unconfirmed: " + String(error?.message || error));
          return false;
        } finally {
          spaceStopInFlight = null;
        }
      })();
      spaceStopInFlight = task;
      return task;
    }
    function abandon() {
      if (!token) { clearAuthority(); return; }
      // A scoped release cannot stop a different newly authorized owner.
      // Independent watchdog remains active if the browser cannot deliver it.
      loseAuthority("Authority released; verify backend motor state.");
    }
    return {request, switchTo, pause, spaceStop, claim, abandon, clearAuthority, generation:()=>generation,
      hasAuthority:()=>Boolean(token && !locked && !switching && !spaceStopInFlight),
      hasVirtualAuthority:()=>Boolean(token && virtualAuthority && !locked && !switching && !spaceStopInFlight)};
  }
  const exported = {create, neutralAck, manualNeutralAck, physicalMotorVerified};
  if (typeof module !== "undefined" && module.exports) module.exports = exported;
  else root.PiSDV17TransitionFactory = exported;
})(typeof window !== "undefined" ? window : globalThis);
