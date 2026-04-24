import React from 'react';
import { motion } from 'framer-motion';
import { Clock, CheckCircle2, XCircle, Trash2, ChevronRight } from 'lucide-react';
import { useAppStore } from '../../store/appStore';
import styles from './HistoryView.module.css';

function HistoryView() {
  const { history, clearHistory, setActiveView } = useAppStore();

  if (history.length === 0) {
    return (
      <div className={styles.empty}>
        <Clock size={40} className={styles.emptyIcon} />
        <h2>No history yet</h2>
        <p>Your executed goals will appear here.</p>
        <button className={styles.ctaBtn} onClick={() => setActiveView('home')}>
          Execute your first goal
          <ChevronRight size={14} />
        </button>
      </div>
    );
  }

  return (
    <div className={styles.container}>
      <div className={styles.header}>
        <div>
          <h1 className={styles.title}>Execution History</h1>
          <p className={styles.subtitle}>{history.length} goals executed this session</p>
        </div>
        <button className={styles.clearBtn} onClick={clearHistory}>
          <Trash2 size={14} />
          Clear
        </button>
      </div>

      <div className={styles.list}>
        {history.map((entry, i) => (
          <motion.div
            key={entry.id}
            className={styles.card}
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.04 }}
          >
            <div className={styles.cardHeader}>
              <div className={styles.cardStatus}>
                {entry.success
                  ? <CheckCircle2 size={14} color="var(--color-success)" />
                  : <XCircle size={14} color="var(--color-error)" />}
              </div>
              <p className={styles.cardGoal}>{entry.goal}</p>
              <span className={styles.cardTime}>
                {new Date(entry.timestamp).toLocaleTimeString()}
              </span>
            </div>
            <div className={styles.cardMeta}>
              <span>{entry.steps.length} action{entry.steps.length !== 1 ? 's' : ''}</span>
              <span>·</span>
              <span>{new Date(entry.timestamp).toLocaleDateString()}</span>
            </div>
          </motion.div>
        ))}
      </div>
    </div>
  );
}

export default HistoryView;
