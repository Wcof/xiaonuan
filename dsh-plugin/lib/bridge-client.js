export function createClient(connection) {
  const requests = new Set();
  return {
    async call(method, payload = {}, signal) {
      const controller = new AbortController(); requests.add(controller);
      const timer = setTimeout(() => controller.abort(), 20000);
      try {
        const combined = signal ? AbortSignal.any([signal, controller.signal]) : controller.signal;
        const result = await connection.rpc.call('/xiaonuan', method, payload, combined);
        if (combined.aborted) throw new Error('CANCELLED');
        if (!result?.ok) throw new Error(result?.error?.code ?? 'OPERATION_FAILED');
        return result.value;
      } finally { clearTimeout(timer); requests.delete(controller); }
    },
    dispose() { for (const request of requests) request.abort(); requests.clear(); },
  };
}
