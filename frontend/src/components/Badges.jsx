import React from 'react'

export function MethodBadge({ method, model }) {
  if (method === 'rule') {
    return <span className="badge t-waiting">rule-based fallback</span>
  }
  if (method === 'manual') {
    return <span className="badge t-note">manual</span>
  }
  return <span className="badge t-good">local llm{model ? ` · ${model}` : ''}</span>
}

export function TierBadge({ tier }) {
  const cls = tier === 'A' ? 't-good' : tier === 'B' ? 't-active' : 't-idle'
  return <span className={`badge ${cls}`}>Tier {tier || 'C'}</span>
}
