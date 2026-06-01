import { useEffect, useState } from 'react';
import { apiGet, apiPost } from '../lib/api';

interface InterfaceInfo {
  name: string;
  display_name: string;
  ip_address: string;
  netmask: string;
  network_cidr: string;
  mac_address?: string;
  is_loopback: boolean;
  is_up: boolean;
  has_link: boolean;
}

interface Props {
  projectId: string;
  currentSubnets: string[];
  onSubnetsChange: (subnets: string[]) => void;
}

export function InterfaceSelector({ projectId, currentSubnets, onSubnetsChange }: Props) {
  const [interfaces, setInterfaces] = useState<InterfaceInfo[]>([]);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set(currentSubnets));
  const [manualCidr, setManualCidr] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    loadInterfaces();
  }, [projectId]);

  // Sync local selection when parent subnets change
  useEffect(() => {
    setSelected(new Set(currentSubnets));
  }, [currentSubnets.join(',')]);

  async function loadInterfaces() {
    setLoading(true);
    try {
      const data = await apiGet<InterfaceInfo[]>(`/api/projects/${projectId}/interfaces`);
      // Show all non-loopback interfaces with IPs (including those with no link)
      setInterfaces(data.filter((i) => !i.is_loopback));
    } catch {
      // endpoint might not be ready yet
    }
    setLoading(false);
  }

  function toggleCidr(cidr: string) {
    const next = new Set(selected);
    if (next.has(cidr)) {
      next.delete(cidr);
    } else {
      next.add(cidr);
    }
    setSelected(next);
    onSubnetsChange(Array.from(next));
  }

  function addManualCidr() {
    if (!manualCidr.trim()) return;
    // Basic CIDR validation
    const parts = manualCidr.split('/');
    if (parts.length !== 2 || isNaN(Number(parts[1]))) {
      setError('Formato inválido (ej: 192.168.1.0/24)');
      return;
    }
    setError('');
    const next = new Set(selected);
    next.add(manualCidr.trim());
    setSelected(next);
    onSubnetsChange(Array.from(next));
    setManualCidr('');
  }

  function removeCidr(cidr: string) {
    const next = new Set(selected);
    next.delete(cidr);
    setSelected(next);
    onSubnetsChange(Array.from(next));
  }

  if (loading) {
    return (
      <div className="card p-4 animate-pulse">
        <div className="h-4 bg-gray-200 dark:bg-gray-700 rounded w-48 mb-2" />
        <div className="h-3 bg-gray-100 dark:bg-gray-800 rounded w-64" />
      </div>
    );
  }

  return (
    <div className="card p-5">
      <div className="flex items-center gap-2 mb-4">
        <span className="text-xl">🌐</span>
        <div>
          <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
            Interfaces de red
          </h3>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            Selecciona las redes sobre las que trabajará la auditoría.
          </p>
        </div>
        <button
          onClick={loadInterfaces}
          className="btn-secondary text-xs ml-auto"
          title="Refrescar"
        >
          ↻
        </button>
      </div>

      {/* Detected interfaces */}
      {interfaces.length > 0 && (
        <div className="grid gap-2 mb-4">
          {interfaces.map((iface) => {
            const isSelected = selected.has(iface.network_cidr);
            return (
              <label
                key={iface.name}
                className={`flex items-center gap-3 p-3 rounded-lg border cursor-pointer transition-all ${
                  isSelected
                    ? 'border-sky-300 bg-sky-50 dark:border-sky-700 dark:bg-sky-900/20'
                    : 'border-gray-200 dark:border-gray-700 hover:border-gray-300 dark:hover:border-gray-600'
                }`}
              >
                <input
                  type="checkbox"
                  checked={isSelected}
                  onChange={() => toggleCidr(iface.network_cidr)}
                  className="w-4 h-4 text-sky-600 rounded"
                />
                <div className="flex-1 min-w-0">
                  <div className="font-medium text-sm text-gray-900 dark:text-white truncate">
                    {iface.name}
                  </div>
                  <div className="text-xs text-gray-500 dark:text-gray-400 flex gap-2 items-center flex-wrap">
                    <span className={`inline-block w-1.5 h-1.5 rounded-full ${iface.has_link ? 'bg-green-500' : 'bg-gray-400'}`} title={iface.has_link ? 'Enlace activo' : 'Sin enlace detectado'} />
                    <span className="font-mono">{iface.ip_address}</span>
                    <span className="text-gray-300 dark:text-gray-600">|</span>
                    <span className="font-mono">{iface.network_cidr}</span>
                    {iface.mac_address && (
                      <>
                        <span className="text-gray-300 dark:text-gray-600">|</span>
                        <span>{iface.mac_address}</span>
                      </>
                    )}
                    {!iface.has_link && (
                      <span className="badge badge-warning text-[10px]">sin enlace</span>
                    )}
                  </div>
                </div>
                {isSelected && (
                  <span className="badge badge-success text-xs">Seleccionada</span>
                )}
              </label>
            );
          })}
        </div>
      )}

      {interfaces.length === 0 && !loading && (
        <p className="text-sm text-gray-500 mb-4">
          No se detectaron interfaces. Conecta una interfaz de red o añade una red manualmente.
        </p>
      )}

      {/* Manual CIDR input */}
      <div className="flex gap-2 items-start">
        <div className="flex-1">
          <input
            type="text"
            className="input-field text-sm"
            value={manualCidr}
            onChange={(e) => { setManualCidr(e.target.value); setError(''); }}
            onKeyDown={(e) => e.key === 'Enter' && addManualCidr()}
            placeholder="Añadir manualmente (192.168.5.0/24)"
          />
          {error && <p className="text-red-500 text-xs mt-1">{error}</p>}
        </div>
        <button onClick={addManualCidr} className="btn-secondary text-sm">
          + Añadir
        </button>
      </div>

      {/* Selected subnets summary */}
      {selected.size > 0 && (
        <div className="mt-4 pt-4 border-t border-gray-200 dark:border-gray-700">
          <p className="text-xs font-medium text-gray-500 mb-2">
            {selected.size} red{selected.size !== 1 ? 'es' : ''} seleccionada{selected.size !== 1 ? 's' : ''} para auditoría:
          </p>
          <div className="flex flex-wrap gap-1">
            {Array.from(selected).map((cidr) => (
              <span key={cidr} className="badge badge-info text-xs">
                {cidr}
                <button onClick={() => removeCidr(cidr)} className="ml-1 hover:text-red-500">×</button>
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
