# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Windows 10/11 desktop users, comfortable with technical tools, who chat with their own OpenAI-compatible model endpoint to inspect and manage their PC and named SSH hosts. Persian, English and other RTL/LTR languages are used. The UI is also installed as a PWA on phones.

## Product Purpose
PeDitX-AI is a user-controlled assistant with a loopback-only web UI and a CLI. Success: the user can see and control exactly what the assistant may do (Limited, Plan, Ask, Full) and approve each tool call.

## Positioning
The user owns the model endpoint, memory, and permissions; nothing leaves the machine except requests to the endpoint they configured.

## Capabilities and Constraints
Sessions, attachments, memory files (user.md, memory.md, long-term-memory.md), Claude-compatible skills, private-Git sync, workspace folder, SSH/SMB. The service stays on 127.0.0.1. The UI must keep RTL support and stay one self-contained HTML file with no network dependencies (strict CSP). See `docs/architecture.md`.

## Brand Commitments
Name PeDitX-AI; logo `assets/peditx-ai.png`. The user asked for a modern, slick dark UI with purple neon colors (confirmed 2026-11-28).

## Product Principles
- Permissions are always visible and one click away.
- Calm, scannable chat; configuration stays out of the way until needed.
- Never imply capabilities the app does not have.

## Accessibility & Inclusion
RTL languages must work. Keyboard operable, visible focus, text contrast at least 4.5:1.
