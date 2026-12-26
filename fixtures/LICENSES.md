# Fixture licences

The fixtures are test data. The repository's own licence (Apache-2.0) covers the code and the
authored fixtures; each third-party snapshot keeps its source's licence, listed below with its
attribution. The full legal code of each licence is in `third_party/licenses/`.

## Third-party snapshots

Snapshots of open-licensed pages, retrieved on 2026-12-06 with
`curl --compressed -A 'fact-survival-corpus/0.1 (+https://github.com/B0yko/fact-survival)'`, one
request at a time. Each `<fixture>.html` is the page body exactly as served; each `<fixture>.md`
is the site's own Markdown version, stored only when the site answered `Accept: text/markdown`
with a `text/markdown` Content-Type. The `<fixture>.facts.yaml` files are written for this
repository (how the facts were chosen: `third_party/SELECTION.md`).

| fixture | source URL | retrieved | licence | licence URL | attribution | changes |
|---|---|---|---|---|---|---|
| wikipedia-dawn | https://en.wikipedia.org/wiki/Dawn_(spacecraft) | 2026-12-06 | CC BY-SA 4.0 | https://creativecommons.org/licenses/by-sa/4.0/ | Wikipedia contributors | none, bytes as served |
| wikipedia-fortran | https://en.wikipedia.org/wiki/Fortran | 2026-12-06 | CC BY-SA 4.0 | https://creativecommons.org/licenses/by-sa/4.0/ | Wikipedia contributors | none, bytes as served |
| wikipedia-tallinn | https://en.wikipedia.org/wiki/Tallinn | 2026-12-06 | CC BY-SA 4.0 | https://creativecommons.org/licenses/by-sa/4.0/ | Wikipedia contributors | none, bytes as served |
| wikipedia-titanium | https://en.wikipedia.org/wiki/Titanium | 2026-12-06 | CC BY-SA 4.0 | https://creativecommons.org/licenses/by-sa/4.0/ | Wikipedia contributors | none, bytes as served |
| k8s-node-pressure-eviction | https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/ | 2026-12-06 | CC BY 4.0 | https://creativecommons.org/licenses/by/4.0/ | The Kubernetes Authors | none, bytes as served |
| k8s-pod-lifecycle | https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/ | 2026-12-06 | CC BY 4.0 | https://creativecommons.org/licenses/by/4.0/ | The Kubernetes Authors | none, bytes as served |
| k8s-resource-quotas | https://kubernetes.io/docs/concepts/policy/resource-quotas/ | 2026-12-06 | CC BY 4.0 | https://creativecommons.org/licenses/by/4.0/ | The Kubernetes Authors | none, bytes as served |
| mdn-cache-control | https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cache-Control | 2026-12-06 | CC BY-SA 2.5 | https://creativecommons.org/licenses/by-sa/2.5/ | Mozilla Contributors | none, bytes as served |
| mdn-font-weight | https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Properties/font-weight | 2026-12-06 | CC BY-SA 2.5 | https://creativecommons.org/licenses/by-sa/2.5/ | Mozilla Contributors | none, bytes as served |
| mdn-img | https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/img | 2026-12-06 | CC BY-SA 2.5 | https://creativecommons.org/licenses/by-sa/2.5/ | Mozilla Contributors | none, bytes as served |
| cloudflare-d1-limits | https://developers.cloudflare.com/d1/platform/limits/ | 2026-12-06 | CC BY 4.0 | https://creativecommons.org/licenses/by/4.0/ | Cloudflare, Inc. and contributors | none, bytes as served; Markdown version as served on Accept: text/markdown |
| cloudflare-durable-objects-limits | https://developers.cloudflare.com/durable-objects/platform/limits/ | 2026-12-06 | CC BY 4.0 | https://creativecommons.org/licenses/by/4.0/ | Cloudflare, Inc. and contributors | none, bytes as served; Markdown version as served on Accept: text/markdown |
| cloudflare-workers-limits | https://developers.cloudflare.com/workers/platform/limits/ | 2026-12-06 | CC BY 4.0 | https://creativecommons.org/licenses/by/4.0/ | Cloudflare, Inc. and contributors | none, bytes as served; Markdown version as served on Accept: text/markdown |
| cloudflare-workers-pricing | https://developers.cloudflare.com/workers/platform/pricing/ | 2026-12-06 | CC BY 4.0 | https://creativecommons.org/licenses/by/4.0/ | Cloudflare, Inc. and contributors | none, bytes as served; Markdown version as served on Accept: text/markdown |
| github-actions-billing | https://docs.github.com/en/billing/concepts/product-billing/github-actions | 2026-12-06 | CC BY 4.0 | https://creativecommons.org/licenses/by/4.0/ | GitHub, Inc. and contributors | none, bytes as served; Markdown version as served on Accept: text/markdown |
| github-lfs | https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-git-large-file-storage | 2026-12-06 | CC BY 4.0 | https://creativecommons.org/licenses/by/4.0/ | GitHub, Inc. and contributors | none, bytes as served; Markdown version as served on Accept: text/markdown |

