import { Link } from 'react-router'
import { buttonClass, Card, EmptyState } from '../components/ui'

export default function NotFound() {
  return (
    <Card>
      <EmptyState title="Page not found" action={<Link to="/" className={buttonClass}>Back to dashboard</Link>} />
    </Card>
  )
}
