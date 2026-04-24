import React, { useState, useEffect, useCallback, useRef } from "react";
import axios from "axios";
import { motion, AnimatePresence } from "framer-motion";
import {
  Zap, Send, History, X, CheckCircle2, XCircle, Clock,
  Loader2, Brain, ChevronRight, Trash2, RotateCcw,
  BookOpen, Code2, Clapperboard, Moon, Activity,
} from "lucide-react";

/* ── Confetti ── */
const fireConfetti = () => {
  try {
    // Inline minimal confetti using canvas
    const canvas = document.createElement("canvas");
    canvas.style.cssText = "position:fixed;top:0;left:0;width:100vw;height:100vh;pointer-events:none;z-index:9999";
    document.body.appendChild(canvas);
    const ctx = canvas.getContext("2d");
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
    const particles = Array.from({length: 120}, () => ({
      x: Math.random() * canvas.width, y: -10,
      vx: (Math.random()-0.5)*6, vy: Math.random()*4+2,
      color: [`#6366f1`,`#8b5cf6`,`#a78bfa`,`#34d399`,`#fbbf24`][Math.floor(Math.random()*5)],
      size: Math.random()*6+3, rot: Math.random()*360, spin: (Math.random()-0.5)*8,
    }));
    let frame = 0;
    const draw = () => {
      ctx.clearRect(0,0,canvas.width,canvas.height);
      particles.forEach(p => {
        p.x += p.vx; p.y += p.vy; p.vy += 0.08; p.rot += p.spin;
        ctx.save(); ctx.translate(p.x,p.y); ctx.rotate(p.rot*Math.PI/180);
        ctx.fillStyle = p.color; ctx.fillRect(-p.size/2,-p.size/2,p.size,p.size);
        ctx.restore();
      });
      if (++frame < 120) requestAnimationFrame(draw);
      else document.body.removeChild(canvas);
    };
    requestAnimationFrame(draw);
  } catch {}
};

/* ── Typing effect hook ── */
const useTypewriter = (text, speed = 18) => {
  const [displayed, setDisplayed] = useState("");
  useEffect(() => {
    setDisplayed("");
    if (!text) return;
    let i = 0;
    const t = setInterval(() => {
      i++;
      setDisplayed(text.slice(0, i));
      if (i >= text.length) clearInterval(t);
    }, speed);
    return () => clearInterval(t);
  }, [text, speed]);
  return displayed;
};

const API = "http://127.0.0.1:5001";

const PLACEHOLDERS = [
  "Open YouTube and play lofi music...",
  "Create a PDF report about sales...",
  "Set up my study session...",
  "Check my system performance...",
  "Take a screenshot and save it...",
  "Set volume to 40% and focus mode...",
];

const SUGGESTIONS = [
  { icon: <BookOpen size={14} />, label: "Study Mode",   value: "Set up study mode: lower volume to 30%, block social media, open my documents folder" },
  { icon: <Code2 size={14} />,    label: "Code Session", value: "Start a coding session: open VS Code, set volume to 50%, open my projects folder" },
  { icon: <Clapperboard size={14} />, label: "Movie Night", value: "Set up movie night: open VLC, set volume to 80%, dim the screen" },
  { icon: <Moon size={14} />,     label: "Wind Down",    value: "Wind down: lower volume to 20%, enable night mode, lock screen in 30 minutes" },
];

const STATUS_ICON = {
  completed: <CheckCircle2 size={16} className="text-emerald-400" />,
  failed:    <XCircle size={16} className="text-red-400" />,
  running:   <Loader2 size={16} className="text-indigo-400 animate-spin" />,
  pending:   <Clock size={16} className="text-gray-500" />,
};

/* ── Glassmorphism card ── */
const Glass = ({ children, className = "", ...p }) => (
  <div
    className={`rounded-2xl border border-white/10 bg-white/5 backdrop-blur-xl ${className}`}
    {...p}
  >
    {children}
  </div>
);

/* ── Animated dots ── */
const Dots = () => {
  const [d, setD] = useState(0);
  useEffect(() => { const t = setInterval(() => setD(x => (x + 1) % 4), 400); return () => clearInterval(t); }, []);
  return <span>{".".repeat(d)}</span>;
};

