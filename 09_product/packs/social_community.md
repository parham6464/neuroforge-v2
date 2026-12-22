---
id: NF-DOMAIN-social_community
type: domain-pack
domain: social_community
title: "social_community - Social / Community Platform"
description: "Product domain requirements, lifecycles, risks and test prompts for social_community."
tags: [product, domain, social_community]
---
# social_community - Social / Community Platform

One job: surface implicit requirements and risks for this product domain without pretending every project needs every feature.

## Overview
- Domain: **Social / Community Platform** (شبکه اجتماعی و انجمن)
- Keywords: social network, community, forum, post, posts, comment, comments, follow, followers, feed, messaging, chat, profile, listings, marketplace, classifieds, discussion
- کلیدواژه‌ها: شبکه اجتماعی, انجمن, فروم, پست, کامنت, نظر, دنبال کردن, فالو, پیام, چت, پروفایل, آگهی, دیوار, گفتگو, اشتراک گذاری

## Roles and entities
- Roles: guest, member, moderator, community_admin, system
- Entities: User, Profile, Follow, Post, Comment, Reaction, Conversation, Message, Report, Notification, Block, MediaAsset

## Requirements

| ID | Category | Requirement | Rationale | Risk if missing | Signals |
|---|---|---|---|---|---|
| `soc.content_reporting` | essential | Report/flag flow for posts, comments and profiles with moderation queue | User-generated content creates abuse, spam and legal takedown obligations. | Harassment and illegal content stay visible and the platform becomes liable. | report, flag, moderation, moderator, abuse |
| `soc.blocking_and_privacy` | essential | Block, mute and visibility controls enforced across feed, search and DMs | Safety controls must work consistently, not only on one screen. | Blocked users keep interacting through profiles or messages. | block, mute, privacy, visibility, private_account |
| `soc.rate_limiting` | essential | Rate limits and cooldowns on posting, following, commenting and messaging | Automated spam and scraping abuse write endpoints. | Spam floods, follower-bombing and denial of service. | rate_limit, throttle, cooldown, limit |
| `soc.feed_pagination` | expected | Stable cursor pagination for feeds and comments | Offset pagination duplicates or skips posts on active feeds. | Users see repeated posts and cannot reach old content. | cursor, pagination, feed, next_page, page |
| `soc.notifications` | expected | In-app notifications with unread counts and user preferences | Social loops depend on timely, non-spammy notifications. | Engagement collapses or users disable everything. | notification, unread, notify, preference |
| `soc.account_deletion` | expected | Account deactivation and deletion with data ownership rules | Users must be able to leave; cascading deletion can break threads. | Orphaned data or retained accounts against user requests. | deactivate, delete_account, delete, anonymize |
| `soc.media_upload_safety` | essential | Validate uploaded media type/size, strip active content, serve from isolated storage | Aliasing SVG/HTML uploads to the main origin enables stored XSS. | Account takeover via malicious uploads. | upload, mime, magic_bytes, image, media, strip_metadata |
| `soc.spam_protection` | optional | Signup/login anti-automation (CAPTCHA, heuristics) when abuse appears | Needed once bots target the platform; adds friction and third-party dependency. | Fake accounts flood the community. | captcha, captcha_token, spam, rate_limit |
| `soc.direct_messages` | assumption | Direct messaging with conversation membership checks (if messaging is in scope) | Chat adds real-time and safety complexity; confirm whether the product includes it. | Users expect DMs that do not exist, or a rushed chat leaks messages. | conversation, dm, message, participant, websocket |

## Lifecycles
### report
- States: open, triaged, actioned, dismissed
- open -> triaged: actors=moderator; condition=report reviewed for urgency; side_effects=assign_moderator, preserve_evidence
- triaged -> actioned: actors=moderator, community_admin; condition=policy violation confirmed; side_effects=hide_or_remove_content, notify_reporter, apply_sanction
- triaged -> dismissed: actors=moderator; condition=no policy violation; side_effects=notify_reporter
- Failure handling: Removed content must remain available to moderators for appeals and legal requests without reappearing in public feeds.
- Audit: Moderation actions record moderator, rule, content version and appeal outcome.

## Edge cases
- A blocked user tries to react to an old comment or open a direct conversation.
- A user deletes a post that has 200 comments and reports.
- A moderator removes content while the author is editing it.
- An upload has a .png extension but HTML content inside.

## Security rules
- Use an HTML sanitizer allowlist for user markdown and render text, never raw HTML.
- Conversation membership and message ownership must be checked on every fetch, not inferred from ids.

## Testing prompts
- Upload an HTML payload named image.png and assert it is rejected or served as inert content.
- Block a user and verify their comments, mentions and messages are hidden across endpoints.
- Fetch the second feed page while new posts are created and assert no duplicates.

## User journeys
- **member: Publish and engage** -> sign_up -> complete_profile -> follow_interests -> create_post -> receive_reactions -> report_or_block
- **moderator: Handle reports** -> review_queue -> inspect_content -> hide_or_remove -> notify_users -> record_decision

## Check
Matched requirements are labeled `covered` only with code/test evidence; everything else stays `missing` or `unknown`. Never silently turn a recommendation into a requirement.
