import { useLayoutEffect, useRef, useState, type RefObject } from 'react'
import { useReducedMotion } from 'motion/react'
import gsap from 'gsap'
import { HeroContent } from './HeroContent'
import { useUiSound } from '@/hooks/use-ui-sound'

type HeroSectionProps = {
  greetingRef?: RefObject<HTMLDivElement | null>
  play: boolean
  schemeName: string
  onNextScheme: () => void
}

export function HeroSection({ greetingRef, play, schemeName, onNextScheme }: HeroSectionProps) {
  const [contentPlay, setContentPlay] = useState(false)
  const reduced = useReducedMotion()
  const contentRef = useRef<HTMLDivElement>(null)
  const { play: playSound } = useUiSound()

  useLayoutEffect(() => {
    const content = contentRef.current
    if (!content) return
    const reduce = reduced ?? false

    if (!play) {
      if (!reduce) {
        gsap.set(content, { opacity: 0, y: 20 })
      }
      return
    }

    if (reduce) {
      setContentPlay(true)
      return
    }
    gsap.set(content, { opacity: 0, y: 20 })
    const tl = gsap.timeline()
    tl.call(() => setContentPlay(true), [], 1.8)
      .to(content, { opacity: 1, y: 0, duration: 0.6, ease: 'power2.out' }, 1.8)
    return () => {
      tl.kill()
    }
  }, [play, reduced])

  return (
    <section className="homepage-card relative z-1 grid">
      <div ref={contentRef} className="relative z-10 h-full flex items-center justify-center px-4 text-near-black">
        <HeroContent greetingRef={greetingRef} play={contentPlay} />
      </div>
      <button
        onClick={() => {
          playSound('toggle-on')
          onNextScheme()
        }}
        className="absolute bottom-4 left-4 z-20 inline-flex min-h-11 items-center gap-2 px-3 py-2 rounded-lg text-sm text-near-black bg-white/85 backdrop-blur-sm border border-black/10 hover:bg-white transition-colors"
      >
        <span>切换配色</span><span lang="en" className="font-mono">{schemeName}</span>
      </button>
    </section>
  )
}
