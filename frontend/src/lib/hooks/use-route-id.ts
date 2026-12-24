import { usePathname } from 'next/navigation'

/**
 * The id in /notebooks/<id> or /sources/<id>.
 *
 * The production build has one page file for every id (see the layout.tsx next
 * to those pages), so useParams() would return its placeholder. The address
 * always holds the real id.
 */
export function useRouteId(): string {
  const segment = usePathname()?.split('/')[2]
  return segment ? decodeURIComponent(segment) : ''
}
