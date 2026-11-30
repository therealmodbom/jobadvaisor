import { useId } from 'react'

/** How alike a submitted posting text is to the stored one it matched, as a percentage from 80
 * (the least that counts as alike) to 100 (the same text). A bar from orange at 80 to green at
 * 100 with a marker at `percent` (clamped to the scale); the number stands beside it, so color
 * is never the only cue. The ends are labelled and a hint says why the scale starts at 80. The
 * bar's colors are its own, the same in both themes: `--negative` to `--success` turns brown in
 * the middle. */
export function Similarity({ percent }: { percent: number }) {
  const labelId = useId()
  const at = Math.max(0, Math.min(100, (percent - 80) * 5))
  return (
    <div className="flex flex-col gap-1 text-[15px]">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span id={labelId} className="text-muted-foreground">Textähnlichkeit</span>
        <div className="flex flex-col gap-1">
          <div role="meter" aria-labelledby={labelId} aria-valuemin={80} aria-valuemax={100}
               aria-valuenow={percent} aria-valuetext={`${percent} %`}
               className="relative h-2.5 w-44 rounded-full bg-[linear-gradient(in_oklch_to_right,#E8590C,#2F9E44)]">
            <span aria-hidden="true" style={{ left: `${at}%` }}
                  className="absolute top-1/2 size-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-[3px] border-card bg-foreground shadow" />
          </div>
          <div aria-hidden="true" className="flex w-44 justify-between text-xs text-muted-foreground tabular-nums">
            <span>80 %</span><span>100 %</span>
          </div>
        </div>
        <span className="font-bold tabular-nums">{percent} %</span>
      </div>
      <p className="text-[13px] text-muted-foreground">Ab 80 % gilt ein Text als ähnlich, 100 % ist derselbe Text.</p>
    </div>
  )
}
