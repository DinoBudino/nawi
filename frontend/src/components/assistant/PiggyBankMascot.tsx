/** Retired (unused) 8-bit piggy bank mascot. Replaced by HexMascot; kept in case it comes back. */
const sprite = [
  '......OO........',
  '.....OYYO.......',
  '.....OYYO.......',
  '......OO........',
  '...KK...KK......',
  '...KPPPPPPKK....',
  '..KLLLLLLLLPK...',
  '.KLLLLLLLLLPPK..',
  'KKLLLLLLKLLPPKK.',
  'KLLLLLLLLLLPPKDK',
  'KLLLLLLLLLLPPKDK',
  '.KLLLLLLLLLPPKK.',
  '..KPPPPPPPPPK...',
  '....KK....KK....',
  '....KK....KK....',
  '................',
]

const palette: Record<string, string> = {
  K: '#70414b',
  P: '#e893a4',
  L: '#f5b9c2',
  D: '#cf6f84',
  O: '#a87525',
  Y: '#f8cb66',
  W: '#fff1b3',
}

function editSprite(changes: [x: number, y: number, shade: string][]) {
  const rows = sprite.map((row) => [...row])
  for (const [x, y, shade] of changes) rows[y][x] = shade
  return rows.map((row) => row.join(''))
}

const frames = [
  sprite,
  editSprite([[8, 8, 'L'], [7, 9, 'K'], [8, 9, 'K'], [9, 9, 'K']]),
  editSprite([[0, 8, '.'], [0, 7, 'K'], [6, 1, 'W'], [11, 13, '.'], [9, 13, 'K'], [11, 14, '.'], [9, 14, 'K']]),
]

// One path per shade keeps each frame small, even in a long conversation.
const framePaths = frames.map((frame) =>
  Object.entries(palette).map(([shade, fill]) => {
    let d = ''
    frame.forEach((row, y) => {
      for (let x = 0; x < row.length; x++) {
        if (row[x] !== shade) continue
        const start = x
        while (row[x + 1] === shade) x++
        d += `M${start} ${y}h${x - start + 1}v1h-${x - start + 1}z`
      }
    })
    return { shade, fill, d }
  }).filter(({ d }) => d),
)

export function PiggyBankMascot() {
  return (
    <svg className="piggy-sprite" viewBox="0 0 16 16" width="32" height="32" shapeRendering="crispEdges" aria-hidden="true" focusable="false">
      {framePaths.map((paths, index) => (
        <g key={index} className={`piggy-sprite-frame piggy-sprite-frame--${index}`}>
          {paths.map(({ shade, fill, d }) => <path key={shade} d={d} fill={fill} />)}
        </g>
      ))}
    </svg>
  )
}
