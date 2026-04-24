import { create } from 'zustand';

/**
 * IntentOS — Global Zustand App Store
 * Manages UI state, execution history, and backend connection status.
 */
export const useAppStore = create((set, get) => ({
  // ── UI State ─────────────────────────────────────────────────────────────
  sidebarOpen: true,
  activeView: 'home',     // 'home' | 'history' | 'settings' | 'system'
  theme: 'dark',

  // ── Backend ───────────────────────────────────────────────────────────────
  backendUrl: 'http://127.0.0.1:5000',
  backendStatus: 'checking',   // 'checking' | 'online' | 'offline'

  // ── Execution State ───────────────────────────────────────────────────────
  isExecuting: false,
  currentGoal: '',
  executionSteps: [],
  planDescription: '',
  executionError: null,

  // ── History ───────────────────────────────────────────────────────────────
  history: [],   // Array of { id, goal, steps, timestamp, success }

  // ── Actions ───────────────────────────────────────────────────────────────
  toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),

  setActiveView: (view) => set({ activeView: view }),

  setBackendStatus: (status) => set({ backendStatus: status }),

  setCurrentGoal: (goal) => set({ currentGoal: goal }),

  startExecution: (goal) =>
    set({
      isExecuting: true,
      currentGoal: goal,
      executionSteps: [],
      planDescription: '',
      executionError: null,
    }),

  setPlanDescription: (text) => set({ planDescription: text }),

  addStep: (step) =>
    set((s) => ({ executionSteps: [...s.executionSteps, step] })),

  updateLastStep: (update) =>
    set((s) => {
      const steps = [...s.executionSteps];
      if (steps.length > 0) {
        steps[steps.length - 1] = { ...steps[steps.length - 1], ...update };
      }
      return { executionSteps: steps };
    }),

  finishExecution: (success = true) =>
    set((s) => {
      const entry = {
        id: Date.now().toString(),
        goal: s.currentGoal,
        steps: s.executionSteps,
        planDescription: s.planDescription,
        timestamp: new Date().toISOString(),
        success,
      };
      return {
        isExecuting: false,
        history: [entry, ...s.history].slice(0, 100), // Keep last 100
      };
    }),

  setExecutionError: (error) =>
    set({ isExecuting: false, executionError: error }),

  clearHistory: () => set({ history: [] }),
}));
