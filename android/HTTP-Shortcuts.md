# Phone setup: HTTP Shortcuts

[HTTP Shortcuts](https://http-shortcuts.rmy.ch/) (open source; F-Droid or Play Store)
adds a "Save reel" entry to Android's Share menu that sends the link to the server.

## 1. Variables (☰ → Variables → +)

- **`shared`**, type *Text*: open its settings and enable
  **"Allow receiving value from Share dialog"** (shared text). Leave the value empty.
- **`folder`**, type *Select*: one option per folder, e.g. `Tech`, `Recipes`, `Fun`, `Inbox`.
  Turn on multi-line/"allow custom value" if your version offers it, to type a new folder.
  (`GET https://reels.glargh.fr/folders` with the same token lists existing ones.)

## 2. Shortcut (+ → Regular shortcut), name it "Save reel"

- **Method / URL:** `POST` `https://reels.glargh.fr/share`
- **Authentication:** *Bearer token* → the `TOKEN` from the server's `.env`
- **Request body:** *Form parameters (x-www-form-urlencoded)*
  - `text` = `{shared}`  (insert the variable)
  - `folder` = `{folder}`
- **Response handling:** show the response as a *Toast*. You'll see
  `Queued for Tech`, `Already saved in Tech`, or an error.
- **Trigger & Execution settings:** enable **"Show in Share menu"**
  (and "Wait for network" so shares made offline are sent later).

## 3. Use it

In Instagram (or TikTok/YouTube): **Share → Copy link** isn't needed. Use
**Share → More/⋯ → HTTP Shortcuts → Save reel**, pick the folder, done.
The reel shows up in Nextcloud under `Reels/<folder>/` a minute later
(with `NTFY_URL` set, you also get a push when it's saved or fails).
