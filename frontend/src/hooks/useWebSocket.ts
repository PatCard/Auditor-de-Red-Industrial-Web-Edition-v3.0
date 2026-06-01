import { useEffect, useRef, useCallback } from 'react';
import { wsUrl } from '../lib/api';
import { usePhaseStore } from '../stores/phaseStore';

export function useWebSocket(projectId: string | null) {
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeout = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const reconnectAttempts = useRef(0);

  const setPhaseStatus = usePhaseStore((s) => s.setPhaseStatus);
  const appendLog = usePhaseStore((s) => s.appendLog);
  const addPingResult = usePhaseStore((s) => s.addPingResult);
  const addHostFound = usePhaseStore((s) => s.addHostFound);
  const addPortFound = usePhaseStore((s) => s.addPortFound);

  const connect = useCallback(() => {
    if (!projectId) return;
    if (wsRef.current?.readyState === WebSocket.OPEN) return;

    const ws = new WebSocket(wsUrl(projectId));
    wsRef.current = ws;

    ws.onopen = () => {
      console.log(`WS connected to project ${projectId}`);
      reconnectAttempts.current = 0;
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        const { type, payload } = msg;

        switch (type) {
          case 'phase.status':
            setPhaseStatus(payload.phase, payload);
            break;
          case 'phase.log':
            appendLog(payload.phase, payload);
            break;
          case 'ping.result':
            addPingResult(payload.phase || 1, payload);
            break;
          case 'host.found':
            addHostFound(payload.phase || 1, payload);
            break;
          case 'port.found':
            addPortFound(payload.phase || 1, payload);
            break;
          case 'phase.complete':
            setPhaseStatus(payload.phase, {
              ...payload,
              status: 'completed',
              progress: 1.0,
            });
            break;
          case 'phase.error':
            setPhaseStatus(payload.phase, {
              ...payload,
              status: 'failed',
              progress: 0,
            });
            break;
          case 'finding':
            appendLog(payload.phase, {
              phase: payload.phase,
              level: payload.severity === 'ALTA' ? 'error' : 'warning',
              message: `${payload.severity}: ${payload.description}`,
              timestamp: '',
            });
            break;
          case 'tool.status':
            appendLog(0, {
              phase: 0,
              level: payload.available ? 'success' : 'warning',
              message: `${payload.tool}: ${payload.available ? 'Found' : 'NOT found'}`,
              timestamp: '',
            });
            break;
        }
      } catch {
        // ignore malformed messages
      }
    };

    ws.onclose = () => {
      console.log('WS disconnected');
      wsRef.current = null;
      // Exponential backoff reconnect
      const delay = Math.min(1000 * Math.pow(2, reconnectAttempts.current), 30000);
      reconnectAttempts.current += 1;
      reconnectTimeout.current = setTimeout(connect, delay);
    };

    ws.onerror = () => {
      ws.close();
    };
  }, [projectId, setPhaseStatus, appendLog, addPingResult, addHostFound, addPortFound]);

  const disconnect = useCallback(() => {
    if (reconnectTimeout.current) {
      clearTimeout(reconnectTimeout.current);
      reconnectTimeout.current = undefined;
    }
    reconnectAttempts.current = 0;
    if (wsRef.current) {
      wsRef.current.onclose = null; // prevent reconnect
      wsRef.current.close();
      wsRef.current = null;
    }
  }, []);

  useEffect(() => {
    connect();
    return () => disconnect();
  }, [connect, disconnect]);

  const send = useCallback((type: string, payload: Record<string, unknown> = {}) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type, payload }));
    }
  }, []);

  const connected = wsRef.current?.readyState === WebSocket.OPEN;

  return { send, connected, reconnect: connect };
}
