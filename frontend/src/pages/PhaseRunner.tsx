import { useEffect, useRef, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { apiPost } from '../lib/api';
import { useWebSocket } from '../hooks/useWebSocket';
import { usePhaseStore } from '../stores/phaseStore';
import { PHASE_NAMES } from '../lib/utils';

export default function PhaseRunner() {
  const { id, phase } = useParams<{ id: string; phase: string }>();
  const navigate = useNavigate();
  const phaseNum = parseInt(phase || '0');
  const { send, connected } = useWebSocket(id || null);
  const phaseState = usePhaseStore((s) => s.phases[phaseNum]);
  const logsEndRef = useRef<HTMLDivElement>(null);

  const [running, setRunning] = useState(false);
  const [config, setConfig] = useState({
    ping_timeout: 2.0,
    monitor_duration: 120,
    monitor_interval: 0.5,
    ports: '',
    iperf_server: '',
  });

  const logs = phaseState?.logs || [];
  const hosts = phaseState?.hostsFound || [];
  const ports = phaseState?.portsFound || [];
  const status = phaseState?.status;
  const progress = status?.progress || 0;

  useEffect(() => {
    if (id) {
      // Check if phase is already running
      apiPost(`/api/projects/${id}/phases/${phaseNum}/status`, {})
        .catch(() => {});
    }
  }, [id, phaseNum]);

  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [logs]);

  async function handleStart() {
    if (!id) return;
    setRunning(true);
    try {
      await apiPost(`/api/projects/${id}/phases/${phaseNum}/run`, config);
    } catch (err) {
      console.error('Failed to start phase:', err);
      setRunning(false);
    }
  }

  async function handleStop() {
    if (!id) return;
    send('phase.stop', { phase: phaseNum });
    setRunning(false);
  }

  // Detect phase completion
  useEffect(() => {
    if (status?.status === 'completed' || status?.status === 'failed' || status?.status === 'aborted') {
      setRunning(false);
    }
  }, [status]);

  return (
    <div className="flex flex-col lg:flex-row gap-6">
      {/* Left: Config */}
      <div className="lg:w-80 flex-shrink-0">
        <button onClick={() => navigate(`/projects/${id}`)} className="text-sm text-gray-500 hover:text-gray-700 mb-3">
          ← Volver al proyecto
        </button>
        <div className="card p-5">
          <h2 className="text-lg font-semibold mb-4 text-gray-900 dark:text-white">
            Fase {phaseNum}: {PHASE_NAMES[phaseNum]}
          </h2>

          {/* Phase-specific config */}
          {phaseNum === 1 && (
            <div className="space-y-3">
              <label className="block text-sm text-gray-600 dark:text-gray-400">
                Ping timeout (s)
                <input type="number" className="input-field mt-1" value={config.ping_timeout}
                  onChange={(e) => setConfig({ ...config, ping_timeout: parseFloat(e.target.value) || 2 })} />
              </label>
              <label className="block text-sm text-gray-600 dark:text-gray-400">
                Ports (optional, e.g. 1-1000,502)
                <input type="text" className="input-field mt-1" value={config.ports}
                  onChange={(e) => setConfig({ ...config, ports: e.target.value })} />
              </label>
            </div>
          )}

          {phaseNum === 2 && (
            <div className="space-y-3">
              <label className="block text-sm text-gray-600 dark:text-gray-400">
                Duration (s)
                <input type="number" className="input-field mt-1" value={config.monitor_duration}
                  onChange={(e) => setConfig({ ...config, monitor_duration: parseInt(e.target.value) || 120 })} />
              </label>
              <label className="block text-sm text-gray-600 dark:text-gray-400">
                Interval (s)
                <input type="number" step="0.1" className="input-field mt-1" value={config.monitor_interval}
                  onChange={(e) => setConfig({ ...config, monitor_interval: parseFloat(e.target.value) || 0.5 })} />
              </label>
            </div>
          )}

          {phaseNum === 6 && (
            <label className="block text-sm text-gray-600 dark:text-gray-400">
              iPerf3 server IP
              <input type="text" className="input-field mt-1" value={config.iperf_server} placeholder="192.168.1.100"
                onChange={(e) => setConfig({ ...config, iperf_server: e.target.value })} />
            </label>
          )}

          <div className="mt-6 space-y-2">
            {!running ? (
              <button onClick={handleStart} className="btn-primary w-full">
                ▶ Ejecutar Fase {phaseNum}
              </button>
            ) : (
              <button onClick={handleStop} className="btn-danger w-full">
                ⏹ Detener
              </button>
            )}
            <p className="text-xs text-gray-400 text-center">
              WS: {connected ? 'Conectado' : 'Desconectado'}
            </p>
          </div>

          {/* Progress */}
          {running && (
            <div className="mt-4">
              <div className="text-sm text-gray-600 dark:text-gray-400 mb-1">
                Progreso: {Math.round(progress * 100)}%
              </div>
              <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2">
                <div className="bg-sky-500 h-2 rounded-full transition-all" style={{ width: `${progress * 100}%` }} />
              </div>
            </div>
          )}
        </div>

        {/* Live stats */}
        {(hosts.length > 0 || ports.length > 0) && (
          <div className="card p-5 mt-4">
            <h3 className="text-sm font-semibold mb-3 text-gray-900 dark:text-white">Resultados en vivo</h3>
            {hosts.length > 0 && (
              <p className="text-xs text-gray-500 mb-2">Hosts encontrados: <strong>{hosts.length}</strong></p>
            )}
            {ports.length > 0 && (
              <p className="text-xs text-gray-500">Puertos abiertos: <strong>{ports.length}</strong></p>
            )}
            <div className="mt-3 max-h-48 overflow-y-auto">
              {hosts.slice(-10).map((h, i) => (
                <div key={i} className="text-xs py-1 border-b border-gray-100 dark:border-gray-800">
                  <span className="font-mono">{h.ip}</span>
                  {h.os_family && <span className="text-gray-400 ml-2">{h.os_family}</span>}
                  {h.latency_ms != null && <span className="text-sky-500 ml-2">{h.latency_ms.toFixed(1)}ms</span>}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Right: Logs */}
      <div className="flex-1 card p-5 min-h-[500px] flex flex-col">
        <h2 className="text-lg font-semibold mb-3 text-gray-900 dark:text-white">Log en vivo</h2>
        <div className="flex-1 bg-gray-900 rounded-lg p-4 overflow-y-auto font-mono text-xs max-h-[600px]">
          {logs.length === 0 ? (
            <p className="text-gray-500">Esperando eventos... Ejecuta la fase para empezar.</p>
          ) : (
            logs.map((entry, i) => (
              <div key={i} className={`py-0.5 ${
                entry.level === 'error' ? 'text-red-400' :
                entry.level === 'warning' ? 'text-yellow-400' :
                entry.level === 'success' ? 'text-green-400' :
                'text-gray-300'
              }`}>
                <span className="text-gray-600 mr-2">{entry.timestamp}</span>
                {entry.message}
              </div>
            ))
          )}
          <div ref={logsEndRef} />
        </div>
      </div>
    </div>
  );
}
