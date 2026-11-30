import { NextResponse } from 'next/server'
import type { NextRequest } from 'next/server'
import { handoffLink, handoffPage } from '@/lib/desktop-handoff'

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl

  // OPEN_NOTEBOOK_DESKTOP_APP=true: a browser on this computer opens the
  // desktop app instead (see lib/desktop-handoff.ts).
  const link = handoffLink({
    enabled: process.env.OPEN_NOTEBOOK_DESKTOP_APP === 'true',
    header: (name) => request.headers.get(name),
    path: (pathname === '/' ? '/notebooks' : pathname) + search,
  })
  if (link) {
    return new NextResponse(handoffPage(link), {
      headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' },
    })
  }

  // Redirect root to notebooks
  if (pathname === '/') {
    return NextResponse.redirect(new URL('/notebooks', request.url))
  }

  return NextResponse.next()
}

export const config = {
  matcher: [
    '/((?!api|_next/static|_next/image|favicon.ico).*)',
  ],
}
