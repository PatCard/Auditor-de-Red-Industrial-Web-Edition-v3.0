import { create } from 'zustand';
import type { PhaseStatus, PhaseLog, PingResult, HostFound, PortFound } from '../types/phase';

interface PhaseState {
  status: PhaseStatus | null;
  logs: PhaseLog[];
  pingResults: PingResult[];
  hostsFound: HostFound[];
  portsFound: PortFound[];
}

interface PhaseStore {
  phases: Record<number, PhaseState>;
  getPhase: (num: number) => PhaseState;
  setPhaseStatus: (num: number, status: PhaseStatus) => void;
  appendLog: (num: number, entry: PhaseLog) => void;
  addPingResult: (num: number, result: PingResult) => void;
  addHostFound: (num: number, host: HostFound) => void;
  addPortFound: (num: number, port: PortFound) => void;
  clearPhase: (num: number) => void;
}

function emptyPhase(): PhaseState {
  return { status: null, logs: [], pingResults: [], hostsFound: [], portsFound: [] };
}

export const usePhaseStore = create<PhaseStore>((set, get) => ({
  phases: {},

  getPhase: (num: number) => get().phases[num] || emptyPhase(),

  setPhaseStatus: (num: number, status: PhaseStatus) =>
    set((s) => {
      const phase = s.phases[num] || emptyPhase();
      return { phases: { ...s.phases, [num]: { ...phase, status } } };
    }),

  appendLog: (num: number, entry: PhaseLog) =>
    set((s) => {
      const phase = s.phases[num] || emptyPhase();
      return {
        phases: {
          ...s.phases,
          [num]: { ...phase, logs: [...phase.logs.slice(-500), entry] },
        },
      };
    }),

  addPingResult: (num: number, result: PingResult) =>
    set((s) => {
      const phase = s.phases[num] || emptyPhase();
      return {
        phases: {
          ...s.phases,
          [num]: { ...phase, pingResults: [...phase.pingResults.slice(-500), result] },
        },
      };
    }),

  addHostFound: (num: number, host: HostFound) =>
    set((s) => {
      const phase = s.phases[num] || emptyPhase();
      const exists = phase.hostsFound.some((h) => h.ip === host.ip);
      return {
        phases: {
          ...s.phases,
          [num]: {
            ...phase,
            hostsFound: exists ? phase.hostsFound : [...phase.hostsFound, host],
          },
        },
      };
    }),

  addPortFound: (num: number, port: PortFound) =>
    set((s) => {
      const phase = s.phases[num] || emptyPhase();
      return {
        phases: {
          ...s.phases,
          [num]: { ...phase, portsFound: [...phase.portsFound, port] },
        },
      };
    }),

  clearPhase: (num: number) =>
    set((s) => ({ phases: { ...s.phases, [num]: emptyPhase() } })),
}));
