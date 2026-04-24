import React, { useEffect } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { useAppStore } from '../../store/appStore';
import HomeView from '../HomeView/HomeView';
import HistoryView from '../HistoryView/HistoryView';
import SystemView from '../SystemView/SystemView';
import SettingsView from '../SettingsView/SettingsView';
import { checkHealth } from '../../api/client';
import styles from './MainView.module.css';

const VIEW_MAP = {
  home: HomeView,
  history: HistoryView,
  system: SystemView,
  settings: SettingsView,
};

const PAGE_VARIANTS = {
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0 },
  exit:    { opacity: 0, y: -8 },
};

function MainView() {
  const { activeView, setBackendStatus } = useAppStore();

  // Poll backend health on mount
  useEffect(() => {
    let interval;
    const poll = async () => {
      try {
        await checkHealth();
        setBackendStatus('online');
      } catch {
        setBackendStatus('offline');
      }
    };

    poll();
    interval = setInterval(poll, 10000); // Every 10s
    return () => clearInterval(interval);
  }, [setBackendStatus]);

  const ActiveComponent = VIEW_MAP[activeView] || HomeView;

  return (
    <main className={styles.mainView}>
      <AnimatePresence mode="wait">
        <motion.div
          key={activeView}
          className={styles.viewWrapper}
          variants={PAGE_VARIANTS}
          initial="initial"
          animate="animate"
          exit="exit"
          transition={{ duration: 0.2, ease: 'easeOut' }}
        >
          <ActiveComponent />
        </motion.div>
      </AnimatePresence>
    </main>
  );
}

export default MainView;
