---
title: "The Rutter Pattern: AI Memory Through Continuous Refinement"
author: konrad
published: 2025-12-21T12:00:00Z
excerpt: "Pilots who survived the age of sail had rutters — distilled wisdom from accumulated voyages. Your AI workflow needs the same: park documents for raw experience, durable artifacts for extracted patterns."
tags: ["AI Workflows", "Claude Code"]
hero: "hero.png"
---
<blockquote>
<p><em>&ldquo;A rutter was a small book containing the detailed observation of a pilot who had been there before. It recorded magnetic compass courses between ports and capes&hellip; the how we got there and how we got back: how many days on a special tack, the pattern of the wind&hellip; where there were friends and where foes.&rdquo;</em>
— James Clavell, <em>Shōgun</em></p>
</blockquote>
<p>Pilots who survived the age of sail had rutters — small books of <strong>extracted wisdom</strong> from accumulated voyages. Safe passages, dangerous shoals, where to find friends and foes.</p>
<p>Your AI workflow needs the same thing.</p>
<hr />
<h2 id="two-artifacts-two-purposes">Two Artifacts, Two Purposes</h2>
<p>Working with Claude Code, I&rsquo;ve landed on two complementary artifacts:</p>
<table>
<thead>
<tr>
<th>Artifact</th>
<th>Purpose</th>
<th>Updates</th>
</tr>
</thead>
<tbody>
<tr>
<td><strong>Park documents</strong></td>
<td>Raw voyage logs — what happened this session</td>
<td>After each session</td>
</tr>
<tr>
<td><strong>Durable artifacts</strong></td>
<td>The rutter — distilled patterns that hold up</td>
<td>When patterns prove themselves</td>
</tr>
</tbody>
</table>
<p>The park document captures everything. The durable artifacts keep only what matters for the next voyage.</p>
<hr />
<h2 id="the-voyage-log-park-documents">The Voyage Log: Park Documents</h2>
<p>The <a href="https://github.com/konradish/prompt-kit/blob/main/claude-config/commands/session/park.md">park protocol</a> is a slash command that compresses a session into an AI-optimized summary. Run <code>/session:park</code> at the end of a working session and it captures:</p>
<ul>
<li><strong>Decisions made</strong> and their rationale</li>
<li><strong>Mistakes and learnings</strong> — what didn&rsquo;t work initially</li>
<li><strong>Technical details</strong> — bug root causes, configurations, API patterns</li>
<li><strong>Improvements needed</strong> — gaps in documentation, missing tools</li>
</ul>
<p>Here&rsquo;s a simplified example:</p>
<pre><code class="language-markdown"># Park: API Integration Refactor
**Date:** 2025-12-13

## What Happened
Refactored the data sync pipeline to handle rate limiting.

## Key Outcomes

- Added exponential backoff to API calls
- Discovered the `/export` endpoint supports pagination
- Fixed timezone bug in date parsing

## Lessons

- ✅ Rate limiting pattern worked first try
- ❌ Spent 40 minutes debugging case-sensitive config keys
- 💡 The `/export` endpoint is more reliable than `/highlights` for bulk operations

## .claude Improvements

- [ ] Add rate limiting pattern to CLAUDE.md
- [ ] Create skill for API debugging workflow
</code></pre>
<p>This is the voyage log. Everything that happened, including dead ends and what you&rsquo;d do differently.</p>
<hr />
<h2 id="the-rutter-durable-artifacts">The Rutter: Durable Artifacts</h2>
<p>When patterns prove themselves across multiple sessions, they graduate from park documents to <strong>durable artifacts</strong>. In Claude Code, this means:</p>
<table>
<thead>
<tr>
<th>Artifact</th>
<th>What Goes Here</th>
<th>Example</th>
</tr>
</thead>
<tbody>
<tr>
<td><a href="https://github.com/konradish/prompt-kit/blob/main/claude-config/CLAUDE.md">CLAUDE.md</a></td>
<td>Universal patterns, project context</td>
<td>&ldquo;Use <code>uv</code> for Python, never <code>pip</code>&ldquo;</td>
</tr>
<tr>
<td><a href="https://github.com/konradish/prompt-kit/tree/main/claude-config/skills">Skills</a></td>
<td>Domain-specific workflows</td>
<td><code>provider-ingestion/</code>, <code>chart-review/</code></td>
</tr>
<tr>
<td><a href="https://github.com/konradish/prompt-kit/tree/main/claude-config/commands">Slash Commands</a></td>
<td>Repeatable macros</td>
<td><code>/commit</code>, <code>/pr</code>, <code>/session:park</code></td>
</tr>
<tr>
<td>Hooks</td>
<td>Deterministic automation</td>
<td>Auto-format on save, lint on edit</td>
</tr>
<tr>
<td>REFERENCE.md</td>
<td>Detailed technical info</td>
<td>API configurations, server IDs</td>
</tr>
</tbody>
</table>
<p>The park document asks &ldquo;what happened?&rdquo; The rutter asks &ldquo;what should every future session know?&rdquo;</p>
<hr />
<h2 id="from-voyage-log-to-rutter">From Voyage Log to Rutter</h2>
<p>The <a href="https://github.com/konradish/prompt-kit/blob/main/claude-config/commands/session/park-apply.md">park-apply</a> command extracts learnings and routes them:</p>
<pre><code class="language-markdown">## Park Apply Summary

