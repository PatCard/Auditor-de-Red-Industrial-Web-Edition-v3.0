import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('es-ES', {
    year: 'numeric', month: 'short', day: 'numeric',
    hour: '2-digit', minute: '2-digit',
  });
}

export function formatRtt(ms: number | null | undefined): string {
  if (ms == null) return '—';
  return `${ms.toFixed(1)} ms`;
}

export function severityColor(severity: string): string {
  switch (severity) {
    case 'ALTA': return 'text-red-600 dark:text-red-400';
    case 'MEDIA': return 'text-yellow-600 dark:text-yellow-400';
    case 'BAJA': return 'text-blue-600 dark:text-blue-400';
    default: return 'text-gray-500';
  }
}

export function statusBadge(status: string): { label: string; className: string } {
  switch (status) {
    case 'alive': case 'completed': return { label: status, className: 'badge badge-success' };
    case 'dead': case 'failed': return { label: status, className: 'badge badge-danger' };
    case 'running': return { label: 'Running', className: 'badge badge-info' };
    case 'pending': return { label: 'Pending', className: 'badge badge-warning' };
    default: return { label: status, className: 'badge' };
  }
}

export const PHASE_NAMES: Record<number, string> = {
  0: 'Preparación del entorno',
  1: 'Descubrimiento de red',
  2: 'Estabilidad de red',
  3: 'Salud del enlace',
  4: 'Rutas y segmentación',
  5: 'Protocolos industriales',
  6: 'Ancho de banda',
};
