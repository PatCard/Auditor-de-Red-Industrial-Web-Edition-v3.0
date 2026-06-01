import { useEffect, useState } from 'react';
import { useProjectStore } from '../stores/projectStore';
import { useWebSocket } from '../hooks/useWebSocket';
import { apiGet, apiPost, apiPatch } from '../lib/api';
import { statusBadge } from '../lib/utils';
import { InterfaceSelector } from '../components/InterfaceSelector';
import type { Target, Finding } from '../types/project';
import type { PhaseStatus } from '../types/phase';

export default function Dashboard() {
  const { projects, loading, fetchProjects, createProject, deleteProject } = useProjectStore();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [targets, setTargets] = useState<Target[]>([]);
  const [findings, setFindings] = useState<Finding[]>([]);
  const [phase1, setPhase1] = useState<PhaseStatus | null>(null);
  const [phase2, setPhase2] = useState<PhaseStatus | null>(null);
  const [phase3, setPhase3] = useState<PhaseStatus | null>(null);
  const [phase4, setPhase4] = useState<PhaseStatus | null>(null);
  const [phase5, setPhase5] = useState<PhaseStatus | null>(null);
  const [phase6, setPhase6] = useState<PhaseStatus | null>(null);
  const [stabDuration, setStabDuration] = useState(30);
  const [iperfServer, setIperfServer] = useState('');
  const [newName, setNewName] = useState('');
  const [showNew, setShowNew] = useState(false);
  const [showPrep, setShowPrep] = useState(false);
  const [saving, setSaving] = useState(false);

  const { connected } = useWebSocket(selectedId);

  useEffect(() => { fetchProjects(); }, [fetchProjects]);

  // Auto-select first project or last used
  useEffect(() => {
    if (!selectedId && projects.length > 0) {
      setSelectedId(projects[0].id);
    }
  }, [projects, selectedId]);

  useEffect(() => {
    if (selectedId) loadAll(selectedId);
  }, [selectedId]);

  async function loadAll(projectId: string) {
    try {
      const data = await apiGet<Target[]>(`/api/projects/${projectId}/targets`);
      setTargets(data);
    } catch {}
    try {
      const data = await apiGet<{ findings: Finding[] }>(`/api/projects/${projectId}/results/findings`);
      setFindings(data.findings);
    } catch {}
    try {
      const s = await apiGet<PhaseStatus>(`/api/projects/${projectId}/phases/1/status`);
      setPhase1(s);
    } catch {}
    try {
      const s = await apiGet<PhaseStatus>(`/api/projects/${projectId}/phases/2/status`);
      setPhase2(s);
    } catch {}
    try {
      const s = await apiGet<PhaseStatus>(`/api/projects/${projectId}/phases/3/status`);
      setPhase3(s);
    } catch {}
    try { const s = await apiGet<PhaseStatus>(`/api/projects/${projectId}/phases/4/status`); setPhase4(s); } catch {}
    try { const s = await apiGet<PhaseStatus>(`/api/projects/${projectId}/phases/5/status`); setPhase5(s); } catch {}
    try { const s = await apiGet<PhaseStatus>(`/api/projects/${projectId}/phases/6/status`); setPhase6(s); } catch {}
  }

  async function runPhase1() {
    if (!selectedId) return;
    setTargets([]);
    setFindings([]);
    setPhase1({ phase_number: 1, status: 'running', progress: 0 });
    try { await apiPost(`/api/projects/${selectedId}/phases/1/run`); } catch {}

    // Poll until phase completes
    let attempts = 0;
    const maxAttempts = 120; // 2 minutes max
    const poll = setInterval(async () => {
      attempts++;
      try {
        const s = await apiGet<PhaseStatus>(`/api/projects/${selectedId}/phases/1/status`);
        setPhase1(s);
        if (s.status === 'completed' || s.status === 'failed' || s.status === 'aborted' || attempts >= maxAttempts) {
          clearInterval(poll);
          loadAll(selectedId);
        }
      } catch {
        if (attempts >= maxAttempts) clearInterval(poll);
      }
    }, 1000);
  }

  async function runPhase2() {
    if (!selectedId) return;
    setPhase2({ phase_number: 2, status: 'running', progress: 0 });
    try {
      await apiPost(`/api/projects/${selectedId}/phases/2/run`, {
        monitor_duration: stabDuration,
        monitor_interval: 1,
      });
    } catch {}

    let attempts = 0;
    const poll = setInterval(async () => {
      attempts++;
      try {
        const s = await apiGet<PhaseStatus>(`/api/projects/${selectedId}/phases/2/status`);
        setPhase2(s);
        if (s.status === 'completed' || s.status === 'failed' || s.status === 'aborted' || attempts >= 300) {
          clearInterval(poll);
        }
      } catch {
        if (attempts >= 300) clearInterval(poll);
      }
    }, 1000);
  }

  async function runPhase3() {
    if (!selectedId) return;
    setPhase3({ phase_number: 3, status: 'running', progress: 0 });
    try { await apiPost(`/api/projects/${selectedId}/phases/3/run`, {}); } catch {}
    let attempts = 0;
    const poll = setInterval(async () => {
      attempts++;
      try {
        const s = await apiGet<PhaseStatus>(`/api/projects/${selectedId}/phases/3/status`);
        setPhase3(s);
        if (s.status === 'completed' || s.status === 'failed' || s.status === 'aborted' || attempts >= 60) clearInterval(poll);
      } catch {
        if (attempts >= 60) clearInterval(poll);
      }
    }, 1000);
  }

  async function runPhase(num: number, setter: (s: PhaseStatus | null) => void, extraConfig = {}) {
    if (!selectedId) return;
    setter({ phase_number: num, status: 'running', progress: 0 });
    try { await apiPost(`/api/projects/${selectedId}/phases/${num}/run`, extraConfig); } catch {}
    let attempts = 0;
    const poll = setInterval(async () => {
      attempts++;
      try {
        const s = await apiGet<PhaseStatus>(`/api/projects/${selectedId}/phases/${num}/status`);
        setter(s);
        if (s.status !== 'running' || attempts >= 300) clearInterval(poll);
      } catch {
        if (attempts >= 300) clearInterval(poll);
      }
    }, 1000);
  }

  async function handleCreate() {
    if (!newName.trim()) return;
    const p = await createProject({ name: newName.trim() });
    setNewName('');
    setShowNew(false);
    setSelectedId(p.id);
    await fetchProjects();
  }

  const current = projects.find((p) => p.id === selectedId);
  const isRunning = phase1?.status === 'running';
  const isDone = phase1?.status === 'completed';
  const discoveredCount = targets.filter((t) => t.status === 'alive' || t.status === 'scanned').length;
  const portsCount = targets.reduce((sum, t) => sum + t.ports.length, 0);

  return (
    <div>
      {/* ─── Top bar: Project selector ──────────────────────── */}
      <div className="flex items-center gap-3 mb-6 flex-wrap">
        <span className="text-xl">🔍</span>
        <span className="font-bold text-lg text-gray-900 dark:text-white">NetAudit</span>

        {/* Project dropdown */}
        <div className="flex-1" />
        {loading ? (
          <span className="text-sm text-gray-400">Cargando...</span>
        ) : projects.length === 0 && !showNew ? (
          <button onClick={() => setShowNew(true)} className="btn-primary text-sm">
            + Nuevo proyecto
          </button>
        ) : (
          <div className="flex items-center gap-2">
            <select
              value={selectedId || ''}
              onChange={(e) => setSelectedId(e.target.value)}
              className="input-field text-sm w-48"
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
            <button onClick={() => setShowNew(true)} className="btn-secondary text-sm">+</button>
            {selectedId && (
              <button
                onClick={async () => {
                  if (!confirm(`¿Eliminar "${current?.name}"?`)) return;
                  await deleteProject(selectedId);
                  setSelectedId(projects.length > 1 ? projects.find(p => p.id !== selectedId)?.id || null : null);
                  await fetchProjects();
                }}
                className="btn-secondary text-sm"
                title="Eliminar proyecto"
              >
                🗑
              </button>
            )}
            {connected && <span className="badge badge-success text-xs">Conectado</span>}
          </div>
        )}
      </div>

      {/* ─── New project inline form ─────────────────────────── */}
      {showNew && (
        <div className="card p-4 mb-6 flex items-center gap-3">
          <input
            type="text"
            className="input-field flex-1"
            placeholder="Nombre del proyecto"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleCreate()}
            autoFocus
          />
          <button onClick={handleCreate} className="btn-primary text-sm">Crear</button>
          <button onClick={() => { setShowNew(false); setNewName(''); }} className="btn-secondary text-sm">Cancelar</button>
        </div>
      )}

      {/* ─── Main content (only if project selected) ─────────── */}
      {!selectedId || !current ? (
        <div className="card p-12 text-center">
          <p className="text-5xl mb-4">📡</p>
          <h2 className="text-xl font-semibold mb-2 text-gray-900 dark:text-white">
            {projects.length === 0 ? 'Sin proyectos' : 'Selecciona un proyecto'}
          </h2>
          <p className="text-gray-500 mb-6">
            {projects.length === 0
              ? 'Crea un proyecto para comenzar la auditoría de red.'
              : 'Elige un proyecto del selector para ver sus resultados.'}
          </p>
          {projects.length === 0 && (
            <button onClick={() => setShowNew(true)} className="btn-primary">
              + Nuevo proyecto
            </button>
          )}
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          {/* Left: Config */}
          <div className="lg:col-span-1 space-y-4">
            <InterfaceSelector
              projectId={selectedId}
              currentSubnets={current?.target_subnets || []}
              onSubnetsChange={async (subnets) => {
                setSaving(true);
                try {
                  await apiPatch(`/api/projects/${selectedId}`, { target_subnets: subnets });
                  await fetchProjects();
                  await loadAll(selectedId);
                } catch {}
                setSaving(false);
              }}
            />
            <div className="card p-4">
              <button onClick={() => setShowPrep(!showPrep)} className="flex items-center gap-2 w-full text-left text-sm font-medium text-gray-700 dark:text-gray-300">
                <span>{showPrep ? '▼' : '▶'}</span>
                <span>🔧 Preparación del entorno</span>
              </button>
              {showPrep && (
                <div className="mt-3 pt-3 border-t border-gray-200 dark:border-gray-700">
                  <button
                    onClick={async () => {
                      try { await apiPost(`/api/projects/${selectedId}/phases/0/run`); } catch {}
                    }}
                    className="btn-secondary text-xs"
                  >
                    Verificar herramientas
                  </button>
                </div>
              )}
            </div>
          </div>

          {/* Right: Discovery */}
          <div className="lg:col-span-2 space-y-4">
            <div className={`card p-6 border-l-4 ${isDone ? 'border-l-green-500' : isRunning ? 'border-l-sky-500' : 'border-l-gray-300 dark:border-l-gray-700'}`}>
              <div className="flex items-start justify-between mb-4">
                <div className="flex items-center gap-4">
                  <span className="text-3xl">{isDone ? '✅' : isRunning ? '🔍' : '📡'}</span>
                  <div>
                    <h2 className="text-xl font-bold text-gray-900 dark:text-white">Descubrimiento de red</h2>
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                      {isRunning
                        ? `Escaneando — ${Math.round((phase1?.progress || 0) * 100)}%`
                        : isDone
                          ? `Encontrados ${discoveredCount} dispositivos, ${portsCount} puertos`
                          : `Segmentos: ${(current?.target_subnets || []).join(', ') || 'ninguno — selecciona interfaces'}`}
                    </p>
                  </div>
                </div>
                {isRunning ? (
                  <span className="btn-secondary text-sm">⏳ Escaneando...</span>
                ) : saving ? (
                  <span className="btn-secondary text-sm">⏳ Guardando...</span>
                ) : (
                  <button
                    onClick={runPhase1}
                    className="btn-primary text-lg px-6 py-2"
                    disabled={!(current?.target_subnets || []).length}
                  >
                    ▶ Iniciar escaneo
                  </button>
                )}
              </div>
              {isRunning && (
                <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2 mb-4">
                  <div className="bg-sky-500 h-2 rounded-full transition-all" style={{ width: `${(phase1?.progress || 0) * 100}%` }} />
                </div>
              )}
              {isDone && (
                <div className="grid grid-cols-3 gap-3 mb-4">
                  <div className="text-center bg-gray-50 dark:bg-gray-800 rounded-lg p-3">
                    <div className="text-2xl font-bold text-sky-600">{discoveredCount}</div>
                    <div className="text-xs text-gray-500">Dispositivos</div>
                  </div>
                  <div className="text-center bg-gray-50 dark:bg-gray-800 rounded-lg p-3">
                    <div className="text-2xl font-bold text-green-600">{portsCount}</div>
                    <div className="text-xs text-gray-500">Puertos</div>
                  </div>
                  <div className="text-center bg-gray-50 dark:bg-gray-800 rounded-lg p-3">
                    <div className="text-2xl font-bold text-orange-600">{findings.length}</div>
                    <div className="text-xs text-gray-500">Hallazgos</div>
                  </div>
                </div>
              )}
            </div>

            {/* ─── Stability ──────────────────────────────── */}
            <div className={`card p-6 border-l-4 ${
              phase2?.status === 'completed' ? 'border-l-green-500' :
              phase2?.status === 'running' ? 'border-l-sky-500' :
              'border-l-gray-300 dark:border-l-gray-700'
            }`}>
              <div className="flex items-start justify-between mb-4">
                <div className="flex items-center gap-4">
                  <span className="text-3xl">
                    {phase2?.status === 'completed' ? '✅' :
                     phase2?.status === 'running' ? '📶' : '⏱️'}
                  </span>
                  <div>
                    <h2 className="text-xl font-bold text-gray-900 dark:text-white">Estabilidad de red</h2>
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                      {phase2?.status === 'running'
                        ? `Midiendo... ${Math.round((phase2?.progress || 0) * 100)}%`
                        : phase2?.status === 'completed'
                          ? `Completado — ${phase2?.summary?.targets_monitored || '?'} objetivos monitoreados`
                          : discoveredCount === 0
                            ? 'Ejecuta primero el descubrimiento de red.'
                            : `Mide latencia y microcortes a ${discoveredCount} dispositivos durante ${stabDuration}s`}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {phase2?.status !== 'running' && (
                    <select
                      value={stabDuration}
                      onChange={(e) => setStabDuration(Number(e.target.value))}
                      className="input-field text-sm w-24"
                    >
                      <option value={15}>15s</option>
                      <option value={30}>30s</option>
                      <option value={60}>60s</option>
                      <option value={120}>120s</option>
                    </select>
                  )}
                  {phase2?.status === 'running' ? (
                    <span className="btn-secondary text-sm">⏳ Midiendo...</span>
                  ) : (
                    <button
                      onClick={runPhase2}
                      className="btn-primary text-sm"
                      disabled={discoveredCount === 0}
                    >
                      ▶ Iniciar
                    </button>
                  )}
                </div>
              </div>
              {phase2?.status === 'running' && (
                <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2 mb-4">
                  <div className="bg-sky-500 h-2 rounded-full transition-all" style={{ width: `${(phase2?.progress || 0) * 100}%` }} />
                </div>
              )}
              {phase2?.status === 'completed' && !!phase2?.summary?.targets && (
                <div className="grid grid-cols-2 gap-2 mt-2">
                  {Object.entries((phase2?.summary?.targets ?? {}) as Record<string, any>).slice(0, 6).map(([label, data]: [string, any]) => (
                    <div key={label} className="bg-gray-50 dark:bg-gray-800 rounded-lg p-2 flex items-center justify-between text-xs">
                      <span className="font-medium truncate">{label}</span>
                      <span className={data.pct_loss > 1 ? 'text-red-500' : data.pct_loss > 0 ? 'text-yellow-500' : 'text-green-500'}>
                        {data.rtt_avg != null ? `${data.rtt_avg}ms` : '—'} / {data.pct_loss}% loss
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* ─── Layer 2 / Link health ──────────────────── */}
            <div className={`card p-6 border-l-4 ${
              phase3?.status === 'completed' ? 'border-l-green-500' :
              phase3?.status === 'running' ? 'border-l-sky-500' :
              'border-l-gray-300 dark:border-l-gray-700'
            }`}>
              <div className="flex items-start justify-between">
                <div className="flex items-center gap-4">
                  <span className="text-3xl">
                    {phase3?.status === 'completed' ? '✅' : phase3?.status === 'running' ? '🔬' : '🔗'}
                  </span>
                  <div>
                    <h2 className="text-xl font-bold text-gray-900 dark:text-white">Salud del enlace</h2>
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                      {phase3?.status === 'running'
                        ? `Analizando capa 2... ${Math.round((phase3?.progress || 0) * 100)}%`
                        : phase3?.status === 'completed'
                          ? `${phase3?.summary?.arp_entries || 0} ARP · ${phase3?.summary?.interfaces_detected || 0} interfaces · ${phase3?.summary?.duplicate_macs || 0} duplicados · ${phase3?.summary?.primary_interface || '?'} (${(phase3?.summary?.interface_stats as any)?.speed || '?'})`
                          : 'Analiza ARP, estadísticas de interfaz, broadcast y errores.'}
                    </p>
                    {phase3?.status === 'completed' && (phase3?.summary?.duplicates_detail as any[])?.length > 0 && (
                      <div className="mt-3 space-y-1">
                        {((phase3?.summary?.duplicates_detail as any[]) || []).slice(0, 5).map((d: any, i: number) => (
                          <div key={i} className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg px-3 py-2 text-xs">
                            <span className="font-mono text-red-700 dark:text-red-400">{d.mac}</span>
                            <span className="text-red-500 mx-2">→</span>
                            <span className="font-mono text-red-600 dark:text-red-300">{(d.ips as string[]).join(', ')}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
                {phase3?.status === 'running' ? (
                  <span className="btn-secondary text-sm">⏳ Analizando...</span>
                ) : (
                  <button onClick={runPhase3} className="btn-primary text-sm">▶ Iniciar</button>
                )}
              </div>
              {phase3?.status === 'running' && (
                <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2 mt-3">
                  <div className="bg-sky-500 h-2 rounded-full transition-all" style={{ width: `${(phase3?.progress || 0) * 100}%` }} />
                </div>
              )}
            </div>

            {/* ─── Routing ────────────────────────────────── */}
            {([
              [4, phase4, setPhase4, '🧭', 'Rutas y segmentación',
                phase4?.status === 'completed'
                  ? `${phase4?.summary?.routes_found || 0} rutas · gateway ${phase4?.summary?.gateway || '?'} · ${phase4?.summary?.targets_traced || 0} traceroutes · ${phase4?.summary?.total_hops || 0} saltos · MTU ${phase4?.summary?.mtu || '?'}B`
                  : 'Analiza tabla de rutas, traceroute, MTU y pathping.',
                {}],
              [5, phase5, setPhase5, '🏭', 'Protocolos industriales',
                phase5?.status === 'completed'
                  ? `Modbus: ${phase5?.summary?.modbus_devices || 0} · EtherNet/IP: ${phase5?.summary?.enip_devices || 0} · SNMP: ${phase5?.summary?.snmp_devices || 0}`
                  : 'Detecta Modbus TCP, EtherNet/IP, Profinet y SNMP.',
                {}],
              [6, phase6, setPhase6, '⚡', 'Ancho de banda', iperfServer ? `Prueba iPerf3 hacia ${iperfServer}` : 'Requiere servidor iPerf3 remoto.', { iperf_server: iperfServer }],
            ] as const).map(([num, state, setter, icon, title, desc, config]) => (
              <div key={num} className={`card p-6 border-l-4 ${
                state?.status === 'completed' ? 'border-l-green-500' :
                state?.status === 'running' ? 'border-l-sky-500' :
                'border-l-gray-300 dark:border-l-gray-700'
              }`}>
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-4">
                    <span className="text-3xl">{state?.status === 'completed' ? '✅' : state?.status === 'running' ? '⏳' : icon}</span>
                    <div>
                      <h2 className="text-xl font-bold text-gray-900 dark:text-white">{title}</h2>
                      <p className="text-sm text-gray-500 dark:text-gray-400">
                        {state?.status === 'running' ? `Ejecutando... ${Math.round((state?.progress || 0) * 100)}%` : desc}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {num === 6 && state?.status !== 'running' && (
                      <input
                        type="text" className="input-field text-sm w-40" placeholder="IP servidor iPerf3"
                        value={iperfServer} onChange={(e) => setIperfServer(e.target.value)}
                      />
                    )}
                    {state?.status === 'running' ? (
                      <span className="btn-secondary text-sm">⏳</span>
                    ) : (
                      <button
                        onClick={() => runPhase(num, setter as any, config)}
                        className="btn-primary text-sm"
                        disabled={num === 6 && !iperfServer}
                      >▶ Iniciar</button>
                    )}
                  </div>
                </div>
              </div>
            ))}

            {/* Targets table */}
            <div className="card overflow-hidden">
              <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-800">
                <h3 className="font-semibold text-gray-900 dark:text-white text-sm">
                  Dispositivos ({discoveredCount})
                </h3>
              </div>
              <div className="overflow-x-auto max-h-96 overflow-y-auto">
                <table className="w-full text-sm">
                  <thead className="bg-gray-50 dark:bg-gray-800 sticky top-0">
                    <tr>
                      <th className="text-left px-4 py-2 font-medium text-xs">IP</th>
                      <th className="text-left px-4 py-2 font-medium text-xs">Estado</th>
                      <th className="text-left px-4 py-2 font-medium text-xs">Latencia</th>
                      <th className="text-left px-4 py-2 font-medium text-xs">Puertos</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                    {targets.length === 0 ? (
                      <tr><td colSpan={4} className="px-4 py-8 text-center text-gray-500">
                        {isRunning ? <><span className="animate-spin inline-block mr-2">⏳</span> Escaneando...</> : 'Sin datos. Selecciona interfaces y ejecuta el escaneo.'}
                      </td></tr>
                    ) : (
                      [...targets]
                        .sort((a, b) => {
                          const aD = a.status === 'alive' || a.status === 'scanned' ? 0 : 1;
                          const bD = b.status === 'alive' || b.status === 'scanned' ? 0 : 1;
                          if (aD !== bD) return aD - bD;
                          return a.ip_address.localeCompare(b.ip_address, undefined, {numeric: true});
                        })
                        .map((t) => {
                          const b = statusBadge(t.status);
                          const disc = t.status === 'alive' || t.status === 'scanned';
                          return (
                            <tr key={t.id} className={disc ? '' : 'opacity-40'}>
                              <td className="px-4 py-1.5 font-mono text-xs">{t.ip_address}</td>
                              <td className="px-4 py-1.5"><span className={b.className}>{b.label}</span></td>
                              <td className="px-4 py-1.5 text-xs">{t.latency_ms ? `${t.latency_ms.toFixed(1)} ms` : '—'}</td>
                              <td className="px-4 py-1.5">
                                {t.ports.length === 0 ? '—' : t.ports.map((p) => (
                                  <span key={p.id} className="badge badge-info mr-0.5 text-[10px]">{p.port}/{p.service || '?'}</span>
                                ))}
                              </td>
                            </tr>
                          );
                        })
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
