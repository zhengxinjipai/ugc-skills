# UGC Skills · H3 LAN handoff and Muse

[LAN setup and 768p walkthrough (Chinese)](skills/ugc-h3-local/references/lan.md) · Both standard shots and managed 4E requests accept integer resolution 768.

[ugc-h3-local](skills/ugc-h3-local/SKILL.md) detects cuts in a target video, extracts local reference frames and lets Codex write shot-specific prompts. It submits selected images and prompts to one MiniMax H3 Studio project over the LAN v1 API. Codex stops at the submission receipts. Open Studio to monitor jobs and review output.

[Voice plans](skills/ugc-h3-local/references/speech.md) bind an approved Studio voice version to native dialogue or separate narration. Use `h3.py --voices` to list available roles. Narration-only edits reuse the existing video shots.

```sh
npx skills add zhengxinjipai/ugc-skills -g --skill ugc-h3-local
```

Requires a Studio server with LAN video API v1, and a Mac or Linux client with Python 3.9+. Install FFmpeg and FFprobe for video splitting. Follow the [configuration guide](skills/ugc-h3-local/references/run.md) to save a private endpoint and key. Use HTTP only on a trusted LAN. Run `python3 -m unittest discover -s tests -v` for offline tests. Original Muse skills are unchanged.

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
