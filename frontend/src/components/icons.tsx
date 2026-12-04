import type { ReactNode } from 'react'

type IconProps = { size?: number }

/** Outline icons (24 px grid, drawn with `currentColor`): no icon library needed. */
function icon(children: ReactNode) {
  return function Icon({ size = 16 }: IconProps) {
    return (
      <svg
        className="icon"
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.8}
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden
        focusable="false"
      >
        {children}
      </svg>
    )
  }
}

export const SearchIcon = icon(
  <>
    <circle cx="11" cy="11" r="6.5" />
    <path d="m20 20-4.2-4.2" />
  </>,
)
export const CloseIcon = icon(<path d="M6 6l12 12M18 6 6 18" />)
export const PencilIcon = icon(
  <>
    <path d="m4 20 4.2-.9L19 8.3a2 2 0 0 0-2.8-2.8L5.4 16.3 4 20Z" />
    <path d="m14.8 6.9 2.8 2.8" />
  </>,
)
export const TrashIcon = icon(
  <>
    <path d="M4.5 7h15M9 7V4.5h6V7M6.5 7l.8 12a2 2 0 0 0 2 1.8h5.4a2 2 0 0 0 2-1.8l.8-12M10 10.5v6M14 10.5v6" />
  </>,
)
export const PinIcon = icon(
  <>
    <path d="M12 21s-6.5-5.7-6.5-11a6.5 6.5 0 0 1 13 0c0 5.3-6.5 11-6.5 11Z" />
    <circle cx="12" cy="10" r="2.3" />
  </>,
)
export const MapIcon = icon(
  <>
    <path d="m3.5 5.5 5.5-2 6 2 5.5-2v15l-5.5 2-6-2-5.5 2Z" />
    <path d="M9 3.5v15M15 5.5v15" />
  </>,
)
export const PortfolioIcon = icon(
  <>
    <rect x="3.5" y="6" width="17" height="14" rx="2" />
    <path d="M7 6V4.5A1.5 1.5 0 0 1 8.5 3h7A1.5 1.5 0 0 1 17 4.5V6M3.5 11h17M10 11v2h4v-2" />
  </>,
)
export const ProgressIcon = icon(
  <>
    <path d="M4 20h16M6 16v-4h3v4M11 16V9h3v7M16 16V5h3v11" />
  </>,
)
export const TeamIcon = icon(
  <>
    <circle cx="9" cy="8" r="2.5" />
    <path d="M3.5 19v-2a5.5 5.5 0 0 1 11 0v2ZM16 5.5a2.5 2.5 0 0 1 0 5M17 13a5 5 0 0 1 3.5 4.8V19" />
  </>,
)
export const PersonIcon = icon(
  <>
    <circle cx="12" cy="8" r="3" />
    <path d="M4.5 20v-2a7.5 7.5 0 0 1 15 0v2Z" />
  </>,
)
export const PersonAddIcon = icon(
  <>
    <circle cx="8.5" cy="8" r="2.5" />
    <path d="M3 19v-2a5.5 5.5 0 0 1 11 0v2M18 8v8M14 12h8" />
  </>,
)
export const PotentialIcon = icon(
  <>
    <path d="M4 19h16M6 16l4-5 3 2 5-7" />
    <path d="M15 6h3v3" />
  </>,
)
/** Agency storefront, matching the white symbol inside the map markers. */
export const StoreIcon = icon(
  <>
    <path d="M7.5 5.5h9l2.5 5c.4.8-.1 1.7-1 1.7H6c-.9 0-1.4-.9-1-1.7l2.5-5Z" />
    <path d="m9.5 7.5-.5 3m5.5-3 .5 3M6 12.2v6.3c0 .55.45 1 1 1h10c.55 0 1-.45 1-1v-6.3M10.5 19.5v-4h3v4" />
  </>,
)
export const ClockIcon = icon(
  <>
    <circle cx="12" cy="12" r="8.5" />
    <path d="M12 7.5V12l3 2" />
  </>,
)
export const FileCsvIcon = icon(
  <>
    <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z" />
    <path d="M14 3v5h5M8.5 13h7M8.5 17h7M12 11v8" />
  </>,
)
export const FilePdfIcon = icon(
  <>
    <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z" />
    <path d="M14 3v5h5M8.5 17c1.5-.5 2.6-2.4 3.5-5 .9 2.6 2 4.5 3.5 5-1.6.2-5-.4-7 0Z" />
  </>,
)
export const TableIcon = icon(
  <>
    <rect x="3.5" y="5" width="17" height="14" rx="2" />
    <path d="M3.5 10h17M3.5 14.5h17M9.5 5v14" />
  </>,
)
export const ListIcon = icon(<path d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01" />)
export const ChevronIcon = icon(<path d="m6 9 6 6 6-6" />)
export const InfoIcon = icon(
  <>
    <circle cx="12" cy="12" r="8.5" />
    <path d="M12 11v5.5M12 7.8h.01" />
  </>,
)
export const ResetIcon = icon(<path d="M4 12a8 8 0 1 0 2.6-5.9M4 4v4.5h4.5" />)
export const EraserIcon = icon(
  <>
    <path d="m7.5 19.5-3.6-3.6a1.5 1.5 0 0 1 0-2.1L13.8 3.9a1.5 1.5 0 0 1 2.1 0l4.2 4.2a1.5 1.5 0 0 1 0 2.1L10.8 19.5Z" />
    <path d="M10.8 19.5H20M8.8 9l6.2 6.2" />
  </>,
)
export const BookIcon = icon(
  <path d="M5 4.5A1.5 1.5 0 0 1 6.5 3H19v15H6.5A1.5 1.5 0 0 0 5 19.5ZM5 19.5A1.5 1.5 0 0 0 6.5 21H19v-3M9 7.5h6" />,
)
export const SunIcon = icon(
  <>
    <circle cx="12" cy="12" r="4" />
    <path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M5.6 18.4 7 17M17 7l1.4-1.4" />
  </>,
)
export const MoonIcon = icon(<path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5Z" />)
export const ChatIcon = icon(<path d="M4.5 5.5h15a1.5 1.5 0 0 1 1.5 1.5v8.5a1.5 1.5 0 0 1-1.5 1.5H11l-4.5 3.5V17h-2A1.5 1.5 0 0 1 3 15.5V7a1.5 1.5 0 0 1 1.5-1.5Z" />)
export const SendIcon = icon(<><path d="M20.8 3.2 3.3 10.1l7.1 3.4 3.4 7.1 7-17.4Z" /><path d="M10.4 13.5 20.8 3.2" /></>)
export const ChevronRightIcon = icon(<path d="m9 6 6 6-6 6" />)
export const CheckIcon = icon(<path d="m5 12.5 4.5 4.5L19 7.5" />)
export const DownloadIcon = icon(<path d="M12 4v11m0 0-4-4m4 4 4-4M5 19.5h14" />)
export const FilterIcon = icon(<path d="M4 5.5h16l-6 7.2V19l-4 1.5v-7.8Z" />)
export const LayersIcon = icon(
  <>
    <path d="m12 3.5 9 4.8-9 4.8-9-4.8Z" />
    <path d="m3 12.5 9 4.8 9-4.8M3 16.5l9 4.8 9-4.8" />
  </>,
)
export const CalendarIcon = icon(
  <>
    <rect x="4" y="5.5" width="16" height="14.5" rx="2" />
    <path d="M4 10h16M8.5 3.5v4M15.5 3.5v4" />
  </>,
)
export const PhoneIcon = icon(
  <path d="M6.6 4h2.7l1.4 3.8-1.9 1.3a10.4 10.4 0 0 0 5.1 5.1l1.3-1.9 3.8 1.4v2.7a1.8 1.8 0 0 1-1.9 1.8A14.6 14.6 0 0 1 4.8 5.9 1.8 1.8 0 0 1 6.6 4Z" />,
)
// EXPERIMENT: grouping of zones (components/map/groups.ts)
export const GroupIcon = icon(
  <>
    <path d="M7 3.5 11 6v4.5L7 13l-4-2.5V6Z" />
    <path d="M17 3.5 21 6v4.5L17 13l-4-2.5V6Z" />
    <path d="M12 11.5l4 2.5v4.5L12 21l-4-2.5V14Z" />
  </>,
)
