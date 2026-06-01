import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useProjectStore } from '../stores/projectStore';

const PRESETS = [
  { label: '192.168.1.0/24', value: '192.168.1.0/24' },
  { label: '10.0.0.0/24', value: '10.0.0.0/24' },
  { label: '172.16.0.0/24', value: '172.16.0.0/24' },
];

export default function CreateProject() {
  const navigate = useNavigate();
  const createProject = useProjectStore((s) => s.createProject);

  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [subnets, setSubnets] = useState<string[]>(['192.168.1.0/24']);
  const [gateway, setGateway] = useState('');
  const [subnetInput, setSubnetInput] = useState('');
  const [submitting, setSubmitting] = useState(false);

  function addSubnet() {
    if (subnetInput && !subnets.includes(subnetInput)) {
      setSubnets([...subnets, subnetInput]);
      setSubnetInput('');
    }
  }

  function togglePreset(subnet: string) {
    if (subnets.includes(subnet)) {
      setSubnets(subnets.filter((s) => s !== subnet));
    } else {
      setSubnets([...subnets, subnet]);
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setSubmitting(true);
    try {
      const project = await createProject({
        name: name.trim(),
        description: description.trim() || undefined,
        target_subnets: subnets,
        gateway: gateway.trim() || undefined,
      });
      navigate(`/projects/${project.id}`);
    } catch {
      setSubmitting(false);
    }
  }

  return (
    <div className="max-w-2xl mx-auto">
      <button onClick={() => navigate('/')} className="text-sm text-gray-500 hover:text-gray-700 mb-4">
        ← Dashboard
      </button>
      <h1 className="text-2xl font-bold mb-6 text-gray-900 dark:text-white">Nuevo Proyecto</h1>

      <form onSubmit={handleSubmit} className="card p-6 space-y-5">
        <div>
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
            Nombre del proyecto *
          </label>
          <input
            type="text"
            className="input-field"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Ej: Auditoría Planta Principal"
            required
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
            Descripción
          </label>
          <textarea
            className="input-field"
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Opcional: describe el propósito de esta auditoría"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
            Segmentos de red (CIDR)
          </label>
          {/* Presets */}
          <div className="flex flex-wrap gap-2 mb-3">
            {PRESETS.map((p) => (
              <button
                key={p.value}
                type="button"
                onClick={() => togglePreset(p.value)}
                className={`px-3 py-1 rounded-full text-xs font-medium transition-colors ${
                  subnets.includes(p.value)
                    ? 'bg-sky-100 text-sky-700 dark:bg-sky-900 dark:text-sky-300'
                    : 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400 hover:bg-gray-200'
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
          {/* Custom input */}
          <div className="flex gap-2">
            <input
              type="text"
              className="input-field flex-1"
              value={subnetInput}
              onChange={(e) => setSubnetInput(e.target.value)}
              placeholder="192.168.5.0/24"
              onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), addSubnet())}
            />
            <button type="button" onClick={addSubnet} className="btn-secondary">
              Añadir
            </button>
          </div>
          {/* Selected subnets */}
          {subnets.length > 0 && (
            <div className="flex flex-wrap gap-1 mt-2">
              {subnets.map((s) => (
                <span key={s} className="badge badge-info">
                  {s}
                  <button
                    type="button"
                    onClick={() => setSubnets(subnets.filter((x) => x !== s))}
                    className="ml-1 hover:text-red-500"
                  >
                    ×
                  </button>
                </span>
              ))}
            </div>
          )}
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
            Gateway principal
          </label>
          <input
            type="text"
            className="input-field"
            value={gateway}
            onChange={(e) => setGateway(e.target.value)}
            placeholder="192.168.1.1 (opcional)"
          />
        </div>

        <div className="flex gap-3 pt-2">
          <button type="submit" className="btn-primary" disabled={submitting || !name.trim()}>
            {submitting ? 'Creando...' : 'Crear Proyecto'}
          </button>
          <button type="button" onClick={() => navigate('/')} className="btn-secondary">
            Cancelar
          </button>
        </div>
      </form>
    </div>
  );
}
