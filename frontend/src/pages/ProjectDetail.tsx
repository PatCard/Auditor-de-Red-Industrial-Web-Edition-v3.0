import { useEffect, useState } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { useProjectStore } from '../stores/projectStore';
import { useWebSocket } from '../hooks/useWebSocket';
import { apiGet, apiPost, apiPatch } from '../lib/api';
import { statusBadge } from '../lib/utils';
import { InterfaceSelector } from '../components/InterfaceSelector';
import type { Target, Finding } from '../types/project';
import type { PhaseStatus } from '../types/phase';

export default function ProjectDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { current, loading, fetchProject } = useProjectStore();
  const { connected } = useWebSocket(id || null);

  const [targets, setTargets] = useState<Target[]>([]);
  const [findings, setFindings] = useState<Finding[]>([]);
  const [phase1, setPhase1] = useState<PhaseStatus | null>(null);
  const [showPrep, setShowPrep] = useState(false);
  const [notFound, setNotFound] = useState(false);

  useEffect(() => {
    if (id) {
      fetchProject(id).catch(() => setNotFound(true));
      loadAll(id).catch(() => {});
    }
  }, [id, fetchProject]);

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
  }

  async function runPhase1() {
    if (!id) return;
    // Clear previous results
    setTargets([]);
    setFindings([]);
    setPhase1({ phase_number: 1, status: 'running', progress: 0 });
    try {
      await apiPost(`/api/projects/${id}/phases/1/run`);
    } catch {}
    // Poll for status updates
    setTimeout(() => loadAll(id), 2000);
  }

  if (loading) {
    return <div className="flex justify-center py-20"><div className="animate-spin text-3xl">⏳</div></div>;
  }

  if (notFound || !current) {
    return (
      <div className="card p-12 text-center max-w-md mx-auto mt-20">
        <p className="text-5xl mb-4">🔍</p>
        <h2 className="text-xl font-bold mb-2 text-gray-900 dark:text-white">Proyecto no encontrado</h2>
        <p className="text-gray-500 mb-6">El proyecto fue eliminado o nunca existió.</p>
        <button onClick={() => navigate('/')} className="btn-primary">
          ← Volver al Dashboard
        </button>
      </div>
    );
  }

  const badge = statusBadge(current.status);
  const isRunning = phase1?.status === 'running';
  const isDone = phase1?.status === 'completed';
  const discoveredCount = targets.filter((t) => t.status === 'alive' || t.status === 'scanned').length;
  const portsCount = targets.reduce((sum, t) => sum + t.ports.length, 0);

  return (
    <div>
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <button onClick={() => navigate('/')} className="text-sm text-gray-500 hover:text-gray-700 mb-1">
            ← Dashboard
          </button>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">{current.name}</h1>
          {current.description && (
            <p className="text-gray-500 text-sm">{current.description}</p>
          )}
        </div>
        <div className="flex items-center gap-3">
          <span className={badge.className}>{badge.label}</span>
          <span className={`badge ${connected ? 'badge-success' : 'badge-danger'}`}>
            {connected ? 'Conectado' : 'Desconectado'}
          </span>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* ─── LEFT COLUMN: Config ──────────────────────────── */}
        <div className="lg:col-span-1 space-y-4">
          {/* Interfaces */}
          <InterfaceSelector
            projectId={id!}
            currentSubnets={current?.target_subnets || []}
            onSubnetsChange={async (subnets) => {
              try {
                await apiPatch(`/api/projects/${id}`, { target_subnets: subnets });
                // Refresh project so the store + InterfaceSelector stay in sync
                await fetchProject(id!);
              } catch {}
            }}
          />

          {/* Preparación del entorno (collapsible) */}
          <div className="card p-4">
            <button
              onClick={() => setShowPrep(!showPrep)}
              className="flex items-center gap-2 w-full text-left text-sm font-medium text-gray-700 dark:text-gray-300 hover:text-gray-900"
            >
              <span>{showPrep ? '▼' : '▶'}</span>
              <span>🔧 Preparación del entorno</span>
            </button>
            {showPrep && (
              <div className="mt-3 pt-3 border-t border-gray-200 dark:border-gray-700">
                <p className="text-xs text-gray-500 mb-2">Verifica que las herramientas de red estén disponibles.</p>
                <Link to={`/projects/${id}/phase/0`} className="btn-secondary text-xs no-underline">
                  Verificar herramientas
                </Link>
              </div>
            )}
          </div>
        </div>

        {/* ─── RIGHT COLUMN: Discovery ──────────────────────── */}
        <div className="lg:col-span-2 space-y-4">
          {/* Main action card */}
          <div className={`card p-6 border-l-4 transition-all ${
            isDone ? 'border-l-green-500' :
            isRunning ? 'border-l-sky-500' :
            'border-l-gray-300 dark:border-l-gray-700'
          }`}>
            <div className="flex items-start justify-between mb-4">
              <div className="flex items-center gap-4">
                <span className="text-3xl">
                  {isDone ? '✅' : isRunning ? '🔍' : '📡'}
                </span>
                <div>
                  <h2 className="text-xl font-bold text-gray-900 dark:text-white">
                    Descubrimiento de red
                  </h2>
                  <p className="text-sm text-gray-500 dark:text-gray-400">
                    {isRunning
                      ? `Escaneando — ${Math.round((phase1?.progress || 0) * 100)}%`
                      : isDone
                        ? `Encontrados ${discoveredCount} dispositivos, ${portsCount} puertos abiertos`
                        : `Listo para escanear ${current?.target_subnets?.length || 0} segmento(s): ${(current?.target_subnets || []).join(', ') || 'ninguno'}`}
                  </p>
                </div>
              </div>

              {isRunning ? (
                <Link to={`/projects/${id}/phase/1`} className="btn-primary text-sm no-underline">
                  Ver en vivo →
                </Link>
              ) : (
                <button onClick={runPhase1} className="btn-primary text-lg px-8 py-3">
                  ▶ Iniciar escaneo
                </button>
              )}
            </div>

            {/* Progress bar when running */}
            {isRunning && (
              <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-2 mb-4">
                <div className="bg-sky-500 h-2 rounded-full transition-all" style={{ width: `${(phase1?.progress || 0) * 100}%` }} />
              </div>
            )}

            {/* Quick stats after scan */}
            {isDone && (
              <div className="grid grid-cols-3 gap-3 mb-4">
                <div className="text-center bg-gray-50 dark:bg-gray-800 rounded-lg p-3">
                  <div className="text-2xl font-bold text-sky-600">{discoveredCount}</div>
                  <div className="text-xs text-gray-500">Dispositivos</div>
                </div>
                <div className="text-center bg-gray-50 dark:bg-gray-800 rounded-lg p-3">
                  <div className="text-2xl font-bold text-green-600">{portsCount}</div>
                  <div className="text-xs text-gray-500">Puertos abiertos</div>
                </div>
                <div className="text-center bg-gray-50 dark:bg-gray-800 rounded-lg p-3">
                  <div className="text-2xl font-bold text-orange-600">{findings.length}</div>
                  <div className="text-xs text-gray-500">Hallazgos</div>
                </div>
              </div>
            )}
          </div>

          {/* Targets table */}
          <div className="card overflow-hidden">
            <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-800 flex items-center justify-between">
              <h3 className="font-semibold text-gray-900 dark:text-white text-sm">
                Dispositivos encontrados ({discoveredCount})
              </h3>
              <Link to={`/projects/${id}/phase/1`} className="text-xs text-sky-600 hover:underline no-underline">
                Ver log completo →
              </Link>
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
                  {isRunning ? (
                    <><div className="animate-spin inline-block mr-2">⏳</div> Escaneando la red...</>
                  ) : (
                    'Sin datos. Ejecuta el descubrimiento de red.'
                  )}
                </td></tr>
              ) : (
                [...targets]
                  .sort((a, b) => {
                    const aDisc = a.status === 'alive' || a.status === 'scanned' ? 0 : 1;
                    const bDisc = b.status === 'alive' || b.status === 'scanned' ? 0 : 1;
                    if (aDisc !== bDisc) return aDisc - bDisc;
                    return a.ip_address.localeCompare(b.ip_address, undefined, {numeric: true});
                  })
                  .map((t) => {
                    const b = statusBadge(t.status);
                    const isDiscovered = t.status === 'alive' || t.status === 'scanned';
                    return (
                      <tr key={t.id} className={`${isDiscovered ? '' : 'opacity-40'}`}>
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
    </div>
  );
}
