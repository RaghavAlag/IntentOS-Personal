import React, { useState } from 'react';
import { Save, Info, AlertTriangle, Key } from 'lucide-react';
import { useAppStore } from '../../store/appStore';
import styles from './SettingsView.module.css';

function SettingsView() {
  const { backendUrl } = useAppStore();
  const [localBackendUrl, setLocalBackendUrl] = useState(backendUrl);

  const handleSave = () => {
    // In a real app we might write this back to a config file via IPC
    // For now we just update the local state conceptually
    alert('Settings saved. (To truly apply changes, restart the app)');
  };

  return (
    <div className={styles.container}>
      <div className={styles.header}>
        <h1 className={styles.title}>Settings</h1>
        <p className={styles.subtitle}>Configure IntentOS behavior and backend connections</p>
      </div>

      <div className={styles.section}>
        <h2 className={styles.sectionTitle}>
          <Key size={18} /> API Configuration
        </h2>
        
        <div className={styles.infoBox}>
          <Info size={20} className={styles.infoIcon} />
          <p>
            API keys (Groq, NVIDIA) are managed securely via the <code>.env</code> file in the backend directory. 
            Update them directly in the <code>.env</code> file and restart the backend to apply changes.
          </p>
        </div>
      </div>

      <div className={styles.section}>
        <h2 className={styles.sectionTitle}>Backend Connection</h2>
        
        <div className={styles.formGroup}>
          <label className={styles.label}>Backend URL</label>
          <input 
            type="text" 
            className={styles.input} 
            value={localBackendUrl}
            onChange={(e) => setLocalBackendUrl(e.target.value)}
            placeholder="http://127.0.0.1:5000"
          />
          <p className={styles.helpText}>
            The local address where the Python Flask backend is running.
          </p>
        </div>
      </div>

      <div className={styles.section}>
        <h2 className={styles.sectionTitle}>Advanced</h2>
        <div className={styles.dangerZone}>
          <div className={styles.dangerHeader}>
            <AlertTriangle size={18} color="var(--color-error)" />
            <span>Danger Zone</span>
          </div>
          <p className={styles.helpText}>
            Actions here can reset your data or break the application if used incorrectly.
          </p>
          <button className={styles.dangerBtn} onClick={() => alert('Not implemented in demo.')}>
            Reset All Settings
          </button>
        </div>
      </div>

      <div className={styles.actions}>
        <button className={styles.saveBtn} onClick={handleSave}>
          <Save size={16} />
          Save Changes
        </button>
      </div>
    </div>
  );
}

export default SettingsView;
