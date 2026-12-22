// Shared constants and display helpers.
export const SUPPORTED_EXTS = ['.py', '.java', '.c', '.h']

export const CLONE_TYPE_META = {
  'Type-1': { label: 'Exact Clone',        color: '#059669', desc: 'Identical code where only whitespace or comments differ.' },
  'Type-2': { label: 'Renamed Clone',      color: '#2563eb', desc: 'Same code structure with renamed identifiers or literals.' },
  'Type-3': { label: 'Near-miss Clone',    color: '#d97706', desc: 'Similar structure with added, removed, or edited statements.' },
  'Type-4': { label: 'Semantic Candidate', color: '#7c3aed', desc: 'Different syntax with potentially equivalent logic; verify manually.' },
}

export const BADGE_CLASS = {
  'Type-1': 'badge-type1',
  'Type-2': 'badge-type2',
  'Type-3': 'badge-type3',
  'Type-4': 'badge-type4',
}

export const STATUS_BADGE = {
  done:     'badge-green',
  complete: 'badge-green',
  running:  'badge-blue',
  queued:   'badge-amber',
  failed:   'badge-rose',
}

export const STATUS_LABEL = {
  done:     'Completed',
  complete: 'Completed',
  running:  'Running',
  queued:   'Queued',
  failed:   'Failed',
}

export function formatDate(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso.slice(0, 10)
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

export const WEEKLY_ACTIVITY = [
  { day: 'Mon', v: 3 }, { day: 'Tue', v: 7 }, { day: 'Wed', v: 5 },
  { day: 'Thu', v: 12 }, { day: 'Fri', v: 9 }, { day: 'Sat', v: 4 }, { day: 'Sun', v: 8 },
]
