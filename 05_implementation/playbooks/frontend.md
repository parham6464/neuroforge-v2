---
id: NF-FRONTEND
type: playbook
title: Frontend implementation
description: Accessible, responsive UI changes verified in a real browser.
tags: [frontend, ui, accessibility]
---
# Frontend playbook

1. Reuse existing design tokens, components and spacing before adding new ones.
2. Handle loading, empty, error and disabled states explicitly.
3. Preserve keyboard navigation, visible focus, labels and semantic roles; images need meaningful `alt`.
4. Test responsive widths (mobile and desktop) and long/RTL text without horizontal overflow.
5. Rendering must not trust client-side checks for security; the server still enforces permissions.
6. Verify in a real browser when the change affects layout/interaction, not only TypeScript build.
