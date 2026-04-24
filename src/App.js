import React from 'react';
import { AnimatePresence } from 'framer-motion';
import TitleBar from './components/TitleBar/TitleBar';
import Sidebar from './components/Sidebar/Sidebar';
import MainView from './components/MainView/MainView';
import { useAppStore } from './store/appStore';
import styles from './App.module.css';

function App() {
  const { sidebarOpen } = useAppStore();

  return (
    <div className={styles.appShell}>
      {/* Custom Electron titlebar — draggable region */}
      <TitleBar />

      <div className={styles.body}>
        {/* Left navigation sidebar */}
        <AnimatePresence>
          {sidebarOpen && <Sidebar key="sidebar" />}
        </AnimatePresence>

        {/* Main content area */}
        <MainView />
      </div>
    </div>
  );
}

export default App;