/* ── Cycling placeholder ── */
const useCyclePlaceholder = () => {
  const [idx, setIdx] = useState(0);
  useEffect(() => { const t = setInterval(() => setIdx(i => (i + 1) % PLACEHOLDERS.length), 3000); return () => clearInterval(t); }, []);
  return PLACEHOLDERS[idx];
};

/* ────────────────────────── MAIN APP ────────────────────────── */
export default function App() {
  const [input, setInput] = useState("");
  const [status, setStatus] = useState("idle");
  const [aiMessage, setAiMessage] = useState("");
  const [actions, setActions] = useState([]);
  const [history, setHistory] = useState([]);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [backendUp, setBackendUp] = useState(null);
  const [errorMsg, setErrorMsg] = useState("");
  const [stats, setStats] = useState(null);
  const inputRef = useRef(null);
  const placeholder = useCyclePlaceholder();
  const typedMessage = useTypewriter(aiMessage);

  const apiGet = useCallback(async (url, config = {}) => {
    console.log("CALLING BACKEND", url, config?.params ?? null);
    const response = await axios.get(url, config);
    console.log("BACKEND RESPONSE", response);
    return response;
  }, []);

  const apiPost = useCallback(async (url, data = {}, config = {}) => {
    console.log("CALLING BACKEND", url, data);
    const response = await axios.post(url, data, config);
    console.log("BACKEND RESPONSE", response);
    return response;
  }, []);

  const apiDelete = useCallback(async (url, config = {}) => {
    console.log("CALLING BACKEND", url, config?.data ?? null);
    const response = await axios.delete(url, config);
    console.log("BACKEND RESPONSE", response);
    return response;
  }, []);

  /* Poll backend health + stats */
  useEffect(() => {
    const check = async () => {
      try {
        await apiGet(`${API}/api/health`);
        setBackendUp(true);
        const s = await apiGet(`${API}/api/status`);
        setStats(s.data);
      } catch { setBackendUp(false); }
    };
    check();
    const t = setInterval(check, 15000);
    return () => clearInterval(t);
  }, [apiGet]);

  /* Keyboard shortcuts */
  useEffect(() => {
    const handler = (e) => {
      if (e.key === "Escape") { setInput(""); }
      if (e.ctrlKey && e.key === "h") { e.preventDefault(); setSidebarOpen(o => !o); }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  /* Load history */
  const loadHistory = useCallback(async () => {
    try {
      const r = await apiGet(`${API}/api/history?limit=10`);
      setHistory(r.data.history || []);
    } catch { setHistory([]); }
  }, [apiGet]);

  useEffect(() => { loadHistory(); }, [loadHistory]);

  /* Submit intent */
  const submit = useCallback(async (goal = input) => {
    const inputValue = typeof goal === "string" ? goal : input;
    console.log('SUBMIT TRIGGERED', inputValue);
    const g = inputValue.trim();
    if (!g || status === "thinking") return;
    setInput("");
    setStatus("thinking");
    setAiMessage("");
    setActions([]);
    setErrorMsg("");

    try {
      console.log('Sending to backend:', g);
      const intentUrl = `${API}/api/intent-and-execute`;
      const intentData = { input: g };
      console.log("CALLING BACKEND", intentUrl, intentData);
      const response = await apiPost(intentUrl, intentData);
      console.log("BACKEND RESPONSE", response);
      console.log('Response:', response);
      const { message, actions: acts = [] } = response.data;

      setAiMessage(message || "On it! 🚀");
      setStatus("executing");

      // Animate actions in sequence
      const pending = acts.map((a, i) => ({ ...a, _status: "pending", _idx: i }));
      setActions(pending);

      for (let i = 0; i < pending.length; i++) {
        setActions(prev => prev.map((a, j) => j === i ? { ...a, _status: "running" } : a));
        await new Promise(res => setTimeout(res, 600));
        setActions(prev => prev.map((a, j) =>
          j === i ? { ...a, _status: a.status === "failed" ? "failed" : "completed" } : a
        ));
      }

      setStatus("done");
      fireConfetti();
      loadHistory();
      // Speak result
      try { await apiPost(`${API}/api/speak`, { text: "All tasks completed successfully!" }); } catch {}
      // Refresh stats
      try { const s = await apiGet(`${API}/api/status`); setStats(s.data); } catch {}
    } catch (error) {
      console.log('Error:', error);
      setStatus("error");
      setErrorMsg(error.response?.data?.error || "Backend unreachable. Make sure Flask is running.");
    }
  }, [input, status, loadHistory, apiGet, apiPost]);

  const handleSubmit = useCallback(() => {
    submit(input);
  }, [submit, input]);

  const handleKey = useCallback((e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent?.isComposing) {
      e.preventDefault();
      e.stopPropagation();
      handleSubmit();
    }
  }, [handleSubmit]);

  const clearHistory = async () => {
    try { await apiDelete(`${API}/api/history`); setHistory([]); }
    catch { setHistory([]); }
  };

  const progress = actions.length
    ? Math.round(actions.filter(a => a._status === "completed" || a._status === "failed").length / actions.length * 100)
    : 0;

  const renderActionOutput = (output) => {
    if (output === undefined || output === null || output === "") return null;

    if (typeof output === "string") {
      return (
        <div className="mt-2 rounded-xl border border-white/10 bg-black/30 p-2 text-xs text-gray-200 whitespace-pre-wrap break-words">
          {output}
        </div>
      );
    }

    if (Array.isArray(output)) {
      return (
        <div className="mt-2 rounded-xl border border-white/10 bg-black/30 p-2 text-xs text-gray-200">
          <div className="space-y-1 max-h-32 overflow-y-auto">
            {output.map((row, idx) => (
              <div key={idx} className="rounded bg-white/5 px-2 py-1">
                {typeof row === "object" ? JSON.stringify(row) : String(row)}
              </div>
            ))}
          </div>
        </div>
      );
    }

    if (typeof output === "object") {
      if (output.cpu_percent !== undefined) {
        return (
          <div className="mt-2 rounded-xl border border-indigo-500/30 bg-indigo-500/10 p-2 text-xs text-indigo-100">
            <p>CPU: {output.cpu_percent}% ({output.cpu_count} cores)</p>
            <p>RAM: {output.ram_percent}% ({output.ram_used_gb}/{output.ram_total_gb} GB)</p>
            <p>Disk: {output.disk_percent}% ({output.disk_free_gb} GB free)</p>
            <p>Battery: {output.battery_percent}%</p>
          </div>
        );
      }

      return (
        <div className="mt-2 rounded-xl border border-white/10 bg-black/30 p-2 text-xs text-gray-200">
          <div className="space-y-1">
            {Object.entries(output).map(([key, value]) => (
              <p key={key}><span className="text-gray-400">{key}:</span> {typeof value === "object" ? JSON.stringify(value) : String(value)}</p>
            ))}
          </div>
        </div>
      );
    }

    return null;
  };

  return (
    <div className="min-h-screen bg-[#0a0a0f] text-white overflow-hidden relative flex flex-col"
         style={{ fontFamily: "'Inter', sans-serif" }}>

      {/* Background ambient glow */}
      <div className="pointer-events-none fixed inset-0">
        <div className="absolute top-1/4 left-1/2 -translate-x-1/2 w-[600px] h-[600px] rounded-full bg-indigo-600/10 blur-[120px]" />
        <div className="absolute bottom-0 right-0 w-80 h-80 rounded-full bg-purple-600/8 blur-[100px]" />
      </div>

      {/* ── TOP BAR ── */}
      <Glass className="mx-4 mt-4 px-6 py-3 flex items-center justify-between shrink-0 z-50">
        {/* Logo */}
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-xl bg-indigo-600 flex items-center justify-center shadow-lg shadow-indigo-600/40">
            <Zap size={16} className="text-white" />
          </div>
          <span className="font-bold text-lg tracking-tight bg-gradient-to-r from-indigo-400 to-purple-400 bg-clip-text text-transparent">
            IntentOS
          </span>
        </div>

        {/* Status */}
        <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-sm">
          {backendUp === null ? (
            <span className="w-2 h-2 rounded-full bg-yellow-400 animate-pulse" />
          ) : backendUp ? (
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
          ) : (
            <span className="w-2 h-2 rounded-full bg-red-500" />
          )}
          <span className="text-gray-300 text-xs">
            {backendUp === null ? "Connecting..." : backendUp ? "AI Ready" : "Backend Offline"}
          </span>
        </div>

        {/* History */}
        <button
          onClick={() => { setSidebarOpen(true); loadHistory(); }}
          className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-white/5 border border-white/10 hover:bg-white/10 hover:border-indigo-500/40 transition-all text-sm text-gray-300"
        >
          <History size={14} />
          <span>History</span>
        </button>
      </Glass>

      {/* ── MAIN CONTENT ── */}
      <div className="flex-1 flex flex-col items-center justify-center px-4 pb-8 gap-6 z-10">

        {/* Hero heading */}
        <AnimatePresence>
          {status === "idle" && (
            <motion.div
              initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }}
              className="text-center"
            >
              <h1 className="text-5xl font-extrabold tracking-tight mb-3">
                <span className="bg-gradient-to-r from-white via-indigo-200 to-purple-300 bg-clip-text text-transparent">
                  What do you want
                </span>
                <br />
                <span className="bg-gradient-to-r from-indigo-400 to-purple-500 bg-clip-text text-transparent">
                  your PC to do?
                </span>
              </h1>
              <p className="text-gray-500 text-base">Type a goal. IntentOS executes it.</p>
            </motion.div>
          )}
        </AnimatePresence>

        {/* ── COMMAND BAR ── */}
        <motion.div layout className="w-full max-w-2xl">
          <Glass
            className={`p-2 transition-all duration-300 ${
              input ? "border-indigo-500/50 shadow-lg shadow-indigo-600/20" : ""
            }`}
          >
            <div className="flex items-center gap-3 px-2">
              <Brain size={20} className="text-indigo-400 shrink-0" />
              <input
                ref={inputRef}
                value={input}
                onChange={e => setInput(e.target.value)}
                onKeyDown={handleKey}
                placeholder={placeholder}
                disabled={status === "thinking"}
                className="flex-1 bg-transparent outline-none text-white placeholder-gray-600 text-base py-3"
              />
              <motion.button
                whileHover={{ scale: 1.05 }} whileTap={{ scale: 0.95 }}
                onClick={handleSubmit}
                disabled={!input.trim() || status === "thinking"}
                className="shrink-0 w-10 h-10 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 disabled:cursor-not-allowed flex items-center justify-center transition-colors shadow-lg shadow-indigo-600/30"
              >
                <Send size={16} />
              </motion.button>
            </div>
          </Glass>
        </motion.div>

        {/* ── QUICK SUGGESTIONS ── */}
        <AnimatePresence>
          {status === "idle" && (
            <motion.div
              initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
              className="flex flex-wrap gap-2 justify-center"
            >
              {SUGGESTIONS.map((s) => (
                <motion.button
                  key={s.label}
                  whileHover={{ scale: 1.06, boxShadow: "0 0 16px rgba(99,102,241,0.3)" }}
                  whileTap={{ scale: 0.97 }}
                  onClick={() => { setInput(s.value); inputRef.current?.focus(); }}
                  className="flex items-center gap-2 px-4 py-2 rounded-xl bg-white/5 border border-white/10 hover:border-indigo-500/50 hover:bg-indigo-500/10 transition-all text-sm text-gray-300 hover:text-white"
                >
                  {s.icon}
                  {s.label}
                </motion.button>
              ))}
            </motion.div>
          )}
        </AnimatePresence>

        {/* ── THINKING STATE ── */}
        <AnimatePresence>
          {status === "thinking" && (
            <motion.div
              initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }}
              className="flex flex-col items-center gap-4"
            >
              <div className="relative">
                <div className="w-16 h-16 rounded-2xl bg-indigo-600/20 border border-indigo-500/30 flex items-center justify-center">
                  <Brain size={28} className="text-indigo-400" />
                </div>
                <div className="absolute inset-0 rounded-2xl border border-indigo-500/40 animate-ping" />
              </div>
              <p className="text-gray-400 text-sm">IntentOS is thinking<Dots /></p>
            </motion.div>
          )}
        </AnimatePresence>

        {/* ── EXECUTION PANEL ── */}
        <AnimatePresence>
          {(status === "executing" || status === "done") && (
            <motion.div
              initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
              className="w-full max-w-2xl"
            >
              <Glass className="overflow-hidden">
                {/* AI message */}
                <div className="px-5 pt-5 pb-3 border-b border-white/5">
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-xl bg-indigo-600/30 flex items-center justify-center">
                      <Zap size={14} className="text-indigo-400" />
                    </div>
                    <p className="text-white font-medium text-sm">{typedMessage || aiMessage}<span className="animate-pulse">▌</span></p>
                  </div>
                </div>

                {/* Action list */}
                <div className="divide-y divide-white/5">
                  {actions.map((action, i) => (
                    <motion.div
                      key={i}
                      initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }}
                      transition={{ delay: i * 0.08 }}
                      className="flex items-center gap-3 px-5 py-3"
                    >
                      <div className="shrink-0">
                        {STATUS_ICON[action._status] || STATUS_ICON.pending}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium text-gray-200 capitalize">
                          {(action.type || "action").replace(/_/g, " ")}
                          {action.target ? (
                            <span className="text-indigo-400 font-mono ml-2 text-xs">{action.target}</span>
                          ) : null}
                        </p>
                        {action.message && (
                          <p className="text-xs text-gray-500 truncate mt-0.5">{action.message}</p>
                        )}
                        {renderActionOutput(action.output)}
                      </div>
                      <span className={`text-xs px-2 py-0.5 rounded-full shrink-0 ${
                        action._status === "completed" ? "bg-emerald-500/15 text-emerald-400" :
                        action._status === "failed"    ? "bg-red-500/15 text-red-400" :
                        action._status === "running"   ? "bg-indigo-500/15 text-indigo-400" :
                        "bg-white/5 text-gray-500"
                      }`}>
                        {action._status}
                      </span>
                    </motion.div>
                  ))}
                </div>

                {/* Progress bar */}
                <div className="px-5 py-4 border-t border-white/5">
                  <div className="flex justify-between text-xs text-gray-500 mb-2">
                    <span>{actions.filter(a => a._status === "completed" || a._status === "failed").length}/{actions.length} actions</span>
                    <span>{progress}%</span>
                  </div>
                  <div className="w-full h-1.5 bg-white/5 rounded-full overflow-hidden">
                    <motion.div
                      className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-purple-500"
                      initial={{ width: 0 }} animate={{ width: `${progress}%` }}
                      transition={{ duration: 0.4 }}
                    />
                  </div>

                  {status === "done" && (
                    <motion.div
                      initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }}
                      className="flex items-center justify-between mt-4"
                    >
                      <p className="text-sm text-emerald-400 font-semibold flex items-center gap-2">
                        <CheckCircle2 size={16} /> All done! 🎉
                      </p>
                      <div className="flex items-center gap-3">
                        {stats && <span className="text-xs text-indigo-400">⚡ {(stats.today_intents||0)+1} tasks today</span>}
                        <button
                          onClick={() => { setStatus("idle"); setActions([]); setAiMessage(""); }}
                          className="text-xs text-gray-500 hover:text-white flex items-center gap-1 transition-colors"
                        >
                          <RotateCcw size={12} /> New goal
                        </button>
                      </div>
                    </motion.div>
                  )}
                </div>
              </Glass>
            </motion.div>
          )}
        </AnimatePresence>

        {/* ── STATS BAR ── */}
        <AnimatePresence>
          {status === "idle" && stats && (
            <motion.div
              initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
              className="flex items-center gap-4 text-xs text-gray-600"
            >
              <span className="flex items-center gap-1"><Activity size={11} className="text-indigo-500" /> {stats.today_intents || 0} tasks today</span>
              <span>·</span>
              <span>✅ {stats.success_rate} success</span>
              <span>·</span>
              <span>⏱ up {stats.uptime}</span>
            </motion.div>
          )}
        </AnimatePresence>

        {/* ── ERROR STATE ── */}
        <AnimatePresence>
          {status === "error" && (
            <motion.div
              initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
              className="w-full max-w-2xl"
            >
              <div className="rounded-2xl border border-red-500/30 bg-red-500/10 px-5 py-4 flex items-start gap-3">
                <XCircle size={18} className="text-red-400 shrink-0 mt-0.5" />
                <div className="flex-1">
                  <p className="text-red-300 font-medium text-sm">
                    {backendUp === false ? "🔴 AI Offline — Start the backend server" : "Something went wrong"}
                  </p>
                  <p className="text-red-400/70 text-xs mt-1">{errorMsg}</p>
                  {backendUp === false && (
                    <p className="text-gray-500 text-xs mt-2 font-mono">cd backend &amp;&amp; python app.py</p>
                  )}
                </div>
                <button onClick={() => setStatus("idle")} className="text-red-400 hover:text-red-300">
                  <X size={16} />
                </button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

      </div>

      {/* ── HISTORY SIDEBAR ── */}
      <AnimatePresence>
        {sidebarOpen && (
          <>
            {/* Backdrop */}
            <motion.div
              initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
              onClick={() => setSidebarOpen(false)}
              className="fixed inset-0 bg-black/50 backdrop-blur-sm z-40"
            />

            {/* Sidebar */}
            <motion.div
              initial={{ x: "100%" }} animate={{ x: 0 }} exit={{ x: "100%" }}
              transition={{ type: "spring", stiffness: 300, damping: 30 }}
              className="fixed right-0 top-0 bottom-0 w-80 z-50 flex flex-col"
              style={{ background: "rgba(10,10,20,0.95)", borderLeft: "1px solid rgba(255,255,255,0.08)" }}
            >
              {/* Header */}
              <div className="flex items-center justify-between px-5 py-4 border-b border-white/8">
                <div className="flex items-center gap-2">
                  <History size={16} className="text-indigo-400" />
                  <span className="font-semibold text-sm">History</span>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={clearHistory}
                    className="p-1.5 rounded-lg hover:bg-white/10 text-gray-500 hover:text-red-400 transition-colors"
                    title="Clear history"
                  >
                    <Trash2 size={14} />
                  </button>
                  <button
                    onClick={() => setSidebarOpen(false)}
                    className="p-1.5 rounded-lg hover:bg-white/10 text-gray-500 hover:text-white transition-colors"
                  >
                    <X size={14} />
                  </button>
                </div>
              </div>

              {/* List */}
              <div className="flex-1 overflow-y-auto py-2">
                {history.length === 0 ? (
                  <div className="flex flex-col items-center justify-center h-full gap-3 text-gray-600">
                    <History size={32} />
                    <p className="text-sm">No history yet</p>
                  </div>
                ) : (
                  history.map((h, i) => (
                    <motion.button
                      key={h.id || i}
                      initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }}
                      transition={{ delay: i * 0.04 }}
                      onClick={() => { setSidebarOpen(false); submit(h.intent); }}
                      className="w-full text-left px-5 py-3 hover:bg-white/5 transition-colors group border-b border-white/5 last:border-0"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <p className="text-sm text-gray-300 group-hover:text-white truncate flex-1 transition-colors">
                          {h.intent}
                        </p>
                        <ChevronRight size={14} className="text-gray-600 group-hover:text-indigo-400 shrink-0 transition-colors" />
                      </div>
                      <div className="flex items-center gap-3 mt-1">
                        <span className={`text-xs ${h.success ? "text-emerald-500" : "text-red-500"}`}>
                          {h.success ? "✓ Success" : "✗ Failed"}
                        </span>
                        <span className="text-xs text-gray-600">{h.timestamp}</span>
                      </div>
                    </motion.button>
                  ))
                )}
              </div>
            </motion.div>
          </>
        )}
      </AnimatePresence>
    </div>
  );
}
