import axios from 'axios';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL || 'http://127.0.0.1:5001';

const api = axios.create({
  baseURL: BACKEND_URL,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
});

// ─── Response Interceptors ────────────────────────────────────────────────────
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const message = error.response?.data?.error || error.message || 'Unknown error';
    return Promise.reject(new Error(message));
  }
);

// ─── Health ───────────────────────────────────────────────────────────────────
export const checkHealth = () => api.get('/api/health').then((r) => r.data);

// ─── Intent ───────────────────────────────────────────────────────────────────
export const executeIntent = (goal) =>
  api.post('/api/intent/execute', { goal }).then((r) => r.data);

export const previewIntent = (goal) =>
  api.post('/api/intent/preview', { goal }).then((r) => r.data);

/**
 * Stream intent execution via Server-Sent Events.
 * @param {string} goal
 * @param {object} callbacks - { onPlan, onStart, onStepStart, onStepDone, onComplete, onError }
 * @returns {() => void} cleanup function to close the stream
 */
export const streamIntent = (goal, callbacks = {}) => {
  // SSE requires a GET or POST with fetch (EventSource only supports GET)
  const controller = new AbortController();

  fetch(`${BACKEND_URL}/api/intent/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ goal }),
    signal: controller.signal,
  })
    .then(async (response) => {
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop(); // Keep incomplete line

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            try {
              const event = JSON.parse(line.slice(6));
              switch (event.type) {
                case 'plan':        callbacks.onPlan?.(event.text); break;
                case 'start':       callbacks.onStart?.(event.total); break;
                case 'step_start':  callbacks.onStepStart?.(event); break;
                case 'step_done':   callbacks.onStepDone?.(event); break;
                case 'complete':    callbacks.onComplete?.(event); break;
                case 'error':       callbacks.onError?.(event.error); break;
                default: break;
              }
            } catch (_) {}
          }
        }
      }
    })
    .catch((err) => {
      if (err.name !== 'AbortError') {
        callbacks.onError?.(err.message);
      }
    });

  return () => controller.abort();
};

// ─── Actions ─────────────────────────────────────────────────────────────────
export const listActions = () => api.get('/api/actions/list').then((r) => r.data);
export const runAction = (tool, args) =>
  api.post('/api/actions/run', { tool, arguments: args }).then((r) => r.data);

// ─── System ───────────────────────────────────────────────────────────────────
export const getSystemInfo = () => api.get('/api/system/info').then((r) => r.data);
export const getProcesses = () => api.get('/api/system/processes').then((r) => r.data);

export default api;
