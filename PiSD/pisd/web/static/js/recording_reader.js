/* Read-only recording library requests. Never abort a mutation. */
(function (root) {
  'use strict';
  function createReader() {
    let generation = 0;
    let controller = null;
    let state = 'unverified';
    function invalidate() {
      generation += 1;
      if (controller) controller.abort();
      controller = null;
      state = 'unverified';
    }
    async function read() {
      invalidate();
      const token = generation;
      const current = new AbortController();
      controller = current;
      state = 'loading';
      const timer = setTimeout(() => current.abort(), 3500);
      try {
        const response = await fetch('/api/recording/items', {cache: 'no-store', signal: current.signal});
        const data = await response.json();
        if (token !== generation) return null;
        if (current.signal.aborted) throw new Error('Read deadline elapsed.');
        const payload = data.payload || data;
        if (!response.ok || data.ok !== true || !Array.isArray(payload.collections?.recordings) ||
            !Array.isArray(payload.collections?.snapshots)) {
          throw new Error(data.message || 'Folder list was not confirmed.');
        }
        state = 'verified';
        return {payload, status: response.status, token};
      } catch (error) {
        if (token !== generation) return null;
        state = 'unverified';
        const message = current.signal.aborted ? 'Folder list timed out.' : String(error.message || error);
        return {error: message, token};
      } finally {
        clearTimeout(timer);
        if (token === generation) controller = null;
      }
    }
    return {read, invalidate, verified: () => state === 'verified',
      loading: () => state === 'loading', isCurrent: token => token === generation};
  }
  // Pure projection: missing metadata is not a zero count or fabricated session.
  function describeRecording(recording = {}) {
    const confirmed = recording?.running === true || recording?.running === false;
    const running = recording?.running === true;
    const count = recording?.frame_count;
    const session = recording?.active_session?.session_id;
    return {
      countText: Number.isInteger(count) && count >= 0 ? String(count) : 'unknown',
      sessionText: !confirmed ? 'Session: unknown' : !running ? 'No active session' :
        typeof session === 'string' && session.trim() ? 'Session: ' + session : 'Session: unknown',
    };
  }
  function retainConfirmedRecording(previous, incoming) {
    if (typeof incoming?.running === 'boolean') return incoming;
    return previous || {};
  }
  function createRecordingGate() {
    let revision = 0, pending = false, readSequence = 0, appliedSequence = 0;
    return {
      begin() { if (pending) return false; pending = true; revision++; return true; },
      finish() { pending = false; revision++; },
      read() { return {revision, sequence: ++readSequence, pending}; },
      accept(token) {
        if (!token || pending || token.pending || token.revision !== revision || token.sequence < appliedSequence) return false;
        appliedSequence = token.sequence;
        return true;
      }
    };
  }
  // V17 uses only fresh backend evidence. A retained historical "running"
  // value must not present a confirmed red dot after a failed status read.
  function createCaptureState() {
    let observed = null, pending = null;
    function phase() {
      if (typeof observed?.running !== 'boolean') return 'unknown';
      const session = observed.active_session?.session_id;
      if (typeof session === 'string' && session.trim()) {
        return observed.finalising === true || !observed.running ? 'finalising' : 'active';
      }
      return observed.running || observed.finalising ? 'unknown' : 'off';
    }
    function can(action) {
      return !pending && phase() !== 'unknown' &&
        !(action === 'snapshot' && phase() === 'finalising');
    }
    return {
      observe(data) { observed = typeof data?.running === 'boolean' ? data : null; },
      unverified() { observed = null; },
      phase, can,
      needsStop: () => ['active','finalising'].includes(phase()),
      begin(action) { if (!can(action)) return false; pending = action; return true; },
      finish() { pending = null; },
      view() {
        const p = phase();
        const elapsed = observed?.elapsed_seconds;
        let clock = 'elapsed unknown';
        if (typeof elapsed === 'number' && Number.isFinite(elapsed) && elapsed >= 0) {
          const n = Math.floor(elapsed);
          clock = String(Math.floor(n / 60)).padStart(2,'0') + ':' + String(n % 60).padStart(2,'0');
        }
        return {phase: pending ? 'pending' : p, confirmed: p,
          text: pending ? ({start:'Starting recording…',stop:'Finalising recording…',snapshot:'Capturing frame…'}[pending] || 'Capture pending…') :
            p === 'active' ? 'REC ' + clock : p === 'finalising' ? 'Finalisation pending — retry stop' :
              p === 'off' ? 'REC off' : 'REC unknown — check connection',
          canRecord: can('start'), canSnapshot: can('snapshot'),
          recordLabel: ['active','finalising'].includes(p) ? 'Stop recording' : 'Start recording'};
      }
    };
  }
  function createV17CaptureHUD({record, snapshot, indicator}) {
    const state = createCaptureState();
    if (record) { record.classList.add('v17-capture-button','v17-record-button'); record.type = 'button'; }
    if (snapshot) { snapshot.classList.add('v17-capture-button','v17-snapshot-button'); snapshot.type = 'button'; }
    function render() {
      const v = state.view();
      if (indicator) {
        indicator.dataset.recording = v.phase === 'active' ? 'on' : v.phase === 'off' ? 'off' : 'unknown';
        indicator.dataset.v17CaptureState = v.phase;
        if (indicator.textContent !== v.text) indicator.textContent = v.text;
      }
      if (record) {
        record.disabled = !v.canRecord;
        record.setAttribute('aria-label', v.recordLabel);
        record.title = v.recordLabel;
        record.dataset.v17RecordAction = state.needsStop() ? 'stop' : 'start';
        record.setAttribute('aria-busy', String(v.phase === 'pending'));
      }
      if (snapshot) {
        snapshot.disabled = !v.canSnapshot;
        snapshot.setAttribute('aria-label','Capture snapshot');
        snapshot.title = 'Capture snapshot';
      }
    }
    render();
    return {...state,
      observe(data) { state.observe(data); render(); },
      unverified() { state.unverified(); render(); },
      begin(action) { const ok = state.begin(action); render(); return ok; },
      finish() { state.finish(); render(); }};
  }
  root.PiSDRecordingReader = {createReader, describeRecording, retainConfirmedRecording, createRecordingGate, createCaptureState, createV17CaptureHUD};
})(typeof window !== 'undefined' ? window : globalThis);
