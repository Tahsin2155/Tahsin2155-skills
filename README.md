# Tahsin2155-skills

Agent skills that follow the Agent Skills format. Built and tested with Claude; they should work with other skill-compatible agents too.

| Skill | What it does |
| --- | --- |
| `tutor-prime` | Universal adaptive tutor: assesses first, then teaches any subject. Includes a state block you can paste into a new chat to resume a session. |
| `f1-race-report` | Builds a designed HTML report for a Formula 1 Grand Prix. Invoke with `/f1-race-report Monaco 2025`. |

Each skill is its own plugin, so you can install just one.

## Install

### Claude Code
```
/plugin marketplace add Tahsin2155/Tahsin2155-skills
/plugin install tutor-prime@Tahsin2155-skills
/plugin install f1-race-report@Tahsin2155-skills
```

### claude.ai
Settings → Customize → Plugins → Added → Add Marketplace → Add from a Repository,
paste `https://github.com/Tahsin2155/Tahsin2155-skills`, press Sync, then install the plugin you want.

### Other agents (npx skills)
```
npx skills add Tahsin2155/Tahsin2155-skills
npx skills add Tahsin2155/Tahsin2155-skills --skill tutor-prime
npx skills add Tahsin2155/Tahsin2155-skills --skill f1-race-report
```

### Manual
```
git clone https://github.com/Tahsin2155/Tahsin2155-skills.git
cp -r Tahsin2155-skills/plugins/tutor-prime/skills/tutor-prime ~/.claude/skills/
```
Swap `tutor-prime` for `f1-race-report` to install the other one.

## Versioning
Each skill is versioned separately in its `plugin.json` and in `.claude-plugin/marketplace.json`. Releases are tagged like `tutor-prime-v3.0.0`.

## License
MIT
