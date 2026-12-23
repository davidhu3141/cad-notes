# Third-party frontend files

Three.js **0.188.0**, including `OrbitControls`, is distributed under the MIT license; see [LICENSE.three](LICENSE.three).

The files are unmodified copies from the [official npm package](https://registry.npmjs.org/three/0.188.0), verified against its published SHA-512 integrity value when downloaded. This is a pinned dependency for the initial replay experiment, not a repo-wide CAD viewer recommendation.

- `package/build/three.module.js`
- `package/build/three.core.js`
- `package/examples/jsm/controls/OrbitControls.js`

Keeping these files local allows the viewer to load without npm, a frontend build, or a CDN. All of the ES modules load when the page opens; switching steps requires no additional modules or geometry requests.
