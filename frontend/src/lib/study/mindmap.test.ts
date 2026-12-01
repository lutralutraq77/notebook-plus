import { describe, expect, it } from 'vitest'
import katex from 'katex'
import { mindMapMath, protectMath, restoreMath, setFolding, type OutlineNode } from './mindmap'

describe('protectMath / restoreMath', () => {
  it('keeps maths away from Markdown parsing and puts it back rendered', () => {
    const { text, formulas } = protectMath('- $a_n \\to L$ and $b_n$, then $$\\sum x_i$$ costs $5')
    expect(text).not.toContain('a_n')
    expect(formulas).toEqual([
      { tex: 'a_n \\to L', display: false },
      { tex: 'b_n', display: false },
      { tex: '\\sum x_i', display: true },
    ])
    const node: OutlineNode = { content: text, children: [{ content: text }] }
    restoreMath(node, formulas, (tex, display) => `<m ${display ? 'd' : 'i'}>${tex}</m>`)
    expect(node.content).toContain('<m i>a_n \\to L</m>')
    expect(node.children?.[0].content).toContain('<m d>\\sum x_i</m>')
    expect(node.content).toContain('costs $5')
  })
})

describe('mindMapMath', () => {
  it.each([false, true])('keeps the MathML but none of KaTeX\'s stylesheet classes (display %s)', (display) => {
    const html = mindMapMath(
      katex.renderToString('|a_n - L| < \\varepsilon', { output: 'mathml', displayMode: display, throwOnError: false })
    )
    expect(html).toContain('<math')
    expect(html).toContain('mindmap-math')
    expect(html).not.toMatch(/class="katex/)
  })
})

describe('setFolding', () => {
  const tree = (): OutlineNode => ({
    content: 'root',
    children: [{ content: 'a', children: [{ content: 'a1' }] }, { content: 'b' }],
  })

  it('folds branches below the given depth', () => {
    const root = tree()
    setFolding(root, 1)
    expect(root.payload?.fold).toBe(0)
    expect(root.children?.[0].payload?.fold).toBe(1)
    expect(root.children?.[1].payload?.fold).toBe(0)
  })

  it('opens everything with depth 0', () => {
    const root = tree()
    setFolding(root, 1)
    setFolding(root, 0)
    expect(root.children?.[0].payload?.fold).toBe(0)
  })
})
