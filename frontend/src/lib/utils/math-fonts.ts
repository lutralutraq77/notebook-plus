// KaTeX's fonts download only once maths is first drawn, and the browser then
// lays out every formula again: on a long chat that is a visible freeze.
// Fetching them early, while the app is idle, avoids it. They are local files.
const MATH_FONTS = [
  '1em KaTeX_Main',
  'bold 1em KaTeX_Main',
  'italic 1em KaTeX_Main',
  'italic 1em KaTeX_Math',
  '1em KaTeX_AMS',
  '1em KaTeX_Size1',
  '1em KaTeX_Size2',
  '1em KaTeX_Size3',
  '1em KaTeX_Size4',
]

export function preloadMathFonts(): () => void {
  if (typeof document === 'undefined' || !document.fonts) return () => {}
  const timer = setTimeout(() => {
    for (const font of MATH_FONTS) document.fonts.load(font).catch(() => {})
  }, 300)
  return () => clearTimeout(timer)
}
