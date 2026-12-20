# Draft: The Constrix mobile application (report chapter material)

Working material for the report chapter on the mobile app. Every statement below
matches the code in `mobile_app/` as of 20 December 2026. Rewrite it in your own
words; it is not meant to be pasted as is. Delete this file before the final commit
if you do not want it in the repository.

## 1. Why a mobile application

Most of the work on a construction project happens on site, not in the office. The
site engineer who pours a footing, the inspector who checks reinforcement, and the
contractor who reports a late delivery are standing in the field with a phone, not
at a desk. The web platform serves the office (planning, review, documents, IFC
models, analysis); the mobile application serves the field. Its job is to let the
person on site report what happened, prove it with photos, and receive what needs
their attention, at the moment it happens rather than at the end of the day.

## 2. Technology

The app is written in Flutter (Dart), which produces a native Android application
from one code base. The main libraries and what each is used for:

| Concern | Library | Use in Constrix |
| --- | --- | --- |
| HTTP | Dio | One API client for every call, with the access token attached automatically |
| State and dependency injection | Riverpod | Screens read services and session state without creating them |
| Navigation | go_router | Named routes, and a different home screen per role |
| Secure storage | flutter_secure_storage | Access and refresh tokens are kept in the platform's encrypted store |
| Audio | record, audioplayers | Recording voice commands and playing spoken answers |
| Photos and files | image_picker, file_picker | Site evidence from the camera or gallery |
| Connectivity | connectivity_plus | Telling the user when the phone is offline |
| Push notifications | Firebase Cloud Messaging, flutter_local_notifications | Alerts when the app is closed |
| Languages | Flutter localization (ARB files) | Full Arabic and English, with right-to-left layout in Arabic |

## 3. Architecture

The app is organised in layers, so that a screen never talks to the network directly:

1. **Features** (`lib/features/`): the screens, one folder per area (tasks, site
   reports, reviews, issues, messages, voice, notifications, and so on).
2. **Services** (`lib/services/`): the operations a screen can ask for, such as
   "submit evidence for this task" or "send this voice command".
3. **Repositories** (`lib/repositories/`): turn server responses into Dart models.
4. **Core** (`lib/core/`): shared infrastructure: the API client, session and
   permissions, secure storage, push notifications, theme and translations.

The mobile app has no database and no business rules of its own. It is a second
client of the same REST API (`/api/v1`) the web application uses. This is the
central design decision: there is one source of truth (the server and its
PostgreSQL database), so the office and the field always see the same data, and
every rule (who may do what, which task needs review, when a cost reaches the
budget) is written once, on the server.

## 4. Security on the phone

- **Sign-in** uses the same accounts as the website. The server returns a
  short-lived access token and a refresh token. Both are stored in the phone's
  encrypted secure storage, never in plain preferences.
- **Silent renewal.** When the server answers 401 because the access token has
  expired, the API client exchanges the refresh token for a new one and repeats
  the request once. The user is not logged out in the middle of their work.
- **Permissions.** After sign-in the app loads the user's capabilities and uses
  them to show only the actions that person may take: a client does not see task
  tools, and a site engineer sees reporting tools. This is a convenience for the
  user, not the protection. The server checks every request again, so a modified
  app still cannot do more than the account allows.
- **Transport.** Release builds refuse unencrypted `http` traffic, so the
  published app can only talk to the server over HTTPS.

## 5. What each user does on the phone

The home screen and its shortcuts depend on the person's role:

- **Site and discipline engineers:** see their own tasks, start a task, record
  progress, attach photo evidence, submit finished work for review, write site
  reports, raise issues and discuss a task with the team.
- **Consultant / reviewer:** a queue of work waiting for their review, with
  approve, request rework and request clarification.
- **Contractor:** their tasks, evidence and site reports.
- **Client (owner):** reports, pending actions and messages only, without the
  technical tools, the same limits as on the website.
- **Everyone:** messages, notifications, profile, Arabic or English.

## 6. The voice assistant on mobile

The phone is where speaking is easier than typing, for example with gloves on or
standing on scaffolding. The user records a sentence such as "the footing in zone A
is 80% done". The app sends the audio to the server, which transcribes it, and a
general-purpose large language model, constrained by written rules and the user's
permissions, turns it into a structured proposal (here: update the progress of
that task). The proposal is shown to the user, who confirms or cancels. Only after
confirmation does the server perform the change. The model never changes data on
its own, and it can only propose actions the user is already allowed to do.

## 7. How data moves from the phone to the website

A worked example you can draw as a sequence diagram:

1. A site engineer finishes a task on site, sets progress to 100% and attaches two
   photos in the app.
2. The app sends the photos and the progress update to the API with the engineer's
   token.
3. The server checks the engineer is assigned to that task, saves the evidence,
   moves the task to "under review", and records a domain event.
4. The event creates a notification for the discipline's reviewer, delivered as a
   push notification on their phone and in the bell on the website.
5. The reviewer opens the task on the website, sees the same photos, and approves.
6. The approval is saved once; the engineer's phone shows the task as done the next
   time it loads, and the project progress on the client's dashboard moves.

Nothing is copied between the phone and the website. Both read and write the same
records through the same API, so the "synchronisation" is simply that there is
only one copy.

## 8. Connecting to the server

The server address is not written into the code; it is passed when the app is
built (`--dart-define=API_BASE_URL=...`). During development the phone uses the
computer's Wi-Fi address (`localhost` on a phone means the phone itself), and the
published app uses the deployed HTTPS address. The steps are in `docs/MOBILE_APP.md`.

## 9. Testing

The app has 142 automated tests in ten test files, covering data models,
navigation per role, the design system, translation coverage in both languages,
push notification handling, and the voice conversation and confirmation flow.
`flutter analyze` reports no issues. The client home shortcuts were changed and
re-tested on 20 December 2026.

## 10. Limitations and future work

- **No offline mode yet.** The app detects when the phone has no connection and
  tells the user, but an action taken offline is not stored for later. Sites often
  have weak coverage, so an offline queue (save locally, send when the connection
  returns, resolve conflicts) is the most valuable next step.
- **Android first.** The code is cross-platform, but only the Android build has been
  produced and tested; an iOS build needs an Apple developer account and a Mac.
- **Push notifications depend on Firebase** being configured for the published app.
- **Trained models on company data.** The assistant uses a general LLM guided by
  rules, not a model trained on the company's projects. Training on each office's
  own history would need a strict isolation layer so that no company's data can
  reach another's model or leave its environment. That is planned future work,
  not part of this version.
