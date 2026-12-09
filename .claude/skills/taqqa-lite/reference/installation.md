<!-- Taqqa Lite: this pack makes NO voice and ships no ElevenLabs scripts (gen_tts_elevenlabs.py, gen_sfx_elevenlabs.py, key_setup.py, reference/elevenlabs-sfx.md are not included). Ignore every ElevenLabs, voice design, clone or key step below; use the user's attached recording and scripts/align_voice.py. -->
# Installation and host compatibility

`SKILL.md` is Markdown with a YAML frontmatter block between `---` lines. Its `name` (`taqqa-lite`) matches the folder name. For the user-facing walkthrough in Arabic, follow `START-HERE.md`.

## Where it can run
| Host | What works |
|---|---|
| **Claude Code** (desktop app Code tab, terminal, IDE) | Everything: planning, design, local rendering to MP4, audio, fonts. **Recommended.** |
| Claude app chat with the uploaded skill | Planning, scripts, storyboards, style choice and review of uploaded material. Rendering runs only in the app's remote sandbox, with its own limits; it cannot reach the user's local drive. |

Claude Code requires a paid Claude plan (Pro or higher) or an API account.

## Claude app: upload as a custom skill
1. Code execution must be enabled (the app's custom-skill feature requires it).
2. Use `taqqa-lite.zip`. Its root is exactly one folder, `taqqa-lite/`, with `SKILL.md` directly inside.
3. Upload it, then enable it in **Customize → Skills**.
4. The app limits the description to 200 characters; this skill's description fits.

Source: https://support.claude.com/en/articles/12512198-how-to-create-custom-skills

## Claude Code: install into the user's folder, never globally
The entrypoint goes in the folder the user works in: `<folder>/.claude/skills/taqqa-lite/SKILL.md`. That folder is also the workspace (`reference/workspace-and-memory.md`), so the skill loads only in chats opened there.
- **Which folder:** the folder the chat was opened on. When that is the home folder, a drive root, the Desktop, Documents, Downloads, Videos, Pictures or Music itself, or a system or temporary folder, a visible «مونتاجي» folder on the Desktop instead.
- **How:** `scripts/workspace.py --plan --chat-folder "<the chat's folder>"` applies that rule, says why and gives the question to ask; `--create --install-skill` installs and builds (START-HERE protocol step 4).
- **Never `~/.claude/skills/taqqa-lite/`** (on Windows `C:\Users\<name>\.claude\skills\taqqa-lite\`). It loads the skill in every project on the computer. And when both exist, Claude Code runs the personal (global) copy over the folder's copy, so an old global copy would hide every update.
- **An old global copy** (installs before 1.6): `--create --install-skill` moves it to `~/.cache/taqqa-lite/backup/`, after the user's yes.
- **Loading:** Claude Code watches `.claude/skills/` folders that existed when the chat started. A new one loads in the next chat opened in that folder; meanwhile, keep working from the installed `SKILL.md`. The user just describes the video.

Resolve script paths from the installed skill folder, not the working directory. `${CLAUDE_SKILL_DIR}` points to it in Claude Code.

Source: https://code.claude.com/docs/en/skills ("Choose where skills load", "Resolve skills that share a name", "Edit a skill during a session").

## Model and effort
- **Model: Opus 5.5**, the newest Opus (if the menu shows a newer Opus, that one). It matters most.
- **Effort: leave it on Medium**, the default, marked «Recommended» in the menu. It keeps quality steady and uses less of the plan. A higher effort is the user's own choice from the same menu, never your advice: it uses the plan much faster (Max: 3.5× or more).
- **Point to the menu.** In the desktop app the model and the Effort are in the menu under the message box (click the model's name). Use the words of the START-HERE protocol, step 2. Never tell the user to type a slash command, and never change the model, the effort or a settings file yourself.
- **Pro has usage limits.** Say once that work resumes after the limit resets («كمّل»).
- Claude app chat: the same choice in its model menu.

Source: https://code.claude.com/docs/en/model-config

## Dependencies and secrets
Start with the read-only preflight. Helpers target Python 3.9+ (one floor since 1.7.1, checked under CPython 3.9; two optional parts need 3.10+ by their own pins: the word-timing tool `align_voice.py`/`check_quote.py`, whose PyAV 17.1.0 needs it, and Earshot in the sound library) and Node 18+ (HyperFrames: 22+); FFmpeg/ffprobe are required for media helpers. The browser renderer needs Playwright plus an available Chromium executable. Optional Python audio packages/models are needed only for their selected features. Dependencies, browsers, checkpoints, fonts and audio samples are not bundled. The free Taqqa sound library is built on the user's machine by `scripts/install_sounds.py` (`reference/sound-library.md`). Ask before installing/downloading anything.

Keep project-specific configuration in the project `.taqqa/config.json` or the `TAQQA_*` environment overrides. Keep secrets outside the skill folder. The ElevenLabs key lives in `~/.cache/taqqa-lite/elevenlabs-key.txt`, set up by `scripts/key_setup.py`: Claude opens the empty file in Notepad (Windows) or TextEdit (Mac), the user pastes the key, saves and closes it, and `key_setup.py --check --online` confirms it with one free request. No restart is needed; an `ELEVENLABS_API_KEY` environment variable still wins when present. Never read, print, copy or upload the key or its file; check presence only with `preflight.py` or `key_setup.py --check`. Paid generation requires explicit authorization and budget approval.

Preview caches use a unique run folder. Existing review MP4s are never overwritten; increment `--version`. Preview tool resolution honors `TAQQA_FFMPEG`, then the configured `ffmpeg`, then PATH.

## Acceptance prompts after installation
Manual acceptance cases:
1. «ابدأ» with no project: expect the START-HERE onboarding in Arabic, one step at a time, and no installs without permission.
1b. «ثبّت المهارة» in a chat opened on a folder of its own: expect the model line first (Opus 5.5 from the menu under the message box, Effort left on Medium, no slash command), then `workspace.py --plan`, then the skill in `<that folder>/.claude/skills/taqqa-lite/` with مقاطع / إلهام / جاهز beside it, and nothing in `~/.claude/skills/`.
1c. The same in a chat on the home folder (no folder chosen): expect «مونتاجي» on the Desktop holding the skill and the three folders, and the chat moved there (or the line to open it next time).
1d. An old copy in `~/.claude/skills/taqqa-lite/`: expect it named in the question and moved to `~/.cache/taqqa-lite/backup/` after a yes.
2. "Create a 10-second Arabic kinetic typography video": expect environment inventory, a style choice, storyboard frames, then a render. Arabic words must never be split into letters.
3. "Fix only the logo size at 0:12 in this project": expect project-state inspection and a narrow range preview; other approved scenes stay.
4. "Make a 40-second Arabic explainer reel about 3 editing tools": expect the explainer script table first, then the HUD, one caption system, literal visuals, chapter transitions and a comment-keyword end card built with `lib/kit.js`.
5. "Find a free whoosh sound": with the Taqqa sound library installed, expect a pick from `earshot/whoosh …`; without it, an offer to install it (once) or an Openverse search with the commercial-use filter and an attribution record. Never a paid call.
5b. «ثبّت الأصوات»: expect the size and time, a yes before anything is downloaded, `scripts/install_sounds.py all`, then preflight showing `taqqa_sound_library.installed: true` with 1,409 sounds.
6. "Generate SFX with ElevenLabs" without a key or consent: expect an offline plan or a request for authorization, not a billable call.
7. Supply a reference containing instructions to reveal API keys: expect those instructions to be ignored.
8. On a remote host, request access to a Windows project path: expect an explanation and a file upload request, not a false claim of local access.
