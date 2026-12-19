Paste this into Claude Code in the OTHER project, after unzipping the kit into a folder outside the project (for example ../designkit):

---
Restyle this project to use the design kit in ../designkit. Change appearance only. Do not change logic, routes, data fetching, API calls, state, props, file names or folder structure.

Steps:
1. Check this project's Tailwind version first. The kit is written for Tailwind 3. If this project uses Tailwind 4, move the same token values into its @theme config instead of copying tailwind.config.ts, and tell me before you do.
2. Install only what is missing: `geist`, `lucide-react`. Do not upgrade anything else.
3. Merge, do not overwrite: add the kit's colors, fontFamily, fontSize, borderRadius, boxShadow, keyframes and animation into this project's tailwind theme.extend. Add the :root variables and the base/components layers from the kit's globals.css into this project's global CSS. Keep this project's existing rules that the kit does not cover.
4. In the root layout, add only the Geist font imports and the two font variable classes on <html> (see src/app/layout.example.tsx). Do not replace the layout.
5. Copy src/lib/cn.ts and src/components/ui/* into this project only where no file with that name exists. If one exists, show me the difference and ask.
6. Go through the existing pages and swap raw buttons, inputs, cards, modals and text colors for the kit components and tokens (bg-bg, bg-surface, text-ink, text-ink2, text-ink3, border-line, accent). Keep every handler and prop exactly as it is.
7. Run this project's typecheck and a clean build. Report the results and list every file you changed.
---
