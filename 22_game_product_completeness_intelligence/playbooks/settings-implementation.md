# Playbook: Implementing Settings Correctly
1. Identify the underlying subsystem first (display API, audio buses, dialogue/captions, input actions, localization, save). If missing → implement the subsystem first.
2. Add the real behavior and persist it (settings file/config with defaults + reset). Only then expose the UI control.
3. Bind UI to the behavior (not to a label-only variable). Handle unsupported values (device-reported modes only), conflicts (input remapping), and safe revert on failure.
4. Provide accessible names/descriptions, keyboard/controller navigation, and immediate feedback.
5. Verify functionally: change → observe real effect → restart → persists → reset works → failure path safe. Record evidence with `gpci verify`.
