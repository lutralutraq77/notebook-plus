/**
 * Helpers for rendering a Markdown outline as a mind map with Markmap.
 *
 * Markmap's KaTeX plugin loads KaTeX from a CDN, so it isn't used: maths is
 * protected from Markdown parsing with placeholders and rendered with the
 * bundled KaTeX as MathML, which needs no stylesheet or fonts and so also
 * survives the SVG and PNG downloads.
 */

export interface OutlineNode {
  content: string
  children?: OutlineNode[]
  payload?: { fold?: number; [key: string]: unknown }
}

const MATH = /\$\$([\s\S]+?)\$\$|\$(?!\s)([^$\n]+?)(?<!\s)\$/g
const PLACEHOLDER = (i: number) => `MMMATH${i}X`
const PLACEHOLDER_RE = /MMMATH(\d+)X/g

/** Replace maths with placeholders Markdown parsing leaves alone. */
export function protectMath(markdown: string): { text: string; formulas: { tex: string; display: boolean }[] } {
  const formulas: { tex: string; display: boolean }[] = []
  const text = markdown.replace(MATH, (_, display: string | undefined, inline: string | undefined) => {
    formulas.push({ tex: (display ?? inline ?? '').trim(), display: display !== undefined })
    return PLACEHOLDER(formulas.length - 1)
  })
  return { text, formulas }
}

/** Put rendered maths back into every node's HTML. */
export function restoreMath(
  node: OutlineNode,
  formulas: { tex: string; display: boolean }[],
  render: (tex: string, display: boolean) => string
): void {
  node.content = node.content.replace(PLACEHOLDER_RE, (match, index: string) => {
    const formula = formulas[Number(index)]
    return formula ? render(formula.tex, formula.display) : match
  })
  node.children?.forEach(child => restoreMath(child, formulas, render))
}

/**
 * Take KaTeX's MathML out of reach of KaTeX's stylesheet. The app loads that
 * stylesheet globally (chat and notes render KaTeX as HTML), and in WebKit —
 * the desktop app's engine — its `.katex` rules make maths inside the map's
 * SVG `foreignObject` labels draw at the map's top-left corner instead of in
 * their nodes. MathML needs no stylesheet, so mind-map maths drops the class.
 */
export function mindMapMath(html: string): string {
  return html.replace(/class="katex(-display)?"/g, 'class="mindmap-math$1"')
}

/** Fold every node deeper than `depth` that has children (0 = all open). */
export function setFolding(node: OutlineNode, depth: number, level = 0): void {
  const hasChildren = !!node.children?.length
  node.payload = { ...node.payload, fold: depth > 0 && level >= depth && hasChildren ? 1 : 0 }
  node.children?.forEach(child => setFolding(child, depth, level + 1))
}

/** A standalone SVG document of the current mind map, sized to its content. */
export function standaloneSvg(svg: SVGSVGElement, styles: string, padding = 24): { markup: string; width: number; height: number } {
  const group = svg.querySelector('g')
  const box = group ? (group as SVGGElement).getBBox() : svg.getBBox()
  const width = Math.ceil(box.width + padding * 2)
  const height = Math.ceil(box.height + padding * 2)
  const clone = svg.cloneNode(true) as SVGSVGElement
  clone.querySelector('g')?.removeAttribute('transform')
  clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg')
  clone.setAttribute('viewBox', `${box.x - padding} ${box.y - padding} ${width} ${height}`)
  clone.setAttribute('width', String(width))
  clone.setAttribute('height', String(height))
  // The inline style carries Markmap's CSS variables (label max width), so
  // keep it and only pin the size.
  clone.style.width = `${width}px`
  clone.style.height = `${height}px`
  clone.removeAttribute('class')
  // Keep the on-screen font and never clip labels: the image renderer can't
  // load the app's web font, and a fallback font with other metrics would
  // otherwise overflow the boxes Markmap measured on screen.
  const label = svg.querySelector('foreignObject div')
  const computed = label ? getComputedStyle(label) : null
  const font = computed ? `font-family:${computed.fontFamily},system-ui,sans-serif;font-size:${computed.fontSize};` : ''
  const style = document.createElementNS('http://www.w3.org/2000/svg', 'style')
  style.textContent = `${styles}
.markmap{background:#ffffff;color:#1d2621;${font}}
.markmap foreignObject{overflow:visible}
.markmap-foreign,.markmap-foreign>div{overflow:visible}`
  clone.insertBefore(style, clone.firstChild)
  const background = document.createElementNS('http://www.w3.org/2000/svg', 'rect')
  background.setAttribute('x', String(box.x - padding))
  background.setAttribute('y', String(box.y - padding))
  background.setAttribute('width', String(width))
  background.setAttribute('height', String(height))
  background.setAttribute('fill', '#ffffff')
  clone.insertBefore(background, style.nextSibling)
  clone.classList.add('markmap')
  return { markup: new XMLSerializer().serializeToString(clone), width, height }
}

/** Rasterise SVG markup to a PNG blob at `scale`. */
export function svgToPng(markup: string, width: number, height: number, scale = 2): Promise<Blob> {
  return new Promise((resolve, reject) => {
    const image = new Image()
    image.onload = () => {
      const canvas = document.createElement('canvas')
      canvas.width = width * scale
      canvas.height = height * scale
      const context = canvas.getContext('2d')
      if (!context) return reject(new Error('No canvas'))
      context.fillStyle = '#ffffff'
      context.fillRect(0, 0, canvas.width, canvas.height)
      context.drawImage(image, 0, 0, canvas.width, canvas.height)
      canvas.toBlob(blob => (blob ? resolve(blob) : reject(new Error('PNG export failed'))), 'image/png')
    }
    image.onerror = () => reject(new Error('Could not draw the mind map'))
    image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(markup)}`
  })
}

export function downloadBlob(fileName: string, blob: Blob): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
