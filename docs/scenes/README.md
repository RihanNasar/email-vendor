# The website's pictures

White clay models of a port, a stack and a ship, drawn by `scene.js` in the exact colour of our ground so they lie on
the page without an edge. Nothing is a photo or bought. The finished files are in
`frontend/src/features/website/scenes`: each at full and half size, for the light and the dark page.

To change one: in this folder run `npm i --no-save three@0.170.0`, serve it (`npx serve .`), open
`/?scene=port&w=2400&h=1240&light=120` (add `&dark=1` for the dark page), wait, save the picture, and convert it to
WebP at both sizes. More `light` means softer shadows and a longer wait. Sizes: port 2400 x 1240, stack 1440 x 1260,
away 2400 x 1000.
