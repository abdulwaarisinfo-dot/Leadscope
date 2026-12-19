# Leadscope design kit

Look: warm off-white background, white cards, stone-gray text, indigo accent, Geist font, 14px base text, small rounded corners, soft shadows.

## Tokens (all in src/app/globals.css as RGB triplets, wired in tailwind.config.ts)
| Tailwind name | Value (RGB) | Use |
|---|---|---|
| bg | 250 250 249 | page background |
| surface | 255 255 255 | cards, inputs, modals |
| sunken | 245 245 244 | hover, chips, tracks |
| line / line2 | 231 229 228 / 214 211 209 | borders |
| ink / ink2 / ink3 | 28 25 23 / 87 83 78 / 140 134 129 | text: main / secondary / muted |
| accent | 79 70 229 | focus ring, selection, links |
| good / warn / bad | 22 128 74 / 180 83 9 / 185 28 28 | status |

Font: Geist Sans and Geist Mono (npm package `geist`). Sizes: 2xs 11/16, xs 12/16, sm 13/20, base 14/22. Radius: lg 8px for buttons and inputs, xl 12px, 2xl 16px. Shadows: card, pop, drawer. Animations: fadeIn, slideIn, rise, shimmer.

## Components (src/components/ui)
Button (primary, secondary, ghost, danger; sm, md), IconButton, Field, Input, Textarea, ChipInput, LinesInput, Segmented, Checkbox, Menu, Modal, Drawer, ToastProvider and useToast, Spinner, Skeleton, Kbd, Avatar, CopyButton, EmptyState, Banner, SectionTitle.
Needs `lucide-react` for icons. `cn` is in src/lib/cn.ts.
