import React, { useState, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Zap, SendHorizonal, Loader2, CheckCircle2, XCircle, ChevronDown, ChevronRight, Terminal } from 'lucide-react';
import { useAppStore } from '../../store/appStore';
import { streamIntent } from '../../api/client';
import styles from './HomeView.module.css';

const EXAMPLE_GOALS = [
  'Open Notepad and type "Hello from IntentOS!" then save the file',
  'Take a screenshot and save it to the Desktop',
  'Set system volume to 50%',
  'Create a Word document with a meeting agenda for tomorrow',
  'Open Chrome and search for the latest AI news',
  'Send a desktop notification saying "Time for a break!"',
];

function StepCard({ step, index }) {
  const [expanded, setExpanded] = useState(false);
  const isSuccess = step.result?.success;
  const isPending = !step.result;

  return (
    <motion.div
      className={`${styles.stepCard} ${isSuccess ? styles.stepSuccess : isPending ? styles.stepPending : styles.stepError}`}
      initial={{ opacity: 0, x: 20 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ delay: index * 0.05 }}
    >
      <div className={styles.stepHeader} onClick={() => setExpanded((p) => !p)}>
        <div className={styles.stepLeft}>
          <div className={styles.stepIndex}>{index + 1}</div>
          <div className={styles.stepInfo}>
            <span className={styles.stepTool}>{step.tool}</span>
            {step.arguments && (
              <span className={styles.stepArgs}>
                {Object.entries(step.arguments).map(([k, v]) => `${k}: ${JSON.stringify(v)}`).join(' | ')}
              </span>
            )}
          </div>
        </div>
        <div className={styles.stepRight}>
          {isPending ? (
            <Loader2 size={16} className={styles.spinIcon} />
          ) : isSuccess ? (
            <CheckCircle2 size={16} color="var(--color-success)" />
          ) : (
            <XCircle size={16} color="var(--color-error)" />
          )}
          {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </div>
      </div>

      <AnimatePresence>
        {expanded && step.result && (
          <motion.div
            className={styles.stepDetails}
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
          >
            <pre className={styles.stepJson}>{JSON.stringify(step.result, null, 2)}</pre>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
}

function HomeView() {
  const {
    isExecuting, executionSteps, planDescription, executionError,
    startExecution, setPlanDescription, addStep, updateLastStep,
    finishExecution, setExecutionError, currentGoal, setCurrentGoal,
  } = useAppStore();

  const [inputValue, setInputValue] = useState('');
  const stopRef = useRef(null);

  const handleSubmit = (e) => {
    e?.preventDefault();
    const goal = inputValue.trim();
    if (!goal || isExecuting) return;

    setCurrentGoal(goal);
    startExecution(goal);
    setInputValue('');

    stopRef.current = streamIntent(goal, {
      onPlan: (text) => setPlanDescription(text),
      onStart: () => {},
      onStepStart: (event) => {
        addStep({ tool: event.tool, arguments: event.arguments, result: null });
      },
      onStepDone: (event) => {
        updateLastStep({ result: event.result });
      },
      onComplete: () => finishExecution(true),
      onError: (err) => setExecutionError(err),
    });
  };

  const handleStop = () => {
    stopRef.current?.();
    finishExecution(false);
  };

  const handleExampleClick = (goal) => {
    setInputValue(goal);
  };

  return (
    <div className={styles.container}>
      {/* Background mesh gradient */}
      <div className={styles.bgMesh} />

      {/* Hero section */}
      <motion.div
        className={styles.hero}
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
      >
        <div className={styles.heroIcon}>
          <Zap size={28} />
        </div>
        <h1 className={styles.heroTitle}>
          <span className={styles.gradientText}>Type a goal.</span>{' '}
          <span>Watch it execute.</span>
        </h1>
        <p className={styles.heroSubtitle}>
          IntentOS translates plain English into real Windows actions — instantly.
        </p>
      </motion.div>

      {/* Goal input */}
      <motion.form
        className={styles.inputWrapper}
        onSubmit={handleSubmit}
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.1 }}
      >
        <div className={styles.inputBox}>
          <Terminal size={18} className={styles.inputIcon} />
          <input
            className={styles.input}
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            placeholder="What do you want your computer to do?"
            disabled={isExecuting}
            autoFocus
            data-selectable
          />
          {isExecuting ? (
            <button type="button" className={styles.stopBtn} onClick={handleStop}>
              Stop
            </button>
          ) : (
            <button
              type="submit"
              className={styles.sendBtn}
              disabled={!inputValue.trim()}
            >
              <SendHorizonal size={18} />
              <span>Execute</span>
            </button>
          )}
        </div>
      </motion.form>

      {/* Example goals */}
      {!isExecuting && executionSteps.length === 0 && (
        <motion.div
          className={styles.examples}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.25 }}
        >
          <p className={styles.examplesLabel}>Try an example</p>
          <div className={styles.exampleGrid}>
            {EXAMPLE_GOALS.map((goal, i) => (
              <motion.button
                key={i}
                className={styles.exampleChip}
                onClick={() => handleExampleClick(goal)}
                whileHover={{ scale: 1.02 }}
                whileTap={{ scale: 0.98 }}
              >
                {goal}
              </motion.button>
            ))}
          </div>
        </motion.div>
      )}

      {/* Execution output */}
      <AnimatePresence>
        {(isExecuting || executionSteps.length > 0) && (
          <motion.div
            className={styles.outputPanel}
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
          >
            {/* Plan description */}
            {planDescription && (
              <div className={styles.planBox}>
                <div className={styles.planLabel}>
                  <Zap size={12} />
                  AI Plan
                </div>
                <p className={styles.planText}>{planDescription}</p>
              </div>
            )}

            {/* Loading indicator */}
            {isExecuting && executionSteps.length === 0 && (
              <div className={styles.loadingRow}>
                <Loader2 size={16} className={styles.spinIcon} />
                <span>Analyzing goal and generating action plan...</span>
              </div>
            )}

            {/* Steps */}
            <div className={styles.stepsList}>
              {executionSteps.map((step, i) => (
                <StepCard key={i} step={step} index={i} />
              ))}
            </div>

            {/* Error */}
            {executionError && (
              <div className={styles.errorBox}>
                <XCircle size={14} />
                <span>{executionError}</span>
              </div>
            )}

            {/* Done */}
            {!isExecuting && executionSteps.length > 0 && !executionError && (
              <motion.div
                className={styles.doneBox}
                initial={{ opacity: 0, scale: 0.95 }}
                animate={{ opacity: 1, scale: 1 }}
              >
                <CheckCircle2 size={16} color="var(--color-success)" />
                <span>Goal completed — {executionSteps.length} action{executionSteps.length !== 1 ? 's' : ''} executed</span>
              </motion.div>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export default HomeView;
