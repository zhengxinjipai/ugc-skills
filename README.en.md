# UGC Skills · H3 LAN handoff and Muse

[中文](README.md) · [Windows 11 setup](skills/ugc-h3-local/references/windows.md) · [macOS and Linux setup](skills/ugc-h3-local/references/start.md) · [Examples](skills/ugc-h3-local/references/workflow.md) (guides in Chinese)

## Choose a mode before batch submission

After the full prompts, choose **Quick test** (320P, HyperFlow Flash 8bit, 4 steps) or **Standard** (768P, HyperFlow Flash 8bit, 8 steps). Select shot IDs or explicitly choose all. Each shot defaults to one candidate. New Flash submissions require `--generation quick` or `--generation standard` on macOS/Linux, and `-Generation quick` or `-Generation standard` on Windows. [See both command examples](skills/ugc-h3-local/references/engine.md#选档后投递).

Codex ends the task after Studio accepts the selected shots into batch management. A queued job is ready for scheduling. A held job is waiting for queue capacity. Check progress and results in Studio.

## Phone-shot UGC

Codex shows the full, copyable prompt for each shot directly in Simplified Chinese, skipping abbreviated previews. Spoken lines stay in the requested language. It matches the operator's position, hand contact, gaze, available light and sound to the action. A phone on a stand stays still. A handheld shot can briefly trail the motion while keeping the key product detail clear. Use the [local brief](skills/ugc-h3-local/references/brief.md) for continuity across shots. See the [paired image and video prompts](skills/ugc-h3-local/references/pillow.md#手持跟拍示例).

The [shooting guide](skills/ugc-h3-local/references/shooting.md#手机实拍感) draws on Keane's [AI UGC Realism Skill](https://github.com/ESRHENG/ai-ugc-realism-skill) and adapts the approach to H3's single-image voice workflow. No extra installation is needed.

## VieNeu V4 voice lookup

The skill includes 670 Vietnamese display names. Try `--v4-voices "缘河眉"` on macOS/Linux or `V4Voices -VoiceName "缘河眉"` on Windows. Confirm the matching role in Studio with `--voices` or `Voices`. A published H3 reference can guide native speech. Managed 4E requires a separate compatible synthesis configuration. The index contains no recordings or credentials.

## Choose a voice after shot analysis

> Use $ugc-h3-local to break down reference.mp4. Show the timing, product actions, speakers and dialogue. Ask me to choose a voice before preparing the final shot plan. Wait for my approval before submitting.

Codex asks in the conversation after checking the shots. Running the split script alone does not open a picker.

1. **Import a reference recording.** Use 2–15 seconds of clean, authorized single-speaker audio. Import it into Studio’s audio library. On the server, open Model Settings → UGC Voice Roles and Permissions, select the recording, review its permitted uses and publish a role version.
2. **Pick a fixed voice.** Choose a numbered role by language, accent, version and supported use. Reuse the same version for each speaker across shots. Only published roles are visible over the LAN. VieNeu V4 previews are separate and choosing a role does not trigger paid synthesis.
3. **Skip speech.** Specify whether to keep ambient sound or mute the entire clip.

A recording alone can guide native dialogue. Separate narration requires a configured synthesis voice. Managed 4E requires a compatible Vietnamese role enabled for both uses. Resume interrupted submissions from the original folder with the same voice plan and receipts.

## Connect to Studio

[LAN setup and 768p walkthrough (Chinese)](skills/ugc-h3-local/references/lan.md) · Both standard shots and managed 4E requests accept integer resolution 768.

[ugc-h3-local](skills/ugc-h3-local/SKILL.md) detects cuts in a target video, extracts local reference frames and lets Codex write shot-specific prompts. It submits selected images and prompts to one MiniMax H3 Studio project over the LAN v1 API. Codex stops at the submission receipts. Open Studio to monitor jobs and review output.

[Voice plans](skills/ugc-h3-local/references/speech.md) bind an approved Studio voice version to native dialogue or separate narration. Use `h3.py --voices` to list available roles. Narration-only edits reuse the existing video shots.

```sh
npx skills add zhengxinjipai/ugc-skills -g --skill ugc-h3-local
```

Enable LAN video API v1 in Studio. Windows 11 users can skip the shell command above and run the bundled h3-win.ps1 with Windows PowerShell. Use Voices to list roles. This client supports silent image shots and managed Vietnamese audio_led dialogue. For other workflows use macOS or Linux with Python 3.9+, Pillow, FFmpeg and FFprobe. Follow the [configuration guide](skills/ugc-h3-local/references/run.md) to save a private endpoint and key. Use HTTP only on a trusted LAN. Run `uv run --with pillow python -m unittest discover -s tests -v` for offline tests. Original Muse skills are unchanged.

---

# Muse UGC Skills

[中文](README.md) | English

Agent Skills for making AI UGC videos with Muse that look like a real person shot them on a phone. Install them and tell your Agent "I want to make a UGC video". It starts with your voiceover script and walks you to the finished cut, one step at a time.

Use it for product ads, a new social account, an app launch or brand content. You can do every step by hand in a browser with no API setup, then switch to the automated route once you know the flow.

Companion article (in Chinese): "Make realistic AI UGC videos with Muse for free: the full workflow + open-source Skills", posted on X by [@0xEcho99](https://x.com/0xEcho99).

> I wrote the Skill files in Chinese. Claude Code, Codex and similar Agents read them fine and will talk to you in your own language.

## What's inside

| Part | What it does |
|---|---|
| Guided workflow Skill (`skills/muse-ugc-video`) | One setup step, then 7 steps. At the start of each step the Agent tells you what it will do and what it needs from you. It shows you the result and waits for your OK before moving on. Close it halfway and you pick up where you stopped |
| Pitfall checklist | The mistakes I hit while making real videos, written as rules inside each step. The Agent checks its work against them before it generates anything. Right now it mostly covers one person filming an indoor phone selfie while holding a product. I'll keep adding to it |
| Review calibration | The Agent turns each piece of your feedback into a rule. When a step gets through two videos in a row with no new rule, the Agent takes over reviewing that step |
| Prompt templates | Four English templates: master portrait tweaks, first frames, talking-head (A-roll) video and B-roll video |
| Reverse-prompt Skill (`skills/photo-reverse-prompt`) | Send it a real photo and it writes an English image prompt that recreates the shot |
| Image, video and review scripts | Generate images with Nano Banana Pro. Send several clips to Muse at once and download them when they finish. Pull frames from each clip and lay them next to the master portrait and product shot so you can compare |
| muse2api concurrency patch (`muse2api-patch`) | Lets one Muse account generate several clips at the same time. Includes a deployment config |

For editing, use the official Skill from the open-source [Hypit](https://github.com/hypit-ai/hypit), or follow the edit list your Agent writes and cut it yourself in CapCut.

## The 7 steps

| Step | What happens | Who leads |
|---|---|---|
| Setup | Pick manual or automated, create the project folder | Agent |
| 1 | Voiceover script: what to say, who it's for, how it flows | You, with the Agent guiding and checking |
| 2 | Find a real photo for reference and turn it into a prompt | Agent |
| 3 | Generate the master portrait. Every shot's person starts from it | Agent |
| 4 | Shot list: split the video into shots | You, with the Agent guiding and checking |
| 5 | Make a first frame for each clip | Agent |
| 6 | Generate the clips in Muse and review each one | Agent |
| 7 | Edit the final video | Agent |

You decide what the video says. The Agent makes the person on screen look like someone really filmed it.

## Install

Install with the [skills](https://github.com/vercel-labs/skills) CLI. It supports Claude Code, Codex and other Agents:

```bash
npx skills add Frio99/muse-ugc-skills -g
```

Or copy the two folders under `skills/` into your Agent's skills directory. For Claude Code that's `~/.claude/skills/`.

## What you need

**Manual (default)**:

- The Gemini web app or mobile app, for Nano Banana Pro image generation (Google sets usage limits)
- A Muse account
- A video editor such as CapCut
- `ffmpeg` for the review sheets (recommended)

**Automated (advanced)**. Set up only the parts you want. Your Agent walks you through it in the setup step:

- **Images**: a Gemini API key from Google AI Studio. Nano Banana Pro gave me the best results. To use another image model that accepts a reference image, change `GEMINI_IMAGE_MODEL`. To point at another endpoint that speaks the Gemini API format, change `GEMINI_BASE_URL`.
- **Video**: Docker + [muse2api](https://github.com/czg86389-hub/muse2api). You'll find deployment steps and the concurrency patch in `muse2api-patch/`.
- **Editing**: Node.js 22.15 or later + Hypit.

Put your keys in `~/.muse-ugc/.env` on your own computer. Don't paste them into a chat or commit them to any repo.

## Credits

- [muse2api](https://github.com/czg86389-hub/muse2api): wraps the Muse web app as an API. MIT licensed, copyright belongs to its author.
- [Hypit](https://github.com/hypit-ai/hypit): edit video by writing a document, with edit points tied to the spoken words.

## Notes

I'm still using this workflow and changing it as I go. Video models move fast.

The pitfall checklist comes from my own tests, so it covers a narrow range of scenes. If you shoot outdoor, multi-person, pet, non-English or app-demo videos and hit a problem the checklist misses, open an Issue or PR. Tell me what happened, which step it showed up in and how you fixed it. I'll merge it after I verify it. Send better prompts and methods too.

## License

MIT
