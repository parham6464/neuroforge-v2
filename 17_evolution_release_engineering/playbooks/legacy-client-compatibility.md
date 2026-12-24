# Playbook: Legacy client compatibility

**Activation:** backend/API change while mobile, web, desktop or external clients may remain on older versions.

1. Detect client versions from real manifests (`package.json`, `pubspec.yaml`, Gradle/Info.plist) or documented evidence; never invent them.
2. Build the compatibility matrix from evidence and mark runtime verification false until tested.
3. Compare old client contracts with the new backend using `ere contracts`; add adapters for legacy shapes or keep the old API version served.
4. Test each discoverable old client or its recorded contract against the new backend; record fixtures and results.
5. Keep legacy support until usage evidence is zero and deprecation prerequisites are met.
