import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Minus, Square, X, Zap, Menu } from 'lucide-react';
import { useAppStore } from '../../store/appStore';
import styles from './TitleBar.module.css';

function TitleBar() {
  const { toggleSidebar, backendStatus } = useAppStore();
  const [isMaximized, setIsMaximized] = useState(false);

  const ipc = window.intentOS?.window;

  useEffect(() => {
    if (ipc) {
      ipc.isMaximized().then(setIsMaximized).catch(() => {});
    }
  }, [ipc]);

  const handleMinimize = () => ipc?.minimize();
  const handleMaximize = () => {
    ipc?.maximize();
    ipc?.isMaximized().then(setIsMaximized).catch(() => {});
  };
  const handleClose = () => ipc?.close();

  const statusColor = {
    checking: '#f59e0b',
    online: '#10b981',
    offline: '#ef4444',
  }[backendStatus] || '#555570';

  return (
    <div className={styles.titleBar} style={{ WebkitAppRegion: 'drag' }}>
      {/* Left: Menu toggle + Logo */}
      <div className={styles.left} style={{ WebkitAppRegion: 'no-drag' }}>
        <button className={styles.menuBtn} onClick={toggleSidebar} title="Toggle sidebar">
          <Menu size={16} />
        </button>
        <div className={styles.logo}>
          <Zap size={16} className={styles.logoIcon} />
          <span className={styles.logoText}>IntentOS</span>
        </div>
      </div>

      {/* Center: Draggable region with backend status */}
      <div className={styles.center}>
        <motion.div
          className={styles.statusPill}
          animate={{ opacity: [1, 0.6, 1] }}
          transition={{ repeat: backendStatus === 'checking' ? Infinity : 0, duration: 1.4 }}
        >
          <span className={styles.statusDot} style={{ background: statusColor }} />
          <span className={styles.statusLabel}>
            {backendStatus === 'checking' ? 'Connecting...' : backendStatus === 'online' ? 'Backend Online' : 'Backend Offline'}
          </span>
        </motion.div>
      </div>

      {/* Right: Window controls */}
      <div className={styles.controls} style={{ WebkitAppRegion: 'no-drag' }}>
        <button className={styles.controlBtn} onClick={handleMinimize} title="Minimize">
          <Minus size={14} />
        </button>
        <button className={styles.controlBtn} onClick={handleMaximize} title="Maximize">
          <Square size={12} />
        </button>
        <button className={`${styles.controlBtn} ${styles.closeBtn}`} onClick={handleClose} title="Close">
          <X size={14} />
        </button>
      </div>
    </div>
  );
}

export default TitleBar;
