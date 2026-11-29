// Domain client owns requests, cancellation and error mapping; UI receives snapshots.
export async function queryLife(params, signal, fetcher = fetch) {
  const response = await fetcher('/api/xiaonuan-life?' + new URLSearchParams(params), {
    method: 'GET', headers: { 'X-Xiaonuan-Read': '1' }, credentials: 'same-origin',
    signal, cache: 'no-store',
  });
  const value = await response.json();
  if (!response.ok) throw new Error(value.error ?? 'ARCHIVE_UNAVAILABLE');
  if (!value.overview || !Array.isArray(value.items)) throw new Error('INVALID_ARCHIVE');
  return value;
}
