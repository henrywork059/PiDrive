/* Read-only recording library requests. Never abort a mutation. */
(function (root) {
  'use strict';
  function createReader({timeoutMs = 3500, accept = payload => Array.isArray(payload.collections?.recordings) && Array.isArray(payload.collections?.snapshots)} = {}) {
    let generation = 0;
    let controller = null;
    let state = 'unverified';
    function invalidate() {
      generation += 1;
      if (controller) controller.abort();
      controller = null;
      state = 'unverified';
    }
    async function read(path = '/api/recording/items') {
      invalidate();
      const token = generation;
      const current = new AbortController();
      controller = current;
      state = 'loading';
      const timer = setTimeout(() => current.abort(), timeoutMs);
      try {
        const response = await fetch(path, {cache: 'no-store', signal: current.signal});
        const data = await response.json();
        if (token !== generation) return null;
        if (current.signal.aborted) throw new Error('Read deadline elapsed.');
        const payload = data.payload || data;
        if (!response.ok || data.ok !== true || !accept(payload)) {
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
  // Pick only an actual nonempty inventory entry. An exact backend last
  // capture identity wins; after restart prefer newest persisted modification.
  function latestSavedCollection(payload) {
    const c=payload?.collections;
    const entries=[...(c?.recordings||[]).map(item=>({kind:'recording',item})),
      ...(c?.snapshots||[]).map(item=>({kind:'snapshot',item}))]
      .filter(x=>typeof x.item?.id==='string' && x.item.id);
    const last=payload?.last_saved_collection;
    const exact=entries.find(x=>x.kind===last?.kind && x.item.id===last?.id &&
      (Number(x.item.frame_count)>0 || payload.catalog_only===true));
    if(exact)return {kind:exact.kind,id:exact.item.id};
    const candidates=entries.filter(x=>Number(x.item.frame_count)>0);
    // Legacy collections without readable manifests are not proven empty.
    const ranked=(candidates.length?candidates:entries.filter(x=>payload.catalog_only===true&&x.item.frame_count===null)).map(x=>({...x,at:Date.parse(x.item.modified_at_utc)}))
      .filter(x=>Number.isFinite(x.at)).sort((a,b)=>b.at-a.at);
    return ranked.length?{kind:ranked[0].kind,id:ranked[0].item.id}:null;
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
        return {phase: pending ? 'pending' : p, confirmed: p, pendingAction: pending,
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
    if (snapshot) {
      snapshot.classList.add('v17-capture-button','v17-snapshot-button'); snapshot.type = 'button';
      // Decorative only; the original button remains the sole hit target and controller.
      for (const part of ['surface','check','warning','ring','wave','rays']) {
        const node = document.createElement('span');
        node.className = 'v17-snapshot-fx v17-snapshot-' + part;
        node.setAttribute('aria-hidden','true');
        snapshot.append(node);
      }
    }
    // Backend monotonic elapsed_seconds is authoritative. Between existing
    // status reads, interpolate briefly with the browser monotonic clock.
    // A hung/offline read must not leave a red recording timer advancing.
    let sample = null, clockTimer = null, snapshotTimer = null;
    let snapshotOutcome = null, snapshotVisible = false;
    function clearSnapshotFeedback() {
      if (snapshotTimer !== null) clearTimeout(snapshotTimer);
      snapshotTimer = null;
      if (snapshot) {
        delete snapshot.dataset.v17SnapshotSuccess;
        delete snapshot.dataset.v17SnapshotFailure;
        snapshot.setAttribute('aria-label','Capture snapshot');
      }
    }
    function acknowledgeSnapshot(outcome) {
      if (!snapshot || document.hidden || !snapshotVisible || snapshotOutcome ||
          state.view().pendingAction !== 'snapshot') return;
      snapshotOutcome = outcome;
      clearSnapshotFeedback();
      snapshot.dataset[outcome === 'success' ? 'v17SnapshotSuccess' : 'v17SnapshotFailure'] = 'true';
      snapshot.setAttribute('aria-label',outcome === 'success' ? 'Snapshot saved' : 'Snapshot not confirmed');
      snapshotTimer = setTimeout(clearSnapshotFeedback, outcome === 'success' ? 800 : 900);
    }
    const freshnessMs = 4200;
    function clearClock() {
      if (clockTimer !== null) clearTimeout(clockTimer);
      clockTimer = null;
    }
    function render() {
      clearClock();
      if (sample && performance.now() - sample.at > freshnessMs) {
        sample = null;
        state.unverified();
      }
      const v = state.view();
      if (indicator) {
        indicator.dataset.recording = v.phase === 'active' ? 'on' : v.phase === 'off' ? 'off' : 'unknown';
        indicator.dataset.v17CaptureState = v.phase;
        indicator.hidden = v.phase === 'off';
        let text = v.text;
        if (v.phase === 'active') {
          const elapsed = sample && Number.isFinite(sample.elapsed)
            ? Math.floor(sample.elapsed + Math.max(0, performance.now() - sample.at) / 1000) : null;
          text = elapsed === null ? 'REC elapsed unknown' :
            'REC ' + String(Math.floor(elapsed / 60)).padStart(2,'0') + ':' + String(elapsed % 60).padStart(2,'0');
        }
        if (indicator.textContent !== text) indicator.textContent = text;
        // The visible red dot is decorative; announce state changes rather
        // than every second. Preserve an accessible recording label.
        indicator.setAttribute('aria-live', v.phase === 'active' ? 'off' : 'polite');
        if (v.phase === 'active' && !document.hidden) clockTimer = setTimeout(render, 250);
      }
      if (record) {
        record.disabled = !v.canRecord;
        record.setAttribute('aria-label', v.recordLabel);
        record.title = v.recordLabel;
        record.dataset.v17RecordAction = state.needsStop() ? 'stop' : 'start';
        record.dataset.v17CaptureConfirmed = v.confirmed;
        record.setAttribute('aria-busy', String(v.pendingAction === 'start' || v.pendingAction === 'stop'));
      }
      if (snapshot) {
        snapshot.disabled = !v.canSnapshot;
        snapshot.setAttribute('aria-busy', String(v.pendingAction === 'snapshot'));
        snapshot.setAttribute('aria-label', snapshot.dataset.v17SnapshotSuccess === 'true' ? 'Snapshot saved' :
          snapshot.dataset.v17SnapshotFailure === 'true' ? 'Snapshot not confirmed' : 'Capture snapshot');
        snapshot.title = 'Capture snapshot';
      }
    }
    window.addEventListener('pagehide', () => { snapshotVisible = false; clearSnapshotFeedback(); clearClock(); sample = null; state.unverified(); render(); });
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) { snapshotVisible = false; clearSnapshotFeedback(); clearClock(); sample = null; state.unverified(); render(); }
    });
    render();
    return {...state,
      observe(data) {
        state.observe(data);
        sample = state.phase() === 'active' ? {
          at: performance.now(),
          elapsed: typeof data.elapsed_seconds === 'number' && Number.isFinite(data.elapsed_seconds) && data.elapsed_seconds >= 0
            ? data.elapsed_seconds : null
        } : null;
        render();
      },
      unverified() { sample = null; state.unverified(); render(); },
      begin(action) {
        const ok = state.begin(action);
        if (ok && action === 'snapshot') {
          clearSnapshotFeedback();
          snapshotOutcome = null;
          snapshotVisible = !document.hidden;
        }
        render();
        return ok;
      },
      snapshotSaved() { acknowledgeSnapshot('success'); },
      snapshotFailed() { acknowledgeSnapshot('failure'); },
      finish() { state.finish(); render(); }};
  }
  root.PiSDRecordingReader = {createReader, latestSavedCollection, describeRecording, retainConfirmedRecording, createRecordingGate, createCaptureState, createV17CaptureHUD};
})(typeof window !== 'undefined' ? window : globalThis);
