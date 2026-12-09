async function request(path, options = {}) {
  const { headers, ...rest } = options;
  const res = await fetch(path, {
    ...rest,
    headers: { 'Content-Type': 'application/json', ...(headers || {}) },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data?.detail;
    const msg =
      typeof detail === 'string'
        ? detail
        : detail?.message || `HTTP ${res.status}`;
    const err = new Error(msg);
    err.status = res.status;
    err.detail = detail;
    throw err;
  }
  return data;
}

export const api = {
  getStatus: () => request('/api/system/status'),
  getHardware: () => request('/api/system/hardware'),
  setModel: (model, pull_via_cli = false) =>
    request('/api/system/model', { method: 'POST', body: JSON.stringify({ model, pull_via_cli }) }),
  getLogs: (limit = 100) => request(`/api/system/logs?limit=${limit}`),
  getQueue: () => request('/api/queue'),
  drainQueue: () => request('/api/queue/drain', { method: 'POST' }),

  getCompany: () => request('/api/company'),
  saveCompany: (payload) => request('/api/company', { method: 'POST', body: JSON.stringify(payload) }),
  scrapeCompany: (payload = {}) => request('/api/company/scrape', { method: 'POST', body: JSON.stringify(payload) }),
  discoverProducts: (payload = {}) =>
    request('/api/company/discover-products', { method: 'POST', body: JSON.stringify(payload) }),
  generateProfile: () => request('/api/company/profile', { method: 'POST' }),

  getProducts: () => request('/api/products'),
  saveProduct: (payload) => request('/api/products', { method: 'POST', body: JSON.stringify(payload) }),
  deleteProduct: (id) => request(`/api/products/${id}`, { method: 'DELETE' }),
  generateIcp: (productId) => request(`/api/products/${productId}/icp`, { method: 'POST' }),
  updateIcpManual: (productId, payload) =>
    request(`/api/products/${productId}/icp`, { method: 'PUT', body: JSON.stringify(payload) }),

  getProspects: () => request('/api/prospects'),
  getProspectDetail: (id) => request(`/api/prospects/${id}`),
  seedDemo: () => request('/api/prospects/seed', { method: 'POST' }),
  importProspects: (payload) => request('/api/prospects/import', { method: 'POST', body: JSON.stringify(payload) }),
  scrapeProspect: (payload) => request('/api/prospects/scrape', { method: 'POST', body: JSON.stringify(payload) }),

  getResearch: (productId = '') =>
    request(`/api/research${productId ? `?product_id=${encodeURIComponent(productId)}` : ''}`),
  runResearch: (payload) => request('/api/research/run', { method: 'POST', body: JSON.stringify(payload) }),

  getSignals: (productId = '', prospectId = '') => {
    const qs = new URLSearchParams();
    if (productId) qs.set('product_id', productId);
    if (prospectId) qs.set('prospect_id', prospectId);
    const s = qs.toString();
    return request(`/api/signals${s ? `?${s}` : ''}`);
  },
  runSignals: (payload) => request('/api/signals/run', { method: 'POST', body: JSON.stringify(payload) }),

  runScoring: (payload) => request('/api/scoring/run', { method: 'POST', body: JSON.stringify(payload) }),
  getPipeline: (productId = '', bestOnly = true) => {
    const qs = new URLSearchParams();
    if (productId) qs.set('product', productId);
    qs.set('best_only', bestOnly ? 'true' : 'false');
    return request(`/api/pipeline?${qs.toString()}`);
  },
  runAllPipeline: (payload) => request('/api/pipeline/run-all', { method: 'POST', body: JSON.stringify(payload) }),

  getEmails: (productId = '') =>
    request(`/api/emails${productId ? `?product_id=${encodeURIComponent(productId)}` : ''}`),
  generateProblem: (payload) => request('/api/emails/problem', { method: 'POST', body: JSON.stringify(payload) }),
  generateEmail: (payload) => request('/api/emails/generate', { method: 'POST', body: JSON.stringify(payload) }),
  patchEmail: (id, payload) => request(`/api/emails/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),

  getReplies: () => request('/api/replies'),
  classifyReplies: (payload) => request('/api/replies/classify', { method: 'POST', body: JSON.stringify(payload) }),
};
