# The website's 3D scenes

Three white clay scenes, drawn live in the browser with three.js: a port, a stack of containers and a ship at sea.
The code is in `frontend/src/features/website/live`. `kit.ts` has the colours and the container, `ship.ts` the ships and
the water, `port.ts` and `others.ts` the scenes, `stage.ts` the light, camera and pointer. Every scene is one function
of time, so it can be stopped, started or shown at any moment.

`scene.tsx` shows a still picture first and puts the live scene over it. The still stays when the browser
has no WebGL, or the machine cannot keep up. A scene loads when it is near and runs
only while it is on the screen. On a slow machine it first does with less (`lighter` in `stage.ts`), and gives up last.
With less motion asked for it starts paused, with a play button.

The light is balanced so that open ground comes out as exactly the colour of the page. If `--ground` of `.site` changes in
`index.css`, change `GROUND` in `kit.ts` too.

The stills are the live scenes at second 0. To make them again, run the site in development, give the canvas the full
size (port 2400 x 1240, stack 1440 x 1260, away 2400 x 1000) and save what `canvas.seek(0)` returns, as WebP at full and half size into `frontend/src/features/website/scenes`.
