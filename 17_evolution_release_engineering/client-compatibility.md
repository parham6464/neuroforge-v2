# Client compatibility matrix

Compatibility rows are built from evidence, not guesses: package manifests (`package.json`, `pubspec.yaml`, Android/iOS version fields), routes/contracts and documented consumers.

- Record client name, known version, contract version it uses, backend version, compatibility status, evidence and whether runtime verification happened.
- Typical statuses: structurally compatible (runtime unverified), requires adapter/upgrade, unknown/no client evidence.
- Do not infer that a mobile app version talks to a particular API version unless the repository proves it. Keep it `unknown` and add a real test.
- Test discovered legacy clients against the new backend through their old contracts when breaking changes exist.
- A compatibility matrix is a planning artifact until real cross-version integration tests execute.
