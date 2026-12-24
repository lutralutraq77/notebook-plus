import type { MetadataRoute } from 'next'

export const dynamic = 'force-static'

/** Web app manifest: lets phones install Open Notebook to the home screen. */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: 'Notebook+',
    short_name: 'Notebook+',
    description: 'Privacy-focused research and study assistant',
    start_url: '/notebooks',
    scope: '/',
    display: 'standalone',
    background_color: '#f5f5f2',
    theme_color: '#2e6b4f',
    icons: [
      { src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
      { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
      { src: '/icons/icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
    ],
  }
}
