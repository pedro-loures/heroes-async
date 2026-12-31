# Android chat sender colors

In Game chat, the sender label previously showed the right color name but always used gold text. The correction uses the sender slot for both the name and the text color. It applies to current and earlier messages. Unknown slots keep the gold fallback. Message bodies are unchanged.

| Player | Name color |
| --- | --- |
| Red | #ff9285 |
| Blue | #86bcff |
| Tan | #edc797 |
| Green | #88df9a |
| Orange | #ffaf64 |
| Purple | #de9aff |
| Teal | #5de2d9 |
| Pink | #ffacd1 |

## Applying the correction

This branch contains a [source patch](../mobile/native-android/chat-color.patch) and [Java regression test](../mobile/native-android/ChatColorTest.java). The Android port is developed separately. The patch targets the R13.1 Android source tree with its original line endings. From that tree, run `git apply --check <patch-path>` followed by `git apply <patch-path>`. Compile the test alongside HeroesSetup and run eu.vcmi.vcmi.ChatColorTest with the Android API classes available.

Local API 35 compilation and the eight valid and two unknown slot checks passed. The development APK passed package verification. No APK is included. Check refresh, reopening and earlier messages on an Android device before release.
