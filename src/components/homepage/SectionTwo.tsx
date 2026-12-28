export function SectionTwo() {
  return (
    <section
      className="homepage-card relative z-1 grid place-items-center bg-[#fffdf6]/80 px-4 py-12 text-near-black sm:px-8"
      aria-labelledby="about-feichuan"
    >
      <div className="w-full max-w-lg">
        <h2 id="about-feichuan" className="text-5xl font-medium tracking-tight sm:text-7xl">Feichuan</h2>
        <p className="mt-4 text-balance text-base leading-relaxed sm:text-xl">
          我是前端开发者，喜欢研究交互和动效。这里记录我在 WebGL 和 AI 界面上的实验。
        </p>
        <nav aria-label="探索博客" className="mt-6 flex flex-wrap gap-x-6">
          <a className="py-3 underline underline-offset-4" href="/blogs">读文章</a>
          <a className="py-3 underline underline-offset-4" href="/labs">看实验</a>
          <a className="py-3 underline underline-offset-4" href="/about">关于我</a>
        </nav>
      </div>
    </section>
  )
}