Wikipedia revisions (permanent links to the exact text snapshotted):

- `wikipedia-dawn`: https://en.wikipedia.org/w/index.php?title=Dawn_(spacecraft)&oldid=1386626433
- `wikipedia-fortran`: https://en.wikipedia.org/w/index.php?title=Fortran&oldid=1387795512
- `wikipedia-tallinn`: https://en.wikipedia.org/w/index.php?title=Tallinn&oldid=1389372606
- `wikipedia-titanium`: https://en.wikipedia.org/w/index.php?title=Titanium&oldid=1384300593

The share-alike terms of CC BY-SA 4.0 (Wikipedia) and CC BY-SA 2.5 (MDN) apply to those
snapshot files only (`wikipedia-*` and `mdn-*` in `third_party/`), not to the rest of the
repository; the facts files next to them are this repository's own work.

### Where each licence was read (2026-12-06)

- Wikipedia: https://en.wikipedia.org/wiki/Wikipedia:Copyrights ("Most of Wikipedia's text and
  many of its images are co-licensed under the Creative Commons Attribution-ShareAlike 4.0
  International License"); each page footer says the same.
- Kubernetes: https://github.com/kubernetes/website/blob/main/LICENSE (the CC BY 4.0 legal code;
  GitHub detects it as CC-BY-4.0); page footer: "© 2026 The Kubernetes Authors | Documentation
  Distributed under CC BY 4.0".
- MDN: https://github.com/mdn/content/blob/main/LICENSE.md ("All prose content is available
  under CC-BY-SA 2.5"; code examples added on or after 2010-08-20 are CC0) and
  https://developer.mozilla.org/en-US/docs/MDN/Writing_guidelines/Attrib_copyright_license
  (attribution to "Mozilla Contributors").
- Cloudflare: https://github.com/cloudflare/cloudflare-docs/blob/production/LICENSE (CC BY 4.0)
  and its README ("Cloudflare and any contributors grant you a license to the Cloudflare
  Developer Documentation ... under the Creative Commons Attribution 4.0 International Public
  License"; code under MIT, LICENSE-CODE).
- GitHub Docs: https://github.com/github/docs/blob/main/LICENSE (CC BY 4.0) and its README
  ("Creative Commons Attribution 4.0 - for documentation and content in the assets, content, and
  data folders"; code under MIT, LICENSE-CODE).

### Licence texts

- `third_party/licenses/CC-BY-4.0.txt`: https://creativecommons.org/licenses/by/4.0/legalcode.txt
- `third_party/licenses/CC-BY-SA-4.0.txt`: https://creativecommons.org/licenses/by-sa/4.0/legalcode.txt
- `third_party/licenses/CC-BY-SA-2.5.txt`: creativecommons.org publishes no `.txt` for 2.5
  (`https://creativecommons.org/licenses/by-sa/2.5/legalcode.txt` returned 404); this file is
  the page https://creativecommons.org/licenses/by-sa/2.5/legalcode converted to plain text
  (markup removed, wording unchanged).

## Authored fixtures

The authored fixtures (`authored/`) are written for this repository and licensed under Apache-2.0
like the rest of it. Velo Labs and Northwind Notes are fictional. Each page isolates one layout; the
`isolates` key of its facts file says which: `pricing-table`, `tile-grid`, `definition-list`,
`figure-caption`, `tabs-hidden-panels`, `streamed-ssr`, `repeated-labels`, `nested-lists`,
`footnoted-numbers`, `card-image-link`, `controls`.

## Worked example

`example/boiko-work-before.*` and `example/boiko-work-after.*`: the page `/work/` of
https://boiko.ai, built with the site's own build script (`node scripts/build.mjs`) from its
repository at commit `7870db2` (before the 22 November 2026 markup fix) and `5c0e5fa` (after),
files `dist/work/index.html` and `dist/work/index.md`. Content (c) Andrii Boiko, included as test
data.

Redaction: personal contact addresses replaced with `contact@example.com`; no declared fact depends on
them. No other byte of these snapshots was changed. The third-party snapshots contain no personal
address (a test checks every fixture).

