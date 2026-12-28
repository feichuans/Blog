import { useState, type RefObject } from 'react'
import { AppleHelloEffectEnglish } from './apple-hello-effect-english'
import { HeroSignature } from './HeroSignature'

type HeroContentProps = {
  greetingRef?: RefObject<HTMLDivElement | null>
  play?: boolean
}

export function HeroContent({ greetingRef, play = true }: HeroContentProps) {
  const [helloComplete, setHelloComplete] = useState(false)

  if (!play) {
    return <div className="flex w-full max-w-96 flex-col items-center gap-6 @container" />
  }

  return (
    <div ref={greetingRef} className="flex w-full max-w-96 flex-col items-center gap-6 @container">
      <AppleHelloEffectEnglish
        className="w-[93%] h-auto"
        onAnimationComplete={() => setHelloComplete(true)}
      />
      <HeroSignature play={helloComplete} />
    </div>
  )
}
