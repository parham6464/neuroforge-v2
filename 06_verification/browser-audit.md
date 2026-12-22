---
id: NF-BROWSER
type: reference
title: Real browser verification
description: Check the rendered page, not only source or build output.
tags: [browser, ui, verification]
---
# Browser verification

When a UI or web route changes, verify the running page at a real URL when a browser tool is available:

- Page loads without console errors or failed critical requests.
- Core controls work via keyboard/pointer; labels and roles are accessible.
- Layout works at mobile and desktop widths; no unintended horizontal overflow.
- Loading, empty, error and success states render correctly.
- Screenshots or DOM evidence are saved under `.neuroforge/evidence/`.
- If no browser is available, report `not_run` and do not claim visual verification.
