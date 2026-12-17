import { useApp } from '../context/AppContext'
import { Spinner } from './UI'

export default function ActivityOverlay() {
  const { activities } = useApp()
  if (!activities.length) return null
  const current = activities[activities.length - 1]
  return (
    <div className="activity-overlay" aria-live="polite" role="status">
      <div className="activity-panel">
        <div className="activity-icon">
          <Spinner size={26} strokeWidth={3.2} />
        </div>
        <h2>{current.label}</h2>
        <p>Please wait a moment while we complete this request.</p>
        <div className="activity-progress" aria-hidden="true">
          <div className="activity-progress-bar" />
        </div>
      </div>
    </div>
  )
}