### Learnings Extracted

#### Code Patterns (→ CLAUDE.md)
- **Python `and` truthiness**: Returns value, not boolean
- **React key stability**: Never include editable content in keys

#### Anti-Patterns (→ Skills)
- `python-gotchas`: Added Decimal serialization
- `wsl-cross-platform`: Added PowerShell curl warning

#### Tech Debt (→ Issue tracker)
- Created: Remove instructor dependency
</code></pre>
<p>Notice the routing. A universal one-liner goes to CLAUDE.md. A detailed debugging workflow becomes a Skill. A technical reference goes to REFERENCE.md. The rutter is not one file — it&rsquo;s the whole Claude Code configuration layer.</p>
<hr />
<h2 id="what-doesnt-make-the-cut">What Doesn&rsquo;t Make the Cut</h2>
<p>A park document might include:</p>
<ul>
<li>&ldquo;Tried three different API endpoints before finding the right one&rdquo;</li>
<li>&ldquo;Spent 40 minutes debugging a typo in the config file&rdquo;</li>
<li>&ldquo;Refactored the approach twice before settling on the final design&rdquo;</li>
</ul>
<p>The rutter keeps:</p>
<ul>
<li>&ldquo;Use <code>/api/v2/export</code> for bulk operations — it&rsquo;s paginated and more reliable&rdquo;</li>
<li>&ldquo;Config keys are case-sensitive in production but not locally&rdquo;</li>
</ul>
<p>The voyage was interesting. The rutter is useful.</p>
<hr />
<h2 id="when-to-update-the-rutter">When to Update the Rutter</h2>
<p>Not after every session. After enough sessions to see patterns:</p>
<ul>
<li>When the same mistake happens twice</li>
<li>When a workaround becomes standard practice</li>
<li>When you notice yourself explaining the same thing to fresh contexts</li>
<li>When a technique proves itself across multiple projects</li>
</ul>
<p>The rutter captures <strong>what held up</strong>, not what seemed good at the time.</p>
<hr />
<h2 id="the-refinement-loop">The Refinement Loop</h2>
<ol>
<li><strong>Park after sessions</strong> — Run <code>/session:park</code> to capture raw experience</li>
<li><strong>Review periodically</strong> — Run <code>/session:apply</code> to extract recurring patterns</li>
<li><strong>Promote to artifacts</strong> — Route learnings to CLAUDE.md, Skills, or Commands</li>
<li><strong>Prune what didn&rsquo;t hold</strong> — Remove instructions that caused problems</li>
</ol>
<p>The rutter gets better by removing what didn&rsquo;t work, not by adding everything new.</p>
<hr />
<h2 id="real-example-wsl-docker">Real Example: WSL + Docker</h2>
<p>From my <a href="https://github.com/konradish/prompt-kit">prompt-kit configuration</a>:</p>
<p>In <strong>CLAUDE.md</strong> (the one-liner version):</p>
<pre><code class="language-markdown">- Use `host.docker.internal` for host access, not `localhost`
</code></pre>
<p>In <strong>Skills</strong> (the detailed workflow):</p>
<pre><code class="language-markdown">## WSL + Docker Gotchas

- Socket-based port checks instead of PowerShell curl
- Build-time vars need `--force-recreate --build`
- LAN IPs (192.168.x.x) for cross-container networking
- Run `docker compose` from WSL, not Windows CMD
</code></pre>
<p>This emerged from five different debugging sessions across three projects. Each time I hit one of these, I&rsquo;d park it. Eventually the pattern was clear enough to extract — some to CLAUDE.md for quick reference, the rest to a dedicated skill for deeper context.</p>
<hr />
<h2 id="the-punchline">The Punchline</h2>
<p>The pilots who survived the age of sail didn&rsquo;t have better ships. They had better rutters.</p>
<p>Build park documents for raw experience. Build durable artifacts for extracted wisdom. Let experience accumulate, then distill.</p>
<hr />
<p><strong>Sources:</strong></p>
<ul>
<li>James Clavell, <em>Shōgun</em> (1975)</li>
<li><a href="https://github.com/konradish/prompt-kit">prompt-kit</a> — Claude Code configuration system with park protocol and artifact templates</li>
<li><a href="https://github.com/konradish/prompt-kit/blob/main/claude-config/commands/session/park.md">park.md</a> — The park protocol definition</li>
<li><a href="https://github.com/konradish/prompt-kit/blob/main/claude-config/commands/session/park-apply.md">park-apply.md</a> — The extraction workflow</li>
</ul>
