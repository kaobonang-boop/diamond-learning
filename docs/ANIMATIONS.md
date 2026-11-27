# Motion system

One system, defined in `static/css/diamond.css` and `static/js/diamond.js`, used on every page.

- `data-reveal` (optional value `left`, `right`, `scale`): fade/slide in when scrolled into view; replays when it leaves and returns.
- `data-stagger` on a container: children reveal one after another.
- `data-progress="NN"` on a bar: grows to NN%.
- Hover: buttons lift 3px, cards 2–6px, arrows nudge. Reveals use the CSS `translate`/`scale` properties so they never fight hover `transform`.
- Hero: staged entrance on load.
- Page navigation: cross-document View Transitions (`@view-transition { navigation: auto }`); browsers without support navigate normally.
- `prefers-reduced-motion: reduce` switches all of it off. Content is visible without JavaScript (`.js` is added by a nonce'd inline script).
