import React from 'react';
import { motion } from 'framer-motion';
import { Home, Clock, Settings, Cpu, ChevronRight } from 'lucide-react';
import { useAppStore } from '../../store/appStore';
import styles from './Sidebar.module.css';

const NAV_ITEMS = [
  { id: 'home',     label: 'Command',  icon: Home,     description: 'Execute goals' },
  { id: 'history',  label: 'History',  icon: Clock,    description: 'Past executions' },
  { id: 'system',   label: 'System',   icon: Cpu,      description: 'System monitor' },
  { id: 'settings', label: 'Settings', icon: Settings, description: 'Configuration' },
];

function Sidebar() {
  const { activeView, setActiveView, history } = useAppStore();

  return (
    <motion.aside
      className={styles.sidebar}
      initial={{ x: -260, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      exit={{ x: -260, opacity: 0 }}
      transition={{ type: 'spring', stiffness: 300, damping: 30 }}
    >
      {/* Ambient gradient decoration */}
      <div className={styles.ambientGlow} />

      <nav className={styles.nav}>
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = activeView === item.id;
          return (
            <motion.button
              key={item.id}
              className={`${styles.navItem} ${isActive ? styles.active : ''}`}
              onClick={() => setActiveView(item.id)}
              whileHover={{ x: 4 }}
              whileTap={{ scale: 0.98 }}
              transition={{ type: 'spring', stiffness: 400, damping: 25 }}
            >
              <div className={styles.navIcon}>
                <Icon size={18} />
              </div>
              <div className={styles.navContent}>
                <span className={styles.navLabel}>{item.label}</span>
                <span className={styles.navDesc}>{item.description}</span>
              </div>
              {isActive && <ChevronRight size={14} className={styles.navArrow} />}
            </motion.button>
          );
        })}
      </nav>

      <div className={styles.footer}>
        <div className={styles.historyCount}>
          <Clock size={12} />
          <span>{history.length} executions logged</span>
        </div>
        <div className={styles.version}>IntentOS v1.0.0</div>
      </div>
    </motion.aside>
  );
}

export default Sidebar;
