import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Cpu, HardDrive, MemoryStick, Activity, RefreshCw } from 'lucide-react';
import { getSystemInfo, getProcesses } from '../../api/client';
import styles from './SystemView.module.css';

function MetricCard({ title, icon: Icon, value, percent, subtitle }) {
  return (
    <div className={styles.metricCard}>
      <div className={styles.metricHeader}>
        <div className={styles.metricTitle}>
          <Icon size={16} />
          <span>{title}</span>
        </div>
        <span className={styles.metricValue}>{value}</span>
      </div>
      
      {percent !== undefined && (
        <div className={styles.progressTrack}>
          <motion.div 
            className={styles.progressBar}
            initial={{ width: 0 }}
            animate={{ width: `${percent}%` }}
            transition={{ duration: 1, ease: "easeOut" }}
            style={{ 
              backgroundColor: percent > 90 ? 'var(--color-error)' : 
                               percent > 75 ? 'var(--color-warning)' : 
                               'var(--color-accent-4)' 
            }}
          />
        </div>
      )}
      
      {subtitle && <div className={styles.metricSubtitle}>{subtitle}</div>}
    </div>
  );
}

function SystemView() {
  const [sysInfo, setSysInfo] = useState(null);
  const [processes, setProcesses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const fetchData = async () => {
    try {
      const [infoRes, procRes] = await Promise.all([
        getSystemInfo(),
        getProcesses()
      ]);
      setSysInfo(infoRes);
      setProcesses(procRes.processes || []);
      setError(null);
    } catch (err) {
      setError('Failed to fetch system data from backend.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 5000); // Refresh every 5s
    return () => clearInterval(interval);
  }, []);

  if (loading && !sysInfo) {
    return (
      <div className={styles.loading}>
        <RefreshCw size={24} className={styles.spin} />
        <p>Gathering system telemetry...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className={styles.error}>
        <Activity size={32} color="var(--color-error)" />
        <p>{error}</p>
        <button onClick={fetchData} className={styles.retryBtn}>Retry</button>
      </div>
    );
  }

  return (
    <div className={styles.container}>
      <div className={styles.header}>
        <div>
          <h1 className={styles.title}>System Telemetry</h1>
          <p className={styles.subtitle}>
            {sysInfo?.os?.system} {sysInfo?.os?.release} · {sysInfo?.os?.processor}
          </p>
        </div>
        <button onClick={fetchData} className={styles.refreshBtn} title="Refresh">
          <RefreshCw size={16} />
        </button>
      </div>

      <div className={styles.grid}>
        <MetricCard 
          title="CPU Usage" 
          icon={Cpu} 
          value={`${sysInfo?.cpu?.usage_percent}%`} 
          percent={sysInfo?.cpu?.usage_percent}
          subtitle={`${sysInfo?.cpu?.logical_cores} Cores @ ${sysInfo?.cpu?.frequency_mhz} MHz`}
        />
        <MetricCard 
          title="Memory (RAM)" 
          icon={MemoryStick} 
          value={`${sysInfo?.ram?.used_gb} / ${sysInfo?.ram?.total_gb} GB`} 
          percent={sysInfo?.ram?.usage_percent}
          subtitle={`${sysInfo?.ram?.available_gb} GB Available`}
        />
        <MetricCard 
          title="Storage" 
          icon={HardDrive} 
          value={`${sysInfo?.disk?.used_gb} / ${sysInfo?.disk?.total_gb} GB`} 
          percent={sysInfo?.disk?.usage_percent}
          subtitle={`${sysInfo?.disk?.free_gb} GB Free`}
        />
      </div>

      <div className={styles.processSection}>
        <h2 className={styles.sectionTitle}>Top Processes (by Memory)</h2>
        <div className={styles.tableContainer}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>PID</th>
                <th>Name</th>
                <th>Status</th>
                <th>CPU %</th>
                <th>Memory (MB)</th>
              </tr>
            </thead>
            <tbody>
              {processes.map(proc => (
                <tr key={proc.pid}>
                  <td className={styles.mono}>{proc.pid}</td>
                  <td className={styles.procName}>{proc.name}</td>
                  <td>
                    <span className={`${styles.statusBadge} ${proc.status === 'running' ? styles.statusRunning : ''}`}>
                      {proc.status}
                    </span>
                  </td>
                  <td className={styles.mono}>{proc.cpu_percent.toFixed(1)}%</td>
                  <td className={styles.mono}>{proc.memory_mb.toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export default SystemView;
